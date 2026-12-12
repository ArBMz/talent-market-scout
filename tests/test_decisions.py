import json
import unittest
from unittest.mock import Mock

import httpx
from langgraph.types import Command

from src.graph import build_graph
from src.nodes.screening import LABELS, classify, complete, metrics
from src.schemas import Analysis, Extraction, Intake, Match, Plan, Verdict
from src.tools.decisions import SystemOne


def answer(label="match", close=False):
    probs = dict(match=.49, reject=.48, review=.03) if close else {
        key: .9 if key == label else .05 for key in LABELS}
    return dict(choice=label, confidence=.8, probabilities=probs)


def votes(*indices):
    return Analysis(decisions=[Verdict(index=i, label="match", reason="same role") for i in indices])


class DecisionTests(unittest.TestCase):
    def test_default_model_routing(self):
        for port, configured, expected in [(8888, "", "default"), (8888, "custom", "custom"),
                                            (8081, "", None), (9999, "default", "default")]:
            with self.subTest(port=port, configured=configured):
                def handle(request):
                    payload = json.loads(request.content)
                    self.assertEqual(payload.get("model"), expected)
                    if expected is None:
                        self.assertNotIn("model", payload)
                    return httpx.Response(200, json={"model": "served-model",
                                                     "answers": {"relevance": answer()}})

                client = SystemOne(port, configured, transport=httpx.MockTransport(handle))
                self.addCleanup(client.close)
                result = client.decide("relevance", {}, "Relevant?", LABELS)
                self.assertEqual(result["model"], "served-model")

    def test_wire_format_and_retry(self):
        calls = []

        def handle(request):
            self.assertEqual(str(request.url), "http://127.0.0.1:8081/v1/systemone")
            body = json.loads(request.content)
            calls.append(body)
            self.assertEqual(body["model"], "mini")
            self.assertEqual(body["questions"]["relevance"]["type"], "choice")
            result = answer()
            if len(calls) == 1:
                result["probabilities"]["match"] = 2
            return httpx.Response(200, json={"answers": {"relevance": result}})

        client = SystemOne(model="mini", transport=httpx.MockTransport(handle))
        self.addCleanup(client.close)
        result = client.decide("relevance", {}, "Relevant?", LABELS)
        self.assertEqual(result["attempts"], 2)
        self.assertEqual(result["choice"], "match")

    def test_wrong_endpoint(self):
        client = SystemOne(transport=httpx.MockTransport(lambda req: httpx.Response(404)))
        self.addCleanup(client.close)
        with self.assertRaisesRegex(RuntimeError, "404"):
            client.decide("relevance", {}, "Relevant?", LABELS)

    def test_partial_duplicate_and_foreign(self):
        ask = Mock(side_effect=[votes(0, 1, 1, 12), votes(2, 1)])
        rows = [{"id": str(i)} for i in range(3)]
        result = complete(ask, {}, rows, Mock())
        self.assertEqual(set(result), {"0", "1", "2"})
        self.assertEqual([r["index"] for r in ask.call_args.args[2]["ads"]], [1, 2])

    def test_missing_is_pending(self):
        report = classify(Mock(return_value=votes()), {}, [{"id":"x"}], None, "llm", Mock(), .15)
        self.assertEqual(report[0]["final"], "pending")
        self.assertEqual(metrics(report)["coverage"], 0)

    def test_hybrid_review(self):
        client = Mock()
        client.decide.side_effect = [answer(), answer("reject"), answer(close=True), answer("review")]
        ask = Mock(return_value=votes(0, 1))
        rows = [dict(id=str(i), title=str(i)) for i in range(4)]
        audit = classify(ask, {}, rows, client, "hybrid", Mock(), .15)
        self.assertEqual([r["final"] for r in audit], ["match", "reject", "match", "match"])
        self.assertEqual([r["title"] for r in ask.call_args.args[2]["ads"]], ["2", "3"])
        self.assertNotIn("id", client.decide.call_args.args[1]["ad"])

    def test_shadow_is_advisory(self):
        client = Mock()
        client.decide.side_effect = [answer("reject"), RuntimeError("offline")]
        audit = classify(Mock(return_value=votes(0, 1, 2)), {}, [{"id":str(i)} for i in range(3)],
                         client, "shadow", Mock(), .15)
        self.assertEqual([r["route"] for r in audit], ["reject", "pending", "pending"])
        self.assertTrue(all(r["final"] == "match" for r in audit))
        self.assertEqual(client.decide.call_count, 2)

    def test_hybrid_failure_stops(self):
        client = Mock()
        client.decide.side_effect = RuntimeError("offline")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            classify(Mock(), {}, [{"id":"a"}], client, "hybrid", Mock(), .15)

    def test_historical_metrics(self):
        audit = [{"id":str(i), "final":"match" if i < 22 else "reject"} for i in range(30)]
        audit += [{"id":"demo-away", "final":"reject"}, {"id":"demo-other", "final":"reject"}]
        score = metrics(audit)
        self.assertEqual((score["precision"], score["recall"], score["f1"]), (1, .7333, .8462))

    def test_full_hybrid_benchmark(self):
        model, client = Mock(), Mock()
        plan = Plan(titles=["HR Manager"], location="Bangalore", country="in", assumptions=[])
        chain = model.with_structured_output.return_value.with_retry.return_value
        chain.invoke.side_effect = [Intake(questions=[]), plan] + [Extraction(records=[]) for _ in range(6)]
        model.bind_tools.return_value.invoke.side_effect = [
            Mock(tool_calls=[dict(name="search_jobs", args=dict(title="HR Manager", location="Bangalore",
                                                                 country="in", days=d))]) for d in (14,30,60)]
        def decide(name, state, *args):
            ad = state["ad"]
            return answer("reject" if ad["location"] != "Bangalore" or ad["title"] == "Piano Tutor" else "match")
        client.decide.side_effect = decide
        graph = build_graph(model, client=client, mode="hybrid", synthetic=True, benchmark=True)
        cfg = {"configurable":{"thread_id":"hybrid"}}
        graph.invoke(dict(role="HR Manager", location="Bangalore"), cfg)
        client.decide.assert_not_called()
        result = graph.invoke(Command(resume={"action":"approve"}), cfg)
        self.assertEqual(client.decide.call_count, 32)
        self.assertEqual(len(result["jobs"]), 30)
        self.assertEqual(metrics(result["audit"])["f1"], 1)
        self.assertTrue(all(not j["skills"] for j in result["jobs"]))
        self.assertIn("missing skill extraction: 30", " ".join(result["brief"]["notes"]))
    def test_answer_specialist(self):
        from src.schemas import Review
        for mode in ("shadow", "hybrid"):
            model, client = Mock(), Mock()
            client.decide.return_value = {"choice": "conflict"}
            chain = model.with_structured_output.return_value.with_retry.return_value
            chain.invoke.side_effect = [Intake(questions=["City in Texas?"]), Review(unresolved=[]),
                Plan(titles=["Painter"], location="Calcutta", country="in", assumptions=[])]
            g = build_graph(model, mode=mode, client=client, check_answers=True, synthetic=True)
            cfg = {"configurable":{"thread_id": mode}}
            g.invoke(dict(role="Painter", location="Texas"), cfg)
            state = g.invoke(Command(resume=["Calcutta"]), cfg)
            self.assertEqual(state["pending"], [0] if mode == "hybrid" else [])
            self.assertEqual(state["clarification_audit"][0]["result"]["choice"], "conflict")
            model.bind_tools.assert_not_called()

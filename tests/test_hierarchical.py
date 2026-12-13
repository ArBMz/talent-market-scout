import unittest
from unittest.mock import Mock

from langgraph.types import Command

from src.graph import build_graph
from src.nodes.hierarchical import timing
from src.nodes.screening import classify
from src.schemas import Analysis, Extraction, Intake, Match, Plan, Verdict


def vote(choice, close=False):
    probs = {k: .9 if choice == k else .05 for k in ("match", "reject", "review")}
    if close:
        probs = {"match": .40, "reject": .48, "review": .12}
    return dict(choice=choice, probabilities=probs, confidence=.6, elapsed_ms=25)


class HierarchicalTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.decide.return_value = vote("match")
        self.ask = Mock(return_value=Analysis(decisions=[Verdict(index=0, label="match", reason="ok")]))
        self.target = dict(plan=dict(titles=["HR Manager"], location="Bangalore", country="in"))
        self.row = dict(id="abc", title="Senior HR Manager", location="Bangalore", description="Hiring")

    def screen(self, mode="hybrid"):
        return classify(self.ask, self.target, [self.row], self.client, mode,
                        Mock(), .15, "hierarchical")[0]

    def test_location_reject_short_circuits(self):
        self.row["location"] = dict(display_name="Oslo, Norway")
        self.client.decide.return_value = vote("reject")
        result = self.screen()
        self.assertEqual(result["final"], "reject")
        self.client.decide.assert_called_once()
        self.assertEqual(self.client.decide.call_args.args[:2],
                         ("geography", dict(requested="Bangalore", country="in", posted="Oslo, Norway")))
        self.ask.assert_not_called()

    def test_unrestricted_level_avoids_extra_inference(self):
        self.row["location"] = "  BANGALORE "
        result = self.screen()
        self.assertEqual(result["final"], "match")
        self.client.decide.assert_called_once()
        name, state = self.client.decide.call_args.args[:2]
        self.assertEqual(name, "occupation")
        self.assertEqual(set(state), {"requested_role", "title", "duties"})
        stats = timing([result])
        self.assertEqual(stats["geography"]["rules"], 1)
        self.assertEqual(stats["occupation"]["elapsed_ms"], 25)

    def test_unresolved_location_cannot_be_overridden_by_occupation(self):
        self.row["location"] = "Bengaluru"
        self.client.decide.side_effect = [vote("reject", close=True), vote("match")]
        result = self.screen()
        self.assertEqual(result["route"], "review")
        self.assertEqual(result["final"], "match")
        self.ask.assert_called_once()

    def test_missing_or_remote_asks_supervisor(self):
        for place in (None, "Remote India"):
            self.row["location"] = place
            self.assertEqual(self.screen()["route"], "review")

    def test_shadow_keeps_supervisor_verdict(self):
        self.row["title"] = "Accountant"
        self.client.decide.return_value = vote("reject")
        result = self.screen("shadow")
        self.assertEqual((result["route"], result["final"]), ("reject", "match"))

    def test_required_seniority_and_constraints(self):
        self.target["details"] = "Senior only, must know payroll"
        self.client.decide.side_effect = [vote("match"), vote("match"), vote("reject")]
        result = self.screen()
        self.assertEqual([s["stage"] for s in result["stages"]],
                         ["geography", "occupation", "seniority", "constraints"])
        self.assertEqual(result["final"], "reject")
        self.ask.assert_not_called()

    def test_level_only_skips_other_constraints(self):
        self.target["details"] = "Senior only"
        self.assertEqual([s["stage"] for s in self.screen()["stages"]],
                         ["geography", "occupation", "seniority"])

    def test_occupation_mismatch_skips_requirements(self):
        self.row["title"] = "Accountant"
        self.target["details"] = "Junior, full-time"
        self.client.decide.return_value = vote("reject")
        self.assertEqual(self.screen()["final"], "reject")
        self.client.decide.assert_called_once()

    def test_benchmark(self):
        model = Mock()
        chain = model.with_structured_output.return_value.with_retry.return_value
        plan = Plan(**self.target["plan"], assumptions=[])
        chain.invoke.side_effect = [Intake(questions=[]), plan] + [
            Extraction(records=[Match(index=i, skills=[]) for i in range(n)]) for n in (8,12,10)]
        model.bind_tools.return_value.invoke.side_effect = [
            Mock(tool_calls=[dict(name="search_jobs", args=dict(title="HR Manager", location="Bangalore",
                                                                country="in", days=d))]) for d in (14,30,60)]
        def answer(name, state, *args):
            return vote("reject" if name == "geography" or state.get("title") == "Piano Tutor" else "match")
        self.client.decide.side_effect = answer
        g = build_graph(model, mode="hybrid", strategy="hierarchical", client=self.client,
                        synthetic=True, benchmark=True)
        cfg = {"configurable":{"thread_id":"staged"}}
        g.invoke(dict(role="HR Manager", location="Bangalore"), cfg)
        self.client.decide.assert_not_called()
        result = g.invoke(Command(resume={"action":"approve"}), cfg)
        self.assertEqual(len(result["audit"]), 32)
        self.assertEqual(len(result["jobs"]), 30)
        stats = timing(result["audit"])
        self.assertEqual(stats["geography"]["calls"], 1)
        self.assertEqual(stats["occupation"]["calls"], 31)
        self.assertEqual(len(stats), 2)

    def test_wrong_function_rejected_before_model(self):
        for title in ("Sales Executive", "HR software engineer", "Technical Recruiter",
                      "HR Coordinator", "ServiceNow Developer - HRSD", "HR Operations Analyst"):
            with self.subTest(title=title):
                self.row.update(title=title, description="Report to the human resources manager.")
                result = self.screen()
                self.assertEqual(result["final"], "reject")
                self.assertEqual(result["stages"][-1]["stage"], "occupation_scope")
        self.client.decide.assert_not_called()
        self.ask.assert_not_called()

    def test_direct_role_disagreement(self):
        self.row["title"] = "Assistant Human Resources Manager"
        self.client.decide.return_value = vote("reject")
        result = self.screen()
        self.assertEqual(result["route"], "review")
        self.assertEqual(result["final"], "match")

    def test_scope_review(self):
        for title in ["People Analytics Manager", "HR Business Partner", "Head of Talent Management"]:
            self.row["title"] = title
            self.assertEqual(self.screen()["route"], "review")
        self.row.update(title="HR Analyst", description="Own the full HR function across sites.")
        self.assertEqual(self.screen()["route"], "review")

    def test_no_hr_policy_on_technical_requests(self):
        self.target["plan"]["titles"] = ["HR Software Developer"]
        self.row["title"] = "Senior HR Software Developer"
        self.assertEqual(self.screen()["final"], "match")
        self.client.decide.assert_called_once()

    def test_shadow_scope_advisory(self):
        self.row["title"] = "Telecaller"
        result = self.screen("shadow")
        self.assertEqual((result["route"], result["final"]), ("reject", "match"))

class MarginTests(unittest.TestCase):
    def test_asymmetric_boundary_and_audit(self):
        from src.nodes.hierarchical import Margins, route
        policy = Margins(.35, .20)
        for choice, expected in [("match", "review"), ("reject", "reject"), ("review", "review")]:
            result = vote(choice)
            result["probabilities"] = {choice: .55, "other": .30, "third": .15}
            self.assertEqual(route(result, policy), expected)
            self.assertAlmostEqual(result["gap"], .25)
        self.assertEqual(route(dict(choice="match", probabilities=dict(match=.6, reject=.25, review=.15)), policy), "match")
        with self.assertRaises(ValueError):
            Margins(-.1, .2)

    def test_asymmetric_adjudication(self):
        from src.nodes.hierarchical import Margins
        client = Mock()
        client.decide.return_value = dict(choice="match", probabilities=dict(match=.55,reject=.3,review=.15))
        ask = Mock(return_value=Analysis(decisions=[Verdict(index=0,label="reject",reason="different role")]))
        for strategy in ("single", "hierarchical"):
            audit = classify(ask, {"plan":{"titles":["Analyst"],"location":"London","country":"gb"}},
                [dict(id="a", title="Analyst", location="London")], client, "hybrid", Mock(),
                Margins(.35, .2), strategy)
            self.assertEqual((audit[0]["route"], audit[0]["final"]), ("review","reject"))

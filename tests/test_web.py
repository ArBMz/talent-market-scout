import unittest
from unittest.mock import Mock, patch
import os
import json
from src.schemas import Intake, Plan, Extraction, Match, Analysis, Verdict

import web
from src.utils.report import make_brief, salary
from src.tools.synthetic import sample_jobs


class DemoTests(unittest.TestCase):
    @patch("src.graph.cached_search", side_effect=AssertionError("Live search"))
    def test_review(self, live):
        r = web.step(dict(action="start", role="Engineer", location="Texas"))
        self.assertEqual(r["stage"], "clarify")
        r = web.step(dict(action="answer", token=r["token"], answers=["Software Engineer", "Austin"]))
        self.assertEqual(r["prompt"]["plan"]["location"], "Austin")
        r = web.step(dict(action="edit", token=r["token"], titles="Software Developer",
                          country="US", location="Dallas"))
        self.assertEqual(r["stage"], "review")
        approval = dict(action="approve", token=r["token"])
        result = web.step(approval)
        self.assertEqual(result["screened"], 22)
        self.assertEqual(len(result["jobs"]), 20)
        self.assertIn("Software Developer in Dallas", result["markdown"])
        self.assertIn("A: Austin", result["markdown"])
        self.assertEqual(web.step(approval)["stage"], "error")
        live.assert_not_called()

    def test_cancel(self):
        r = web.step(dict(action="start", role="HR Manager", location="Bangalore"))
        self.assertEqual(r["stage"], "review")
        self.assertEqual(web.step(dict(action="cancel", token=r["token"]))["stage"], "cancelled")
        self.assertEqual(web.step(dict(action="approve", token=r["token"]))["stage"], "error")

    def test_salary_thresholds(self):
        rows = sample_jobs("Data Analyst", "Bangalore", 60, "in")
        for size, paid, enough in [(20, 4, False), (26, 5, False), (25, 5, True)]:
            jobs = [dict(row, salary_is_predicted=int(i >= paid), skills=[], url="",
                         salary_min=700000, salary_max=800000, period="annual", currency="INR")
                    for i, row in enumerate(rows[:size])]
            brief = make_brief(dict(jobs=jobs, plan=dict(country="in", titles=["Data Analyst"],
                                    location="Bangalore", assumptions=[]), questions=[], notes=["Demo"],
                                    seen=[], role="Data Analyst", location="Bangalore"))
            self.assertEqual("INR" in brief["recommendations"]["Salary"], enough)
            self.assertEqual(any("Median" in item["finding"] for item in brief["insights"]), enough)
        self.assertIsNone(salary(dict(salary_min=1e308, salary_max=1e308, period="hourly"), "INR"))

    @patch("web.live_model")
    def test_cloud_requires_opt_in(self, live):
        with self.assertRaises(ValueError):
            web.step(dict(action="start", role="Analyst", location="London", mode="llm", provider="groq"))
        live.assert_not_called()

    @patch.dict(os.environ, {"DECISION_PORT":"8888", "DECISION_API_KEY":"secret", "DECISION_MODEL":""})
    @patch("web.SystemOne")
    @patch("web.live_model")
    def test_changed_port_omits_auth(self, live, decision):
        run = web.new_run(dict(mode="hybrid", port="8081"), False, False)
        decision.assert_called_once_with(8081, "", "")
        run.close()
        decision.return_value.close.assert_called_once()

    @patch("src.graph.cached_search", side_effect=AssertionError("Live search"))
    @patch("web.SystemOne")
    @patch("web.live_model")
    def test_model_workflows(self, live, decision, search):
        model = live.return_value
        plan = Plan(titles=["Analyst"], location="London", country="gb", assumptions=[])
        def predict(messages):
            rows = json.loads(messages[1][1]).get("ads", [])
            if not rows:
                return Intake(questions=[]) if "ambiguous" in messages[0][1] else plan
            if "Extract explicitly" in messages[0][1]:
                return Extraction(records=[Match(index=r["index"], skills=["SQL"]) for r in rows])
            return Analysis(decisions=[Verdict(index=r["index"], label="match", reason="test")
                                       for r in rows])
        model.with_structured_output.return_value.with_retry.return_value.invoke.side_effect = predict
        decision.return_value.decide.side_effect = lambda *args: dict(
            choice="match", probabilities={"match":.95, "reject":.05})
        for mode in ("llm", "hybrid", "shadow"):
            model.bind_tools.return_value.invoke.side_effect = [
                Mock(tool_calls=[dict(name="search_jobs", args=dict(title="Analyst", location="London",
                                                                     country="gb", days=d))])
                for d in (14, 30, 60)]
            r = web.step(dict(action="start", role="Analyst", location="London", mode=mode,
                              provider="gemini", strategy="single", accept=".35", reject=".20"), cloud=True)
            self.assertEqual(r["stage"], "review")
            report = web.step(dict(action="approve", token=r["token"]))
            self.assertEqual(report["stage"], "report")
            if mode != "llm":
                self.assertIn("Accept gap: 0.35", report["markdown"])
                count = 22 if mode == "shadow" else 0
                self.assertIn(f"Supervisor screened {count}/22", report["markdown"])
        self.assertEqual(decision.return_value.close.call_count, 2)
        search.assert_not_called()

    @patch.dict(os.environ, {"ADZUNA_APP_ID":"test", "ADZUNA_APP_KEY":"test"})
    @patch("web.live_model")
    @patch("web.save_snapshot")
    @patch("src.tools.jobs.httpx.get")
    def test_live_approval_and_replay(self, get, save, live):
        args = dict(title="Analyst", location="London", country="gb", days=14)
        rows = [dict(id="42", title="Analyst", company="Example", description="SQL",
                     redirect_url="https://www.adzuna.co.uk/details/42?utm_source=private")]
        get.return_value.json.return_value = {"results":rows}
        model = live.return_value
        model.bind_tools.return_value.invoke.return_value = Mock(
            tool_calls=[dict(name="search_jobs", args=args)])
        plan = Plan(titles=["Analyst"], location="London", country="gb", assumptions=[])
        votes = Analysis(decisions=[Verdict(index=0, label="match", reason="title")])
        skills = Extraction(records=[Match(index=0, skills=["SQL"])])
        model.with_structured_output.return_value.with_retry.return_value.invoke.side_effect = [
            Intake(questions=[]), plan, Intake(questions=[]), plan, votes, skills, votes, skills]
        start = dict(action="start", mode="llm", source="live", role="Analyst", location="London")
        r = web.step(start)
        with self.assertRaises(web.SearchError):
            web.step(dict(action="approve", token=r["token"]))
        r = web.step(start)
        r = web.step(dict(action="edit", token=r["token"], titles="Analyst", location="London", country="gb"))
        get.assert_not_called()
        approval = dict(action="approve", token=r["token"], confirmLive=True)
        report = web.step(approval)
        self.assertEqual(report["calls"], 1)
        self.assertEqual(report["attempts"], 1)
        self.assertNotIn("utm_source", report["markdown"])
        self.assertEqual(web.step(approval)["stage"], "error")
        save.assert_called_once_with(args, [dict(rows[0], redirect_url="https://www.adzuna.co.uk/details/42")])
        snap = dict(query=args, rows=rows, timestamp=1700000000, name="Test", id="x", reference=False)
        with patch("web.snapshots", return_value=[snap]):
            r = web.step(dict(action="start", mode="llm", source="cached", snapshot="x"))
            report = web.step(dict(action="approve", token=r["token"]))
            self.assertEqual(report["calls"], 0)
            self.assertEqual(report["screened"], 1)
            self.assertIn("Historical Adzuna", report["markdown"])
        get.assert_called_once()

    @patch("src.tools.jobs.httpx.get")
    def test_missing_snapshot_and_offline_live(self, get):
        with self.assertRaises(web.SearchError):
            web.step(dict(action="start", source="cached", snapshot="../.env"))
        with self.assertRaises(web.SearchError):
            web.step(dict(action="start", source="live", role="Analyst", location="London", mode="offline"))
        get.assert_not_called()

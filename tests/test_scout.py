import unittest
from unittest.mock import Mock, patch
from langgraph.types import Command
from src.graph import build_graph, candidates
from src.schemas import Intake, Plan, Analysis, Match, Extraction, Verdict
from src.utils.report import salary
from src.tools.jobs import search_jobs


class ScoutTests(unittest.TestCase):
    def setUp(self):
        self.config = {"configurable": {"thread_id": "test"}}

    def approved(self, graph, request):
        state = graph.invoke(request, self.config)
        self.assertIn("plan", state["__interrupt__"][0].value)
        return graph.invoke(Command(resume={"action": "approve"}), self.config)

    def test_pause(self):
        graph = build_graph()
        state = graph.invoke(dict(role="Engineer", location="Texas"), self.config)
        self.assertEqual(len(state["__interrupt__"][0].value), 2)
        self.assertEqual(state["attempt"], 0)
        result = graph.invoke(Command(resume=["Software Engineer", "Austin"]), self.config)
        self.assertEqual(result["plan"]["location"], "Austin")
        self.assertEqual(result["attempt"], 0)
        result = graph.invoke(Command(resume={"action":"approve"}), self.config)
        self.assertEqual(result["attempt"], 2)
        self.assertEqual(len(result["jobs"]), 20)
        self.assertEqual(result["jobs"][0]["skills"].count("postgresql"), 1)

    def test_clear(self):
        s = self.approved(build_graph(), dict(role="Data Analyst", location="Bangalore"))
        self.assertFalse(s["questions"])
        self.assertIn("Missing or invalid dates", " ".join(s["brief"]["notes"]))

    def test_salary(self):
        row = dict(salary_min=10, salary_max=20, period="hourly")
        self.assertEqual(salary(row, "USD"), 31200)
        for change in [dict(period="weekly"), dict(salary_is_predicted="1"),
                       dict(currency="GBP"), dict(salary_min=None), dict(salary_min=21)]:
            self.assertIsNone(salary(row | change, "USD"))

    def test_duplicate(self):
        row = dict(id="1", title="Analyst", company="A", description="Excel")
        self.assertEqual(len(list(candidates([row, row, row | {"id":"2"}], set()))), 1)

    def run_mock(self, rows, synthetic=False):
        model, tool = Mock(), Mock()
        tool.name = "search_jobs"
        tool.invoke.return_value = rows
        args = dict(title="Analyst", location="London", country="gb")
        model.bind_tools.return_value.invoke.side_effect = [
            Mock(tool_calls=[dict(name=tool.name, args=dict(args, days=d))]) for d in (14,30,60)]
        chain = model.with_structured_output.return_value.with_retry.return_value
        import json
        def respond(messages):
            data = json.loads(messages[1][1])
            if "ads" not in data:
                if "questions" not in data:
                    return Intake(questions=[])
                return Plan(titles=["Analyst"], location="London", country="gb", assumptions=[])
            if "Extract explicitly" in messages[0][1]:
                return Extraction(records=[Match(index=r["index"], skills=["SQL"]) for r in data["ads"]])
            return Analysis(decisions=[Verdict(index=r["index"], label="match", reason="test")
                                       for r in data["ads"]])
        chain.invoke.side_effect = respond
        result = self.approved(build_graph(model, tool, synthetic=synthetic),
            dict(role="Analyst", location="London"))
        if synthetic:
            tool.invoke.assert_not_called()
        return result

    def test_model_with_synthetic_jobs(self):
        result = self.run_mock([], synthetic=True)
        self.assertIn("SYNTHETIC", result["brief"]["summary"])
        # The mock accepts every row, including both distractors.
        self.assertEqual(len(result["jobs"]), 22)
        self.assertIn("Model excluded 0/2", result["brief"]["notes"][-1])

    def test_hr_demo(self):
        result = self.approved(build_graph(), dict(role="HR manager", location="Bangalore"))
        self.assertIn("recruitment", result["jobs"][0]["skills"])

    def test_empty_limit(self):
        s = self.run_mock([])
        self.assertEqual(s["attempt"], 3)
        self.assertFalse(s["brief"]["insights"])

    def test_large_batch(self):
        s = self.run_mock([dict(id=str(k), title="Analyst") for k in range(211)])
        self.assertEqual(len(s["jobs"]), 211)
        self.assertEqual(s["attempt"], 1)

    @patch.dict("os.environ", ADZUNA_APP_ID="test", ADZUNA_APP_KEY="test")
    @patch("src.tools.jobs.httpx.get")
    def test_timeout(self, get):
        import httpx
        get.side_effect = httpx.ReadTimeout("failure")
        with self.assertRaises(RuntimeError):
            search_jobs.invoke(dict(title="Analyst", location="London", country="gb", days=14))
        self.assertEqual(get.call_count, 1)

    def test_painter_conflict(self):
        from src.schemas import Review, FollowUp
        model, tool = Mock(), Mock()
        chain = model.with_structured_output.return_value.with_retry.return_value
        chain.invoke.side_effect = [
            Intake(questions=["Which city in Texas?", "Residential or commercial?"]),
            Review(unresolved=[FollowUp(index=0, question="Calcutta or Texas?")]),
            Review(unresolved=[]),
            Plan(titles=["Commercial Painter"], location="Kolkata", country="in", assumptions=[])]
        graph = build_graph(model, tool)
        graph.invoke(dict(role="Painter", location="Texas"), self.config)
        s = graph.invoke(Command(resume=["calcutta", "commercial"]), self.config)
        self.assertEqual(s["prompts"], ["Calcutta or Texas?"])
        s = graph.invoke(Command(resume=["Switch to Kolkata, India"]), self.config)
        self.assertEqual(s["answers"][1], "commercial")
        self.assertEqual(s["plan"]["location"], "Kolkata")
        self.assertFalse(s["warning"])
        s = graph.invoke(Command(resume={"action":"cancel"}), self.config)
        self.assertNotIn("brief", s)
        model.bind_tools.assert_not_called()
        tool.invoke.assert_not_called()

    def test_invented_city_blocks_search(self):
        from src.schemas import Review
        model = Mock()
        model.with_structured_output.return_value.with_retry.return_value.invoke.side_effect = [
            Intake(questions=["City?", "Type?"]), Review(unresolved=[]),
            Plan(titles=["Commercial Painter"], location="Houston", country="us", assumptions=[])]
        graph = build_graph(model)
        graph.invoke(dict(role="Painter", location="Texas"), self.config)
        s = graph.invoke(Command(resume=["calcutta", "commercial"]), self.config)
        self.assertTrue(s["warning"])
        with self.assertRaisesRegex(ValueError, "corrected"):
            graph.invoke(Command(resume={"action":"approve"}), self.config)
        model.bind_tools.assert_not_called()

    def test_edit_and_reapprove(self):
        graph = build_graph()
        graph.invoke(dict(role="Painter", location="Texas"), self.config)
        graph.invoke(Command(resume=["Austin"]), self.config)
        plan = dict(titles=["Commercial Painter"], location="Kolkata", country="in", assumptions=[])
        s = graph.invoke(Command(resume={"action":"edit", "plan":plan}), self.config)
        self.assertEqual(s["__interrupt__"][0].value["plan"], plan)
        self.assertEqual(s["attempt"], 0)
        s = graph.invoke(Command(resume={"action":"approve"}), self.config)
        self.assertTrue(all(j["location"] == "Kolkata" for j in s["jobs"]))

    def test_vague_limit(self):
        graph = build_graph()
        graph.invoke(dict(role="Engineer", location="Texas"), self.config)
        s = graph.invoke(Command(resume=["Software Engineer", ""]), self.config)
        self.assertEqual(s["pending"], [1])
        graph.invoke(Command(resume=["anything"]), self.config)
        with self.assertRaisesRegex(ValueError, "three rounds"):
            graph.invoke(Command(resume=["idk"]), self.config)

    @patch.object(type(search_jobs), "invoke", return_value=[])
    def test_live_budget(self, invoke):
        model = Mock()
        model.with_structured_output.return_value.with_retry.return_value.invoke.side_effect = [
            Intake(questions=[]), Plan(titles=["Analyst"], location="London", country="gb", assumptions=[])]
        model.bind_tools.return_value.invoke.return_value = Mock(tool_calls=[
            dict(name="search_jobs", args=dict(title="Analyst", location="London", country="gb", days=14))])
        s = self.approved(build_graph(model), dict(role="Analyst", location="London"))
        self.assertEqual(s["adzuna_calls"], 1)
        invoke.assert_called_once()

    @patch("src.tools.jobs.httpx.get")
    def test_cache_budget(self, get):
        from tempfile import TemporaryDirectory
        from src.tools.jobs import cached_search
        query = dict(title="Analyst", location="London", country="gb", days=14)
        get.return_value.json.return_value = {"results":[{"id":"1"}]}
        with TemporaryDirectory(dir="tests") as directory, patch.dict("os.environ", ADZUNA_APP_ID="test", ADZUNA_APP_KEY="test"):
            with self.assertRaises(RuntimeError):
                cached_search(query, 0, directory)
            get.assert_not_called()
            self.assertEqual(cached_search(query, 1, directory)[1], 1)
            self.assertEqual(cached_search(query, 0, directory)[:2], ([{"id":"1"}], 0))
            with self.assertRaises(RuntimeError):
                cached_search(query | {"days":30}, 0, directory)
            with patch("src.tools.jobs.time.time", return_value=10**11), self.assertRaises(RuntimeError):
                cached_search(query, 0, directory)
            get.assert_called_once()

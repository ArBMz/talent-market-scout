import unittest
from datetime import datetime, timezone

from src.graph import candidates, build_graph
from src.tools.synthetic import sample_jobs, offline_matches
from src.utils.report import salary
from langgraph.types import Command


class SyntheticTests(unittest.TestCase):
    def test_windows(self):
        now = datetime(2026, 12, 13, tzinfo=timezone.utc)
        seen = set()
        for days, count in [(14, 8), (30, 12), (60, 10)]:
            rows = sample_jobs("Commercial Painter", "Austin", days, "us", now)
            fresh = list(candidates(rows, seen))
            self.assertEqual(len(offline_matches(fresh)), count)
            self.assertTrue(all(0 <= (now - datetime.fromisoformat(row["created"])).days < days
                                for row in rows if row["created"]))
            self.assertLess(len(fresh), len(rows))

    def test_salary_cases(self):
        by_id = {r["id"]: r for r in sample_jobs("HR Manager", "Bangalore", 30, "in")}
        for i in range(3):
            self.assertAlmostEqual(salary(by_id[f"demo-{i}"], "INR"), (48000+1800*i)*12*1.1, delta=11)
        for i in (6, 7, 8, 9):
            self.assertIsNone(salary(by_id[f"demo-{i}"], "INR"))
        self.assertIsNone(salary(sample_jobs("Analyst", "Unknown", 14, "xx")[0], "USD"))

    def test_painter_report(self):
        graph = build_graph()
        config = {"configurable": {"thread_id": "painting"}}
        graph.invoke(dict(role="Commercial Painter", location="Kolkata"), config)
        state = graph.invoke(Command(resume={"action":"approve"}), config)
        brief = state["brief"]
        self.assertIn("INR", brief["recommendations"]["Salary"])
        self.assertIn("spray painting", brief["recommendations"]["Skills"])
        self.assertIn("Offline rules excluded 2/2", brief["notes"][-1])
        findings = " ".join(i["finding"] for i in brief["insights"])
        self.assertIn("12/20 (60%)", findings)
        self.assertIn("5 of 18 dated ads", findings)
        self.assertEqual(len(brief["sources"]), 20)

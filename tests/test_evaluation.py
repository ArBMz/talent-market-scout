import csv
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import evaluate
from src.schemas import Analysis, Verdict


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir="tests")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.ads = [dict(id=str(i), title="HR Manager", location="Bangalore",
                         description="Manage the HR function.") for i in range(49)]
        self.data = dict(plan=dict(titles=["HR Manager"], country="in", location="Bangalore"),
                         ads=self.ads)
        self.snapshot = self.folder / "postings.json"
        self.snapshot.write_text(json.dumps(self.data))
        with (self.folder / "reference.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "label", "prior_verdict", "rationale"])
            for i in range(49):
                w.writerow([i, "match" if i < 45 else "review", "reject", "secret-reference"])

    def test_abstentions(self):
        result = evaluate.score(dict(a="match", b="reject", c="review", d="match"),
                                dict(a="pending", b="review", c="match", d="match"))
        self.assertEqual(result["coverage"], .33333)
        self.assertEqual(result["recall"], .5)
        self.assertEqual(result["precision"], 1)
        self.assertEqual(result["ambiguous"], 1)

    def test_invalid_input_stops_before_inference(self):
        args = Namespace(mode="hybrid", verbose=False, strategy="single", margin=.2)
        self.ads[-1]["id"] = "0"
        self.snapshot.write_text(json.dumps(self.data))
        with patch("evaluate.infer") as infer, self.assertRaises(ValueError):
            evaluate.run(args, self.folder)
        infer.assert_not_called()

    @patch("evaluate.load_dotenv")
    @patch("evaluate.live_model")
    @patch("evaluate.SystemOne")
    def test_modes(self, decision, supervisor, dotenv):
        supervisor.return_value.model_name = "fake"
        chain = supervisor.return_value.with_structured_output.return_value.with_retry.return_value
        def reply(messages):
            data = json.loads(messages[1][1])
            self.assertNotIn("secret-reference", str(data))
            self.assertTrue(all("id" not in row for row in data["ads"]))
            return Analysis(decisions=[Verdict(index=r["index"], label="match", reason="ok")
                                       for r in data["ads"]])
        chain.invoke.side_effect = reply
        decision.return_value.decide.return_value = dict(choice="match", elapsed_ms=1,
            probabilities={"match": .9, "reject": .05, "review": .05})
        for mode in ["saved", "specialist", "llm", "shadow", "hybrid"]:
            with self.subTest(mode=mode), redirect_stdout(StringIO()):
                decision.reset_mock()
                supervisor.reset_mock()
                args = Namespace(mode=mode, verbose=False, strategy="hierarchical", margin=.2)
                result = evaluate.run(args, self.folder)
                self.assertEqual(result["adzuna_calls"], 0)
                self.assertEqual(len(result["postings"]), 49)
                self.assertEqual(supervisor.called, mode in ("llm","shadow","hybrid"))
                self.assertEqual(decision.called, mode in ("shadow","hybrid","specialist"))
                if mode != "saved":
                    self.assertEqual(result["scores"]["final"]["f1"], 1)
        self.assertEqual(len(list(self.folder.glob("benchmarks/*/comparison.csv"))), 5)

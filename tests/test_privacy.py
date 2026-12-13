import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main
from src.graph import candidates
from src.tools import snapshots
from src.tools.jobs import clean_postings


class PrivacyTests(unittest.TestCase):
    def test_tracking_parameters_never_become_an_identifier(self):
        base = "https://www.adzuna.in/details/1"
        rows = [dict(title="Engineer", redirect_url=base + suffix)
                for suffix in ("?utm_source=private#part", "#part", "?other=private")]
        seen = set()
        jobs = list(candidates(rows, seen))
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["id"], base)
        self.assertEqual(jobs[0]["url"], base)
        self.assertEqual(seen, {base})
        self.assertNotIn("private", str(clean_postings(rows)))

    @patch.dict(os.environ, {"DECISION_PORT":"8888", "DECISION_API_KEY":"configured-only"}, clear=True)
    @patch("main.run")
    @patch("main.live_model")
    @patch("main.SystemOne")
    def test_cli_key_scoped_to_configured_port(self, client, model, run):
        for port, expected in [(8081, ""), (8888, "configured-only")]:
            args = ["main.py", "--demo", "--provider", "llama.cpp", "--mode", "hybrid",
                    "--decision-port", str(port), "Engineer", "Texas"]
            with patch("sys.argv", args):
                main.main()
            client.assert_called_with(port, "", expected)

    def test_cache_cleanup_requires_confirmation_and_preserves_other_files(self):
        with TemporaryDirectory(dir="tests") as directory:
            folder = Path(directory).resolve()
            with patch.object(snapshots, "CACHE", folder):
                snapshots.save_snapshot({}, [{"redirect_url":"https://example.org/1?utm_source=private"}])
                saved, = snapshots.cache_files()
                self.assertNotIn("private", saved.read_text())
                other = folder / "brief.json"
                other.write_text("{}")
                with patch("builtins.input", return_value=""):
                    snapshots.clear_cache()
                self.assertTrue(saved.exists())
                with patch("builtins.input", return_value="DELETE"):
                    snapshots.clear_cache()
                self.assertFalse(saved.exists())
                self.assertTrue(other.exists())

"""Offline tests for SKYNET research_lab; all network and library calls are mocked."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import research_lab


class ResearchLabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_work, self.old_state = research_lab.WORK, research_lab.STATE
        research_lab.WORK = Path(self.temp.name)
        research_lab.STATE = research_lab.WORK / "research_lab.json"

    def tearDown(self):
        research_lab.WORK, research_lab.STATE = self.old_work, self.old_state
        self.temp.cleanup()

    def test_status_empty_state_is_honest(self):
        report = research_lab.status()
        self.assertIn("Research runs recorded: 0", report)
        self.assertIn("not model-weight retraining", report)

    def test_experiment_defaults_to_unverified(self):
        item_id = research_lab.record_experiment("unit test", "hypothesis", "method", "result")
        self.assertTrue(item_id.startswith("exp-"))
        state = research_lab._load()
        self.assertFalse(state["experiments"][0]["verified"])
        self.assertEqual(state["curriculum"][0]["status"], "pending")

    def test_research_uses_guarded_existing_interfaces(self):
        fake_netguard = SimpleNamespace(is_cut=lambda: False)
        fake_web = SimpleNamespace(search=lambda topic, n=5: [
            {"title": "Mock source", "url": "https://example.org/research", "snippet": "mock"}
        ])
        fake_library = SimpleNamespace(add_url=lambda url: "Indexed locally: 2 chunks")
        with patch.dict("sys.modules", {
            "netguard": fake_netguard, "web": fake_web, "knowledge_library": fake_library
        }):
            result = research_lab.run_research("safe research topic")
        self.assertIn("1 source(s) indexed", result)
        self.assertIn("https://example.org/research", result)
        state = research_lab._load()
        self.assertEqual(len(state["runs"]), 1)
        self.assertEqual(len(state["experiments"]), 1)
        self.assertFalse(state["experiments"][0]["verified"])

    def test_empty_topic_rejected(self):
        with self.assertRaises(ValueError):
            research_lab.run_research("  ")


if __name__ == "__main__":
    unittest.main()

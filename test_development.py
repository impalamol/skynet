"""Offline tests for encrypted, measured daily development records."""
import sys
import types
from unittest.mock import patch
import development


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)

metrics = {
    "feedback_positive": 2, "feedback_negative": 1, "saved_preferences": 3,
    "task_outcomes": 4, "task_successes": 3, "verified_task_outcomes": 2,
    "learned_facts": 6, "semantic_records": 10, "knowledge_sources": 4,
    "market_forecasts": 5, "resolved_market_forecasts": 3,
    "verified_code_changes": 1, "code_rollbacks": 0,
}
observations, focus = development._advice(metrics)
check("development review counts explicit feedback", any("3 explicit feedback" in x for x in observations))
check("development review reports measured task outcomes", any("3/4" in x for x in observations))

empty = {k: 0 for k in metrics}
observations, focus = development._advice(empty)
check("no feedback is reported as absent rather than learned", any("No explicit feedback" in x for x in observations))
check("insufficient outcomes are not converted into forecasts", any("too few" in x for x in observations))

formatted = development._format({"date": "2026-12-17", "metrics": metrics,
                                 "observations": ["example"], "next_focus": ["test"]})
check("daily report explicitly states model weights unchanged", "Model weights are unchanged" in formatted)
check("daily report disclaims consciousness scoring", "not a consciousness or intelligence score" in formatted)

class FakeCore:
    encrypt = True
    key = b"k" * 32
    locked = False
    state = {"feedback": [], "preferences": [], "outcomes": []}
    def __init__(self):
        self.reviews = []
    def development_reviews(self):
        return list(self.reviews)
    def record_development_review(self, item):
        self.reviews = [x for x in self.reviews if x.get("date") != item.get("date")]
        self.reviews.append(item)
        return True

fake_cognition = types.SimpleNamespace(core=FakeCore())
with patch.dict(sys.modules, {"cognition": fake_cognition}):
    first = development.daily_cycle(None, force=False, now=1797530000)
    second = development.daily_cycle(None, force=False, now=1797530001)
    check("daily cycle writes a measured record", first.startswith("DAILY DEVELOPMENT RECORDED"))
    check("daily cycle is idempotent on the same date", second.startswith("DAILY DEVELOPMENT ALREADY RECORDED"))
print("TEST SUMMARY: PASS — daily development checks")

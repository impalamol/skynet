"""Offline regression tests for bounded self-evolution. No source is modified."""
import evolution


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)


source = "def compute(value):\n    return value + 1\n"
valid = {
    "skip": False,
    "file": "knowledge_library.py",
    "test_reference": "test_advanced_capabilities.py",
    "find": "return value + 1",
    "replace": "return value + 2",
    "reason": "Test-backed arithmetic correction",
}

ok, _ = evolution._validate(valid, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("unique exact replacement accepted", ok)

bad = dict(valid, file="app.py")
ok, _ = evolution._validate(bad, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("protected target rejected", not ok)

bad = dict(valid, replace="return __import__('os').system('whoami')")
ok, _ = evolution._validate(bad, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("dynamic/process execution rejected", not ok)

bad = dict(valid, replace="import socket\nreturn value")
ok, _ = evolution._validate(bad, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("new imports rejected", not ok)

bad = dict(valid, test_reference="test_agent.py")
ok, _ = evolution._validate(bad, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("unmapped test reference rejected", not ok)

bad = dict(valid, find="value")
ok, _ = evolution._validate(bad, "knowledge_library.py", source, "test_advanced_capabilities.py")
check("non-unique or absent source block rejected", not ok)

check("market focus selects market feature", evolution._target_for_focus("market pattern analysis") == "market_patterns.py")
check("book focus selects knowledge feature", evolution._target_for_focus("read and index a book") == "knowledge_library.py")

report = evolution.status()
check("status clearly labels bounded editable scope", "knowledge_library.py" in report and "market_patterns.py" in report)
print("TEST SUMMARY: PASS — bounded self-evolution checks")

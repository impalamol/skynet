"""Run SKYNET's self-executing regression scripts safely as subprocesses.

The test files are standalone scripts, not unittest.TestCase modules. Running unittest
-discover imports them and misreports their deliberate SystemExit as import failures.
Use: python run_tests.py
"""
from __future__ import annotations
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKIP_DIRS = {"__pycache__", ".git", "venv", ".venv", "node_modules", "chrome-profile"}
FAILURE = re.compile(r"^(?:FAIL(?:ED)?(?:\b|:)|ERROR(?:\b|:)|\d+\s+FAILED\s*$|Traceback \(most recent call last\))", re.I)

def main() -> int:
    tests = sorted(p for p in ROOT.glob("test_*.py") if p.is_file())
    if not tests:
        print("TEST SUMMARY: FAIL - no test_*.py scripts found")
        return 1
    failed = []
    for path in tests:
        try:
            result = subprocess.run(
                [sys.executable, str(path)], cwd=ROOT, capture_output=True, text=True,
                timeout=180, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            lines = [line.strip() for line in ((result.stdout or "") + "\n" + (result.stderr or "")).splitlines() if line.strip()]
            reported_failure = any(FAILURE.search(line) for line in lines)
            ok = result.returncode == 0 and not reported_failure
            print(f"{'PASS' if ok else 'FAIL'} {path.name} (exit={result.returncode})")
            if not ok:
                failed.append((path.name, lines[-12:]))
                for line in lines[-12:]:
                    print("  " + line[:300])
        except subprocess.TimeoutExpired:
            failed.append((path.name, ["timed out after 180 seconds"]))
            print(f"FAIL {path.name} (timeout)")
        except Exception as exc:
            failed.append((path.name, [f"{type(exc).__name__}: {exc}"]))
            print(f"FAIL {path.name} ({type(exc).__name__})")
    print(f"\nTEST SUMMARY: {'PASS' if not failed else 'FAIL'} — {len(tests)-len(failed)}/{len(tests)} scripts passed")
    return 1 if failed else 0

if __name__ == "__main__":
    raise SystemExit(main())

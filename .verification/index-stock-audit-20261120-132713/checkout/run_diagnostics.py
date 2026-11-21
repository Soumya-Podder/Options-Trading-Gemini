import unittest
from pathlib import Path

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(".", "test_*.py")
    result = unittest.TestResult()
    suite.run(result)
    lines = [f"Ran {result.testsRun} tests", f"Errors: {len(result.errors)}", f"Failures: {len(result.failures)}"]
    for kind, cases in (("ERROR", result.errors), ("FAIL", result.failures)):
        lines.extend(f"{kind}: {test.id()} | {trace.strip().splitlines()[-1]}" for test, trace in cases)
    Path("../full-suite-diagnostics.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:3]))

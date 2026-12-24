"""Verifica la copia de trabajo sin instalar el paquete ni acceder a la red."""

import json
import platform
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / ".harness" / "report.json"


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    ok = result.testsRun > 0 and result.wasSuccessful() and not result.skipped
    report = {
        "ok": bool(ok),
        "python": platform.python_version(),
        "pruebas": result.testsRun,
        "fallos": [str(test) for test, _ in result.failures],
        "errores": [str(test) for test, _ in result.errors],
        "omitidas": [str(test) for test, _ in result.skipped],
    }
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Harness: {'OK' if ok else 'FALLO'} | {REPORT}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

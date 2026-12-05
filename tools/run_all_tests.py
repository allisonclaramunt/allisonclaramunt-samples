"""Run every sample's tests in its own process, so one long local Spark session never has to serve them all.

Usage (from the repo root):  .venv\\Scripts\\python tools\\run_all_tests.py
Prints one summary line per test folder and exits 1 if any folder failed.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = re.compile(r"(\d+ (passed|failed|error)[^\n]*) in [\d.]+s")


def test_folders():
    """The shared tools tests first, then each sample's tests folder in project order."""
    folders = [ROOT / "tools"]
    folders += sorted(p for p in (ROOT / "projects").glob("*/tests") if p.is_dir())
    return folders


def run_folder(folder):
    """Run pytest on one folder in a fresh interpreter; return (ok, summary line)."""
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", str(folder)],
        cwd=str(ROOT), capture_output=True, text=True,
    )
    match = SUMMARY.search(result.stdout)
    summary = match.group(1) if match else "no summary (exit code %d)" % result.returncode
    return result.returncode == 0, summary


def short_name(folder):
    """'tools' or the sample folder name, e.g. 'metadata-driven-file-ingestion'."""
    return folder.name if folder.name == "tools" else folder.parent.name


def main():
    all_ok = True
    for folder in test_folders():
        ok, summary = run_folder(folder)
        all_ok = all_ok and ok
        print("%-4s %-62s %s" % ("ok" if ok else "FAIL", short_name(folder)[:62], summary), flush=True)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())

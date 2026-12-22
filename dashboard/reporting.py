"""Load validation reports written by scripts/run_validation.py."""

import json
import re
from pathlib import Path

S3_TESTS = (
    ("upload", "S3 upload", "test_upload_attachment"),
    ("retrieval", "S3 retrieval", "test_get_attachment"),
    ("deletion", "S3 deletion", "test_delete_attachment"),
    ("error_handling", "S3 error handling", "test_s3_exception"),
)

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"


def load_reports():
    """Load every JSON report. Unreadable files stay visible as errors."""
    if not REPORTS.exists():
        return []
    loaded = []
    for path in sorted(REPORTS.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            payload = {
                "run_id": path.stem,
                "timestamp": None,
                "overall": "FAIL",
                "duration_seconds": None,
                "checks": [],
                "read_error": str(exc),
                "paths": {
                    "json": path.relative_to(ROOT).as_posix(),
                },
            }
        payload["_path"] = str(path)
        loaded.append(payload)
    loaded.reverse()
    return loaded


def read_text(relative_path):
    """Read a report log. Missing files return an error string and False."""
    if not relative_path:
        return False, "This report does not name a log file."
    path = ROOT / relative_path
    if not path.is_file():
        return False, "Log file was not found: {0}".format(relative_path)
    try:
        return True, path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return False, "Could not read {0}: {1}".format(relative_path, exc)


def check_by_id(report, check_id):
    """Return one check dict from a report."""
    for check in report.get("checks") or []:
        if check.get("id") == check_id:
            return check
    return None


def format_seconds(value):
    """Format a duration that was actually recorded."""
    if value is None:
        return "—"
    seconds = float(value)
    if seconds < 60:
        return "{0:.2f}s".format(seconds)
    minutes, remainder = divmod(int(seconds), 60)
    return "{0}m {1:02d}s".format(minutes, remainder)


def pytest_output(report):
    """Return the Pytest stdout and stderr recorded for one run."""
    check = check_by_id(report or {}, "pytest")
    if not check:
        return ""
    return "\n".join(
        part for part in (check.get("stdout"), check.get("stderr")) if part
    )


def s3_test_results(report):
    """Read S3 test statuses from the Pytest log of one validation run."""
    output = pytest_output(report)
    results = []
    for key, label, test_name in S3_TESTS:
        match = re.search(
            r"::{0}(?:\[[^\]]+\])?\s+(PASSED|FAILED|ERROR|SKIPPED)\b".format(
                re.escape(test_name)
            ),
            output,
        )
        results.append({
            "key": key,
            "label": label,
            "test": test_name,
            "status": match.group(1) if match else "NOT RECORDED",
        })
    return results


def pytest_totals(report):
    """Return passed and failed counts parsed from Pytest's own summary."""
    check = check_by_id(report or {}, "pytest")
    if not check:
        return {
            "available": False,
            "passed": None,
            "failed": None,
            "summary_line": None,
        }
    parsed = check.get("pytest") or {}
    if not parsed.get("parsed"):
        return {
            "available": False,
            "passed": None,
            "failed": None,
            "summary_line": None,
        }
    return {
        "available": True,
        "passed": parsed.get("passed"),
        "failed": parsed.get("failed"),
        "summary_line": parsed.get("summary_line"),
    }


def counts(reports):
    """Count stored runs by the overall status written in each report."""
    passed = sum(1 for report in reports if report.get("overall") == "PASS")
    failed = sum(1 for report in reports if report.get("overall") == "FAIL")
    return {
        "total": len(reports),
        "passed": passed,
        "failed": failed,
    }

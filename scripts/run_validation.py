"""Run SMARTCI local validation and store the real command results.

Every check is executed. Status, output, and duration come from that process.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "reports"
KEEP_REPORTS = 20

PYTEST_SUMMARY_RE = re.compile(
    r"^=+\s+(?P<body>.+?)\s+in\s+(?P<seconds>\d+(?:\.\d+)?)s\s+=+$",
    re.MULTILINE,
)
PYTEST_COUNT_RE = re.compile(
    r"(\d+)\s+(passed|failed|skipped|errors|error)\b"
)
CFN_ISSUE_RE = re.compile(r"\b([EW])\d{3,4}\b")


def check_specs():
    """Return the three required validation commands."""
    cfn_lint = shutil.which("cfn-lint") or "cfn-lint"
    return [
        {
            "id": "flake8",
            "name": "Code quality",
            "tool": "Flake8",
            "command": "python -m flake8 src tests scripts dashboard",
            "argv": [
                sys.executable, "-m", "flake8",
                "src", "tests", "scripts", "dashboard",
            ],
        },
        {
            "id": "pytest",
            "name": "Unit testing",
            "tool": "Pytest",
            "command": "python -m pytest -v",
            "argv": [sys.executable, "-m", "pytest", "-v"],
        },
        {
            "id": "cfn-lint",
            "name": "Infrastructure validation",
            "tool": "cfn-lint",
            "command": "cfn-lint template.yaml",
            "argv": [cfn_lint, "template.yaml"],
        },
    ]


def parse_pytest_summary(output):
    """Read Pytest's own summary line. Missing output stays unparsed."""
    matches = list(PYTEST_SUMMARY_RE.finditer(output or ""))
    if not matches:
        return {
            "parsed": False,
            "passed": None,
            "failed": None,
            "skipped": None,
            "errors": None,
            "duration_seconds": None,
            "summary_line": None,
        }

    match = matches[-1]
    counts = {
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
    }
    for number, label in PYTEST_COUNT_RE.findall(match.group("body")):
        key = "errors" if label in ("error", "errors") else label
        counts[key] = int(number)

    return {
        "parsed": True,
        "passed": counts["passed"],
        "failed": counts["failed"],
        "skipped": counts["skipped"],
        "errors": counts["errors"],
        "duration_seconds": float(match.group("seconds")),
        "summary_line": match.group(0).strip(),
    }


def parse_cfn_issues(output):
    """Count cfn-lint error and warning codes present in the output."""
    errors = 0
    warnings = 0
    for kind in CFN_ISSUE_RE.findall(output or ""):
        if kind == "E":
            errors += 1
        else:
            warnings += 1
    return {"errors": errors, "warnings": warnings}


def run_check(spec):
    """Execute one command and record its actual output."""
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            spec["argv"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_child_env(),
            check=False,
        )
        exit_code = completed.returncode
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
    except FileNotFoundError as exc:
        exit_code = 127
        stdout = ""
        stderr = (
            "Command could not be started: {0}\n{1}".format(
                spec["command"], exc
            )
        )
    except OSError as exc:
        exit_code = 127
        stdout = ""
        stderr = (
            "Command failed to start: {0}\n{1}".format(
                spec["command"], exc
            )
        )

    duration = time.perf_counter() - started
    output = "\n".join(part for part in (stdout, stderr) if part)
    result = {
        "id": spec["id"],
        "name": spec["name"],
        "tool": spec["tool"],
        "command": spec["command"],
        "argv": spec["argv"],
        "status": "PASS" if exit_code == 0 else "FAIL",
        "exit_code": exit_code,
        "duration_seconds": round(duration, 3),
        "stdout": stdout,
        "stderr": stderr,
    }
    if spec["id"] == "pytest":
        result["pytest"] = parse_pytest_summary(output)
    if spec["id"] == "cfn-lint":
        result["cfn_lint"] = parse_cfn_issues(output)
    return result


def _child_env():
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PY_COLORS"] = "0"
    env["NO_COLOR"] = "1"
    env.setdefault("AWS_DEFAULT_REGION", "us-east-1")
    env.setdefault("AWS_ACCESS_KEY_ID", "testing")
    env.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
    env.setdefault("AWS_EC2_METADATA_DISABLED", "true")
    return env


def new_run_id():
    """Build a unique timestamp id for this validation run."""
    base = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    run_id = base
    suffix = 1
    while (REPORTS / "{0}.json".format(run_id)).exists():
        run_id = "{0}-{1}".format(base, suffix)
        suffix += 1
    return run_id


def format_check_log(check):
    """Format one check as a plain-text log."""
    lines = [
        "Tool: {0}".format(check["tool"]),
        "Command: {0}".format(check["command"]),
        "Status: {0}".format(check["status"]),
        "Exit code: {0}".format(check["exit_code"]),
        "Duration seconds: {0}".format(check["duration_seconds"]),
        "",
        "----- stdout -----",
        check["stdout"].rstrip(),
        "",
        "----- stderr -----",
        check["stderr"].rstrip(),
        "",
    ]
    return "\n".join(lines)


def format_report(result):
    """Build the terminal report from recorded results."""
    width = 64
    lines = [
        "=" * width,
        " SMARTCI  Local Validation Report",
        "=" * width,
        " Run ID    : {0}".format(result["run_id"]),
        " Timestamp : {0}".format(result["timestamp"]),
        "-" * width,
    ]
    for check in result["checks"]:
        lines.append(
            " [{status}] {command:<28} {duration:6.2f}s  exit {code}".format(
                status=check["status"],
                command=check["command"],
                duration=check["duration_seconds"],
                code=check["exit_code"],
            )
        )
        if check["status"] != "PASS":
            lines.append("-" * width)
            lines.append(" Actual output from {0}:".format(check["command"]))
            actual = "\n".join(
                part for part in (check["stdout"], check["stderr"]) if part
            ).rstrip()
            lines.append(actual or "(The command produced no output.)")
            lines.append("-" * width)
    lines.extend([
        "=" * width,
        " OVERALL  : {0}".format(result["overall"]),
        " Duration : {0:.2f}s".format(result["duration_seconds"]),
        " Report   : {0}".format(result["paths"]["json"]),
        " Log      : {0}".format(result["paths"]["combined_log"]),
        "=" * width,
    ])
    return "\n".join(lines) + "\n"


def save_result(result, report_text):
    """Write the JSON report, the combined log, and per-check logs."""
    REPORTS.mkdir(parents=True, exist_ok=True)
    run_id = result["run_id"]
    json_path = REPORTS / "{0}.json".format(run_id)
    log_path = REPORTS / "{0}.log".format(run_id)
    run_dir = REPORTS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    result["paths"] = {
        "json": json_path.relative_to(ROOT).as_posix(),
        "combined_log": log_path.relative_to(ROOT).as_posix(),
        "directory": run_dir.relative_to(ROOT).as_posix(),
        "checks": {},
    }
    for check in result["checks"]:
        check_path = run_dir / "{0}.log".format(check["id"])
        check_path.write_text(format_check_log(check), encoding="utf-8")
        result["paths"]["checks"][check["id"]] = (
            check_path.relative_to(ROOT).as_posix()
        )

    json_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    log_path.write_text(report_text, encoding="utf-8")
    prune_reports()
    return json_path


def prune_reports():
    """Keep the latest 20 JSON reports and their logs."""
    reports = sorted(REPORTS.glob("*.json"))
    stale = reports[:-KEEP_REPORTS] if len(reports) > KEEP_REPORTS else []
    for path in stale:
        run_id = path.stem
        path.unlink(missing_ok=True)
        log_path = REPORTS / "{0}.log".format(run_id)
        log_path.unlink(missing_ok=True)
        run_dir = REPORTS / run_id
        if run_dir.exists():
            shutil.rmtree(run_dir)


def run_validation():
    """Run all three checks and persist the real results."""
    started = time.perf_counter()
    run_id = new_run_id()
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    checks = []
    print("SMARTCI validation {0}".format(run_id), flush=True)
    for index, spec in enumerate(check_specs(), start=1):
        print(
            "[{0}/3] Running: {1}".format(index, spec["command"]),
            flush=True,
        )
        check = run_check(spec)
        checks.append(check)
        print(
            "[{0}/3] {1}  exit {2}  {3:.2f}s".format(
                index,
                check["status"],
                check["exit_code"],
                check["duration_seconds"],
            ),
            flush=True,
        )

    overall = "PASS" if all(
        check["status"] == "PASS" for check in checks
    ) else "FAIL"
    result = {
        "run_id": run_id,
        "timestamp": timestamp,
        "project": "SMARTCI",
        "overall": overall,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "checks": checks,
        "paths": {
            "json": "reports/{0}.json".format(run_id),
            "combined_log": "reports/{0}.log".format(run_id),
            "directory": "reports/{0}".format(run_id),
            "checks": {
                check["id"]: "reports/{0}/{1}.log".format(
                    run_id, check["id"]
                )
                for check in checks
            },
        },
    }
    report_text = format_report(result)
    save_result(result, report_text)
    print(report_text, flush=True)
    return result


def main():
    """Run validation and return 0 only when every check passes."""
    result = run_validation()
    return 0 if result["overall"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

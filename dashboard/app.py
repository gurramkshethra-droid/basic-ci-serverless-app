"""SMARTCI local validation dashboard.

The page reads JSON reports produced by scripts/run_validation.py.
It does not invent pass or fail counts.
"""

import subprocess
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard import explanations, github_client, reporting  # noqa: E402

st.set_page_config(
    page_title="SMARTCI",
    page_icon="S",
    layout="wide",
)
st.title("SMARTCI – Automated Code Validation & Monitoring Dashboard")
st.caption(
    "Local validation for Flake8, Pytest, and cfn-lint. "
    "S3 attachment tests use Moto. This page does not call AWS."
)


def run_validation_now():
    """Run the shared validation script and return its combined output."""
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_validation.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = "\n".join(
        part for part in (completed.stdout, completed.stderr) if part
    )
    return completed.returncode, output


def status_color(status):
    if status in ("PASS", "PASSED"):
        return "green"
    if status in ("FAIL", "FAILED", "ERROR"):
        return "red"
    return "gray"


reports = reporting.load_reports()
latest = reports[0] if reports else None

with st.sidebar:
    st.header("Validation")
    st.write("Runs Flake8, Pytest, and cfn-lint, then stores the real output.")
    if st.button("RUN VALIDATION NOW", type="primary"):
        with st.spinner("Running flake8, pytest, and cfn-lint..."):
            code, output = run_validation_now()
        st.session_state["validation_output"] = output
        st.session_state["validation_code"] = code
        st.rerun()
    if "validation_output" in st.session_state:
        st.write("Last button run exit code: {0}".format(
            st.session_state["validation_code"]
        ))

if not latest:
    st.info("No validation report yet. Use RUN VALIDATION NOW to create one.")
    st.stop()

summary = reporting.counts(reports)
pytest_check = reporting.check_by_id(latest, "pytest") or {}
flake_check = reporting.check_by_id(latest, "flake8") or {}
cfn_check = reporting.check_by_id(latest, "cfn-lint") or {}
pytest_counts = reporting.pytest_totals(latest)

st.header("Dashboard overview")
columns = st.columns(6)
columns[0].metric("Current status", latest.get("overall") or "—")
columns[1].metric("Total runs", summary["total"])
columns[2].metric("Successful runs", summary["passed"])
columns[3].metric("Failed runs", summary["failed"])
columns[4].metric("Latest run", latest.get("timestamp") or "—")
columns[5].metric(
    "Duration",
    reporting.format_seconds(latest.get("duration_seconds")),
)
if latest.get("read_error"):
    st.error("This report could not be read: {0}".format(latest["read_error"]))

overview, quality, tests, s3_tab, infra, history, logs, failures, github = st.tabs([
    "Overview",
    "Code quality",
    "Unit testing",
    "S3 tests",
    "Infrastructure",
    "History",
    "Logs",
    "Failure analysis",
    "GitHub Actions",
])

with overview:
    st.subheader(latest.get("run_id") or "Latest run")
    for check in latest.get("checks") or []:
        st.write(
            ":{color}[{status}] {command} — {duration} — exit {code}".format(
                color=status_color(check.get("status")),
                status=check.get("status"),
                command=check.get("command"),
                duration=reporting.format_seconds(check.get("duration_seconds")),
                code=check.get("exit_code"),
            )
        )

with quality:
    st.subheader("Flake8")
    st.write("Status: {0}".format(flake_check.get("status") or "Not recorded"))
    st.write("Exit code: {0}".format(flake_check.get("exit_code", "—")))
    flake_log = "\n".join(
        part for part in (flake_check.get("stdout"), flake_check.get("stderr"))
        if part
    )
    st.code(flake_log or "(no output)")

with tests:
    st.subheader("Pytest")
    if pytest_counts["available"]:
        test_columns = st.columns(3)
        test_columns[0].metric("Passed", pytest_counts["passed"])
        test_columns[1].metric("Failed", pytest_counts["failed"])
        test_columns[2].metric(
            "Duration",
            reporting.format_seconds(pytest_check.get("duration_seconds")),
        )
        if pytest_counts["summary_line"]:
            st.code(pytest_counts["summary_line"])
    else:
        st.warning("Pytest did not record a summary line in this report.")
    skipped = (pytest_check.get("pytest") or {}).get("skipped")
    errors = (pytest_check.get("pytest") or {}).get("errors")
    st.write("Skipped: {0}".format(skipped if skipped is not None else "—"))
    st.write("Errors: {0}".format(errors if errors is not None else "—"))
    st.subheader("Pytest log")
    st.code(reporting.pytest_output(latest) or "(no Pytest output)")

with s3_tab:
    st.subheader("S3 attachment tests")
    st.write(
        "Statuses come from the Pytest log of run {0}. "
        "Moto mocked the bucket. No AWS account was used.".format(
            latest.get("run_id")
        )
    )
    s3_results = reporting.s3_test_results(latest)
    s3_columns = st.columns(4)
    for column, item in zip(s3_columns, s3_results):
        column.metric(item["label"], item["status"])
        column.caption(item["test"])
    total_columns = st.columns(2)
    if pytest_counts["available"]:
        total_columns[0].metric("Total passed", pytest_counts["passed"])
        total_columns[1].metric("Total failed", pytest_counts["failed"])
    else:
        st.warning("Passed and failed totals were not present in the Pytest log.")
    st.subheader("Actual Pytest log")
    st.code(reporting.pytest_output(latest) or "(no Pytest output)")

with infra:
    st.subheader("cfn-lint")
    st.write("Status: {0}".format(cfn_check.get("status") or "Not recorded"))
    issues = cfn_check.get("cfn_lint") or {}
    st.write("Errors counted in output: {0}".format(issues.get("errors", "—")))
    st.write("Warnings counted in output: {0}".format(
        issues.get("warnings", "—")
    ))
    st.code(
        "\n".join(
            part for part in (cfn_check.get("stdout"), cfn_check.get("stderr"))
            if part
        ) or "(no output)"
    )

with history:
    st.subheader("Stored validation runs")
    rows = []
    for report in reports:
        rows.append({
            "run_id": report.get("run_id"),
            "timestamp": report.get("timestamp"),
            "overall": report.get("overall"),
            "duration": reporting.format_seconds(report.get("duration_seconds")),
        })
    st.dataframe(rows, use_container_width=True)

with logs:
    st.subheader("Log explorer")
    labels = [
        "{0} · {1}".format(report.get("run_id"), report.get("overall"))
        for report in reports
    ]
    selected_label = st.selectbox("Validation run", labels)
    selected = reports[labels.index(selected_label)]
    query = st.text_input("Search this run's logs")
    paths = selected.get("paths") or {}
    choices = [("Combined log", paths.get("combined_log"))]
    for check_id, relative in (paths.get("checks") or {}).items():
        choices.append((check_id, relative))
    choice_name = st.selectbox(
        "Log file",
        [name for name, _path in choices],
    )
    relative = dict(choices)[choice_name]
    ok, text = reporting.read_text(relative)
    if not ok:
        st.error(text)
    else:
        if query:
            matched = [
                line for line in text.splitlines()
                if query.lower() in line.lower()
            ]
            shown = "\n".join(matched) if matched else "(no matching lines)"
        else:
            shown = text
        st.code(shown)
        st.download_button(
            "Download this log",
            data=text,
            file_name=Path(relative).name,
            mime="text/plain",
        )

with failures:
    st.subheader("Failure analysis")
    failed = explanations.failed_checks(latest)
    if not failed:
        st.success("The latest stored run has no failed check.")
    for check in failed:
        st.write("Failed stage: {0}".format(check.get("name")))
        st.write("Command: {0}".format(check.get("command")))
        actual = "\n".join(
            part for part in (check.get("stdout"), check.get("stderr")) if part
        )
        st.markdown("**Actual tool output**")
        st.code(actual or "(no output)")
        st.markdown("**Suggested reading of that output**")
        for hint in explanations.suggestions_for(actual):
            st.write("- {0}".format(hint["message"]))

with github:
    st.subheader("GitHub Actions")
    st.write("Repository: {0}".format(github_client.REPO))
    if st.button("Refresh GitHub runs") or "github_runs" not in st.session_state:
        st.session_state["github_runs"] = github_client.fetch_runs()
    github_state = st.session_state["github_runs"]
    st.write(github_state.get("message") or "")
    if github_state.get("detail"):
        st.caption(github_state["detail"])
    if not github_state.get("available"):
        st.info(
            "GitHub is optional. Local validation, history, and logs "
            "continue to work."
        )
    else:
        st.dataframe(github_state.get("runs") or [], use_container_width=True)
        run_ids = [
            str(item.get("id"))
            for item in github_state.get("runs") or []
            if item.get("id")
        ]
        if run_ids:
            chosen = st.selectbox("Workflow run log", run_ids)
            if st.button("Load selected workflow log"):
                loaded = github_client.fetch_run_log(chosen)
                if loaded.get("ok"):
                    st.code(loaded.get("text") or "")
                else:
                    st.error(loaded.get("message") or "Log unavailable")
                if loaded.get("message") and loaded.get("ok"):
                    st.caption(loaded["message"])

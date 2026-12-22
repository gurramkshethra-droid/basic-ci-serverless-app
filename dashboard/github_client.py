"""Read GitHub Actions runs without storing credentials."""

import json
import os
import shutil
import subprocess

import requests

REPO = "gurramkshethra-droid/basic-ci-serverless-app"
API_ROOT = "https://api.github.com"
RUN_FIELDS = [
    "databaseId",
    "name",
    "displayTitle",
    "headBranch",
    "status",
    "conclusion",
    "workflowName",
    "event",
    "url",
    "createdAt",
    "updatedAt",
    "headSha",
    "number",
]
LOG_LIMIT = 200000


def unavailable(message, detail=""):
    """Return a local-only result when GitHub cannot be queried."""
    cleaned = _redact(detail)
    return {
        "available": False,
        "message": message,
        "detail": cleaned,
        "runs": [],
    }


def fetch_runs(limit=10):
    """Load recent workflow runs through gh or an optional token."""
    gh_path = shutil.which("gh")
    gh_detail = ""
    if gh_path:
        auth = _run([gh_path, "auth", "status"])
        if auth.returncode == 0:
            return _runs_from_gh(gh_path, limit)
        gh_detail = (auth.stderr or auth.stdout or "").strip()
    else:
        gh_detail = "GitHub CLI (gh) is not installed."

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return _runs_from_api(token, limit)

    return unavailable(
        "GitHub authentication is unavailable. Local validation, "
        "history, and logs still work. Sign in with `gh auth login`, "
        "or set the GITHUB_TOKEN environment variable. The dashboard "
        "reads that variable and does not store it in the project.",
        gh_detail,
    )


def fetch_run_log(run_id):
    """Load the log text for one workflow run."""
    gh_path = shutil.which("gh")
    if gh_path:
        auth = _run([gh_path, "auth", "status"])
        if auth.returncode == 0:
            return _log_from_gh(gh_path, run_id)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return _log_from_api(token, run_id)

    return {
        "ok": False,
        "text": "",
        "message": (
            "GitHub authentication is unavailable, so workflow logs "
            "cannot be downloaded. Local validation logs are unaffected."
        ),
    }


def _run(argv):
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=25,
        )
    except subprocess.TimeoutExpired as exc:
        completed = subprocess.CompletedProcess(
            argv, 124, stdout="", stderr=str(exc)
        )
        return completed


def _runs_from_gh(gh_path, limit):
    completed = _run([
        gh_path, "run", "list",
        "--repo", REPO,
        "--limit", str(limit),
        "--json", ",".join(RUN_FIELDS),
    ])
    if completed.returncode != 0:
        return unavailable(
            "GitHub CLI could not list workflow runs.",
            completed.stderr or completed.stdout,
        )
    try:
        payload = json.loads(completed.stdout or "[]")
    except json.JSONDecodeError as exc:
        return unavailable(
            "GitHub CLI returned data that is not valid JSON.",
            str(exc),
        )
    return {
        "available": True,
        "message": "Loaded from GitHub CLI for {0}.".format(REPO),
        "detail": "",
        "runs": [_normalize_gh_run(item) for item in payload],
    }


def _runs_from_api(token, limit):
    url = "{0}/repos/{1}/actions/runs".format(API_ROOT, REPO)
    try:
        response = requests.get(
            url,
            headers=_headers(token),
            params={"per_page": limit},
            timeout=20,
        )
    except requests.RequestException as exc:
        return unavailable("The GitHub API request failed.", str(exc))
    if response.status_code != 200:
        return unavailable(
            "GitHub API returned HTTP {0}.".format(response.status_code),
            response.text[:500],
        )
    payload = response.json()
    runs = [
        _normalize_api_run(item)
        for item in payload.get("workflow_runs", [])
    ]
    return {
        "available": True,
        "message": "Loaded from the GitHub API for {0}.".format(REPO),
        "detail": "",
        "runs": runs,
    }


def _log_from_gh(gh_path, run_id):
    completed = _run([
        gh_path, "run", "view", str(run_id),
        "--repo", REPO,
        "--log",
    ])
    if completed.returncode != 0:
        return {
            "ok": False,
            "text": "",
            "message": _redact(completed.stderr or completed.stdout),
        }
    return _clip(completed.stdout or "")


def _log_from_api(token, run_id):
    url = "{0}/repos/{1}/actions/runs/{2}".format(API_ROOT, REPO, run_id)
    try:
        response = requests.get(
            url,
            headers=_headers(token),
            timeout=20,
        )
    except requests.RequestException as exc:
        return {"ok": False, "text": "", "message": _redact(str(exc))}
    if response.status_code != 200:
        return {
            "ok": False,
            "text": "",
            "message": "GitHub API returned HTTP {0} for this run.".format(
                response.status_code
            ),
        }
    jobs_url = response.json().get("jobs_url")
    if not jobs_url:
        return {
            "ok": False,
            "text": "",
            "message": "This workflow run did not include a jobs URL.",
        }
    try:
        jobs_response = requests.get(
            jobs_url,
            headers=_headers(token),
            timeout=20,
        )
    except requests.RequestException as exc:
        return {"ok": False, "text": "", "message": _redact(str(exc))}
    if jobs_response.status_code != 200:
        return {
            "ok": False,
            "text": "",
            "message": "GitHub API returned HTTP {0} for jobs.".format(
                jobs_response.status_code
            ),
        }
    parts = []
    for job in jobs_response.json().get("jobs", []):
        parts.append("===== {0} ({1}) =====".format(
            job.get("name") or "job",
            job.get("conclusion") or job.get("status"),
        ))
        for step in job.get("steps") or []:
            parts.append(
                "- {0}: {1}".format(
                    step.get("name"),
                    step.get("conclusion") or step.get("status"),
                )
            )
    note = (
        "Job and step conclusions came from the GitHub API. "
        "Full log text is available with `gh run view {0} --repo {1} --log`."
    ).format(run_id, REPO)
    return _clip("\n".join(parts) + "\n\n" + note)


def _headers(token):
    return {
        "Authorization": "Bearer {0}".format(token),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "SMARTCI-local-dashboard",
    }


def _normalize_gh_run(item):
    return {
        "id": item.get("databaseId"),
        "workflow": item.get("workflowName") or item.get("name"),
        "commit_message": item.get("displayTitle") or item.get("name"),
        "branch": item.get("headBranch"),
        "status": item.get("status"),
        "conclusion": item.get("conclusion"),
        "event": item.get("event"),
        "url": item.get("url"),
        "created_at": item.get("createdAt"),
        "updated_at": item.get("updatedAt"),
        "sha": item.get("headSha"),
        "number": item.get("number"),
    }


def _normalize_api_run(item):
    return {
        "id": item.get("id"),
        "workflow": item.get("name"),
        "commit_message": item.get("display_title") or item.get("name"),
        "branch": item.get("head_branch"),
        "status": item.get("status"),
        "conclusion": item.get("conclusion"),
        "event": item.get("event"),
        "url": item.get("html_url"),
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "sha": item.get("head_sha"),
        "number": item.get("run_number"),
    }


def _clip(text):
    if len(text) <= LOG_LIMIT:
        return {"ok": True, "text": text, "message": ""}
    return {
        "ok": True,
        "text": text[:LOG_LIMIT],
        "message": (
            "Log output is truncated to {0} characters. "
            "The workflow link still opens the full log on GitHub."
        ).format(LOG_LIMIT),
    }


def _redact(text):
    """Remove token-like values before the dashboard shows an error."""
    if not text:
        return ""
    redacted = text
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(name)
        if value:
            redacted = redacted.replace(value, "[redacted]")
    return redacted.strip()

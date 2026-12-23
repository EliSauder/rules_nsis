#!/usr/bin/env python3
"""Retry CI jobs cancelled because a hosted macOS runner was unavailable."""

import argparse
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request


MAX_ACTIVE_MACOS_JOBS = 2
MAX_RUN_ATTEMPTS = 6
COOLDOWN = dt.timedelta(minutes=10)
RUNNER_UNAVAILABLE = (
    "The job was not acquired by Runner of type hosted even after multiple attempts"
)


class GitHub:
    def __init__(self, repository, token, api_url):
        self.base = f"{api_url}/repos/{repository}"
        self.token = token

    def request(self, path, *, method="GET"):
        request = urllib.request.Request(
            self.base + path,
            data=b"{}" if method == "POST" else None,
            method=method,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read()
            return json.loads(data) if data else None

    def pages(self, path, key):
        separator = "&" if "?" in path else "?"
        page = 1
        while True:
            result = self.request(f"{path}{separator}per_page=100&page={page}")
            if key is not None:
                result = result[key]
            yield from result
            if len(result) < 100:
                return
            page += 1


def is_macos(job):
    return any(label.lower().startswith("macos-") for label in job["labels"])


def jobs_for_run(github, run_id):
    return list(github.pages(f"/actions/runs/{run_id}/jobs?filter=latest", "jobs"))


def active_macos_jobs(github):
    run_ids = set()
    for status in ("queued", "in_progress", "waiting", "pending", "requested"):
        for run in github.pages(f"/actions/runs?status={status}", "workflow_runs"):
            run_ids.add(run["id"])
    return sum(
        is_macos(job) and job["status"] != "completed"
        for run_id in run_ids
        for job in jobs_for_run(github, run_id)
    )


def is_current_head(github, run):
    branch = urllib.parse.quote(run["head_branch"], safe="")
    try:
        current = github.request(f"/branches/{branch}")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise
    return current["commit"]["sha"] == run["head_sha"]


def find_retry(github, now):
    created = (now - dt.timedelta(days=30)).date().isoformat()
    query = urllib.parse.urlencode({"status": "failure", "created": f">={created}"})
    runs = list(github.pages(f"/actions/workflows/ci.yml/runs?{query}", "workflow_runs"))
    for run in sorted(runs, key=lambda item: item["updated_at"]):
        updated = dt.datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        created_at = dt.datetime.fromisoformat(run["created_at"].replace("Z", "+00:00"))
        if (
            run["run_attempt"] >= MAX_RUN_ATTEMPTS
            or now - updated < COOLDOWN
            or now - created_at >= dt.timedelta(days=30)
            or not is_current_head(github, run)
        ):
            continue
        for job in jobs_for_run(github, run["id"]):
            if (
                job["conclusion"] != "cancelled"
                or not is_macos(job)
                or job["runner_id"]
                or job["steps"]
            ):
                continue
            annotations = github.pages(f"/check-runs/{job['id']}/annotations", None)
            if any(annotation["message"] == RUNNER_UNAVAILABLE for annotation in annotations):
                return run, job
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    github = GitHub(
        os.environ["GITHUB_REPOSITORY"],
        os.environ["GH_TOKEN"],
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
    active = active_macos_jobs(github)
    print(f"Active or queued macOS jobs: {active}")
    if active >= MAX_ACTIVE_MACOS_JOBS:
        return
    retry = find_retry(github, dt.datetime.now(dt.timezone.utc))
    if retry is None:
        print("No eligible macOS runner allocation failure.")
        return
    run, job = retry
    print(f"Retrying job {job['id']} ({job['name']}) in run {run['id']}.")
    if not args.dry_run:
        github.request(f"/actions/jobs/{job['id']}/rerun", method="POST")


if __name__ == "__main__":
    main()

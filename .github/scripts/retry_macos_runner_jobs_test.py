import datetime as dt
import unittest
import urllib.error
from unittest import mock

import retry_macos_runner_jobs as retry


NOW = dt.datetime(2026, 12, 22, 20, 0, tzinfo=dt.timezone.utc)


def job(job_id=10, **changes):
    result = {
        "id": job_id,
        "name": "macOS build",
        "labels": ["macos-latest"],
        "status": "completed",
        "conclusion": "cancelled",
        "runner_id": None,
        "steps": [],
    }
    result.update(changes)
    return result


def run(run_id=1, **changes):
    result = {
        "id": run_id,
        "created_at": "2026-12-20T00:00:00Z",
        "updated_at": "2026-12-22T19:00:00Z",
        "run_attempt": 2,
        "head_branch": "feature/test",
        "head_sha": "current",
    }
    result.update(changes)
    return result


class FakeGitHub:
    def __init__(self, runs=(), jobs=None, annotations=None, active=None, head="current"):
        self.runs = runs
        self.jobs = jobs or {}
        self.annotations = annotations or {}
        self.active = active or {}
        self.head = head
        self.requests = []

    def pages(self, path, key):
        if path.startswith("/actions/workflows/"):
            return iter(self.runs)
        if path.startswith("/actions/runs?"):
            status = path.split("status=")[1]
            return iter(self.active.get(status, []))
        if path.startswith("/actions/runs/"):
            return iter(self.jobs.get(int(path.split("/")[3]), []))
        if path.startswith("/check-runs/"):
            return iter(self.annotations.get(int(path.split("/")[2]), []))
        raise AssertionError(path)

    def request(self, path, *, method="GET"):
        self.requests.append((path, method))
        if path.startswith("/branches/"):
            if self.head is None:
                raise urllib.error.HTTPError(path, 404, "Not Found", {}, None)
            return {"commit": {"sha": self.head}}


class RetryTests(unittest.TestCase):
    def test_inventory_deduplicates_runs_and_counts_queued_and_running_macos(self):
        github = FakeGitHub(
            active={"queued": [run()], "in_progress": [run(), run(2)]},
            jobs={
                1: [
                    job(status="queued"),
                    job(11, status="in_progress", labels=["ubuntu-latest"]),
                ],
                2: [job(12, status="in_progress"), job(13)],
            },
        )
        self.assertEqual(retry.active_macos_jobs(github), 2)

    def test_only_retries_unassigned_macos_jobs_with_matching_annotation(self):
        candidates = [
            job(10, labels=["ubuntu-latest"]),
            job(11, runner_id=123),
            job(12, steps=[{"name": "Set up job"}]),
            job(13, conclusion="failure"),
            job(14),
            job(15),
        ]
        github = FakeGitHub(
            runs=[run()],
            jobs={1: candidates},
            annotations={
                14: [{"message": "The operation was canceled."}],
                15: [{"message": retry.RUNNER_UNAVAILABLE}],
            },
        )
        self.assertEqual(retry.find_retry(github, NOW)[1]["id"], 15)

    def test_skips_recent_old_and_exhausted_runs(self):
        github = FakeGitHub(
            runs=[
                run(1, updated_at="2026-12-22T19:55:00Z"),
                run(2, run_attempt=retry.MAX_RUN_ATTEMPTS),
                run(3, created_at="2026-11-22T19:59:59Z"),
            ],
        )
        self.assertIsNone(retry.find_retry(github, NOW))

    def test_skips_deleted_or_updated_branches(self):
        for head in (None, "newer"):
            with self.subTest(head=head):
                github = FakeGitHub(runs=[run()], head=head)
                self.assertIsNone(retry.find_retry(github, NOW))

    def test_main_does_not_retry_when_macos_slots_are_full(self):
        github = FakeGitHub()
        with (
            mock.patch.object(retry, "GitHub", return_value=github),
            mock.patch.object(retry, "active_macos_jobs", return_value=2),
            mock.patch.object(retry, "find_retry") as find,
            mock.patch.dict(
                retry.os.environ, {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "test"}
            ),
            mock.patch("sys.argv", ["retry"]),
        ):
            retry.main()
        find.assert_not_called()
        self.assertEqual(github.requests, [])

    def test_main_starts_only_one_job(self):
        github = FakeGitHub()
        with (
            mock.patch.object(retry, "GitHub", return_value=github),
            mock.patch.object(retry, "active_macos_jobs", return_value=1),
            mock.patch.object(retry, "find_retry", return_value=(run(), job())),
            mock.patch.dict(
                retry.os.environ, {"GITHUB_REPOSITORY": "owner/repo", "GH_TOKEN": "test"}
            ),
            mock.patch("sys.argv", ["retry"]),
        ):
            retry.main()
        self.assertEqual(github.requests, [("/actions/jobs/10/rerun", "POST")])


if __name__ == "__main__":
    unittest.main()

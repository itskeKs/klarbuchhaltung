"""Merge a reviewed PR through the owner REST endpoint and verify its ancestry."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parents[1]
REPO = "itskeKs/klarbuchhaltung"
ORIGIN = "https://github.com/itskeKs/klarbuchhaltung.git"
SSH_ORIGIN = f"git@github.com:{REPO}.git"
LOCK = Path("/tmp/klar-buha-merge.lock")
LOCK_WAIT_SECONDS = 1800
WORKFLOWS = {
    "test.yml": ("test (ubuntu-latest)",),
    "tests-on-pr.yaml": ("lint", "agent-rules", "docs"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def merge_lock(number):
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        try:
            LOCK.mkdir(mode=0o700)
            break
        except FileExistsError:
            remaining = deadline - time.monotonic()
            require(remaining > 0, f"{LOCK} is still held. Inspect its info before proceeding.")
            time.sleep(min(10, remaining))

    marker = LOCK / "info"
    info = f"{number} {datetime.now(timezone.utc).isoformat()} pid={os.getpid()}\n"
    try:
        with marker.open("x") as stream:
            stream.write(info)
        yield
    finally:
        require(not LOCK.is_symlink() and not marker.is_symlink() and marker.read_text() == info,
                f"Ownership of {LOCK} changed. Left it in place.")
        marker.unlink()
        LOCK.rmdir()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def api(path, *args, note=None):
    command = ["gh", "api", "--hostname", "github.com", path, *args]
    return json.loads(subprocess.check_output(command, input=note, cwd=ROOT))


def pages(path):
    result = api(path, "--paginate", "--slurp")
    require(isinstance(result, list) and result and all(isinstance(page, list) for page in result),
            "Incomplete GitHub pagination.")
    return [item for page in result for item in page]


def fetch_main(number=None):
    origins = (ORIGIN, ORIGIN.removesuffix(".git"), SSH_ORIGIN, SSH_ORIGIN.removesuffix(".git"))
    require(git("remote", "get-url", "origin") in origins,
            f"Expected origin to point to {ORIGIN}.")
    refs = ["refs/heads/main:refs/remotes/origin/main"]
    if number is not None:
        refs.append(f"refs/pull/{number}/head")
    git("fetch", "--no-tags", "--no-recurse-submodules", "origin", *refs)
    return git("rev-parse", "--verify", "refs/remotes/origin/main")


def check_pull(pull, number, reviewed, main):
    require(pull["number"] == number and pull["state"] == "open" and pull["draft"] is False
            and pull["merged"] is False, "Expected an open, ready pull request.")
    base = pull["base"]
    require(base["repo"]["full_name"] == REPO and base["ref"] == "main",
            f"Expected a pull request targeting {REPO}:main.")
    require(pull["head"]["sha"] == reviewed, "Head changed. Review the new head and verify CI.")
    require(base["sha"] == main and pull["mergeable_state"] != "behind",
            "Update the branch from origin/main, review the new head and verify CI.")
    require(pull["mergeable"] is True and pull["mergeable_state"] in ("clean", "blocked"),
            "GitHub has no confirmed mergeable state.")


def check_reviews(path, head):
    # Reviews arrive chronologically. Comments do not clear a change request.
    decisions = {}
    for review in pages(f"{path}/reviews?per_page=100"):
        state = review["state"]
        if state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            decisions[review["user"]["id"]] = state
        else:
            require(state in ("COMMENTED", "PENDING"), "Unknown review state.")
    require("CHANGES_REQUESTED" not in decisions.values(), "A reviewer requested changes.")
    query = urlencode({"state": "open", "base": head["ref"], "per_page": 100})
    require(not pages(f"repos/{REPO}/pulls?{query}"), "Another open PR depends on this branch.")


def check_ci(head):
    for workflow, required in WORKFLOWS.items():
        path = f"repos/{REPO}/actions/workflows/{workflow}/runs"
        result = api(f"{path}?event=pull_request&head_sha={head['sha']}&per_page=100")
        runs = result["workflow_runs"]
        require(0 < len(runs) == result["total_count"], f"Missing or incomplete {workflow} history.")
        latest = max(run["run_number"] for run in runs)
        matches = [run for run in runs if run["run_number"] == latest]
        require(len(matches) == 1, f"Ambiguous latest {workflow} run.")
        run = matches[0]
        require(run["path"] == f".github/workflows/{workflow}" and run["event"] == "pull_request"
                and run["head_sha"] == head["sha"] and run["head_branch"] == head["ref"]
                and run["head_repository"]["id"] == head["repo"]["id"],
                f"Unexpected {workflow} run identity.")
        require(run["status"] == "completed" and run["conclusion"] == "success",
                f"Latest {workflow} run must finish successfully.")
        path = f"repos/{REPO}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs"
        result = api(f"{path}?per_page=100")
        jobs = result["jobs"]
        require(len(jobs) == result["total_count"], f"Incomplete {workflow} jobs.")
        for name in required:
            matches = [job for job in jobs if job["name"] == name]
            require(len(matches) == 1, f"Missing or ambiguous job {name}.")
            job = matches[0]
            require(job["run_id"] == run["id"] and job["head_sha"] == head["sha"]
                    and job["status"] == "completed" and job["conclusion"] == "success",
                    f"Job {name} must succeed on the reviewed head.")


def merge(number, reviewed, note):
    user = api("user")
    require((user["login"], user["id"], user["type"]) == ("itskeKs", 24968046, "User"),
            "The active GitHub account must be itskeKs (24968046).")
    path = f"repos/{REPO}/pulls/{number}"
    pull = api(path)
    main = fetch_main(number)
    check_pull(pull, number, reviewed, main)
    require(subprocess.run(["git", "merge-base", "--is-ancestor", main, reviewed], cwd=ROOT).returncode == 0,
            "Update the branch from origin/main, review the new head and verify CI.")
    check_reviews(path, pull["head"])
    check_ci(pull["head"])
    final = api(path)
    check_pull(final, number, reviewed, main)
    require(final["head"]["ref"] == pull["head"]["ref"]
            and final["head"]["repo"]["id"] == pull["head"]["repo"]["id"],
            "The pull request head changed during verification.")

    try:
        result = api(f"{path}/merge", "-X", "PUT", "-f", f"sha={reviewed}",
                     "-f", "merge_method=merge", "-F", "commit_message=@-", note=note)
        sha = result["sha"]
        require(result["merged"] is True and re.fullmatch(r"[0-9a-f]{40}", sha),
                "GitHub did not confirm the merge.")
        print(f"GitHub reported merge {sha}. Verifying origin/main.", flush=True)
        final = api(path)
        require(final["number"] == number and final["state"] == "closed" and final["merged"] is True
                and final["merge_commit_sha"] == sha and final["head"]["sha"] == reviewed
                and final["base"]["ref"] == "main" and final["base"]["repo"]["full_name"] == REPO,
                "The merged PR does not match the response.")
        tip = fetch_main()
        require(git("rev-list", "--parents", "-n", "1", sha).split() == [sha, main, reviewed],
                "Unexpected merge parents.")
        git("merge-base", "--is-ancestor", sha, tip)
    except BaseException:
        print(f"Merge attempted for #{number}. Check the PR and origin/main before any retry.",
              file=sys.stderr)
        raise
    print(f"Verified #{number}: {sha} on origin/main.")


def main():
    parser = argparse.ArgumentParser(prog="scripts/merge-pr.sh", allow_abbrev=False)
    parser.add_argument("pr", type=int)
    parser.add_argument("--reviewed", required=True, type=str.lower)
    parser.add_argument("--note-file", required=True, type=Path)
    args = parser.parse_args()
    if args.pr <= 0 or not re.fullmatch(r"[0-9a-f]{40}", args.reviewed):
        parser.error("Expected a positive PR number and a full 40-character reviewed SHA.")
    if not args.note_file.is_file():
        parser.error("Expected a readable merge note file.")
    note = args.note_file.read_bytes()
    if not note.strip():
        parser.error("The merge note must contain text.")

    def stop(signum, _frame):
        raise SystemExit(128 + signum)

    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop)
    with merge_lock(args.pr):
        merge(args.pr, args.reviewed, note)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"merge-pr: {error}")

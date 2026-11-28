"""Check the main tip, its merged PR and the two main-branch push workflows."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def state(sha, repository, get):
    if get("git/ref/heads/main")["object"]["sha"] != sha:
        return "superseded"
    pulls = get(f"commits/{sha}/pulls?per_page=100")
    if not any(pr["merged_at"] and pr["merge_commit_sha"] == sha
               and pr["base"]["ref"] == "main" and pr["base"]["repo"]["full_name"] == repository
               for pr in pulls):
        return "unmerged"
    for workflow in ("test.yml", "tests-on-pr.yaml"):
        runs = get(f"actions/workflows/{workflow}/runs?branch=main&event=push&head_sha={sha}&per_page=1")
        latest = next(iter(runs["workflow_runs"]), None)
        if not latest or (latest["head_sha"], latest["head_branch"], latest["event"],
                          latest["status"]) != (sha, "main", "push", "completed"):
            return "waiting"
        if latest["conclusion"] != "success":
            return "failed"
    return "ready"


def main():
    sha = os.environ["GITHUB_SHA"]
    repository = os.environ["GITHUB_REPOSITORY"]

    def get(path):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repository}/{path}"]))

    wait = sys.argv[1:] == ["--wait"]
    deadline = time.monotonic() + 30 * 60
    # The push and the PR association can become visible at different times.
    association_deadline = time.monotonic() + 60
    while True:
        result = state(sha, repository, get)
        now = time.monotonic()
        if not wait or not (result == "waiting" and now < deadline
                            or result == "unmerged" and now < association_deadline):
            break
        time.sleep(15)

    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        print(f"state={result}", file=output)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        print(f"Deployment eligibility for `{sha}`: **{result}**.", file=summary)
    return int(result in {"failed", "waiting"})


if __name__ == "__main__":
    sys.exit(main())

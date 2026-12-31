"""Check release eligibility and whether a deployment needs owner approval."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPOSITORY = "itskeKs/klarbuchhaltung"
WORKFLOW_PATH = ".github/workflows/deploy.yml"
MAX_COMMITS = 30
MAX_RUNS = 50


def is_owner(user):
    return (user["type"], user["id"], user["login"]) == ("User", 24968046, "itskeKs")


def merged_into_main(pr, sha, repository):
    return (pr["merged_at"] and pr["merge_commit_sha"] == sha
            and pr["base"]["ref"] == "main" and pr["base"]["repo"]["full_name"] == repository)


def state(sha, repository, get):
    if get("git/ref/heads/main")["object"]["sha"] != sha:
        return "superseded"
    pulls = get(f"commits/{sha}/pulls?per_page=100")
    if not any(merged_into_main(pr, sha, repository) for pr in pulls):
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


def succeeded(item):
    return item["status"] == "completed" and item["conclusion"] == "success"


def verified_update(run, get):
    # A successful run can have skipped the deploy job or the actual update.
    jobs = get(f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs?per_page=100")
    if jobs["total_count"] != len(jobs["jobs"]) or len(jobs["jobs"]) >= 100:
        return False
    deploy = [job for job in jobs["jobs"] if job["name"] == "deploy"]
    if len(deploy) != 1 or not succeeded(deploy[0]):
        return False
    updates = [step for step in deploy[0]["steps"]
               if step["name"] == "Update and verify the existing stack"]
    return len(updates) == 1 and succeeded(updates[0])


def deployment_mode(sha, repository, get):
    """Only trust a continuous chain of owner PRs ending at a verified update."""
    if repository != REPOSITORY:
        return "manual"
    try:
        workflow = get("actions/workflows/deploy.yml")
        if workflow["path"] != WORKFLOW_PATH:
            return "manual"
        history = get("actions/workflows/deploy.yml/runs"
                      f"?branch=main&event=workflow_run&status=success&per_page={MAX_RUNS}")
        runs = [run for run in history["workflow_runs"][:MAX_RUNS]
                if run["workflow_id"] == workflow["id"] and run["path"] == WORKFLOW_PATH
                and run["head_branch"] == "main" and run["event"] == "workflow_run"
                and succeeded(run) and run["display_title"] == f"Check deployment of {run['head_sha']}"]
        if not runs:
            return "manual"

        seen = set()
        for _ in range(MAX_COMMITS):
            if sha in seen or not re.fullmatch(r"[0-9a-f]{40}", sha):
                return "manual"
            seen.add(sha)
            pulls = get(f"commits/{sha}/pulls?per_page=100")
            if len(pulls) != 1:
                return "manual"
            pr = pulls[0]
            if not (merged_into_main(pr, sha, repository) and is_owner(pr["user"])
                    and pr["head"]["repo"]["full_name"] == repository):
                return "manual"
            commit = get(f"git/commits/{sha}")
            if commit["sha"] != sha or len(commit["parents"]) not in (1, 2):
                return "manual"
            sha = commit["parents"][0]["sha"]
            if sha in seen or not re.fullmatch(r"[0-9a-f]{40}", sha):
                return "manual"
            if any(verified_update(run, get) for run in runs if run["head_sha"] == sha):
                return "auto"
    except (KeyError, TypeError, ValueError, subprocess.CalledProcessError):
        # Missing or unreadable history cannot establish automatic authorization.
        return "manual"
    return "manual"


def owner_approved(reviews):
    return any(review["state"] == "approved" and is_owner(review["user"])
               and any(env["name"] == "production-approval" for env in review["environments"])
               for review in reviews)


def main(args=()):
    sha = os.environ["RELEASE_SHA"]
    repository = os.environ["GITHUB_REPOSITORY"]
    if sha != os.environ["GITHUB_SHA"] or not re.fullmatch(r"[0-9a-f]{40}", sha):
        print("Release SHA does not match the workflow revision.", file=sys.stderr)
        return 1

    def get(path):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repository}/{path}"]))

    if args == ["--approval"]:
        if owner_approved(get(f"actions/runs/{os.environ['GITHUB_RUN_ID']}/approvals")):
            return 0
        print("Missing owner approval for production-approval.", file=sys.stderr)
        return 1

    result = state(sha, repository, get)
    requested = os.environ.get("DEPLOY_MODE")
    mode = None
    if result == "ready":
        mode = "manual" if requested == "manual" else deployment_mode(sha, repository, get)
        if requested is not None and requested != mode:
            print("Deployment authorization changed during recheck.", file=sys.stderr)
            return 1
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        print(f"state={result}", file=output)
        if mode:
            print(f"mode={mode}", file=output)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        print(f"Deployment eligibility for `{sha}`: **{result}**.", file=summary)
        if mode:
            print(f"Deployment mode: **{mode}**.", file=summary)
    return int(result == "failed")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

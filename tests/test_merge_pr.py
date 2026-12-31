"""Exercise the owner merge command with a local bare remote and a fake gh."""

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
REPO = "itskeKs/klarbuchhaltung"
PULL = f"repos/{REPO}/pulls/7"
NOTE = "Reviewed head and gates\n\nUser check passed.\n"

FAKE_GH = """#!/usr/bin/env python3
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

root = Path.cwd()
data = json.loads((root / "responses").read_text())
args = sys.argv[1:]
assert args[:3] == ["api", "--hostname", "github.com"]
assert (root / "lock/info").read_text().startswith("7 ")
path = args[3]
if "-X" in args:
    with (root / "requests").open("a") as out:
        print(json.dumps([args[3:], sys.stdin.read()]), file=out)
    if data["advance"]:
        subprocess.run(["git", "push", "origin", data["merge"]["sha"] + ":refs/heads/main"],
                       check=True)
    if data["lose_response"]:
        sys.exit(1)
    result = data["merge"]
elif path == "user" and data["interrupt"]:
    os.kill(os.getppid(), signal.SIGTERM)
    sys.exit(1)
elif path == data["pull_path"] and (root / "requests").exists():
    result = data["merged"]
elif path == data["pull_path"] and (root / "read").exists():
    result = data["final"]
else:
    result = data[path]
    if path == data["pull_path"]:
        (root / "read").touch()
    if isinstance(result, list):
        assert args[4:] == ["--paginate", "--slurp"]
print(json.dumps(result))
"""


@pytest.fixture
def merge(tmp_path):
    env = {
        "PATH": str(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": "file", "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.org", "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.org",
    }

    for tool in ("git", "bash", "dirname"):
        (tmp_path / tool).symlink_to(shutil.which(tool))

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, env=env,
                                       text=True, stderr=subprocess.PIPE).strip()

    git("init", "-b", "main")
    git("init", "--bare", "remote")
    git("remote", "add", "origin", str(tmp_path / "remote"))
    git("commit", "--allow-empty", "-m", "base")
    base = git("rev-parse", "HEAD")
    git("push", "origin", "main")
    git("switch", "-c", "fix/example")
    git("commit", "--allow-empty", "-m", "reviewed")
    head = git("rev-parse", "HEAD")
    git("push", "origin", "HEAD:refs/pull/7/head")
    git("switch", "main")
    git("merge", "--no-ff", "-m", "merged", head)
    merged = git("rev-parse", "HEAD")
    git("switch", "fix/example")

    config = {
        "user": {"login": "itskeKs", "id": 24968046, "type": "User"},
        "pull_path": PULL, "advance": True, "lose_response": False, "interrupt": False,
        PULL: {"number": 7, "state": "open", "draft": False, "merged": False,
               "mergeable": True, "mergeable_state": "blocked",
               "base": {"ref": "main", "sha": base, "repo": {"full_name": REPO}},
               "head": {"ref": "fix/example", "sha": head, "repo": {"id": 42}}},
        f"{PULL}/reviews?per_page=100": [[]],
        f"repos/{REPO}/pulls?state=open&base=fix%2Fexample&per_page=100": [[]],
        "merge": {"merged": True, "sha": merged},
    }
    config["merged"] = dict(config[PULL], state="closed", merged=True, merge_commit_sha=merged)
    config["final"] = dict(config[PULL], head=dict(config[PULL]["head"], repo={"id": 42, "watchers": 2}))
    for run_id, workflow, names in [
        (11, "test.yml", ["test (ubuntu-latest)"]),
        (22, "tests-on-pr.yaml", ["lint", "agent-rules", "docs"]),
    ]:
        run = {"id": run_id, "run_number": 3, "run_attempt": 2,
               "path": f".github/workflows/{workflow}", "event": "pull_request",
               "head_sha": head, "head_branch": "fix/example", "head_repository": {"id": 42},
               "status": "completed", "conclusion": "success"}
        runs = f"repos/{REPO}/actions/workflows/{workflow}/runs"
        config[f"{runs}?event=pull_request&head_sha={head}&per_page=100"] = {
            "total_count": 1, "workflow_runs": [run]}
        jobs = f"repos/{REPO}/actions/runs/{run_id}/attempts/2/jobs?per_page=100"
        config[jobs] = {"total_count": len(names), "jobs": [
            dict(run, name=name, run_id=run_id) for name in names]}

    (tmp_path / "python3").symlink_to(sys.executable)
    (tmp_path / "gh").write_text(FAKE_GH)
    (tmp_path / "gh").chmod(0o755)
    assert shutil.which("gh", path=env["PATH"]) == str(tmp_path / "gh")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("merge-pr.sh", "merge_pr.py"):
        source = (ROOT / "scripts" / name).read_text()
        source = source.replace("/tmp/klar-buha-merge.lock", str(tmp_path / "lock"))
        source = source.replace("https://github.com/itskeKs/klarbuchhaltung.git", str(tmp_path / "remote"))
        source = source.replace("LOCK_WAIT_SECONDS = 1800", "LOCK_WAIT_SECONDS = 0")
        (scripts / name).write_text(source)
        (scripts / name).chmod((ROOT / "scripts" / name).stat().st_mode)
    (tmp_path / "note").write_text(NOTE)

    def invoke(sha=head):
        (tmp_path / "responses").write_text(json.dumps(config))
        result = subprocess.run(["scripts/merge-pr.sh", "7", "--reviewed", sha, "--note-file", "note"],
                                cwd=tmp_path, env=env, capture_output=True, text=True, timeout=15)
        requests = tmp_path / "requests"
        invoke.requests = [json.loads(line) for line in requests.read_text().splitlines()] if requests.exists() else []
        return result

    invoke.config = config
    invoke.git = git
    invoke.head = head
    invoke.lock = tmp_path / "lock"
    return invoke


@pytest.mark.parametrize("state", ["blocked", "clean"])
def test_owner_merges_reviewed_head_and_verifies_main(merge, state):
    merge.config[PULL]["mergeable_state"] = state
    result = merge()
    assert result.returncode == 0, result.stderr
    assert merge.requests == [[
        [f"{PULL}/merge", "-X", "PUT", "-f", f"sha={merge.head}",
         "-f", "merge_method=merge", "-F", "commit_message=@-"], NOTE]]
    assert merge.git("rev-parse", "origin/main") == merge.config["merge"]["sha"]
    assert merge.git("branch", "--show-current") == "fix/example"
    assert not merge.lock.exists()


@pytest.mark.parametrize("field,value", [
    ("state", "closed"), ("draft", True), ("mergeable", False),
    ("mergeable_state", "dirty"), ("mergeable_state", "unknown"),
    ("mergeable_state", "behind"), ("head.sha", "a" * 40), ("base.ref", "dev"),
    ("base.repo.full_name", "elsewhere/other"), ("user.login", "other"),
    ("user.id", 999), ("user.type", "Bot"),
])
def test_refuses_unverified_pr_or_account(merge, field, value):
    target = merge.config if field.startswith("user.") else merge.config[PULL]
    *keys, key = field.split(".")
    for part in keys:
        target = target[part]
    target[key] = value
    assert merge().returncode != 0
    assert not merge.requests and not merge.lock.exists()


def test_refuses_behind_branch_even_when_github_reports_blocked(merge):
    merge.git("switch", "main")
    merge.git("reset", "--hard", "HEAD^1")
    merge.git("commit", "--allow-empty", "-m", "new main")
    merge.git("push", "origin", "main")
    merge.config[PULL]["base"]["sha"] = merge.git("rev-parse", "HEAD")
    result = merge()
    assert result.returncode != 0 and "review" in result.stderr
    assert not merge.requests and not merge.lock.exists()


@pytest.mark.parametrize("problem", ["missing", "stale", "duplicate", "pending", "failed",
                                     "skipped", "wrong_workflow", "new_failure", "truncated",
                                     "ambiguous_run", "wrong_fork", "wrong_attempt"])
def test_refuses_incomplete_or_ambiguous_checks(merge, problem):
    runs = merge.config[f"repos/{REPO}/actions/workflows/test.yml/runs"
                        f"?event=pull_request&head_sha={merge.head}&per_page=100"]
    jobs = merge.config[f"repos/{REPO}/actions/runs/22/attempts/2/jobs?per_page=100"]
    if problem == "missing":
        jobs["jobs"].pop()
        jobs["total_count"] -= 1
    elif problem == "stale":
        jobs["jobs"][0]["head_sha"] = "b" * 40
    elif problem == "duplicate":
        jobs["jobs"].append(jobs["jobs"][0])
        jobs["total_count"] += 1
    elif problem == "pending":
        runs["workflow_runs"][0].update(status="in_progress", conclusion=None)
    elif problem in ("failed", "skipped"):
        jobs["jobs"][1]["conclusion"] = "failure" if problem == "failed" else "skipped"
    elif problem == "wrong_workflow":
        runs["workflow_runs"][0]["path"] = ".github/workflows/other.yml"
    elif problem == "new_failure":
        runs["workflow_runs"].append(dict(runs["workflow_runs"][0], id=44, run_number=4, conclusion="failure"))
        runs["total_count"] += 1
    elif problem == "ambiguous_run":
        runs["workflow_runs"].append(dict(runs["workflow_runs"][0], id=44))
        runs["total_count"] += 1
    elif problem == "wrong_fork":
        runs["workflow_runs"][0]["head_repository"] = {"id": 999}
    elif problem == "wrong_attempt":
        jobs["jobs"][0]["run_id"] = 33
    else:
        runs["total_count"] += 1
    assert merge().returncode != 0
    assert not merge.requests and not merge.lock.exists()


@pytest.mark.parametrize("later", ["COMMENTED", "APPROVED"])
def test_only_a_subsequent_decision_clears_a_change_request(merge, later):
    review = {"user": {"id": 333}, "state": "CHANGES_REQUESTED"}
    merge.config[f"{PULL}/reviews?per_page=100"] = [[review], [dict(review, state=later)]]
    result = merge()
    assert (result.returncode == 0) == (later == "APPROVED")
    assert len(merge.requests) == int(later == "APPROVED")
    assert not merge.lock.exists()


def test_refuses_dependent_pr_on_later_page(merge):
    merge.config[f"repos/{REPO}/pulls?state=open&base=fix%2Fexample&per_page=100"] = [[], [{"number": 8}]]
    assert merge().returncode != 0
    assert not merge.requests and not merge.lock.exists()


def test_refuses_head_change_during_verification(merge):
    merge.config["final"]["head"]["sha"] = "b" * 40
    assert merge().returncode != 0
    assert not merge.requests and not merge.lock.exists()


def test_refuses_unrelated_origin(merge):
    merge.git("remote", "set-url", "origin", "other-local-repo")
    result = merge()
    assert result.returncode != 0 and "Expected origin" in result.stderr
    assert not merge.requests and not merge.lock.exists()


def test_requires_a_nonempty_note(merge):
    (merge.lock.parent / "note").write_text(" \n")
    assert merge().returncode == 2
    assert not merge.requests and not merge.lock.exists()


@pytest.mark.parametrize("failure", ["lose_response", "advance", "merged", "merge"])
def test_unconfirmed_merge_is_never_retried(merge, failure):
    if failure == "lose_response":
        merge.config[failure] = True
    elif failure == "advance":
        merge.config[failure] = False
    elif failure == "merged":
        merge.config[failure]["merge_commit_sha"] = "f" * 40
    else:
        merge.config[failure]["merged"] = False
    result = merge()
    assert result.returncode != 0 and "retry" in result.stderr
    assert len(merge.requests) == 1 and not merge.lock.exists()


def test_keeps_existing_lock(merge):
    merge.lock.mkdir()
    (merge.lock / "info").write_text("6 other")
    assert merge().returncode != 0
    assert (merge.lock / "info").read_text() == "6 other"
    assert not merge.requests


def test_removes_owned_lock_on_signal(merge):
    merge.config["interrupt"] = True
    assert merge().returncode == 128 + signal.SIGTERM
    assert not merge.requests and not merge.lock.exists()


@pytest.mark.parametrize("sha", ["123abc", "g" * 40])
def test_refuses_invalid_sha(merge, sha):
    assert merge(sha).returncode == 2
    assert not merge.requests and not merge.lock.exists()

"""The deploy gate uses only merged main revisions and their push workflows."""

import json
import re
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts import deploy_gate, deploy_hosted


SHA = "a" * 40
OTHER = "b" * 40
BASELINE = "c" * 40
REPO = "itskeKs/klarbuchhaltung"
OWNER = {"type": "User", "id": 24968046, "login": "itskeKs"}
WORKFLOWS = ("test.yml", "tests-on-pr.yaml")


DEPLOY_SECRETS = {"DEPLOY_SSH_KEY", "DEPLOY_KNOWN_HOSTS"}
SECRET_ACCESS = re.compile(
    r"""\bsecrets\b(?:\s*(?:\.\s*(\w+)|\[\s*['"](\w+)['"]\s*\]))?""", re.IGNORECASE
)
OWNER_GUARD = "github.triggering_actor == github.repository_owner"
UPSTREAM_GUARD = "github.event.workflow_run.triggering_actor.login == github.repository_owner"


def _reads_deploy_secret(value):
    if isinstance(value, dict):
        return any(_reads_deploy_secret(item) for item in value.values())
    if isinstance(value, list):
        return any(_reads_deploy_secret(item) for item in value)
    if not isinstance(value, str):
        return False
    for expression in re.findall(r"\$\{\{(.*?)\}\}", value, re.DOTALL):
        for match in SECRET_ACCESS.finditer(expression):
            name = match.group(1) or match.group(2)
            # Dynamic indexing and the entire secrets context may expose either key.
            if name is None or name.upper() in DEPLOY_SECRETS:
                return True
    return False


def _requires_guard(condition, guard):
    # Only a mandatory top-level conjunct can protect every branch of the condition.
    expression = condition.strip().removeprefix("${{").removesuffix("}}")
    expression = re.sub(r"'(?:''|[^'])*'", "''", expression)
    depth = 0
    terms = []
    start = 0
    for token in re.finditer(r"\(|\)|&&|\|\|", expression):
        operator = token.group()
        if operator == "(":
            depth += 1
        elif operator == ")":
            depth -= 1
        elif depth == 0:
            if operator == "||":
                return False
            terms.append(expression[start:token.start()])
            start = token.end()
    terms.append(expression[start:])
    return depth == 0 and any(" ".join(term.split()) == guard for term in terms)


def _check_deploy_job(job, *, upstream=False):
    if job.get("secrets") != "inherit" and not _reads_deploy_secret(job):
        return
    environment = job.get("environment")
    if isinstance(environment, dict):
        environment = environment.get("name")
    assert environment == "production", "Deployment secrets require the production environment"
    condition = job.get("if", "")
    assert _requires_guard(condition, OWNER_GUARD), "Deployment secrets require the triggering owner"
    if upstream:
        assert _requires_guard(condition, UPSTREAM_GUARD), "Upstream run must be triggered by the owner"


def _check_workflow(workflow):
    if _reads_deploy_secret(workflow.get("env")):
        raise AssertionError("Deployment secrets must be scoped to a production job")
    # PyYAML also parses an unquoted on key as the boolean True.
    events = workflow.get("on", workflow.get(True, []))
    upstream = "workflow_run" in events
    for name, job in workflow["jobs"].items():
        try:
            _check_deploy_job(job, upstream=upstream)
        except AssertionError as error:
            raise AssertionError(f"job {name}: {error}") from None


def test_workflow_jobs_protect_deployment_secrets():
    workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for path in sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")]):
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        try:
            _check_workflow(workflow)
        except AssertionError as error:
            pytest.fail(f"{path.name} {error}", pytrace=False)


def test_deployment_checks_require_owner_triggered_push_workflow():
    path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "deploy.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert _requires_guard(workflow["jobs"]["checks"]["if"], UPSTREAM_GUARD)


@pytest.mark.parametrize("events", ["workflow_run", ["workflow_run"], {"workflow_run": {}}])
def test_upstream_reruns_need_their_own_owner_check(events):
    job = {"environment": "production", "if": OWNER_GUARD,
           "env": {"KEY": "${{ secrets.DEPLOY_SSH_KEY }}"}}
    workflow = {"on": events, "jobs": {"deploy": job}}
    with pytest.raises(AssertionError, match="Upstream run"):
        _check_workflow(workflow)
    job["if"] = f"{OWNER_GUARD} && {UPSTREAM_GUARD}"
    _check_workflow(workflow)


@pytest.mark.parametrize("environment,condition", [
    (None, OWNER_GUARD),
    ("production-approval", OWNER_GUARD),
    ("production", ""),
    ("production", f"{OWNER_GUARD} && auto || manual"),
    ("production", f"auto || manual && {OWNER_GUARD}"),
    ("production", f"({OWNER_GUARD} || auto) && manual"),
])
def test_deployment_secret_guard_rejects_unguarded_jobs(environment, condition):
    job = {
        "environment": environment,
        "if": condition,
        "steps": [{"env": {"KEY": "${{ secrets['DEPLOY_SSH_KEY'] }}"}}],
    }
    with pytest.raises(AssertionError):
        _check_deploy_job(job)


@pytest.mark.parametrize("expression", [
    "${{ secrets.DEPLOY_SSH_KEY }}",
    "${{ secrets[ 'deploy_known_hosts' ] }}",
    "${{ secrets[inputs.key] }}",
    "${{ toJSON(secrets) }}",
])
def test_deployment_secrets_cannot_be_shared_across_jobs(expression):
    with pytest.raises(AssertionError, match="scoped"):
        _check_workflow({"env": {"KEY": expression}, "jobs": {}})
    with pytest.raises(AssertionError, match="production"):
        _check_deploy_job({"env": {"KEY": expression}})


def test_inherited_secrets_require_the_same_deployment_guard():
    with pytest.raises(AssertionError, match="triggering owner"):
        _check_deploy_job({"environment": "production", "secrets": "inherit"})


def test_public_landing_page_links_to_browser_sign_in_and_hosted_setup():
    hrefs = set()

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                hrefs.add(dict(attrs).get("href"))

    root = Path(__file__).resolve().parents[1]
    links = Links()
    links.feed((root / "site/index.html").read_text(encoding="utf-8"))
    assert {
        "https://buha.fogu.app/login",
        "https://github.com/itskeKs/klarbuchhaltung/blob/main/hosted/README.md#start-behind-an-existing-https-proxy",
    } <= hrefs


class Repository:
    def __init__(self):
        self.head = SHA
        self.pulls = [dict(merged_at="2026-01-01", merge_commit_sha=SHA,
                           base={"ref": "main", "repo": {"full_name": "example/ledger"}})]
        self.runs = {name: [{"head_sha": SHA, "event": "push", "head_branch": "main",
                             "status": "completed", "conclusion": "success"}] for name in WORKFLOWS}

    def get(self, path):
        if path == "git/ref/heads/main":
            return {"object": {"sha": self.head}}
        if path == f"commits/{SHA}/pulls?per_page=100":
            return self.pulls
        for name in WORKFLOWS:
            if path == f"actions/workflows/{name}/runs?branch=main&event=push&head_sha={SHA}&per_page=1":
                return {"workflow_runs": self.runs[name]}
        pytest.fail(f"Unexpected gate request {path}")


def merged_pr(sha):
    return {
        "merged_at": "2026-01-01", "merge_commit_sha": sha,
        "base": {"ref": "main", "repo": {"full_name": REPO}},
        "head": {"repo": {"full_name": REPO}},
        "user": OWNER.copy(),
    }


class History:
    def __init__(self):
        self.pulls = {sha: [merged_pr(sha)] for sha in (SHA, OTHER)}
        self.parents = {SHA: OTHER, OTHER: BASELINE}
        self.run = {
            "id": 10, "run_attempt": 1, "head_sha": BASELINE,
            "workflow_id": 25, "path": ".github/workflows/deploy.yml",
            "head_branch": "main", "event": "workflow_run",
            "status": "completed", "conclusion": "success",
            "display_title": f"Check deployment of {BASELINE}",
        }
        self.step = {"name": "Update and verify the existing stack",
                     "status": "completed", "conclusion": "success"}
        self.job = {"name": "deploy", "status": "completed", "conclusion": "success",
                    "steps": [self.step]}
        self.jobs = {"jobs": [self.job], "total_count": 1}
        self.runs = [self.run]

    def get(self, path):
        if path == "actions/workflows/deploy.yml":
            return {"id": 25, "path": ".github/workflows/deploy.yml"}
        if path == "actions/workflows/deploy.yml/runs?branch=main&event=workflow_run&status=success&per_page=50":
            return {"workflow_runs": self.runs, "total_count": len(self.runs)}
        if path == "actions/runs/10/attempts/1/jobs?per_page=100":
            return self.jobs
        for sha, parent in self.parents.items():
            if path == f"git/commits/{sha}":
                return {"sha": sha, "parents": [{"sha": parent}, {"sha": "d" * 40}]}
            if path == f"commits/{sha}/pulls?per_page=100":
                return self.pulls[sha]
        raise KeyError(path)

    def mode(self):
        return deploy_gate.deployment_mode(SHA, REPO, self.get)


def test_automatic_deployment_checks_every_first_parent_since_verified_update():
    history = History()
    history.pulls[SHA][0]["merged_by"] = {"type": "Bot"}
    assert history.mode() == "auto"
    history.pulls[OTHER][0]["user"] = {"type": "User", "id": 42, "login": "other"}
    history.pulls[OTHER][0]["merged_by"] = OWNER
    assert history.mode() == "manual"


@pytest.mark.parametrize("changes", [
    {"user": None}, {"user": {**OWNER, "type": "Bot"}},
    {"user": {**OWNER, "id": 42}}, {"user": {**OWNER, "login": "other"}},
    {"head": {"repo": None}}, {"head": {"repo": {"full_name": "example/fork"}}},
    {"merged_at": None}, {"merge_commit_sha": OTHER},
])
def test_untrusted_or_unproven_author_requires_approval(changes):
    history = History()
    history.pulls[SHA][0].update(changes)
    assert history.mode() == "manual"


@pytest.mark.parametrize("count", [0, 2, 100])
def test_missing_ambiguous_or_truncated_pull_history_requires_approval(count):
    history = History()
    history.pulls[OTHER] = [merged_pr(OTHER)] * count
    assert history.mode() == "manual"


@pytest.mark.parametrize("part,changes", [
    ("run", {"head_sha": OTHER}), ("run", {"display_title": f"Check deployment of {SHA}"}),
    ("run", {"event": "push"}), ("run", {"head_branch": "feature"}),
    ("run", {"workflow_id": 42}), ("run", {"path": ".github/workflows/other.yml"}),
    ("run", {"conclusion": "failure"}), ("job", {"conclusion": "skipped"}),
    ("job", {"name": "checks"}), ("step", {"conclusion": "skipped"}),
    ("step", {"name": "Recheck main"}),
])
def test_only_a_proven_update_can_bound_the_release_history(part, changes):
    history = History()
    getattr(history, part).update(changes)
    assert history.mode() == "manual"


def test_missing_history_or_an_unreachable_baseline_requires_approval():
    history = History()
    del history.parents[OTHER]
    assert history.mode() == "manual"
    history.parents[OTHER] = SHA
    assert history.mode() == "manual"


def test_truncated_job_page_cannot_prove_an_update():
    history = History()
    history.jobs["total_count"] = 101
    assert history.mode() == "manual"


def test_history_limits_require_manual_review():
    history = History()
    history.runs = [{**history.run, "head_sha": "d" * 40}] * 50 + [history.run]
    assert history.mode() == "manual"
    history.runs = [history.run]
    for index in range(30):
        sha = f"{index:040x}"
        history.parents[sha] = history.parents[SHA]
        history.parents[SHA] = sha
        history.pulls[sha] = [merged_pr(sha)]
    assert history.mode() == "manual"


def test_recheck_blocks_automatic_release_if_proof_disappears(tmp_path, monkeypatch):
    history = History()
    repo = Repository()
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("RELEASE_SHA", SHA)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))

    def api(args):
        path = args[-1].removeprefix(f"repos/{REPO}/")
        if path == "git/ref/heads/main" or "event=push" in path:
            return json.dumps(repo.get(path))
        return json.dumps(history.get(path))

    monkeypatch.setattr(deploy_gate.subprocess, "check_output", api)
    assert deploy_gate.main() == 0
    assert output.read_text().splitlines() == ["state=ready", "mode=auto"]
    monkeypatch.setenv("DEPLOY_MODE", "auto")
    history.step["conclusion"] = "skipped"
    assert deploy_gate.main() == 1
    monkeypatch.setenv("DEPLOY_MODE", "manual")
    assert deploy_gate.main() == 0
    assert output.read_text().splitlines()[-2:] == ["state=ready", "mode=manual"]


@pytest.mark.parametrize("changes,expected", [
    ({}, True), ({"state": "rejected"}, False), ({"user": {**OWNER, "id": 42}}, False),
    ({"environments": [{"name": "production"}]}, False),
])
def test_manual_approval_must_be_by_the_owner_for_the_approval_environment(changes, expected):
    review = {"user": OWNER, "state": "approved", "environments": [{"name": "production-approval"}]}
    review.update(changes)
    assert deploy_gate.owner_approved([review]) is expected
    assert not deploy_gate.owner_approved([])


def test_missing_environment_review_stops_the_approval_job(monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("RELEASE_SHA", SHA)
    reviews = []

    def api(args):
        assert args[-1] == f"repos/{REPO}/actions/runs/42/approvals"
        return json.dumps(reviews)

    monkeypatch.setattr(deploy_gate.subprocess, "check_output", api)
    assert deploy_gate.main(["--approval"]) == 1
    reviews.append({"user": OWNER, "state": "approved",
                    "environments": [{"name": "production-approval"}]})
    assert deploy_gate.main(["--approval"]) == 0


def test_workflow_context_must_match_the_release(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", OTHER)
    monkeypatch.setenv("RELEASE_SHA", SHA)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    assert deploy_gate.main() == 1


def state(repo):
    return deploy_gate.state(SHA, "example/ledger", repo.get)


def test_verified_merge_is_deployable_until_superseded():
    repo = Repository()
    assert state(repo) == "ready"
    repo.head = OTHER
    assert state(repo) == "superseded"


def test_later_completion_rechecks_the_triggering_merge_without_a_polling_deadline(tmp_path, monkeypatch):
    repo = Repository()
    repo.runs["test.yml"][0].update(status="in_progress", conclusion=None)
    output = tmp_path / "output"
    monkeypatch.setenv("RELEASE_SHA", SHA)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("GITHUB_REPOSITORY", "example/ledger")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setattr(deploy_gate.subprocess, "check_output",
                        lambda args: json.dumps(repo.get(args[-1].removeprefix("repos/example/ledger/"))))
    assert deploy_gate.main() == 0
    assert output.read_text().splitlines() == ["state=waiting"]
    # The second push workflow can finish hours after the first one.
    repo.runs["test.yml"][0].update(status="completed", conclusion="success")
    assert deploy_gate.main() == 0
    assert output.read_text().splitlines() == ["state=waiting", "state=ready", "mode=manual"]


@pytest.mark.parametrize("changes", [
    {"merged_at": None}, {"merge_commit_sha": OTHER},
    {"base": {"ref": "feature", "repo": {"full_name": "example/ledger"}}},
    {"base": {"ref": "main", "repo": {"full_name": "example/fork"}}},
])
def test_only_this_pull_requests_merge_into_main_counts(changes):
    repo = Repository()
    repo.pulls[0].update(changes)
    assert state(repo) == "unmerged"


@pytest.mark.parametrize("name", WORKFLOWS)
@pytest.mark.parametrize("change,expected", [
    (None, "waiting"), ({"status": "in_progress", "conclusion": None}, "waiting"),
    ({"conclusion": "cancelled"}, "failed"), ({"conclusion": "failure"}, "failed"),
    ({"head_sha": OTHER}, "waiting"), ({"event": "pull_request"}, "waiting"),
    ({"head_branch": "feature"}, "waiting"),
])
def test_both_current_push_workflows_must_have_succeeded(name, change, expected):
    repo = Repository()
    if change is None:
        repo.runs[name] = []
    else:
        repo.runs[name][0].update(change)
    assert state(repo) == expected


@pytest.mark.parametrize("body", [
    '<html><h1>Welcome</h1></html>',
    '<form action="/login" method="post"></form>',
    '<form action="/other" method="post"><input name="username"><input name="password" type="password"></form>',
])
def test_a_success_page_must_contain_the_login_form(body):
    assert not deploy_hosted.has_login_form(body)


def test_accepts_the_actual_gateway_login_form():
    template = Path(__file__).resolve().parents[1] / "templates/hosted_login.html"
    assert deploy_hosted.has_login_form(template.read_text(encoding="utf-8"))


@pytest.mark.parametrize("service", ["gateway", "tenant-a", "tenant-b"])
@pytest.mark.parametrize("observed", ["exited sha256:expected", "paused sha256:expected",
                                     "restarting sha256:expected", "running sha256:other", ""])
def test_each_service_must_be_running_the_exact_image(monkeypatch, service, observed):
    def docker(*args):
        if args[0] == "image":
            return "sha256:expected"
        if args[0] == "compose":
            return "id-" + args[-1]
        assert args[0] == "inspect"
        return observed if args[-1] == "id-" + service else "running sha256:expected"

    monkeypatch.setattr(deploy_hosted, "docker", docker)
    with pytest.raises(RuntimeError, match=service):
        deploy_hosted.verify_services("klar-test:" + SHA)


@pytest.mark.parametrize("status,expected", [(404, True), (200, False), (502, False), (503, False)])
def test_tenant_readiness_requires_the_running_app_guard(monkeypatch, status, expected):
    from hosted import check_tenants
    monkeypatch.setattr(HTTPConnection, "request", lambda *args, **kwargs: None)
    monkeypatch.setattr(HTTPConnection, "getresponse", lambda self: SimpleNamespace(status=status))
    assert check_tenants.ready("tenant-a", "fixture.invalid") is expected

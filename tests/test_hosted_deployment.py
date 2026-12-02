"""The deploy gate uses only merged main revisions and their push workflows."""

import json
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import deploy_gate, deploy_hosted


SHA = "a" * 40
OTHER = "b" * 40
WORKFLOWS = ("test.yml", "tests-on-pr.yaml")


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
    monkeypatch.setenv("GITHUB_SHA", OTHER)  # workflow_run has a separate default-branch context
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
    assert output.read_text().splitlines() == ["state=waiting", "state=ready"]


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

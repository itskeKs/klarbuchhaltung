"""Release rehearsal on the disposable Linux VM used by the Tests workflow."""

import http.cookiejar
import os
import re
from contextlib import ExitStack
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

from hosted.provision import provision
from scripts import deploy_hosted


def test_repeat_deployment_preserves_both_logins_and_customer_records(tmp_path, monkeypatch):
    # This rehearsal owns its Docker daemon's test network. Fail closed elsewhere.
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    assert os.environ.get("RUNNER_OS") == "Linux"
    monkeypatch.setenv("DOCKER_HOST", "unix:///var/run/docker.sock")
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    project = "klar-test-" + uuid4().hex
    proxy = project + "-proxy"
    private = tmp_path / "secrets"
    passwords = provision(private, ["Alex", "Blake"])
    for path in private.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o444)
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", project)
    monkeypatch.setenv("RELEASE_SHA", os.environ["GITHUB_SHA"])
    monkeypatch.setenv("KLAR_SECRETS_DIR", str(private))

    with ExitStack() as cleanup:
        docker = deploy_hosted.docker
        assert "buha-proxy" not in docker("network", "ls", "--format", "{{.Name}}").splitlines()
        network_id = docker("network", "create", "buha-proxy")
        cleanup.callback(docker, "network", "rm", network_id)
        caddy = tmp_path / "Caddyfile"
        caddy.write_text("https://localhost {\n tls internal\n reverse_proxy klarbuchhaltung-gateway:8000\n}\n")
        proxy_id = docker("run", "-d", "--name", proxy, "--network", "buha-proxy",
                          "-p", "127.0.0.1::443", "-v", f"{caddy}:/etc/caddy/Caddyfile:ro", "caddy:2-alpine")
        cleanup.callback(docker, "rm", "-fv", proxy_id)
        port = docker("port", proxy_id, "443/tcp").rsplit(":", 1)[1]
        origin = f"https://localhost:{port}"
        monkeypatch.setenv("KLAR_PUBLIC_ORIGIN", origin)
        ca = tmp_path / "ca.crt"
        # Pulling and building the two images also gives the proxy time to issue its CA.
        for tag in ("seed", "release"):
            image = f"{project}:{tag}"
            revision = os.environ["RELEASE_SHA"] if tag == "release" else "fixture"
            docker("build", "-f", "hosted/Dockerfile", "--label", f"org.opencontainers.image.revision={revision}",
                   "-t", image, ".")
            cleanup.callback(docker, "image", "rm", image)
        docker("cp", f"{proxy}:/data/caddy/pki/authorities/local/root.crt", str(ca))
        monkeypatch.setenv("SSL_CERT_FILE", str(ca))

        monkeypatch.setenv("KLAR_HOSTED_IMAGE", f"{project}:seed")
        cleanup.callback(deploy_hosted.compose, "down", "-v", "--rmi", "local")
        deploy_hosted.compose("up", "-d", "--no-build", "--pull", "never", "--wait")
        deploy_hosted.compose("exec", "-T", "gateway", "python", "-m", "hosted.check_tenants")
        deploy_hosted.verify_login(origin + "/login")

        def sign_in(name):
            client = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
            data = urlencode({"username": name, "password": passwords[name]}).encode()
            with client.open(Request(origin + "/login", data, {"Origin": origin}), timeout=10) as response:
                assert response.url != origin + "/login"
                page = response.read().decode()
            return client, page

        def submit(client, path, page, fields):
            token = re.search(r'name="klar-csrf" content="([a-f0-9]+)"', page).group(1)
            request = Request(origin + path, urlencode(fields).encode(), {"Origin": origin, "X-Klar-CSRF": token})
            with client.open(request, timeout=10) as response:
                return response.read().decode()

        for name in passwords:
            client, setup = sign_in(name)
            home = submit(client, "/setup", setup, {"name": f"{name} company", "owner": name,
                          "street": "1 Test Street", "city": "10115 Berlin"})
            customers = submit(client, "/customers", home, {"name": f"{name} test customer"})
            assert f"{name} test customer" in customers

        monkeypatch.setenv("KLAR_HOSTED_IMAGE", f"{project}:release")
        deploy_hosted.update()
        deploy_hosted.update()
        for name, other in (("Alex", "Blake"), ("Blake", "Alex")):
            client, _ = sign_in(name)
            with client.open(origin + "/invoices?tab=customers", timeout=10) as response:
                customers = response.read().decode()
            assert f"{name} test customer" in customers
            assert f"{other} test customer" not in customers

"""Update the existing hosted Compose project and verify its running release."""

import json
import os
import subprocess
import time
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.error import URLError
from urllib.request import urlopen


SERVICES = ("gateway", "tenant-a", "tenant-b")


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def compose(*args):
    return docker("compose", "-f", "compose.hosted.yml", *args)


def check_existing_mounts():
    project = os.environ["COMPOSE_PROJECT_NAME"]
    secrets = PurePosixPath(os.environ["KLAR_SECRETS_DIR"])
    if not secrets.is_absolute():
        raise ValueError("KLAR_SECRETS_DIR must be absolute on the Docker host")
    for service in SERVICES:
        cid = compose("ps", "--all", "--quiet", service)
        mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", cid))
        by_target = {mount["Destination"]: mount for mount in mounts}
        volume = by_target["/data"]
        gateway = service == "gateway"
        bind = by_target["/run/klar/gateway.json" if gateway else "/run/klar"]
        source = secrets / ("gateway.json" if gateway else service)
        if (volume["Type"] != "volume" or volume["Name"] != f"{project}_{service}-data"
                or bind["Type"] != "bind" or bind["Source"] != str(source) or bind["RW"]):
            raise RuntimeError(f"{service}: configured mounts differ from the existing deployment")


def verify_services(image):
    image_id = docker("image", "inspect", "--format", "{{.Id}}", image)
    for service in SERVICES:
        cid = compose("ps", "--quiet", service)
        if not cid or docker("inspect", "--format", "{{.State.Status}} {{.Image}}", cid) != f"running {image_id}":
            raise RuntimeError(f"{service}: expected a running container using {image}")


class LoginForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.fields = set()
        self.found = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.active = attrs.get("action") == "/login" and attrs.get("method", "").lower() == "post"
            self.fields.clear()
        elif self.active and tag == "input":
            if attrs.get("name") == "username" or (
                    attrs.get("name") == "password" and attrs.get("type") == "password"):
                self.fields.add(attrs["name"])

    def handle_endtag(self, tag):
        if tag == "form":
            self.found |= self.active and self.fields == {"username", "password"}
            self.active = False


def has_login_form(html):
    parser = LoginForm()
    parser.feed(html)
    parser.close()
    return parser.found


def verify_login(url):
    for attempt in range(12):
        try:
            with urlopen(url, timeout=5) as response:
                if (response.status == 200 and response.url == url
                        and has_login_form(response.read().decode("utf-8"))):
                    return
        except (URLError, TimeoutError, ConnectionError):
            pass
        if attempt < 11:
            time.sleep(2)
    raise RuntimeError("Public /login did not serve the expected login form")


def update():
    image = os.environ["KLAR_HOSTED_IMAGE"]
    revision = docker("image", "inspect", "--format", '{{index .Config.Labels "org.opencontainers.image.revision"}}', image)
    if revision != os.environ["RELEASE_SHA"]:
        raise RuntimeError("Image revision differs from the selected commit")
    check_existing_mounts()
    compose("up", "-d", "--no-build", "--pull", "never", "--wait", "--wait-timeout", "120", *SERVICES)
    compose("exec", "-T", "gateway", "python", "-m", "hosted.check_tenants")
    verify_login(os.environ["KLAR_PUBLIC_ORIGIN"] + "/login")
    verify_services(image)


if __name__ == "__main__":
    update()

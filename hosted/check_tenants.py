"""Probe the existing tenant HTTP guard from inside the running gateway."""

import time
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from hosted.common import TENANTS, origin


def ready(tenant, host):
    connection = HTTPConnection(tenant, 8000, timeout=3)
    try:
        # A booted tenant rejects an unsigned gateway request before reading the ledger.
        connection.request("GET", "/", headers={"Host": host})
        return connection.getresponse().status == 404
    except (HTTPException, OSError):
        return False
    finally:
        connection.close()


if __name__ == "__main__":
    host = urlsplit(origin()).netloc
    for tenant in TENANTS:
        deadline = time.monotonic() + 30
        while not ready(tenant, host):
            if time.monotonic() >= deadline:
                raise SystemExit(f"{tenant}: HTTP worker did not become ready")
            time.sleep(1)

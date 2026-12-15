"""Names that exist only because Starlette's TestClient uses them ("testserver" as Host, "testclient" as client address).

They are accepted only while pytest is running a test (pytest sets PYTEST_CURRENT_TEST for the whole test, including its
fixtures). In production they are ordinary host names and are refused like any other, so a request cannot pass a loopback
or Host guard just by claiming one of them.
"""
from __future__ import annotations

import os

TEST_HOST = "testserver"
TEST_CLIENT = "testclient"


def under_pytest() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST"))


def is_test_host(name: str | None) -> bool:
    return name == TEST_HOST and under_pytest()


def is_test_client(name: str | None) -> bool:
    return name == TEST_CLIENT and under_pytest()

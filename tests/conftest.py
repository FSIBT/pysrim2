"""Shared test helpers.

Pytest puts this folder on ``sys.path`` (it holds this conftest), so the helper modules here,
such as ``run_folders``, import by name from any test folder.
"""

import warnings

import pytest


@pytest.fixture(autouse=True)
def deprecations_are_errors():
    """A pysrim2 deprecation warning fails the test, unless the test expects it (pytest.warns).

    This is set here, not with ``filterwarnings`` in pyproject.toml: pytest resolves that
    category by importing ``srim`` before coverage starts, so every line run on import (the
    imports and definitions of each module) would count as never run.
    """
    from srim._deprecation import Pysrim2DeprecationWarning

    warnings.filterwarnings("error", category=Pysrim2DeprecationWarning)


@pytest.fixture(autouse=True)
def own_data_directory(tmp_path_factory, monkeypatch):
    """Every test has its own data directory. The user's is never read: it may hold the discovery
    file of an app that is running, and a test must not reach it (see ``srim.mcp.app_client``)."""
    monkeypatch.setenv("PYSRIM2_HOME", str(tmp_path_factory.mktemp("pysrim2-home")))


@pytest.fixture(autouse=True)
def amd64_host(request, monkeypatch):
    """Tests see an amd64 host (so the image platform is ``linux/amd64``) whatever machine runs
    them; a test that needs an arm64 host patches ``host_is_arm64`` itself. Tests that run real
    containers (marker ``container``) keep the real host, so they use the image built for it."""
    from srim.installer import container

    if request.node.get_closest_marker("container"):
        return
    monkeypatch.setattr(container, "host_is_arm64", lambda: False)
    monkeypatch.delenv("PYSRIM2_IMAGE_PLATFORM", raising=False)

"""Fixtures for the tests that run real SRIM (``pytest -m srim``)."""

import shutil

import pytest

from srim.paths import srim_dir, wine_prefix

# Resolved when this conftest is imported, before ``own_data_directory`` (tests/conftest.py)
# points PYSRIM2_HOME at a temporary folder: the real SRIM install and wine prefix.
REAL_SRIM_DIR = srim_dir()
REAL_WINE_PREFIX = wine_prefix()


@pytest.fixture(autouse=True)
def real_srim_install(own_data_directory, monkeypatch):
    """Keep each test's own data directory, but run the SRIM that is installed."""
    monkeypatch.setenv("PYSRIM2_SRIM_DIR", str(REAL_SRIM_DIR))
    monkeypatch.setenv("PYSRIM2_WINEPREFIX", str(REAL_WINE_PREFIX))


def pytest_configure(config):
    config.addinivalue_line("markers", "srim: runs real SRIM (needs SRIM and wine, or Windows)")


def pytest_collection_modifyitems(items):
    """Mark everything in this directory ``srim`` and skip it without SRIM."""
    missing = not (REAL_SRIM_DIR / "TRIM.exe").is_file()
    skip = pytest.mark.skip(reason=f"SRIM is not installed ({REAL_SRIM_DIR}/TRIM.exe is missing)")
    for item in items:
        if "integration" not in item.path.parts or item.get_closest_marker("container"):
            continue  # container tests run pysrim2 in an image: SRIM is not needed here
        item.add_marker(pytest.mark.srim)
        if missing:
            item.add_marker(skip)


@pytest.fixture
def srim_copy(tmp_path):
    """A private copy of the SRIM install in a directory whose name has a space."""
    target = tmp_path / "srim copy"
    shutil.copytree(REAL_SRIM_DIR, target)
    return target

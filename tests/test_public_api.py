"""Public modules say what they export; private modules and removed modules stay out."""

import importlib

import pytest

PUBLIC = [
    "srim",
    "srim.core",
    "srim.output",
    "srim.spec",
    "srim.paths",
    "srim.analysis",
    "srim.beam",
    "srim.scan",
    "srim.scan.events",
    "srim.scan.extract",
    "srim.notebook",
    "srim.plot",
    "srim.export",
]


@pytest.mark.parametrize("mod", PUBLIC)
def test_has_all_and_every_name_exists(mod):
    m = importlib.import_module(mod)
    assert hasattr(m, "__all__")
    for name in m.__all__:
        assert hasattr(m, name), name


def test_beam_all():
    import srim.beam as b

    assert "sample_ions" in b.__all__
    assert not {"check_beam", "fingerprint", "GRID_POINTS"} & set(b.__all__)


def test_output_does_not_leak():
    import srim.output as o

    assert "buffered_findall" not in o.__all__ and "SRIM_Output" not in o.__all__


def test_notebook_all():
    import srim.notebook as n

    assert n.__all__ == ["load_run", "LoadedRun"]


def test_config_is_gone():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("srim.config")


def test_export_only_metadata_key():
    import srim.export

    assert srim.export.__all__ == ["METADATA_KEY"]


@pytest.mark.parametrize("mod", ["srim.rundir", "srim.mcp.limits"])
def test_moved_modules_have_no_shim(mod):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(mod)


@pytest.mark.parametrize("mod", ["srim._export", "srim._rundir", "srim.mcp._limits"])
def test_private_modules_exist(mod):
    importlib.import_module(mod)

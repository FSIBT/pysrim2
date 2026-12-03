"""One name per thing in the results: attributes equal the ``to_dataframes`` keys, the per-ion
column is ``ion_number``, the metadata keys are ``ion_symbol`` and ``n_ions``."""

import subprocess
from pathlib import Path

import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.output import EXYZ, Results

ROOT = Path(__file__).resolve().parents[2]
SIC = str(ROOT / "test_files" / "SiC-C")
EXYZ_DIR = str(ROOT / "test_files" / "outputs-0.8" / "exyz")


@pytest.fixture
def results():
    return Results(SIC)


def test_attributes_match_dataframe_keys(results):
    for key in results.to_dataframes():
        assert getattr(results, key) is not None


def test_old_attributes_warn(results):
    with pytest.warns(Pysrim2DeprecationWarning, match="e2recoil"):
        assert results.etorecoils is results.e2recoil
    with pytest.warns(Pysrim2DeprecationWarning, match="phonon"):
        assert results.phonons is results.phonon


def test_one_mapping():
    from srim import export
    from srim.mcp import results as mres
    from srim.output._names import TABLES
    from srim.scan import batches

    assert export._TABLES is TABLES
    assert mres._TABLES is TABLES
    assert batches._TABLES is TABLES
    assert all(key == attribute for key, attribute in TABLES.items())


def test_ion_columns_and_metadata():
    exyz = EXYZ(EXYZ_DIR)
    assert "ion_number" in exyz.df.columns and "ion" not in exyz.df.columns
    assert exyz.metadata["ion_symbol"] and "ion" not in exyz.metadata
    assert "n_ions" in exyz.metadata and "num_ions" not in exyz.metadata


def test_profile_metadata(results):
    meta = results.range.metadata
    assert meta["ion_symbol"] == "C" and meta["n_ions"] == 999
    assert "ion" not in meta and "num_ions" not in meta


def test_source_has_no_num_ions():
    out = subprocess.run(
        ["/usr/bin/grep", "-rn", "--include=*.py", "num_ions", "srim", "--exclude=_deprecation.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert out.stdout == ""

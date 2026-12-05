"""One name per thing in the results: attributes equal the ``to_dataframes`` keys, the per-ion
column is ``ion_number``, the metadata keys are ``ion_symbol`` and ``n_ions``."""

from pathlib import Path

import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.output import EXYZ, Range3D, Results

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
    from srim import _export as export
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


ALIAS_DECLARATION = '    num_ions = deprecated_alias("n_ions", "num_ions")'


def test_source_has_no_num_ions():
    """``num_ions`` appears only as the exact alias declaration, in the classes that have one."""
    found = []
    declarations = {}
    for path in sorted((ROOT / "srim").rglob("*.py")):
        if path.name in ("_deprecation.py", "_renames.py"):
            continue
        name = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "num_ions" not in line:
                continue
            if line == ALIAS_DECLARATION:
                declarations[name] = declarations.get(name, 0) + 1
            else:
                found.append(f"{name}:{number}: {line.strip()}")
    assert found == []
    assert declarations == {
        "srim/output/events.py": 2,
        "srim/output/range3d.py": 1,
        "srim/output/tables.py": 6,
        "srim/scan/batches.py": 1,
    }


def test_num_ions_property_is_a_deprecated_alias():
    meta_cls = Results(SIC).range
    with pytest.warns(Pysrim2DeprecationWarning, match="num_ions"):
        assert meta_cls.num_ions == meta_cls.n_ions == 999
    exyz = EXYZ(EXYZ_DIR)
    with pytest.warns(Pysrim2DeprecationWarning, match="num_ions"):
        assert exyz.num_ions == exyz.n_ions
    r3 = Range3D(str(ROOT / "test_files" / "1"))
    with pytest.warns(Pysrim2DeprecationWarning, match="num_ions"):
        assert r3.num_ions == r3.n_ions

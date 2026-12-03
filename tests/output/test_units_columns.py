"""Parser columns are nm, keV and eV/nm. Expected values come from the raw files, read here with
plain Python and numpy, not through the parsers."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from srim._renames import rename_column, translate_frame, translate_mapping
from srim.output import EXYZ, Backscat, Collision, Range3D, Results, Sputter, Transmit

ROOT = Path(__file__).resolve().parents[2]
FILES = ROOT / "test_files"
OUT08 = FILES / "outputs-0.8"
FOLDERS = ["1", "2"]


def _floats(tokens):
    try:
        return [float(t) for t in tokens]
    except ValueError:
        return None


def raw_rows(path, n_columns, encoding="latin-1"):
    """Every line of the file whose whitespace-separated tokens are all numbers, n of them."""
    rows = []
    for line in Path(path).read_bytes().decode(encoding).splitlines():
        line = re.sub(r"-\s+(?=\d)", "-", line)
        values = _floats(line.split())
        if values is not None and len(values) == n_columns:
            rows.append(values)
    return np.array(rows)


# file -> (Results key, scale of the non-depth columns); None: not a length-based density
TABLES = {
    "IONIZ.txt": ("ioniz", 10),
    "VACANCY.txt": ("vacancy", 10),
    "NOVAC.txt": ("novac", 10),
    "E2RECOIL.txt": ("e2recoil", 10),
    "PHONON.txt": ("phonon", 10),
    "RANGE.txt": ("range", None),
}


@pytest.fixture(params=FOLDERS)
def folder(request):
    return FILES / request.param


@pytest.mark.parametrize("filename", sorted(TABLES))
def test_depth_tables_are_nm(folder, filename):
    key, scale = TABLES[filename]
    path = folder / filename
    if not path.exists():
        pytest.skip(f"{filename} not in {folder.name}")
    df = getattr(Results(str(folder)), key).df
    assert "depth_nm" in df and "depth_A" not in df
    bad = [c for c in df.columns if c.endswith("_A") or "_per_A" in c]
    assert not bad
    raw = raw_rows(path, len(df.columns))
    assert len(raw) == len(df)
    np.testing.assert_array_equal(df["depth_nm"], raw[:, 0] / 10)
    for j, column in enumerate(df.columns[1:], start=1):
        expected = raw[:, j] * scale if scale else raw[:, j]
        np.testing.assert_array_equal(df[column], expected)


def test_ioniz_names(folder):
    df = Results(str(folder)).ioniz.df
    assert list(df.columns) == [
        "depth_nm",
        "ions_eV_per_nm_per_ion",
        "recoils_eV_per_nm_per_ion",
    ]


def test_range_summary_nm(folder):
    s = Results(str(folder)).range.summary
    assert {"mean_depth_nm", "straggle_depth_nm"} <= set(s)
    text = (folder / "RANGE.txt").read_text(encoding="latin-1")
    m = re.search(r"Ion\s+Average\s+Range\s*=\s*(\S+)\s*A\s+Straggling\s*=\s*(\S+)\s*A", text)
    assert s["mean_depth_nm"] == float(m.group(1)) / 10
    assert s["straggle_depth_nm"] == float(m.group(2)) / 10
    assert not [k for k in s if k.endswith("_A")]


def test_range3d_nm():
    path = FILES / "1" / "RANGE_3D.txt"
    df = Range3D(str(FILES / "1")).df
    assert list(df.columns) == ["ion_number", "depth_nm", "y_nm", "z_nm"]
    raw = raw_rows(path, 4)
    assert len(raw) == len(df)
    for j, name in enumerate(["depth_nm", "y_nm", "z_nm"], start=1):
        np.testing.assert_array_equal(df[name], raw[:, j] / 10)
    meta = Range3D(str(FILES / "1")).metadata
    assert meta["energy_keV"] == 5000.0 and "energy_eV" not in meta


def test_exyz_nm_and_ev_per_nm():
    exyz = EXYZ(str(OUT08 / "exyz"))
    df = exyz.df
    raw = raw_rows(OUT08 / "exyz" / "EXYZ.txt", 7)
    assert len(raw) == len(df)
    np.testing.assert_array_equal(df["energy_keV"], raw[:, 1])
    for j, name in enumerate(["depth_nm", "y_nm", "z_nm"], start=2):
        np.testing.assert_array_equal(df[name], raw[:, j] / 10)
    np.testing.assert_array_equal(df["electronic_stopping_eV_per_nm"], raw[:, 5] * 10)
    np.testing.assert_array_equal(df["last_recoil_energy_eV"], raw[:, 6])
    meta = exyz.metadata
    assert meta["energy_keV"] == 50.0 and "energy_eV" not in meta
    assert meta["energy_interval_eV"] == 1000.0


EVENT_FILES = [
    (Transmit, "thin", "TRANSMIT.txt"),
    (Backscat, "thin", "BACKSCAT.txt"),
]


@pytest.mark.parametrize(("cls", "sub", "name"), EVENT_FILES)
def test_event_files_nm_keV(cls, sub, name):
    out = cls(str(OUT08 / sub))
    df = out.df
    lines = (OUT08 / sub / name).read_bytes().decode("latin-1").splitlines()
    rows = []
    for line in lines:
        if line[:1] in "TB" and line[:1].strip():
            vals = _floats(re.sub(r"-\s+(?=\d)", "-", line[1:]).split())
            rows.append(vals)
    raw = np.array(rows)
    assert len(raw) == len(df) > 0
    np.testing.assert_array_equal(df["energy_keV"], raw[:, 2] / 1000)
    for j, col in enumerate(["depth_nm", "y_nm", "z_nm"], start=3):
        np.testing.assert_array_equal(df[col], raw[:, j] / 10)
    assert "energy_eV" not in df and "depth_A" not in df
    assert "energy_keV" in out.metadata and "energy_eV" not in out.metadata


def test_sputter_columns():
    df = Sputter(str(OUT08 / "sputter")).df
    assert {"energy_keV", "depth_nm", "y_nm", "z_nm"} <= set(df.columns)
    assert not [c for c in df.columns if c.endswith("_A") or c == "energy_eV"]


def test_collision_nm():
    df = Collision(str(FILES / "SiC-C")).df
    lines = (FILES / "SiC-C" / "COLLISON.txt").read_bytes().decode("cp437").splitlines()
    ion = [ln.strip("│").split("│") for ln in lines if re.match(r"│\d{5}│", ln)]
    ion = [f for f in ion if len(f) >= 6]
    depth = np.array([float(f[2]) for f in ion])
    stopping = np.array([float(f[5]) for f in ion])
    sub = df[df["kind"] == "ion"]
    assert len(sub) == len(ion)
    np.testing.assert_array_equal(sub["depth_nm"], depth / 10)
    np.testing.assert_array_equal(sub["electronic_stopping_eV_per_nm"], stopping * 10)
    recoils = [
        ln.replace("█", " ").split()
        for ln in lines
        if re.match(r"█ \d{5}\s+\d+\s", ln)
    ]
    rec = df[df["kind"] == "recoil"]
    # the parser skips stray recoil lines of no collision (Collision.skipped_lines)
    expected = np.array([float(r[3]) / 10 for r in recoils])
    assert 0 < len(rec) <= len(recoils)
    np.testing.assert_array_equal(rec["depth_nm"].to_numpy()[:50], expected[:50])
    assert np.isin(rec["depth_nm"], expected).all()
    assert not [c for c in df.columns if c.endswith("_A") or "_per_A" in c]
    assert "recoil_energy_eV" in df


def test_no_angstrom_names_anywhere():
    results = Results(str(FILES / "SiC-C"))
    frames = results.to_dataframes()
    frames["range3d"] = Range3D(str(FILES / "1")).df
    frames["collision"] = Collision(str(FILES / "SiC-C")).df
    for name, df in frames.items():
        bad = [c for c in df.columns if c.endswith("_A") or "_per_A" in c]
        assert not bad, (name, bad)


def test_implant_summary_nm():
    from srim.analysis import implant_summary

    s = implant_summary(Range3D(str(FILES / "1")).df)
    assert {"mean_depth_nm", "straggle_depth_nm", "lateral_range_nm", "radial_range_nm"} <= set(s)
    assert not [k for k in s if k.endswith("_A")]


def test_translate_frame_idempotent():
    df = pd.DataFrame({"depth_A": [10.0], "x_per_A_per_ion": [1.0], "n_ions": [5]})
    once = translate_frame(df)
    assert list(once.columns) == ["depth_nm", "x_per_nm_per_ion", "n_ions"]
    assert once["depth_nm"][0] == 1.0 and once["x_per_nm_per_ion"][0] == 10.0
    pd.testing.assert_frame_equal(translate_frame(once), once)


@pytest.mark.parametrize(
    ("old", "new", "factor"),
    [
        ("depth_A", "depth_nm", 0.1),
        ("ions_eV_per_A_per_ion", "ions_eV_per_nm_per_ion", 10.0),
        ("vacancies_per_A_per_ion_at_50nm", "vacancies_per_nm_per_ion_at_50nm", 10.0),
        ("electronic_stopping_eV_per_A", "electronic_stopping_eV_per_nm", 10.0),
        ("mean_depth_A", "mean_depth_nm", 0.1),
        ("num_ions", "n_ions", 1.0),
        ("ion", "ion_number", 1.0),
        ("energy_eV", "energy_keV", 0.001),
    ],
)
def test_rename_column(old, new, factor):
    assert rename_column(old) == (new, factor)


@pytest.mark.parametrize(
    "new",
    ["depth_nm", "n_ions", "ion_number", "energy_keV", "recoil_energy_eV", "energy_interval_eV"],
)
def test_rename_column_leaves_new_and_eV_recoils(new):
    assert rename_column(new) is None


def test_translate_mapping():
    out = translate_mapping({"energy_eV": 5_000_000.0, "num_ions": 3, "ion": "Ni", "source": "x"})
    assert out == {"energy_keV": 5000.0, "n_ions": 3, "ion_number": "Ni", "source": "x"}

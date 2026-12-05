"""SRResults.df, .metadata and the deprecated accessors."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.output import SRResults

SRIM = Path(__file__).parents[2] / "test_files" / "SRIM"
RAW = (SRIM / "SR_OUTPUT.txt").read_bytes()

_TO_KEV = {"eV": 1e-3, "keV": 1.0, "MeV": 1e3, "GeV": 1e6}
_TO_NM = {"A": 0.1, "um": 1e3, "mm": 1e6, "m": 1e9, "cm": 1e7, "km": 1e12}


def raw_rows(raw=RAW):
    """Rows of the table, parsed here independently of the parser."""
    text = raw.decode()
    table = text.split("-----------  ---------- ---------- ----------  ----------  ----------")[1]
    rows = []
    for line in table.split("\n")[1:]:
        tok = line.split()
        if len(tok) != 10 or not re.fullmatch(r"[\d.]+", tok[0]):
            break
        rows.append(tok)
    return rows


def with_units(tmp_path, unit):
    out = RAW.replace(b"Stopping Units =  MeV/(mg/cm2) ", b"Stopping Units =  " + unit + b" ")
    assert b"Stopping Units =  MeV/(mg/cm2) " in RAW
    (tmp_path / "SR_OUTPUT.txt").write_bytes(out)
    return SRResults(str(tmp_path))


def test_columns_for_the_fixture_output_type():
    df = SRResults(SRIM).df
    assert list(df.columns) == [
        "energy_keV",
        "electronic_stopping_MeV_per_mg_cm2",
        "nuclear_stopping_MeV_per_mg_cm2",
        "projected_range_nm",
        "longitudinal_straggling_nm",
        "lateral_straggling_nm",
    ]
    assert len(df) == 159


def test_values_match_the_raw_file_with_per_row_units():
    df = SRResults(SRIM).df
    rows = raw_rows()
    assert len(rows) == len(df)
    assert {r[5] for r in rows} > {"A"} and len({r[5] for r in rows}) >= 2  # units differ per row
    energy = [float(r[0]) * _TO_KEV[r[1]] for r in rows]
    np.testing.assert_allclose(df["energy_keV"], energy, rtol=1e-12)
    for col, (v, u) in {
        "projected_range_nm": (4, 5),
        "longitudinal_straggling_nm": (6, 7),
        "lateral_straggling_nm": (8, 9),
    }.items():
        expected = [float(r[v]) * _TO_NM[r[u]] for r in rows]
        np.testing.assert_allclose(df[col], expected, rtol=1e-12)
    np.testing.assert_allclose(
        df["electronic_stopping_MeV_per_mg_cm2"], [float(r[2]) for r in rows], rtol=1e-12
    )
    assert df["energy_keV"].iloc[0] == pytest.approx(0.999999)  # eV row
    assert df["projected_range_nm"].iloc[1] == pytest.approx(2.8)  # 28 A


def test_type_1_converted_to_ev_per_nm_exactly(tmp_path):
    df = with_units(tmp_path, b"eV/Angstrom").df
    rows = raw_rows()
    assert list(df.columns)[1:3] == ["electronic_stopping_eV_per_nm", "nuclear_stopping_eV_per_nm"]
    for i, name in ((2, "electronic"), (3, "nuclear")):
        raw = np.array([float(r[i]) for r in rows])
        assert (df[f"{name}_stopping_eV_per_nm"].to_numpy() == raw * 10).all()


@pytest.mark.parametrize(
    "unit, factor",
    [(b"keV/micron", 1.0), (b"MeV/mm", 1.0)],
)
def test_types_2_and_3_to_ev_per_nm(tmp_path, unit, factor):
    df = with_units(tmp_path, unit).df
    raw = np.array([float(r[2]) for r in raw_rows()])
    np.testing.assert_allclose(df["electronic_stopping_eV_per_nm"], raw * factor)


@pytest.mark.parametrize(
    "unit, suffix, output_type",
    [
        (b"keV/(ug/cm2)", "keV_per_ug_cm2", 4),
        (b"MeV/(mg/cm2)", "MeV_per_mg_cm2", 5),
        (b"keV/(mg/cm2)", "keV_per_mg_cm2", 6),
        (b"eV/(1E15 atoms/cm2)", "eV_per_1e15_atoms_cm2", 7),
        (b"L.S.S. reduced units", "lss_reduced", 8),
    ],
)
def test_other_types_keep_their_own_unit(tmp_path, unit, suffix, output_type):
    res = with_units(tmp_path, unit)
    assert res.df.columns[1] == f"electronic_stopping_{suffix}"
    assert res.df.columns[2] == f"nuclear_stopping_{suffix}"
    assert res.metadata["output_type"] == output_type
    np.testing.assert_allclose(res.df.iloc[:, 1], [float(r[2]) for r in raw_rows()])


def test_metadata():
    md = SRResults(SRIM).metadata
    assert list(md) == [
        "ion_symbol",
        "ion_mass_amu",
        "density_g_cm3",
        "density_atoms_cm3",
        "output_type",
        "stopping_unit",
    ]
    assert md["ion_symbol"] == "Xe"
    assert md["ion_mass_amu"] == 131.293
    assert isinstance(md["density_g_cm3"], float) and md["density_g_cm3"] == 3.21
    assert md["density_atoms_cm3"] == 9.6421e22
    assert md["output_type"] == 5
    assert md["stopping_unit"] == "MeV/(mg/cm2)"
    assert all(" " not in k for k in md)


def test_max_energy_applies_to_df():
    df = SRResults(SRIM, max_energy=50.0).df
    assert 0 < len(df) < 159 and df["energy_keV"].max() <= 50.0


@pytest.mark.parametrize("name", ["data", "ion", "target", "units"])
def test_old_accessors_warn(name):
    res = SRResults(SRIM)
    with pytest.warns(Pysrim2DeprecationWarning, match=name):
        getattr(res, name)


def test_old_accessors_keep_their_values():
    res = SRResults(SRIM)
    with pytest.warns(Pysrim2DeprecationWarning):
        assert res.data.shape == (6, 159)
        assert res.units == "MeV/(mg/cm2)"
        assert res.ion == {"A1": 131.293, "Z1": 54, "name": "Xenon"}
        assert res.target["density g/cm3"] == 3.21


def test_a_caller_cannot_change_the_cached_df_or_metadata():
    results = SRResults(SRIM)
    first = results.df
    original = first.copy()
    first.iloc[:, :] = -1.0
    first["extra"] = 1
    pd.testing.assert_frame_equal(results.df, original)
    results.metadata["n_ions"] = -5
    assert results.metadata.get("n_ions") != -5


def test_large_units_in_the_table_are_converted_to_nm_and_keV(tmp_path):
    """Rows with the units the fixture does not have: GeV, and ranges in cm, m and km."""
    lines = RAW.split(b"\r\n")
    first = next(i for i, line in enumerate(lines) if line.startswith(b"999.999 eV"))
    lines[first] = b"   2.50 GeV   1.599E-01  2.126E+00    1.5 m         2.0 km        3.0 cm  "
    lines[first + 1] = b"   0.50 MeV   1.677E-01  2.230E+00    4.0 mm        5.0 um        6.0 A   "
    (tmp_path / "SR_OUTPUT.txt").write_bytes(b"\r\n".join(lines))
    df = SRResults(str(tmp_path)).df
    assert df["energy_keV"].iloc[0] == pytest.approx(2.5e6)
    assert df["projected_range_nm"].iloc[0] == pytest.approx(1.5e9)
    assert df["longitudinal_straggling_nm"].iloc[0] == pytest.approx(2.0e12)
    assert df["lateral_straggling_nm"].iloc[0] == pytest.approx(3.0e7)
    assert df["energy_keV"].iloc[1] == pytest.approx(500.0)
    assert df["projected_range_nm"].iloc[1] == pytest.approx(4.0e6)
    assert df["longitudinal_straggling_nm"].iloc[1] == pytest.approx(5.0e3)
    assert df["lateral_straggling_nm"].iloc[1] == pytest.approx(0.6)
    # the other rows are untouched
    rest = SRResults(SRIM).df.iloc[2:].reset_index(drop=True)
    pd.testing.assert_frame_equal(df.iloc[2:].reset_index(drop=True), rest)

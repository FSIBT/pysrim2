import os

import numpy as np
import pandas as pd
import pytest

from srim.output import EnergyToRecoils, Ioniz, NoVacancy, Phonons, Range, Results, Vacancy

D = "test_files"

IONIZ = ["depth_nm", "ions_eV_per_nm_per_ion", "recoils_eV_per_nm_per_ion"]
PHONON = ["depth_nm", "ions_phonons_per_nm_per_ion", "recoils_phonons_per_nm_per_ion"]
NOVAC = ["depth_nm", "replacements_per_nm_per_ion"]

# directory -> (ion, energy_keV, n_ions, target elements in column order)
CASES = {
    "1": ("Ni", 5_000.0, None, ["Ni"]),
    "comma": ("Ni", 5_000.0, None, ["Ni"]),
    "SiC-C": ("C", 4_500.0, 999, ["C", "Si"]),
}


def columns(directory):
    els = CASES[directory][3]
    return {
        Ioniz: IONIZ,
        Vacancy: ["depth_nm", "knock_ons_per_nm_per_ion"]
        + [f"vacancies_{e}_per_nm_per_ion" for e in els],
        NoVacancy: NOVAC,
        EnergyToRecoils: ["depth_nm", "ions_eV_per_nm_per_ion"]
        + [f"absorbed_{e}_eV_per_nm_per_ion" for e in els],
        Phonons: PHONON,
        Range: ["depth_nm", "ions_atoms_per_cm3_per_atoms_per_cm2"]
        + [f"{e}_atoms_per_cm3_per_atoms_per_cm2" for e in els],
    }


@pytest.mark.parametrize("directory", list(CASES))
@pytest.mark.parametrize("cls", [Ioniz, Vacancy, NoVacancy, EnergyToRecoils, Phonons, Range])
def test_df_shape_and_columns(directory, cls):
    obj = cls(os.path.join(D, directory))
    df = obj.df
    assert isinstance(df, pd.DataFrame)
    assert df.shape[0] == 100
    assert list(df.columns) == columns(directory)[cls]
    np.testing.assert_array_equal(df["depth_nm"].to_numpy(), obj.depth / 10)


@pytest.mark.parametrize("directory", list(CASES))
def test_df_values_equal_properties(directory):
    p = os.path.join(D, directory)
    i, v, n, e, ph, r = (
        Ioniz(p),
        Vacancy(p),
        NoVacancy(p),
        EnergyToRecoils(p),
        Phonons(p),
        Range(p),
    )
    np.testing.assert_array_equal(i.df.iloc[:, 1].to_numpy(), i.ions * 10)
    np.testing.assert_array_equal(i.df.iloc[:, 2].to_numpy(), i.recoils * 10)
    np.testing.assert_array_equal(v.df.iloc[:, 1].to_numpy(), v.knock_ons * 10)
    np.testing.assert_array_equal(v.df.iloc[:, 2:].to_numpy(), v.vacancies * 10)
    np.testing.assert_array_equal(n.df.iloc[:, 1].to_numpy(), n.number * 10)
    np.testing.assert_array_equal(e.df.iloc[:, 1].to_numpy(), e.ions * 10)
    np.testing.assert_array_equal(e.df.iloc[:, 2:].to_numpy(), e.absorbed * 10)
    np.testing.assert_array_equal(ph.df.iloc[:, 1].to_numpy(), ph.ions * 10)
    np.testing.assert_array_equal(ph.df.iloc[:, 2].to_numpy(), ph.recoils * 10)
    np.testing.assert_array_equal(r.df.iloc[:, 1].to_numpy(), r.ions)
    np.testing.assert_array_equal(r.df.iloc[:, 2:].to_numpy(), r.elements)


@pytest.mark.parametrize("cls", [Ioniz, Vacancy, NoVacancy, EnergyToRecoils, Phonons, Range])
def test_comma_equals_dot(cls):
    pd.testing.assert_frame_equal(cls(os.path.join(D, "comma")).df, cls(os.path.join(D, "1")).df)


@pytest.mark.parametrize("directory", list(CASES))
def test_metadata(directory):
    ion, energy, n_ions, _ = CASES[directory]
    obj = Ioniz(os.path.join(D, directory))
    md = obj.metadata
    assert set(md) - {"ions_calculated"} == {"ion_symbol", "energy_keV", "n_ions", "source"}
    assert md["ion_symbol"] == ion
    assert md["energy_keV"] == pytest.approx(energy)
    assert md["n_ions"] == obj.n_ions
    if n_ions is not None:
        assert md["n_ions"] == n_ions
    assert md["source"] == os.path.join(D, directory, "IONIZ.txt")


def test_repeated_element_names_are_unique():
    # test_files/3 has Si in two layers
    df = Vacancy(os.path.join(D, "3")).df
    assert list(df.columns) == [
        "depth_nm",
        "knock_ons_per_nm_per_ion",
        "vacancies_W_per_nm_per_ion",
        "vacancies_Si_per_nm_per_ion",
        "vacancies_O_per_nm_per_ion",
        "vacancies_Si_2_per_nm_per_ion",
    ]


@pytest.mark.filterwarnings("ignore:.*stray recoil")
@pytest.mark.parametrize("directory", list(CASES))
def test_results_to_dataframes(directory):
    dfs = Results(os.path.join(D, directory)).to_dataframes()
    expected = ["ioniz", "vacancy", "novac", "e2recoil", "phonon", "range"]
    if os.path.exists(os.path.join(D, directory, "RANGE_3D.txt")):
        expected.append("range3d")
    # collision is opt-in: never part of the default selection
    assert list(dfs) == expected
    assert all(isinstance(x, pd.DataFrame) for x in dfs.values())


def test_results_to_dataframes_omits_missing_novac():
    res = Results(os.path.join(D, "1"))
    res.novac = None
    assert "novac" not in res.to_dataframes()


def test_unreadable_element_header_warns_and_falls_back_to_numbers(tmp_path):
    with open(os.path.join(D, "SiC-C", "VACANCY.txt"), "rb") as f:
        data = f.read()
    header = b"   DEPTH          C            C           Si       "
    assert header in data
    (tmp_path / "VACANCY.txt").write_bytes(data.replace(header, b"   DEPTH" + b" " * 43))
    with pytest.warns(UserWarning, match="element names"):
        df = Vacancy(str(tmp_path)).df
    assert list(df.columns) == [
        "depth_nm",
        "knock_ons_per_nm_per_ion",
        "vacancies_1_per_nm_per_ion",
        "vacancies_2_per_nm_per_ion",
    ]


def test_kinchin_pease_header_without_symbols_uses_the_single_target_element(tmp_path):
    with open(os.path.join(D, "1", "VACANCY.txt"), "rb") as f:
        data = f.read()
    header = b"   DEPTH         Ni           Ni       "
    assert header in data
    kp = data.replace(header, b"   DEPTH         by            by     ")
    (tmp_path / "VACANCY.txt").write_bytes(kp)
    df = Vacancy(str(tmp_path)).df
    assert list(df.columns) == [
        "depth_nm",
        "knock_ons_per_nm_per_ion",
        "vacancies_Ni_per_nm_per_ion",
    ]


def test_kinchin_pease_multi_element_target_keeps_numbered_columns():
    # test_files/4: Ti/Si/C target, header without symbols, one vacancy column
    df = Vacancy(os.path.join(D, "4")).df
    assert "vacancies_1_per_nm_per_ion" in df.columns


# SRIM writes the ions of a calculation as an effective number ("Total Ions calculated")
@pytest.mark.parametrize(
    "folder, n_ions, calculated",
    [
        ("1", 1000, 1000.0),
        ("SiC-C", 999, 999.40),
        ("outputs-0.8/thin", 60, 59.93),  # run with 60 ions
        ("outputs-0.8/exyz", 10, 9.52),  # run with 10 ions
    ],
)
def test_n_ions_is_rounded_and_raw_value_kept(folder, n_ions, calculated):
    range_ = Range(os.path.join(D, folder))
    assert range_.n_ions == n_ions
    assert range_.metadata["n_ions"] == n_ions
    assert range_.metadata["ions_calculated"] == pytest.approx(calculated)

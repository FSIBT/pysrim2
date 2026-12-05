"""The legacy names that ``srim._renames`` translates are pinned, so a future ``*_A`` name that is
not a length (an ampere, say) cannot be renamed by the pattern rules without this test failing."""

import pandas as pd
import pytest

from srim._renames import COLUMN_RENAMES, rename_builtin, rename_column

#: every exact legacy name and what it becomes (name, factor)
EXACT = {
    "depth_A": ("depth_nm", 0.1),
    "y_A": ("y_nm", 0.1),
    "z_A": ("z_nm", 0.1),
    "ions_eV_per_A_per_ion": ("ions_eV_per_nm_per_ion", 10.0),
    "recoils_eV_per_A_per_ion": ("recoils_eV_per_nm_per_ion", 10.0),
    "knock_ons_per_A_per_ion": ("knock_ons_per_nm_per_ion", 10.0),
    "replacements_per_A_per_ion": ("replacements_per_nm_per_ion", 10.0),
    "ions_phonons_per_A_per_ion": ("ions_phonons_per_nm_per_ion", 10.0),
    "recoils_phonons_per_A_per_ion": ("recoils_phonons_per_nm_per_ion", 10.0),
    "electronic_stopping_eV_per_A": ("electronic_stopping_eV_per_nm", 10.0),
    "mean_depth_A": ("mean_depth_nm", 0.1),
    "straggle_depth_A": ("straggle_depth_nm", 0.1),
    "lateral_range_A": ("lateral_range_nm", 0.1),
    "lateral_straggle_A": ("lateral_straggle_nm", 0.1),
    "radial_range_A": ("radial_range_nm", 0.1),
    "radial_straggle_A": ("radial_straggle_nm", 0.1),
    "num_ions": ("n_ions", 1.0),
    "ion": ("ion_number", 1.0),
    "energy_eV": ("energy_keV", 0.001),
}


def test_the_exact_legacy_names_are_pinned():
    assert COLUMN_RENAMES == EXACT


def test_every_name_ending_in_A_in_the_table_is_a_length():
    for old, (new, factor) in EXACT.items():
        if old.endswith("_A") and not old.endswith("_per_A"):
            assert new == old[:-2] + "_nm" and factor == 0.1


#: the 0.14 scan columns written by the built-in extractors that the pattern rules translate
BUILTIN_PATTERNS = {
    "peak_vacancy_depth_A": ("peak_vacancy_depth_nm", 0.1),
    "vacancies_per_A_per_ion_at_50nm": ("vacancies_per_nm_per_ion_at_50nm", 10.0),
    "knock_ons_per_A_per_ion_at_12.5nm": ("knock_ons_per_nm_per_ion_at_12.5nm", 10.0),
}


@pytest.mark.parametrize(("old", "expected"), BUILTIN_PATTERNS.items())
def test_the_builtin_extractor_names_are_translated(old, expected):
    assert rename_builtin(old) == expected == rename_column(old)


def test_the_columns_of_the_0_14_scan_fixture_that_are_translated_are_pinned():
    old = pd.read_csv("test_files/scan-0.14/result/scan.csv")
    translated = {}
    for column in old.columns:
        found = rename_column(column)
        if found is not None:
            translated[column] = found
    assert set(translated) == {
        "mean_depth_A",
        "straggle_depth_A",
        "lateral_range_A",
        "lateral_straggle_A",
        "radial_range_A",
        "radial_straggle_A",
        "peak_vacancy_depth_A",
        "vacancies_per_A_per_ion_at_50nm",
        "knock_ons_per_A_per_ion_at_50nm",
        "vacancies_per_A_per_ion_at_50nm_err",
        "knock_ons_per_A_per_ion_at_50nm_err",
    }


def test_a_user_name_that_ends_in_a_unit_is_not_a_builtin_name():
    # the pattern rules translate these in a folder written before 0.15 (rename_column), but a
    # new definition may use them, because rename_builtin only knows the built-in names
    for name in ("my_depth_A", "current_A", "heat_per_A", "dose_A_per_cm2"):
        assert rename_builtin(name) is None

"""Translate old (0.14 and earlier) column and metadata names to the 0.15 names and units.

The parsers build the new names directly; this module is only for data written before 0.15
and for refusal messages. Lengths are nm, ion energies keV and stopping eV/nm.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

#: old exact name -> (new name, factor to multiply an old value by)
COLUMN_RENAMES: dict[str, tuple[str, float]] = {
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

_PER_A_PER_ION = re.compile(r"_per_A_per_ion(?![A-Za-z])")
_EV_PER_A = re.compile(r"eV_per_A(?![A-Za-z])")


def rename_column(old: str) -> tuple[str, float] | None:
    """The new name and the factor for an old column name, or ``None`` if it is not an old name.

    Exact names first, then the patterns: ``*_per_A_per_ion`` (x10), ``*eV_per_A*`` (x10),
    ``*_per_A`` (x10) and ``*_A`` (x0.1). Names that are already new give ``None``.
    """
    if old in COLUMN_RENAMES:
        return COLUMN_RENAMES[old]
    if _PER_A_PER_ION.search(old):
        return _PER_A_PER_ION.sub("_per_nm_per_ion", old), 10.0
    if _EV_PER_A.search(old):
        return _EV_PER_A.sub("eV_per_nm", old), 10.0
    if old.endswith("_per_A"):
        return old[: -len("_per_A")] + "_per_nm", 10.0
    if old.endswith("_A"):
        return old[: -len("_A")] + "_nm", 0.1
    return None


def _scale(value, factor: float):
    """``value * factor`` computed as a division for factors below 1, so ``x / 10`` is exact"""
    if factor == 1.0:
        return value
    if factor < 1.0:
        return value / round(1 / factor)
    return value * factor


def translate_frame(df):
    """A copy of ``df`` with every known old column renamed and scaled; new names pass through."""
    out = df.copy()
    names = {}
    for column in df.columns:
        found = rename_column(column) if isinstance(column, str) else None
        if found is None:
            continue
        new, factor = found
        if factor != 1.0:
            out[column] = _scale(df[column], factor)
        names[column] = new
    return out.rename(columns=names)


def translate_mapping(d: Mapping) -> dict:
    """The same for a metadata or units mapping: keys renamed, numeric values scaled."""
    out = {}
    for key, value in d.items():
        found = rename_column(key) if isinstance(key, str) else None
        if found is None:
            out[key] = value
            continue
        new, factor = found
        numeric = isinstance(value, int | float) and not isinstance(value, bool)
        out[new] = _scale(value, factor) if numeric else value
    return out

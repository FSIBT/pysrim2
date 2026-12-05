"""The user's own materials: ``<data dir>/app/materials.json``.

The file is ``{"version": 1, "materials": [...]}`` (the old bare list reads too); unknown keys and
a higher version are kept on save.

Each entry is a material with a name, a density in g/cm³, a phase and its elements (as
:func:`srim.app.model.new_element` makes them, isotopes included). A file that is missing,
not JSON or without a list reads as no materials, and an entry that is not a mapping, has no
name or density, or has a bad element is skipped; the rest still load. Writes go through
the atomic writer of :mod:`srim.app.settings`. A save or delete that would rewrite a file that
does not load in full first copies it to ``materials.json.bak``. Nothing here imports Qt.
"""

import math
import numbers
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from srim.app.model import new_element
from srim.app.settings import read_envelope, write_envelope
from srim.paths import data_dir

_ELEMENT_NUMBERS = ("stoich", "displacement_eV", "lattice_eV", "surface_eV")


@dataclass
class UserMaterial:
    name: str
    density_g_cm3: float
    phase: int
    elements: list[dict]


def materials_path() -> Path:
    return data_dir() / "app" / "materials.json"


def _real(value: Any) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool) and math.isfinite(value)


def _element(raw: Any) -> dict | None:
    if not isinstance(raw, dict):
        return None
    symbol = raw.get("symbol")
    if not isinstance(symbol, str) or not symbol:
        return None
    mass = raw.get("mass_amu")
    if mass is not None and not _real(mass):
        return None
    element = new_element(symbol, None if mass is None else float(mass))
    for key in _ELEMENT_NUMBERS:
        if key in raw:
            if not _real(raw[key]):
                return None
            element[key] = float(raw[key])
    return element


def _material(raw: Any) -> UserMaterial | None:
    """The material of one entry, or None when the entry is broken."""
    if not isinstance(raw, dict):
        return None
    name = raw.get("name")
    density = raw.get("density_g_cm3")
    phase = raw.get("phase", 0)
    elements_raw = raw.get("elements")
    if not isinstance(name, str) or not name:
        return None
    if not _real(density) or density <= 0:
        return None
    if isinstance(phase, bool) or not isinstance(phase, int) or phase not in (0, 1):
        return None
    if not isinstance(elements_raw, list) or not elements_raw:
        return None
    elements = [_element(item) for item in elements_raw]
    if any(element is None for element in elements):
        return None
    return UserMaterial(name, float(density), phase, elements)


def _to_json(material: UserMaterial) -> dict:
    return {
        "name": material.name,
        "density_g_cm3": material.density_g_cm3,
        "phase": material.phase,
        "elements": material.elements,
    }


def _loads_in_full(path: Path) -> bool:
    """True when the file is a list whose every entry is a material (an empty list too)."""
    _, _, data = read_envelope(path, "materials", strict=True)
    return data is not None and all(_material(raw) is not None for raw in data)


def _keep_damaged_copy(path: Path) -> None:
    """Copy a materials file that does not load in full to ``materials.json.bak``.

    Called before the file is rewritten: the rewrite keeps only what loads, so a broken file or
    entry would otherwise be lost. A missing or intact file gets no copy.
    """
    if path.exists() and not _loads_in_full(path):
        shutil.copyfile(path, path.with_name(path.name + ".bak"))


def load_user_materials(path: Path | None = None, *, strict: bool = False) -> list[UserMaterial]:
    """The saved materials in file order; a broken file or entry gives none or is skipped.

    With ``strict`` a file that cannot be read (other than a missing one) raises
    :class:`OSError` instead; saving uses it.
    """
    path = path or materials_path()
    _, _, data = read_envelope(path, "materials", strict=strict)
    if data is None:
        return []
    return [m for m in (_material(raw) for raw in data) if m is not None]


def _merge_elements(new: list[dict], old: Any) -> list[dict]:
    """``new`` elements with the unknown keys of the old raw elements.

    An element takes the extras of the first unused old element with the same symbol and the
    same known values (so a material that lists one element twice keeps each entry's extras
    when one is removed or reordered); failing that, of the old element at the same position
    when that has the same symbol and is unused."""
    if not isinstance(old, list):
        return new
    used: set[int] = set()

    def known(raw: dict) -> dict:
        return {k: v for k, v in raw.items() if k in new_known}

    def same_symbol(i: int, element: dict) -> bool:
        return isinstance(old[i], dict) and old[i].get("symbol") == element.get("symbol")

    new_known = {key for element in new for key in element}
    out = []
    for position, element in enumerate(new):
        match = next(
            (
                i
                for i in range(len(old))
                if i not in used
                and same_symbol(i, element)
                and known(old[i]) == known(element)
            ),
            None,
        )
        if match is None and position < len(old) and position not in used:
            if same_symbol(position, element):
                match = position
        if match is not None:
            used.add(match)
            raw = old[match]
            element = {**{k: v for k, v in raw.items() if k not in element}, **element}
        out.append(element)
    return out


def _write(path: Path, materials: list[UserMaterial]) -> None:
    """Write ``materials``, keeping the file's version, unknown top-level keys, the unknown keys
    of each entry (matched by name) and of each element (by position and symbol). In a file
    newer than version 1, entries that do not validate are carried through untouched."""
    version, extras, raw = read_envelope(path, "materials", strict=True)
    old = {
        r["name"]: r for r in raw or [] if isinstance(r, dict) and isinstance(r.get("name"), str)
    }
    items = []
    for material in materials:
        entry = _to_json(material)
        previous = old.get(material.name, {})
        kept = {k: v for k, v in previous.items() if k not in entry}
        entry["elements"] = _merge_elements(entry["elements"], previous.get("elements"))
        items.append({**kept, **entry})
    if version > 1:
        items.extend(r for r in raw or [] if _material(r) is None)
    write_envelope(path, "materials", version, extras, items, ".materials-")


def save_user_material(material: UserMaterial, path: Path | None = None) -> None:
    """Save ``material``, replacing the one of the same name (in its place) or adding it last.

    Raises ValueError for a material that the file would not load (no name, a density that
    is not positive, or no elements).
    """
    if _material(_to_json(material)) is None:
        raise ValueError("a material needs a name, a positive density and at least one element")
    path = path or materials_path()
    out: list[UserMaterial] = []
    placed = False
    for existing in load_user_materials(path, strict=True):
        if existing.name == material.name:
            if not placed:
                out.append(material)
                placed = True
        else:
            out.append(existing)
    if not placed:
        out.append(material)
    _keep_damaged_copy(path)
    _write(path, out)


def delete_user_material(name: str, path: Path | None = None) -> None:
    """Remove the material called ``name``; nothing is written when there is none."""
    path = path or materials_path()
    current = load_user_materials(path, strict=True)
    kept = [m for m in current if m.name != name]
    if len(kept) != len(current):
        _keep_damaged_copy(path)
        _write(path, kept)

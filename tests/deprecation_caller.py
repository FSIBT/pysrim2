"""A caller outside the ``srim`` package, for ``test_deprecation_callers.py``.

Every public function makes exactly one call that must warn, on a line that ends in ``# CALL``.
The test checks that the warning is blamed on that line of this file: a ``stacklevel`` that is
too high would blame the frame that called this module, one that is too low a frame in ``srim``.
"""

# ruff: noqa: B015, B018

from pathlib import Path

from srim import Layer, SRSettings, TRIMSettings
from srim.beam.shapes import Histogram
from srim.core.material import Material
from srim.output import Results
from srim.scan.batches import BatchInfo, MergedResults

ROOT = Path(__file__).resolve().parents[1]
SIC = str(ROOT / "test_files" / "SiC-C")
OLD_KEYS = {"Si": {"stoich": 1, "E_d": 20, "lattice": 1, "surface": 4}}


def _entry():
    return next(iter(Material({"Si": {"stoich": 1}}, 2.3).elements.values()))


def _merged():
    return MergedResults._from_batches([Results(SIC)], [BatchInfo(0, 1, 10)])


def material_old_keys():
    Material(OLD_KEYS, 2.3)  # CALL


def entry_getitem():
    entry = _entry()
    entry["E_d"]  # CALL


def entry_setitem():
    entry = _entry()
    entry["E_d"] = 30  # CALL


def entry_get():
    entry = _entry()
    entry.get("E_d")  # CALL


def entry_in():
    entry = _entry()
    "E_d" in entry  # CALL


def entry_update():
    entry = _entry()
    entry.update({"E_d": 30})  # CALL


def entry_ior():
    entry = _entry()
    entry |= {"E_d": 30}  # CALL


def trim_settings_angle_ions():
    TRIMSettings(angle_ions=7)  # CALL


def sr_settings_energy_min():
    SRSettings(energy_min=1000)  # CALL


def layer_width_keyword():
    Layer({"Si": {"stoich": 1}}, 2.3, width=1000)  # CALL


def layer_positional_width():
    Layer({"Si": {"stoich": 1}}, 2.3, 1000)  # CALL


def layer_width_get():
    layer = Layer({"Si": {"stoich": 1}}, 2.3, thickness_nm=100)
    layer.width  # CALL


def layer_width_set():
    layer = Layer({"Si": {"stoich": 1}}, 2.3, thickness_nm=100)
    layer.width = 500  # CALL


def layer_old_element_keys():
    Layer(OLD_KEYS, 2.3, thickness_nm=100)  # CALL


def histogram_from_centres_range():
    Histogram.from_centres([1, 2, 3], [1, 1, 1], range=(1, 3))  # CALL


def histogram_from_file_range(path):
    Histogram.from_file(path, range=(1, 3))  # CALL


def merged_etorecoils():
    merged = _merged()
    merged.etorecoils  # CALL


def merged_phonons():
    merged = _merged()
    merged.phonons  # CALL


CALLS = {
    name: function
    for name, function in dict(globals()).items()
    if callable(function) and function.__module__ == __name__ and not name.startswith("_")
}

"""Every Pysrim2DeprecationWarning is attributed to the user's calling frame.

Python shows a DeprecationWarning by default only when it is attributed to user code, so a
warning blamed on a frame inside ``srim`` is invisible. Each case below is a call that must warn;
the case runs in this file, so the warning's ``filename`` must be this file.
"""

import warnings
from pathlib import Path

import pytest
import yaml

import deprecation_caller as caller
import srim
from srim import SR, TRIM, Ion, Layer, SRSettings, TRIMSettings
from srim._deprecation import Pysrim2DeprecationWarning
from srim.beam.shapes import (
    Fixed,
    Function,
    Gaussian,
    Histogram,
    LogNormal,
    Triangular,
    Uniform,
    shape_from_dict,
)
from srim.core.material import Material
from srim.output import Results, SRResults
from srim.spec import RunSpec

ROOT = Path(__file__).resolve().parents[1]
SIC = str(ROOT / "test_files" / "SiC-C")
SRIM_DIR = ROOT / "test_files" / "SRIM"

OLD_KEYS = {"Si": {"stoich": 1, "E_d": 20, "lattice": 1, "surface": 4}}
LIST_FORM = {"Si": [1.0, 20.0]}


def _identity(x):
    return x


def _layer():
    return Layer({"Si": {"stoich": 1}}, 2.3, thickness_nm=100)


def _write_hist(tmp_path):
    path = tmp_path / "h.txt"
    path.write_text("1 5\n2 6\n3 7\n")
    return path


def _run_yaml(tmp_path):
    path = tmp_path / "run.yaml"
    document = {
        "version": 1,
        "spec": {
            "ion": {
                "symbol": "B",
                "energy_keV": {"uniform": {"low": 1, "high": 2, "range": [1, 2]}},
            },
            "target": [
                {
                    "name": "Si",
                    "thickness_nm": 100.0,
                    "density_g_cm3": 2.33,
                    "elements": [{"symbol": "Si", "stoich": 1.0}],
                }
            ],
        },
    }
    path.write_text(yaml.safe_dump(document))
    return path


def _element_entry():
    return next(iter(Material({"Si": {"stoich": 1}}, 2.3).elements.values()))


def _entry_update():
    _element_entry().update({"E_d": 30})


def _entry_ior():
    entry = _element_entry()
    entry |= {"E_d": 30}


def _layer_width_set():
    layer = _layer()
    layer.width = 500


CASES = {
    "ion energy=": lambda tp: Ion("He", energy=2e6),
    "ion mass=": lambda tp: Ion("He", energy_keV=2000, mass=4.0),
    "ion positional mass": lambda tp: Ion("He", 2000, 4.0),
    "ion .energy": lambda tp: Ion("He", energy_keV=2000).energy,
    "layer width=": lambda tp: Layer({"Si": {"stoich": 1}}, 2.3, width=1000),
    "layer positional width": lambda tp: Layer({"Si": {"stoich": 1}}, 2.3, 1000),
    "layer positional phase": lambda tp: Layer({"Si": {"stoich": 1}}, 2.3, 100, 0),
    "layer .width get": lambda tp: _layer().width,
    "layer .width set": lambda tp: _layer_width_set(),
    "layer old element keys": lambda tp: Layer(OLD_KEYS, 2.3, thickness_nm=100),
    "layer list form": lambda tp: Layer(LIST_FORM, 2.3, thickness_nm=100),
    "layer from_formula positional": lambda tp: Layer.from_formula("SiC", 3.2, 100, 0),
    "material old keys": lambda tp: Material(OLD_KEYS, 2.3),
    "material list form": lambda tp: Material(LIST_FORM, 2.3),
    "entry getitem": lambda tp: _element_entry()["E_d"],
    "entry setitem": lambda tp: _element_entry().__setitem__("E_d", 30),
    "entry get": lambda tp: _element_entry().get("E_d"),
    "entry in": lambda tp: "E_d" in _element_entry(),
    "entry update": lambda tp: _entry_update(),
    "entry |=": lambda tp: _entry_ior(),
    "TRIM angle_ions": lambda tp: TRIM(_layer(), Ion("He", energy_keV=2000), angle_ions=7),
    "TRIMSettings angle_ions": lambda tp: TRIMSettings(angle_ions=7),
    "SR energy_min": lambda tp: SR(_layer(), Ion("He", energy_keV=2000), energy_min=1000),
    "SRSettings energy_min": lambda tp: SRSettings(energy_min=1000),
    "Fixed range=": lambda tp: Fixed(5, range=(1, 9)),
    "Gaussian range=": lambda tp: Gaussian(5, 1, range=(1, 9)),
    "Uniform range=": lambda tp: Uniform(1, 2, range=(1, 2)),
    "Triangular range=": lambda tp: Triangular(1, 2, 3, range=(1, 3)),
    "LogNormal range=": lambda tp: LogNormal(1, 0.5, range=(0.1, 9)),
    "Histogram range=": lambda tp: Histogram([1, 2, 3], [1, 1], range=(1, 3)),
    "Function range=": lambda tp: Function(_identity, range=(0, 1)),
    "Histogram.from_centres range=": lambda tp: Histogram.from_centres(
        [1, 2, 3], [1, 1, 1], range=(1, 3)
    ),
    "Histogram.from_file range=": lambda tp: Histogram.from_file(_write_hist(tp), range=(1, 3)),
    "Shape.range": lambda tp: Gaussian(5, 1, bounds=(1, 9)).range,
    "Shape.mean()": lambda tp: Uniform(1, 2).mean(),
    "shape_from_dict range": lambda tp: shape_from_dict(
        {"uniform": {"low": 1, "high": 2, "range": [1, 2]}}
    ),
    "RunSpec.from_yaml range": lambda tp: RunSpec.from_yaml(_run_yaml(tp)),
    "Results.etorecoils": lambda tp: Results(SIC).etorecoils,
    "Results.phonons": lambda tp: Results(SIC).phonons,
    "Results.num_ions": lambda tp: Results(SIC).ioniz.num_ions,
    "SRResults.data": lambda tp: SRResults(str(SRIM_DIR)).data,
    "SRResults.units": lambda tp: SRResults(str(SRIM_DIR)).units,
    "SRResults.ion": lambda tp: SRResults(str(SRIM_DIR)).ion,
    "SRResults.target": lambda tp: SRResults(str(SRIM_DIR)).target,
}


@pytest.mark.parametrize("name", list(CASES))
def test_warning_points_at_the_caller(name, tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        CASES[name](tmp_path)
    ours = [w for w in caught if issubclass(w.category, Pysrim2DeprecationWarning)]
    assert ours, f"{name} did not warn"
    for w in ours:
        assert w.filename == __file__, f"{name}: {w.message} blamed on {w.filename}:{w.lineno}"


def test_exported():
    assert srim.Pysrim2DeprecationWarning is Pysrim2DeprecationWarning


def _call_lines():
    """function name -> line of its ``# CALL`` in the out-of-package caller module"""
    import ast

    path = Path(caller.__file__)
    text = path.read_text()
    lines = text.splitlines()
    found = {}
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            span = range(node.lineno, node.end_lineno + 1)
            marked = [n for n in span if lines[n - 1].endswith("# CALL")]
            assert len(marked) == 1, node.name
            found[node.name] = marked[0]
    return found


CALL_LINES = _call_lines()


@pytest.mark.parametrize("name", sorted(caller.CALLS))
def test_warning_is_blamed_on_the_line_of_an_out_of_package_caller(name, tmp_path):
    function = caller.CALLS[name]
    args = (_write_hist(tmp_path),) if name == "histogram_from_file_range" else ()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        function(*args)
    ours = [w for w in caught if issubclass(w.category, Pysrim2DeprecationWarning)]
    assert ours, f"{name} did not warn"
    for w in ours:
        assert (w.filename, w.lineno) == (caller.__file__, CALL_LINES[name]), (
            f"{name}: {w.message} blamed on {w.filename}:{w.lineno}"
        )


def test_the_caller_module_covers_every_case():
    assert set(CALL_LINES) == set(caller.CALLS)

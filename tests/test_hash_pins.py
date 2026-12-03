"""Pinned digests: a change to ``spec_hash`` or ``cache_key`` invalidates every cache and
every scan folder, so these literals must not change."""

import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.scan.cache import cache_key
from srim.scan.spec import spec_hash
from srim.spec import RunSpec


def boron(energy=20.0):
    return {
        "version": 1,
        "ion": {"symbol": "B", "energy_keV": energy, "angle_deg": 7.0},
        "number_ions": 100,
        "calculation": 1,
        "seed": 12345,
        "settings": {"description": "pysrim run", "ranges": 1},
        "target": [
            {
                "name": "Au",
                "thickness_nm": 100.0,
                "density_g_cm3": 19.3,
                "phase": 0,
                "elements": [
                    {
                        "symbol": "Au",
                        "stoich": 1.0,
                        "displacement_eV": 25.0,
                        "lattice_eV": 0.0,
                        "surface_eV": 3.0,
                    }
                ],
            },
            {
                "name": "Si",
                "thickness_nm": 1000.0,
                "density_g_cm3": 2.33,
                "phase": 0,
                "elements": [
                    {
                        "symbol": "Si",
                        "stoich": 1.0,
                        "displacement_eV": 25.0,
                        "lattice_eV": 0.0,
                        "surface_eV": 3.0,
                    }
                ],
            },
        ],
    }


GAUSSIAN = {"gaussian": {"mean": 20, "sigma": 1, "bounds": [15, 25]}}
HISTOGRAM = {"histogram": {"edges": [10, 15, 20, 25], "counts": [1, 3, 2], "bounds": [10, 25]}}


def _old(shape):
    """The 0.14 spelling: ``range`` for ``bounds``."""
    ((kind, params),) = shape.items()
    return {kind: {("range" if k == "bounds" else k): v for k, v in params.items()}}


def pins(energy, spelling="bounds"):
    if spelling == "range":
        with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
            spec = RunSpec.from_dict(boron(_old(energy)))
    else:
        spec = RunSpec.from_dict(boron(energy))
    return spec_hash(spec), cache_key(spec, 1)


def test_boron_pins():
    assert pins(20.0) == (
        "85efaf63493927294c2e6a17622bfa412e4f024b47b8589b3363708026537145",
        "1b78def3f5e3994efb49228aa490fab3114f40c9974b18916a65d0a121fbc1c8",
    )


@pytest.mark.parametrize("spelling", ["bounds", "range"])
def test_gaussian_pins(spelling):
    assert pins(GAUSSIAN, spelling) == (
        "388a2d2d5d11494fe4d0005ee69d1dff4a79420e1c8416de4fee919badaaad74",
        "230b2c2b19f40eec64c860f119c2db0ab0d245ae1510d3f6e96e27d8e79ebe8f",
    )


@pytest.mark.parametrize("spelling", ["bounds", "range"])
def test_histogram_pins(spelling):
    assert pins(HISTOGRAM, spelling) == (
        "4acab1f5f9249b7e13d4a859e5c72c4b453d8651c399632f86e0241ddce76f36",
        "a1c76ce4d3b1ad70c32b30d2fa89481919e20490235158ad61248599c650e8a7",
    )

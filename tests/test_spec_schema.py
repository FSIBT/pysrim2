"""run.yaml schema versioning: parsing, required version, stamping."""

from copy import deepcopy

import pytest
import yaml

from srim.scan.spec import spec_hash
from srim.spec import (
    SCHEMA,
    RunSpec,
    SpecError,
    parse_schema,
    required_schema,
    schema_text,
)

PLAIN = {
    "version": 1,
    "ion": {"symbol": "B", "energy_keV": 20.0, "angle_deg": 7.0},
    "number_ions": 10,
    "calculation": 1,
    "seed": 5,
    "settings": {"description": "t", "ranges": 1},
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
        }
    ],
}


def plain():
    return deepcopy(PLAIN)


def with_ion(**kw):
    d = plain()
    d["ion"].update(kw)
    return d


def test_schema_constant():
    assert SCHEMA == (1, 1)


@pytest.mark.parametrize("value, want", [(1, (1, 0)), ("1", (1, 0)), ("1.1", (1, 1))])
def test_parse_ok(value, want):
    assert parse_schema(value) == want


def test_parse_float_asks_for_quotes():
    with pytest.raises(SpecError, match="quote it"):
        parse_schema(1.1)


@pytest.mark.parametrize("value", ["x", True, "1.-1"])
def test_parse_bad(value):
    with pytest.raises(SpecError, match="version"):
        parse_schema(value)


def test_parse_newer_minor():
    with pytest.raises(SpecError) as info:
        parse_schema("1.2")
    for text in ("needs schema 1.2", "reads up to 1.1", "upgrade pysrim2"):
        assert text in str(info.value)


def test_parse_newer_major():
    with pytest.raises(SpecError, match="needs schema 2.0"):
        parse_schema(2)


def test_required_plain():
    assert required_schema(plain()) == (1, 0)


@pytest.mark.parametrize(
    "spec",
    [
        with_ion(azimuth_deg=5.0),
        with_ion(position={"y_nm": 1.0}),
        {**plain(), "beam": {"x": 1}},
        with_ion(energy_keV={"gaussian": {"mean": 20.0, "sigma": 1.0}}),
    ],
)
def test_required_11(spec):
    assert required_schema(spec) == (1, 1)


def test_required_scan():
    assert required_schema(plain(), scan=True) == (1, 1)


def test_schema_text():
    assert schema_text((1, 0)) == 1
    assert schema_text((1, 1)) == "1.1"


def test_plain_written_as_1(tmp_path):
    path = tmp_path / "run.yaml"
    RunSpec.from_dict(plain()).to_yaml(path)
    assert "version: 1\n" in path.read_text()


def test_azimuth_written_as_1_1_and_hash_stable(tmp_path):
    spec = RunSpec.from_dict(with_ion(azimuth_deg=5.0))
    path = tmp_path / "run.yaml"
    spec.to_yaml(path)
    assert "version: '1.1'" in path.read_text()
    back = RunSpec.from_yaml(path)
    assert back.to_dict()["version"] == 1
    doc = yaml.safe_load(path.read_text())
    doc["version"] = 1
    other = tmp_path / "other.yaml"
    other.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert spec_hash(back) == spec_hash(RunSpec.from_yaml(other))


def test_version_1_file_may_use_new_features(tmp_path):
    spec = RunSpec.from_dict(with_ion(azimuth_deg=5.0))
    path = tmp_path / "run.yaml"
    spec.to_yaml(path)
    doc = yaml.safe_load(path.read_text())
    doc["version"] = 1
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert RunSpec.from_yaml(path).ion.azimuth_deg == 5.0


def test_write_read_write_identical(tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    RunSpec.from_dict(with_ion(azimuth_deg=5.0)).to_yaml(a)
    RunSpec.from_yaml(a).to_yaml(b)
    assert a.read_text() == b.read_text()


def test_override_version_1():
    assert RunSpec.from_dict(plain()).with_overrides(["version=1"]).to_dict()["version"] == 1


def test_override_version_quoted_minor():
    assert RunSpec.from_dict(plain()).with_overrides(["version=1.1"]).to_dict()["version"] == 1


def test_override_version_newer():
    with pytest.raises(SpecError, match="needs schema 2.0"):
        RunSpec.from_dict(plain()).with_overrides(["version=2"])


ACCEPTED_KEYS = {
    "beam",
    "beam.bins",
    "beam.bins.angle_deg",
    "beam.bins.energy_keV",
    "beam.max_bins",
    "beam.mode",
    "calculation",
    "ion",
    "ion.angle_deg",
    "ion.azimuth_deg",
    "ion.energy_keV",
    "ion.mass_amu",
    "ion.position",
    "ion.position.depth_nm",
    "ion.position.y_nm",
    "ion.position.z_nm",
    "ion.symbol",
    "number_ions",
    "scan.batch_ions",
    "scan.extract",
    "scan.grid",
    "scan.ions",
    "scan.keep_seed",
    "scan.points",
    "scan.precision",
    "scan.seed",
    "seed",
    "settings",
    "settings.autosave",
    "settings.backscattered",
    "settings.bragg_correction",
    "settings.collisions",
    "settings.description",
    "settings.exyz",
    "settings.plot_mode",
    "settings.plot_xmax",
    "settings.plot_xmin",
    "settings.ranges",
    "settings.reminders",
    "settings.sputtered",
    "settings.transmit",
    "settings.version",
    "shape.fixed.range",
    "shape.fixed.value",
    "shape.function.range",
    "shape.function.ref",
    "shape.gaussian.mean",
    "shape.gaussian.range",
    "shape.gaussian.sigma",
    "shape.histogram.centres",
    "shape.histogram.counts",
    "shape.histogram.edges",
    "shape.histogram.file",
    "shape.histogram.range",
    "shape.lognormal.mu",
    "shape.lognormal.range",
    "shape.lognormal.sigma",
    "shape.triangular.high",
    "shape.triangular.low",
    "shape.triangular.mode",
    "shape.triangular.range",
    "shape.uniform.high",
    "shape.uniform.low",
    "shape.uniform.range",
    "target",
    "target.density_g_cm3",
    "target.elements",
    "target.elements.displacement_eV",
    "target.elements.lattice_eV",
    "target.elements.mass_amu",
    "target.elements.stoich",
    "target.elements.surface_eV",
    "target.elements.symbol",
    "target.name",
    "target.phase",
    "target.thickness_nm",
    "version",
}


def _accepted_keys():
    from srim import spec as s
    from srim.scan import spec as ss

    keys = set(s._TOP)
    keys |= {f"ion.{k}" for k in s._ION}
    keys |= {f"target.elements.{k}" for k in s._ELEMENT}
    keys |= {f"target.{k}" for k in s._LAYER}
    keys |= {f"settings.{k}" for k in s.SETTINGS_SCHEMA}
    keys |= {f"beam.{k}" for k in s._BEAM}
    keys |= {f"beam.bins.{k}" for k in s._BINS}
    keys |= {f"ion.position.{k}" for k in s._POSITION}
    keys |= {f"shape.{n}.{p}" for n, params in s._SHAPE_PARAMS.items() for p in params}
    keys |= {f"scan.{k}" for k in ss._SECTION_KEYS}
    return keys


def test_accepted_keys_snapshot():
    assert _accepted_keys() == ACCEPTED_KEYS, (
        "A run.yaml key was added or removed. Add the feature to srim.spec.SCHEMA_FEATURES under "
        "a new minor version, bump SCHEMA, document it in docs/run-spec.md, then update this "
        "snapshot."
    )


def test_every_feature_has_a_detector():
    from srim.spec import _FEATURE_DETECTORS, SCHEMA_FEATURES

    assert set(_FEATURE_DETECTORS) == {f for fs in SCHEMA_FEATURES.values() for f in fs}


def test_newest_schema_has_features():
    from srim.spec import SCHEMA_FEATURES

    assert max(SCHEMA_FEATURES) == SCHEMA


def test_scan_file_is_schema_1_1(tmp_path):
    from srim.scan import Scan

    scan = Scan(RunSpec.from_dict(deepcopy(PLAIN)), grid={"ion.energy_keV": [1.0, 2.0]})
    path = tmp_path / "run.yaml"
    scan.to_yaml(path)
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["version"] == "1.1"
    Scan.from_yaml(path)

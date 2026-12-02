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
    assert back.version == 1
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
    assert RunSpec.from_dict(plain()).with_overrides(["version=1"]).version == 1


def test_override_version_quoted_minor():
    assert RunSpec.from_dict(plain()).with_overrides(["version=1.1"]).version == 1


def test_override_version_newer():
    with pytest.raises(SpecError, match="needs schema 2.0"):
        RunSpec.from_dict(plain()).with_overrides(["version=2"])

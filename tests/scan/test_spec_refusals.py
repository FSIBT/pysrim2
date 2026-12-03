"""Scan definitions that name 0.14 column names are refused when they are read."""

import pytest

from srim.scan import Precision, Scan
from srim.spec import RunSpec, SpecError

BASE = {
    "ion": {"symbol": "B", "energy_keV": 20.0, "angle_deg": 0.0},
    "number_ions": 200,
    "seed": 7,
    "target": [
        {
            "name": "Si",
            "thickness_nm": 100.0,
            "density_g_cm3": 2.33,
            "elements": [{"symbol": "Si", "stoich": 1.0}],
        }
    ],
}


def never(spec):
    raise AssertionError("the scan must be refused before anything runs")


def test_precision_target_old_name_refused():
    base = RunSpec.from_dict(BASE)
    with pytest.raises(
        SpecError, match=r"'mean_depth_A' was renamed to 'mean_depth_nm' in 0.15.*now in nm"
    ):
        Scan(base, ions=Precision(target="mean_depth_A", abs=5))


def test_precision_target_old_name_refused_from_yaml(tmp_path):
    base = RunSpec.from_dict(BASE)
    scan = Scan(base, ions=Precision(target="mean_depth_nm", abs=0.5))
    path = tmp_path / "scan.yaml"
    scan.to_yaml(path)
    path.write_text(path.read_text().replace("mean_depth_nm", "mean_depth_A"))
    with pytest.raises(SpecError, match="'mean_depth_A' was renamed to 'mean_depth_nm'"):
        Scan.from_yaml(path)


def test_extract_old_name_refused():
    base = RunSpec.from_dict(BASE)
    with pytest.raises(SpecError, match="vacancies_per_nm_per_ion_at_50nm"):
        Scan(base, extract=["vacancies_per_A_per_ion_at_50nm"])


def test_non_length_rename_has_no_nm_clause():
    base = RunSpec.from_dict(BASE)
    with pytest.raises(SpecError) as info:
        Scan(base, ions=Precision(target="ions_eV_per_A_per_ion", rel=0.1))
    assert "was renamed to 'ions_eV_per_nm_per_ion' in 0.15" in str(info.value)
    assert "now in nm" not in str(info.value)


def test_new_names_are_accepted():
    base = RunSpec.from_dict(BASE)
    Scan(base, ions=Precision(target="mean_depth_nm", abs=0.5))

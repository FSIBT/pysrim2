"""Finished 0.14 scan folders are translated to nm, keV and eV/nm when they are read."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from srim.mcp.headless import HeadlessBackend
from srim.notebook import load_run
from srim.scan import Scan, run_scan
from srim.scan.result import read_scan_result
from srim.spec import SpecError

FIXTURE = Path("test_files/scan-0.14")


def test_old_scan_folder_translates(tmp_path):
    folder = shutil.copytree(FIXTURE, tmp_path / "s")
    old = pd.read_csv(FIXTURE / "result" / "scan.csv")
    res = read_scan_result(folder)
    a_cols = [c for c in old.columns if c.endswith("_A") or c.endswith("_A_err")]
    assert a_cols  # the fixture really has old names
    for c in a_cols:
        new = c.replace("_A_err", "_nm_err") if c.endswith("_err") else c[:-2] + "_nm"
        np.testing.assert_allclose(res.table[new], old[c] / 10)
    per_a = [c for c in old.columns if "_per_A_per_ion" in c]
    assert per_a
    for c in per_a:
        np.testing.assert_allclose(res.table[c.replace("_per_A_", "_per_nm_")], old[c] * 10)
    assert not [c for c in res.table.columns if c.endswith("_A") or "_per_A" in c or "_A_" in c]
    # eV per ion and other unit-free columns are untouched
    np.testing.assert_allclose(
        res.table["energy_to_recoils_eV_per_ion"], old["energy_to_recoils_eV_per_ion"]
    )


def test_old_folder_through_load_run_and_mcp(tmp_path):
    folder = shutil.copytree(FIXTURE, tmp_path / "s")
    loaded = load_run(folder)
    assert "mean_depth_nm" in loaded.result.table.columns
    assert "mean_depth_A" not in loaded.result.table.columns
    backend = HeadlessBackend(tmp_path)
    row = backend.summary(str(folder), 0)
    assert "mean_depth_nm" in row
    assert not [k for k in row if k.endswith("_A")]


def _old_precision_folder(tmp_path):
    """The 0.14 folder with a definition that has an old-named precision target."""
    folder = shutil.copytree(FIXTURE, tmp_path / "s")
    path = folder / "scan.yaml"
    document = yaml.safe_load(path.read_text())
    section = document["scan"]
    section.pop("ions")
    section["precision"] = {"target": "mean_depth_A", "abs": 5}
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    return folder


def test_finished_old_folder_with_an_old_precision_target_opens(tmp_path):
    folder = _old_precision_folder(tmp_path)
    ids = [p.id for p in Scan._read_yaml(folder / "scan.yaml", translate=True).points()]
    res = read_scan_result(folder)
    precision = res.scan.ions
    assert precision.target == "mean_depth_nm"
    assert precision.abs == pytest.approx(0.5)
    assert [p.id for p in res.scan.points()] == ids  # the point ids do not depend on it
    assert load_run(folder).result.scan.ions.target == "mean_depth_nm"


def test_the_same_definition_is_still_refused_when_it_is_run(tmp_path):
    folder = _old_precision_folder(tmp_path)
    with pytest.raises(SpecError, match="'mean_depth_A' was renamed to 'mean_depth_nm'"):
        Scan.from_yaml(folder / "scan.yaml")

    def never(spec):
        raise AssertionError("a refused scan must not run")

    with pytest.raises(SpecError, match="was renamed"):
        run_scan(Scan.from_yaml(folder / "scan.yaml"), folder / "out", runner=never)


# -- only folders written before 0.15 are translated ---------------------------------------------


def _folder_with(tmp_path, version, columns):
    """The fixture folder stamped ``version`` (None: no provenance) with a new scan table."""
    folder = shutil.copytree(FIXTURE, tmp_path / "s")
    path = folder / "scan.yaml"
    document = yaml.safe_load(path.read_text())
    if version is None:
        document.pop("provenance")
    else:
        document["provenance"] = {"pysrim2_version": version}
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    old = pd.read_csv(folder / "result" / "scan.csv")
    new = old[["ion.energy_keV", "id", "n_ions", "seeds", "status", "error", "path"]].copy()
    for name, value in columns.items():
        new[name] = value
    new.to_csv(folder / "result" / "scan.csv", index=False)
    return folder


USER_COLUMNS = {"my_depth_A": 100.0, "energy_eV": 5000.0, "current_A": 1.0, "my_depth_A_err": 2.0}


@pytest.mark.parametrize("version", ["0.15.0", "0.15.1.dev3", "0.16.0", "1.0.0"])
def test_a_015_folder_is_read_back_unchanged(tmp_path, version):
    folder = _folder_with(tmp_path, version, USER_COLUMNS)
    table = read_scan_result(folder).table
    for name, value in USER_COLUMNS.items():
        assert name in table.columns
        assert table[name].iloc[0] == value
    assert "my_depth_nm" not in table.columns and "energy_keV" not in table.columns
    assert load_run(folder).result.table["my_depth_A"].iloc[0] == 100.0


@pytest.mark.parametrize("version", ["0.14.1", "0.9.0", "0.14.2.dev1", None])
def test_a_folder_before_015_or_without_a_version_still_translates(tmp_path, version):
    folder = _folder_with(tmp_path, version, USER_COLUMNS)
    table = read_scan_result(folder).table
    assert table["my_depth_nm"].iloc[0] == pytest.approx(10.0)
    assert table["my_depth_nm_err"].iloc[0] == pytest.approx(0.2)
    assert table["energy_keV"].iloc[0] == pytest.approx(5.0)
    assert "my_depth_A" not in table.columns


def test_the_translation_gate_reads_the_provenance_of_a_run_file(tmp_path):
    from srim._renames import written_before_015

    def stamp(provenance):
        path = tmp_path / "run.yaml"
        path.write_text(yaml.safe_dump({"version": "1.1", "spec": {}, "provenance": provenance}))
        return path

    assert written_before_015(stamp({"pysrim2_version": "0.14.1"}))
    assert written_before_015(stamp({}))
    assert written_before_015(stamp({"pysrim2_version": "nonsense"}))
    assert not written_before_015(stamp({"pysrim2_version": "0.15.0"}))
    assert not written_before_015(stamp({"pysrim2_version": "0.15.0.dev0"}))
    assert written_before_015(tmp_path / "missing.yaml")


def _scan_with_precision(target):
    from srim.scan import Precision

    base = Scan.from_yaml(FIXTURE / "scan.yaml").base
    return Scan(
        base,
        grid={"ion.energy_keV": [10]},
        extract=["implant_summary"],
        ions=Precision(target=target, abs=5),
    )


def test_a_precision_target_on_a_user_column_is_accepted():
    _scan_with_precision("my_depth_A")  # no refusal: not a name a built-in extractor wrote
    with pytest.raises(SpecError, match="'mean_depth_A' was renamed to 'mean_depth_nm'"):
        _scan_with_precision("mean_depth_A")
    with pytest.raises(SpecError, match="was renamed"):
        _scan_with_precision("vacancies_per_A_per_ion_at_50nm")
    with pytest.raises(SpecError, match="was renamed"):
        _scan_with_precision("peak_vacancy_depth_A")


def test_user_extractor_names_ending_in_a_unit_are_accepted():
    from srim.scan.spec import _check_not_renamed

    for name in ("my_depth_A", "current_A", "heat_per_A", "x_eV_per_A_thing", "dose_A_per_cm2"):
        _check_not_renamed(name, "scan.extract[0]")
    for name in ("depth_A", "energy_eV", "num_ions", "knock_ons_per_A_per_ion_at_12.5nm"):
        with pytest.raises(SpecError, match="was renamed"):
            _check_not_renamed(name, "scan.extract[0]")


def _folder_with_precision(tmp_path, version):
    """The 0.14 fixture, unfinished, its scan.yaml stamped ``version`` with a precision goal
    on the column ``my_depth_A`` (a user column)."""
    folder = shutil.copytree(FIXTURE, tmp_path / "s")
    shutil.rmtree(folder / "result")
    path = folder / "scan.yaml"
    document = yaml.safe_load(path.read_text())
    document["provenance"]["pysrim2_version"] = version
    document["scan"].pop("ions")
    document["scan"]["precision"] = {"target": "my_depth_A", "abs": 5}
    document["scan"]["extract"] = ["implant_summary"]
    path.write_text(yaml.safe_dump(document, sort_keys=False))
    return folder


@pytest.mark.parametrize(
    ("version", "target", "goal"),
    [("0.15.0", "my_depth_A", 5), ("0.14.1", "my_depth_nm", 0.5)],
)
def test_the_readers_of_a_run_folder_gate_the_translation(tmp_path, version, target, goal):
    from srim.notebook import _read_scan, read_run_folder

    folder = _folder_with_precision(tmp_path, version)
    result, finished = read_run_folder(folder)
    assert not finished
    for scan in (result.scan, _read_scan(folder)):
        assert scan.ions.target == target and scan.ions.abs == goal


@pytest.mark.parametrize(("version", "translated"), [("0.15.0", False), ("0.14.1", True)])
def test_the_scan_viewer_gates_the_translation(tmp_path, monkeypatch, version, translated):
    from srim.ui.tui import view

    seen = []
    original = Scan._read_yaml.__func__

    def spy(cls, path, *, translate):
        seen.append(translate)
        return original(cls, path, translate=translate)

    def stop(names, plot):
        raise ValueError("stop here")

    monkeypatch.setattr(Scan, "_read_yaml", classmethod(spy))
    monkeypatch.setattr(view, "check_plot", stop)
    folder = _folder_with_precision(tmp_path, version)
    assert view.main([str(folder)]) == 2
    assert seen == [translated]


def test_a_per_length_goal_refusal_says_the_goal_is_now_ten_times_larger():
    with pytest.raises(SpecError) as per_length:
        _scan_with_precision("vacancies_per_A_per_ion_at_50nm")
    message = str(per_length.value)
    assert "was renamed to 'vacancies_per_nm_per_ion_at_50nm' in 0.15" in message
    assert (
        "abs: precision goal" in message and "x10" in message and "per nm instead of per" in message
    )
    with pytest.raises(SpecError) as length:
        _scan_with_precision("mean_depth_A")
    assert "are now in nm" in str(length.value) and "x10" not in str(length.value)

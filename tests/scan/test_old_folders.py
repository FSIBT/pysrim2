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
    rows = backend.summary(str(folder), 0)
    assert "mean_depth_nm" in rows[0]
    assert not [k for k in rows[0] if k.endswith("_A")]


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

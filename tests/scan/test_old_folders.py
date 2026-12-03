"""Finished 0.14 scan folders are translated to nm, keV and eV/nm when they are read."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from srim.mcp.headless import HeadlessBackend
from srim.notebook import load_run
from srim.scan.result import read_scan_result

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

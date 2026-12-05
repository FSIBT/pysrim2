"""Run the real TRIM and SR programs (``pytest -m srim``).

These are physics sanity checks, not exact numbers: SRIM is Monte Carlo.
"""

import re
from pathlib import Path

import numpy as np
import pytest

from srim import SR, TRIM, Ion, Layer, Target
from srim.output import Results, SRResults

# Mean ion depth in nm for 200 B ions at 20 keV, 7 degrees, into 100 nm Au on Si,
# with random_seed=12345 (wine 10.0, SRIM-2013; reproduced 282.0 angstrom in two container runs).
# Checked within +-30 %.
REFERENCE_MEAN_DEPTH_NM = 28.2


def mean_depth_3d(directory):
    """Mean depth in nm of the ions in ``RANGE_3D.txt`` (its first coordinate, in angstrom)."""
    depths = []
    path = next(
        p
        for p in (directory / "RANGE_3D.txt", directory / "SRIM Outputs" / "RANGE_3D.txt")
        if p.is_file()
    )
    with open(path, "rb") as f:
        for line in f.read().decode("latin-1").splitlines():
            parts = line.split()
            if len(parts) == 4 and re.fullmatch(r"\d{7}", parts[0]):
                depths.append(float(parts[1]))
    assert depths, "no ion positions found in RANGE_3D.txt"
    return float(np.mean(depths)) / 10


def test_ni_in_ni_quick_kp():
    ion = Ion("Ni", energy_keV=3000)
    layer = Layer.from_formula("Ni", density=8.9, thickness_nm=3000)
    results = TRIM(Target([layer]), ion, number_ions=10, calculation=1, random_seed=12345).run()
    assert isinstance(results, Results)
    assert results.range.ions.sum() > 0


def test_b_into_au_on_si():
    ion = Ion("B", energy_keV=20)
    au = Layer.from_formula("Au", density=19.3, thickness_nm=100)
    si = Layer.from_formula("Si", density=2.33, thickness_nm=1000)
    results = TRIM(
        Target([au, si]),
        ion,
        number_ions=200,
        calculation=1,
        angle_deg=7.0,
        ranges=1,
        random_seed=12345,
    ).run()
    assert results.range.depth.shape == (100,)
    assert results.range.ions.sum() > 0
    mean = mean_depth_3d(Path(results.directory))
    print(f"mean depth from RANGE_3D.txt: {mean:.2f} nm")
    low, high = 0.7 * REFERENCE_MEAN_DEPTH_NM, 1.3 * REFERENCE_MEAN_DEPTH_NM
    assert low <= mean <= high


def test_sr_table_below_33_kev_finishes():
    # SR Module alone never finishes a table that ends below 33 keV; SR.run asks for
    # 33 keV and cuts the table at the ion energy.
    layer = Layer.from_formula("Si", density=2.33, thickness_nm=1000)
    results = SR(layer, Ion("B", energy_keV=20)).run()
    df = results.df
    assert df["energy_keV"].iloc[-1] == 20.0
    assert df["energy_keV"].iloc[0] == pytest.approx(1.0, rel=1e-3)
    assert (df[["electronic_stopping_eV_per_nm", "nuclear_stopping_eV_per_nm"]] > 0).all().all()
    assert (df["projected_range_nm"] > 0).all()


def test_sr_table_for_he_in_si():
    ion = Ion("He", energy_keV=1000)
    layer = Layer.from_formula("Si", density=2.33, thickness_nm=1000)
    results = SR(layer, ion, output_type=5).run()
    assert isinstance(results, SRResults)
    assert results.df.shape[0] > 0 and results.df.shape[1] == 6
    assert (results.df["energy_keV"] > 0).all()


def test_run_in_directory_with_space(srim_copy):
    ion = Ion("Ni", energy_keV=3000)
    layer = Layer.from_formula("Ni", density=8.9, thickness_nm=3000)
    results = TRIM(Target([layer]), ion, number_ions=5, calculation=1, random_seed=12345).run(
        srim_directory=str(srim_copy)
    )
    assert results.range.ions.sum() > 0

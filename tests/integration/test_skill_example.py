"""Run the reference example shipped with the agent skill (``pytest -m srim``)."""

import importlib.resources
import importlib.util
from pathlib import Path

import pytest

NAME = "boron_in_gold_on_silicon.py"


def example_path():
    """The example from the installed package, else from a source checkout."""
    packaged = importlib.resources.files("srim") / "_skill" / "examples" / NAME
    if packaged.is_file():
        return Path(str(packaged))
    return Path(__file__).resolve().parents[2] / "skills" / "pysrim2" / "examples" / NAME


REFERENCE_MEAN_DEPTH_NM = 28.2
# SRIM-style statistics from RANGE_3D.txt of the reference run (seed 12345, 147 ions stopped
# in the target; SRIM's own RANGE.txt header gives 145.9, 238.2 and 154.4). Checked within +-30 %.
REFERENCE_DEPTH_STRAGGLE_NM = 14.64
REFERENCE_LATERAL_STRAGGLE_NM = 24.18
REFERENCE_RADIAL_STRAGGLE_NM = 15.49


# an example that uses a deprecated name fails
@pytest.mark.filterwarnings("error::srim._deprecation.Pysrim2DeprecationWarning")
def test_skill_example_mean_depth(tmp_path):
    spec = importlib.util.spec_from_file_location("skill_example", example_path())
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.run(200, tmp_path / "output")
    assert 0.7 * REFERENCE_MEAN_DEPTH_NM <= result["mean_depth_nm"] <= 1.3 * REFERENCE_MEAN_DEPTH_NM
    for key, reference in (
        ("straggle_depth_nm", REFERENCE_DEPTH_STRAGGLE_NM),
        ("lateral_straggle_nm", REFERENCE_LATERAL_STRAGGLE_NM),
        ("radial_straggle_nm", REFERENCE_RADIAL_STRAGGLE_NM),
    ):
        assert 0.7 * reference <= result[key] <= 1.3 * reference, key
    assert (tmp_path / "output" / "RANGE_3D.txt").is_file()

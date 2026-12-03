import math

import beam_funcs
import numpy as np
import pytest
from numpy.random import PCG64, Generator

from srim.beam import (
    Fixed,
    Function,
    Gaussian,
    Histogram,
    LogNormal,
    Triangular,
    Uniform,
    shape_from_dict,
)
from srim.beam import shapes as shapes_module
from srim.beam.shapes import GRID_POINTS
from srim.spec import SpecError


def test_grid_points():
    assert GRID_POINTS == 4097


def test_gaussian_moments():
    s = Gaussian(100, 5).sample(Generator(PCG64(1)), 200_000)
    assert abs(s.mean() - 100) < 0.05
    assert abs(s.std() - 5) < 0.05
    assert Gaussian(100, 5).support() == (75.0, 125.0)


def test_gaussian_range_truncates():
    g = Gaussian(100, 5, bounds=(100, 125))
    assert g.cdf(100) == 0
    assert g.mean_value() == pytest.approx(103.989, abs=0.01)


def test_uniform_probabilities():
    u = Uniform(10, 20)
    assert u.probabilities([10, 15, 20]).tolist() == [0.5, 0.5]
    assert u.interval_mean(10, 15) == pytest.approx(12.5, abs=1e-9)
    assert Uniform(0, 10).equal_probability_edges(5) == pytest.approx([0, 2, 4, 6, 8, 10])


def test_triangular():
    t = Triangular(0, 1, 2)
    assert t.cdf(1) == pytest.approx(0.5, abs=1e-3)
    assert t.mean_value() == pytest.approx(1, abs=1e-3)


def test_lognormal_median():
    assert LogNormal(0, 0.5).cdf(1.0) == pytest.approx(0.5, abs=1e-3)


def test_histogram_exact():
    h = Histogram([0, 1, 3], [1, 1])
    assert h.probabilities([0, 1, 3]).tolist() == [0.5, 0.5]
    assert h.pdf([0.5, 2]).tolist() == [0.5, 0.25]
    assert h.interval_mean(1, 3) == 2
    assert Histogram.from_centres([1, 2, 4], [1, 1, 2]).edges == [0.5, 1.5, 3, 5]


def test_histogram_range_truncates():
    h = Histogram([0, 1, 3], [1, 1], bounds=(0.5, 2))
    assert h.support() == (0.5, 2.0)
    assert h.mean_value() == pytest.approx(1.125, abs=1e-12)


def test_from_centres_needs_two_centres():
    with pytest.raises(SpecError):
        Histogram.from_centres([1], [1])


def test_function_ramp():
    f = Function("python:beam_funcs:ramp", bounds=(0, 1))
    assert f.cdf(0.5) == pytest.approx(0.25, abs=1e-4)
    assert f.mean_value() == pytest.approx(2 / 3, abs=1e-4)


def test_function_callable_reference():
    f = Function(beam_funcs.ramp, bounds=(0, 1))
    assert f.to_dict() == {"function": {"ref": "python:beam_funcs:ramp", "bounds": [0.0, 1.0]}}


def test_function_inline_contains_source():
    d = Function("python:beam_funcs:ramp", bounds=(0, 1)).to_dict(inline=True)
    assert "def ramp" in d["function"]["source"]


def test_source_of_falls_back_to_reference():
    assert shapes_module._source_of(math.sin) == "python:math:sin"


def test_function_errors():
    with pytest.raises(TypeError):
        Function("python:beam_funcs:ramp", bounds=None)
    with pytest.raises(SpecError):
        shape_from_dict({"function": {"ref": "python:beam_funcs:bad", "bounds": [0, 1]}})
    with pytest.raises(SpecError):
        Function("python:beam_funcs:bad", bounds=(0, 1)).cdf(0.5)
    assert Function("python:beam_funcs:flat", bounds=(1, 1)).degenerate() == 1.0


def test_degenerate_becomes_fixed():
    assert shape_from_dict({"gaussian": {"mean": 100, "sigma": 0}}) == 100.0
    assert shape_from_dict({"uniform": {"low": 3, "high": 3}}) == 3.0
    assert shape_from_dict({"fixed": {"value": 2}}) == 2.0
    assert Fixed(2).degenerate() == 2.0
    assert shape_from_dict(5) == 5.0


def test_clip():
    assert Gaussian(1, 2).clip(0, math.inf).support()[0] == 0
    with pytest.raises(SpecError, match="clip"):
        Uniform(-5, -1).clip(0, math.inf)


def test_round_trip():
    shapes = [
        Gaussian(100, 5),
        Gaussian(100, 5, bounds=(100, 125)),
        Uniform(10, 20),
        Triangular(0, 1, 2),
        LogNormal(0, 0.5),
        Histogram([0, 1, 3], [1, 1]),
        Histogram.from_centres([1, 2, 4], [1, 1, 2]),
        Function("python:beam_funcs:ramp", bounds=(0, 1)),
    ]
    for s in shapes:
        assert shape_from_dict(s.to_dict()).to_dict() == s.to_dict()


def test_unknown():
    with pytest.raises(SpecError, match="distribution") as info:
        shape_from_dict({"gauss": {"mean": 1, "sigma": 1}})
    assert "gaussian" in str(info.value)
    with pytest.raises(SpecError, match="distribution") as info:
        shape_from_dict({"gaussian": {"mean": 1}})
    assert "sigma" in str(info.value)


def test_same_seed_same_sample():
    a = Gaussian(100, 5).sample(Generator(PCG64(7)), 10)
    b = Gaussian(100, 5).sample(Generator(PCG64(7)), 10)
    assert np.array_equal(a, b)


# --- bounds, readable parameters (0.15) ----------------------------------------------


def test_bounds_and_range_alias():
    from srim._deprecation import Pysrim2DeprecationWarning

    g = Gaussian(20, 1, bounds=(15, 25))
    assert g.bounds == (15, 25) and g.mean == 20 and g.sigma == 1
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        assert Gaussian(20, 1, range=(15, 25)).bounds == (15, 25)
    with pytest.raises(TypeError):
        Gaussian(20, 1, bounds=(1, 2), range=(1, 2))
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        assert g.range == (15, 25)


def test_mean_value_everywhere():
    from srim._deprecation import Pysrim2DeprecationWarning

    assert Uniform(0, 10).mean_value() == pytest.approx(5)
    assert Gaussian(20, 1).mean_value() == pytest.approx(20)
    with pytest.warns(Pysrim2DeprecationWarning, match="mean_value"):
        assert Uniform(0, 10).mean() == pytest.approx(5)


def test_function_needs_bounds():
    ref = "python:beam_funcs:flat"
    with pytest.raises(TypeError):
        Function(ref)
    assert Function(ref, (0, 1)).bounds == (0, 1)
    assert Function(ref, bounds=(0, 1)).ref == ref


def test_parameters_are_read_only_properties():
    cases = [
        (Fixed(3), {"value": 3}),
        (Uniform(1, 2), {"low": 1, "high": 2}),
        (Triangular(1, 2, 3), {"low": 1, "mode": 2, "high": 3}),
        (LogNormal(1, 0.5), {"mu": 1, "sigma": 0.5}),
        (Gaussian(1, 2), {"mean": 1, "sigma": 2}),
        (Histogram([0, 1, 2], [1, 1]), {"edges": [0, 1, 2], "counts": [1, 1], "file": None}),
        (Function("python:beam_funcs:flat", (0, 1)), {"ref": "python:beam_funcs:flat"}),
    ]
    for shape, expected in cases:
        for name, value in expected.items():
            assert getattr(shape, name) == value
        for name in expected:
            with pytest.raises(AttributeError):
                setattr(shape, name, 5)


def test_to_dict_writes_bounds_and_from_dict_reads_range_with_a_warning():
    from srim._deprecation import Pysrim2DeprecationWarning

    g = Gaussian(20, 1, bounds=(15, 25))
    assert g.to_dict() == {"gaussian": {"mean": 20.0, "sigma": 1.0, "bounds": [15.0, 25.0]}}
    assert shape_from_dict(g.to_dict()).bounds == (15, 25)
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        old = shape_from_dict({"gaussian": {"mean": 20, "sigma": 1, "range": [15, 25]}})
    assert old.bounds == (15, 25)
    with pytest.raises(SpecError, match="distribution: give bounds or range, not both"):
        shape_from_dict({"gaussian": {"mean": 20, "sigma": 1, "range": [1, 2], "bounds": [1, 2]}})
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        f = shape_from_dict({"function": {"ref": "python:beam_funcs:flat", "range": [0, 1]}})
    assert f.bounds == (0, 1)
    with pytest.raises(SpecError, match="bounds"):
        shape_from_dict({"function": {"ref": "python:beam_funcs:flat"}})


def test_histogram_classmethods_keep_range(tmp_path):
    from srim._deprecation import Pysrim2DeprecationWarning

    path = tmp_path / "h.txt"
    path.write_text("0 1\n1 2\n2 1\n", encoding="utf-8")
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        assert Histogram.from_centres([0, 1, 2], [1, 2, 1], range=(0, 1)).bounds == (0, 1)
    with pytest.warns(Pysrim2DeprecationWarning, match="bounds"):
        assert Histogram.from_file(path, range=(0, 1)).bounds == (0, 1)
    with pytest.raises(TypeError):
        Histogram.from_centres([0, 1, 2], [1, 2, 1], bounds=(0, 1), range=(0, 1))
    with pytest.raises(TypeError):
        Histogram.from_file(path, bounds=(0, 1), range=(0, 1))


def test_with_file_returns_a_copy(tmp_path):
    h = Histogram([0, 1, 2], [1, 1])
    h.nodes()
    other = h.with_file("beam/x.txt")
    assert other.file == "beam/x.txt" and h.file is None
    assert other.edges == h.edges and other._nodes_cache is None


def test_range_key_in_a_file_warns_without_a_removal_date_but_the_keyword_has_one():
    """A file's ``range:`` is read in every 1.x; the Python ``range=`` goes in 1.0."""
    from srim._deprecation import Pysrim2DeprecationWarning

    with pytest.warns(Pysrim2DeprecationWarning, match="bounds") as file_key:
        shape_from_dict({"gaussian": {"mean": 20, "sigma": 1, "range": [15, 25]}})
    assert "1.0" not in str(file_key[0].message)
    assert "keep reading" in str(file_key[0].message)
    with pytest.warns(Pysrim2DeprecationWarning, match="removed in 1.0"):
        Gaussian(20, 1, range=(15, 25))
    with pytest.warns(Pysrim2DeprecationWarning, match="removed in 1.0"):
        _ = Gaussian(20, 1, bounds=(15, 25)).range

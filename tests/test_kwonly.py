"""Keyword-only options and private spec internals (0.15)."""

import dataclasses
import warnings
from concurrent.futures import ThreadPoolExecutor

import pytest

from srim._deprecation import Pysrim2DeprecationWarning
from srim.beam.shapes import Gaussian, shape_from_dict
from srim.beam.spec import BeamOptions, PositionSpec
from srim.output import Results
from srim.scan import run_batches
from srim.scan.batches import MergedResults
from srim.scan.precision import Precision
from srim.spec import ElementSpec, IonSpec, LayerSpec, RunSpec
from srim.srim import SR, TRIM

BORON = {
    "ion": {"symbol": "B", "energy_keV": 20.0},
    "number_ions": 10,
    "seed": 1,
    "target": [
        {
            "name": "Si",
            "thickness_nm": 100.0,
            "density_g_cm3": 2.33,
            "elements": [{"symbol": "Si", "stoich": 1.0}],
        }
    ],
}


@pytest.fixture
def boron_dict():
    return {k: (dict(v) if isinstance(v, dict) else v) for k, v in BORON.items()}


@pytest.fixture
def boron_spec(boron_dict):
    return RunSpec.from_dict(boron_dict)


@pytest.fixture
def results():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return Results("test_files/1")


def fixture_runner(spec):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return Results("test_files/1")


def test_spec_dataclasses_are_keyword_only():
    with pytest.raises(TypeError):
        IonSpec("B", None, 20.0)
    assert IonSpec(symbol="B", mass_amu=None, energy_keV=20.0).energy_keV == 20.0
    for cls, args in (
        (ElementSpec, ("Si", 1.0)),
        (LayerSpec, ("x", 1.0, 2.0)),
        (Precision, ("x",)),
        (PositionSpec, (0.0,)),
        (BeamOptions, ("exact",)),
    ):
        with pytest.raises(TypeError):
            cls(*args)


def test_runspec_has_no_version_field_but_dict_has_it(boron_spec):
    assert "version" not in {f.name for f in dataclasses.fields(RunSpec)}
    assert next(iter(boron_spec.to_dict())) == "version"
    assert boron_spec.to_dict()["version"] == 1
    with pytest.raises(TypeError):
        RunSpec(version=1, ion=boron_spec.ion, target=boron_spec.target)


def test_from_dict_base_dir_keyword_only(boron_dict):
    with pytest.raises(TypeError):
        RunSpec.from_dict(boron_dict, "x")
    assert RunSpec.from_dict(boron_dict, base_dir=None).seed == 1
    with pytest.raises(TypeError):
        Precision.from_dict({"target": "x", "rel": 0.1}, "scan.precision.")
    with pytest.raises(TypeError):
        shape_from_dict({"gaussian": {"mean": 1, "sigma": 1}}, "key")


def test_shape_clip_has_no_key_argument():
    shape = Gaussian(mean=10.0, sigma=1.0)
    assert shape.clip(8.0, 12.0) is not None
    with pytest.raises(TypeError):
        shape.clip(8.0, 12.0, "ion.energy_keV")


def test_run_batches_parallel_warns(boron_spec):
    with pytest.warns(Pysrim2DeprecationWarning, match="workers"):
        merged = run_batches(boron_spec, 20, 10, runner=fixture_runner, parallel=1)
    merged.close()


def test_run_batches_pool_warns(boron_spec):
    with pytest.warns(Pysrim2DeprecationWarning, match="workers"):
        merged = run_batches(boron_spec, 20, 10, runner=fixture_runner, workers=2, pool="thread")
    merged.close()


def test_run_batches_workers_int_and_executor(boron_spec):
    with run_batches(boron_spec, 30, 10, seed=3, runner=fixture_runner, workers=3) as merged:
        assert merged.n_ions == 30
    with ThreadPoolExecutor(2) as executor:
        with run_batches(
            boron_spec, 30, 10, seed=3, runner=fixture_runner, workers=executor
        ) as merged:
            assert merged.n_ions == 30
        executor.submit(int).result()  # still usable: not shut down by run_batches


def test_run_batches_options_are_keyword_only(boron_spec):
    with pytest.raises(TypeError):
        run_batches(boron_spec, 20, 10, 1, fixture_runner)


def test_to_parquet_positional_spec_warns(tmp_path, results, boron_spec):
    pytest.importorskip("pyarrow")
    with pytest.warns(Pysrim2DeprecationWarning, match="by keyword"):
        results.to_parquet(tmp_path, boron_spec)


def test_to_csv_positional_spec_warns(tmp_path, results, boron_spec):
    with pytest.warns(Pysrim2DeprecationWarning, match="by keyword"):
        results.to_csv(tmp_path, boron_spec)
    results.to_csv(tmp_path, spec=boron_spec)


def test_to_dataframes_include_is_keyword_only_with_warning(results):
    with pytest.warns(Pysrim2DeprecationWarning, match="by keyword"):
        frames = results.to_dataframes(["ioniz"])
    assert list(frames) == ["ioniz"]


def test_trim_run_write_spec_positional_warns():
    import inspect

    sig = inspect.signature(TRIM.run)
    assert sig.parameters["write_spec"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["srim_directory"].kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    sr = inspect.signature(SR.run)
    for name in ("work_dir", "output_dir", "keep", "lock_timeout", "run_dir"):
        assert sr.parameters[name].kind is inspect.Parameter.KEYWORD_ONLY


def test_merged_results_public_constructor_takes_folder_and_spec(tmp_path, boron_spec):
    import shutil

    for i in range(2):
        shutil.copytree("test_files/1", tmp_path / str(i))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        merged = MergedResults(tmp_path, boron_spec)
    assert len(merged.batches) == 2
    assert merged.spec["number_ions"] == boron_spec.number_ions
    merged.close()
    with pytest.raises(TypeError):
        MergedResults([], [], spec=None)

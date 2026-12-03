"""The in-process filter of tests/deprecation_filter.py really turns the warning into an error."""

import subprocess
import sys
import warnings

import pytest
from deprecation_filter import (
    FILTER_SOURCE,
    module_command,
    with_filter_cell,
)

from srim._deprecation import Pysrim2DeprecationWarning

OLD_NAME = "from srim._deprecation import warn_renamed\nwarn_renamed('a', 'b')\nprint('reached')\n"


def test_the_filter_cell_makes_the_warning_an_error():
    namespace = {}
    with warnings.catch_warnings():
        exec(FILTER_SOURCE, namespace)  # noqa: S102
        with pytest.raises(Pysrim2DeprecationWarning):
            exec(OLD_NAME, namespace)  # noqa: S102


def test_other_deprecations_stay_warnings():
    with warnings.catch_warnings():
        exec(FILTER_SOURCE, {})  # noqa: S102
        with pytest.warns(DeprecationWarning):
            warnings.warn("third party", DeprecationWarning, stacklevel=1)


def test_with_filter_cell_prepends_in_memory_only():
    nbformat = pytest.importorskip("nbformat")
    notebook = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell(OLD_NAME)])
    changed = with_filter_cell(notebook)
    assert len(notebook.cells) == 1
    assert len(changed.cells) == 2
    assert changed.cells[0].source == FILTER_SOURCE


def test_the_module_wrapper_passes_arguments():
    done = subprocess.run(
        module_command("srim", "--version"), capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr


def test_the_module_wrapper_carries_the_filter(tmp_path):
    (tmp_path / "old_name_module.py").write_text(
        "from srim._deprecation import warn_renamed\nwarn_renamed('a', 'b')\nprint('reached')\n"
    )
    wrapped = subprocess.run(
        module_command("old_name_module"), cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert wrapped.returncode != 0
    assert "Pysrim2DeprecationWarning" in wrapped.stderr
    assert "reached" not in wrapped.stdout
    # control: the same module without the wrapper only warns
    plain = subprocess.run(
        [sys.executable, "-m", "old_name_module"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert plain.returncode == 0, plain.stderr
    assert "reached" in plain.stdout

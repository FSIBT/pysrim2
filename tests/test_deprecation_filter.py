"""The in-process filter of tests/deprecation_filter.py really turns the warning into an error."""

import subprocess
import warnings

import pytest
from deprecation_filter import (
    FILTER_SOURCE,
    module_command,
    script_command,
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


def test_the_script_wrapper_fails_on_an_old_name(tmp_path):
    script = tmp_path / "old.py"
    script.write_text(OLD_NAME)
    done = subprocess.run(script_command(script), capture_output=True, text=True, check=False)
    assert done.returncode != 0
    assert "Pysrim2DeprecationWarning" in done.stderr
    assert "reached" not in done.stdout


def test_the_script_wrapper_runs_the_main_guard(tmp_path):
    script = tmp_path / "ok.py"
    script.write_text("if __name__ == '__main__':\n    print('main ran')\n")
    done = subprocess.run(script_command(script), capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert "main ran" in done.stdout


def test_the_module_wrapper_passes_arguments():
    done = subprocess.run(
        module_command("srim", "--version"), capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr

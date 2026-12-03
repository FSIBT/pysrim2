"""Make pysrim2's own deprecation warnings errors in a notebook, a script or a CLI run.

``PYTHONWARNINGS=error::srim._deprecation.Pysrim2DeprecationWarning`` does not work: Python
resolves the category at startup, before ``srim`` is importable, and ignores the option. So the
filter is installed from inside the process.
"""

from __future__ import annotations

import copy
import sys

FILTER_SOURCE = (
    "import warnings\n"
    "from srim._deprecation import Pysrim2DeprecationWarning\n"
    "warnings.filterwarnings('error', category=Pysrim2DeprecationWarning)\n"
)


def with_filter_cell(notebook):
    """A copy of an nbformat v4 notebook with a first code cell that installs the filter.

    The copy is in memory only; the committed notebook is never changed.
    """
    import nbformat

    result = copy.deepcopy(notebook)
    result.cells.insert(0, nbformat.v4.new_code_cell(FILTER_SOURCE))
    return result


def script_command(path, *args):
    """``argv`` that runs a script as ``__main__`` with the filter installed."""
    wrapper = (
        FILTER_SOURCE + "import runpy, sys\nrunpy.run_path(sys.argv[1], run_name='__main__')\n"
    )
    return [sys.executable, "-c", wrapper, str(path), *args]


def module_command(module, *args):
    """``argv`` that runs ``python -m module args`` with the filter installed."""
    wrapper = (
        FILTER_SOURCE
        + "import runpy, sys\n"
        + "sys.argv = [sys.argv[1], *sys.argv[2:]]\n"
        + "runpy.run_module(sys.argv[0], run_name='__main__', alter_sys=True)\n"
    )
    return [sys.executable, "-c", wrapper, module, *args]

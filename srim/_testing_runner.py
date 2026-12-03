"""The test-only scan runner hook: ``PYSRIM2_SCAN_RUNNER=module:function`` replaces SRIM.

It is for the tests of the command line, the agent server and the app. It is outside the
compatibility promise of pysrim2.
"""

import importlib
import os
import sys

#: the environment variable that replaces SRIM by a runner (``module:function``), tests only
SCAN_RUNNER_VAR = "PYSRIM2_SCAN_RUNNER"


def runner_from_env():
    """The runner named by ``$PYSRIM2_SCAN_RUNNER`` (``module:function``), or None."""
    ref = os.environ.get(SCAN_RUNNER_VAR)
    if not ref:
        return None
    module_name, _, name = ref.partition(":")
    if not module_name or not name:
        raise ValueError(f"{SCAN_RUNNER_VAR} must look like module:function, got {ref!r}")
    try:
        runner = getattr(importlib.import_module(module_name), name)
    except (ImportError, AttributeError) as exc:
        raise ValueError(f"{SCAN_RUNNER_VAR}={ref}: {exc}") from None
    print(f"pysrim2: using test runner {ref} ({SCAN_RUNNER_VAR})", file=sys.stderr)
    return runner

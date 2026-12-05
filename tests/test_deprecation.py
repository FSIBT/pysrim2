import subprocess
import sys

import pytest

from srim._deprecation import (
    Pysrim2DeprecationWarning,
    deprecated_alias,
    keyword_only,
    warn_renamed,
)


def test_warn_renamed_category_and_text():
    with pytest.warns(Pysrim2DeprecationWarning, match=r"old is deprecated; use new"):
        warn_renamed("old", "new")


def test_keyword_only_maps_and_warns():
    @keyword_only(1, ("b", "c"))
    def f(a, *, b=0, c=0):
        return (a, b, c)

    assert f(1, b=2) == (1, 2, 0)
    with pytest.warns(Pysrim2DeprecationWarning, match="positionally"):
        assert f(1, 2, 3) == (1, 2, 3)
    with pytest.raises(TypeError):
        f(1, 2, b=5)


def test_deprecated_alias_forwards():
    class A:
        def __init__(self):
            self.new = 1

        old = deprecated_alias("new", "A.old")

    a = A()
    with pytest.warns(Pysrim2DeprecationWarning, match="A.old is deprecated; use new"):
        assert a.old == 1
    with pytest.warns(Pysrim2DeprecationWarning):
        a.old = 5
    assert a.new == 5


def test_top_level_exports():
    import srim

    for name in [
        "TRIMSettings",
        "SRSettings",
        "SpecError",
        "SRIMRunError",
        "SRIMProcessError",
        "SRIMOutputParseError",
        "Pysrim2DeprecationWarning",
    ]:
        assert name in srim.__all__ and hasattr(srim, name)


OLD_SCRIPT = (
    "import warnings\n"
    "from srim import Ion, Pysrim2DeprecationWarning\n"
    "{filter}\n"
    "Ion('He', energy=2e6)\n"
    "print('survived')\n"
)


def test_documented_filter_turns_the_warning_into_an_error():
    """The in-process filter of docs/compatibility.md stops the script; no filter does not."""
    flt = 'warnings.filterwarnings("error", category=Pysrim2DeprecationWarning)'
    with_filter = subprocess.run(
        [sys.executable, "-c", OLD_SCRIPT.format(filter=flt)], capture_output=True, text=True
    )
    assert with_filter.returncode != 0 and "survived" not in with_filter.stdout
    assert "Pysrim2DeprecationWarning" in with_filter.stderr
    without = subprocess.run(
        [sys.executable, "-c", OLD_SCRIPT.format(filter="")], capture_output=True, text=True
    )
    assert without.returncode == 0 and "survived" in without.stdout


def test_python_w_option_cannot_name_the_category():
    """Why the page does not suggest ``-W error::srim._deprecation...``: Python ignores it."""
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::srim._deprecation.Pysrim2DeprecationWarning",
            "-c",
            OLD_SCRIPT.format(filter=""),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0 and "survived" in result.stdout


def test_a_pysrim2_deprecation_fails_a_test_that_does_not_expect_it():
    """The autouse fixture in conftest.py turns them into errors (not pyproject.toml, see there)."""
    import warnings

    with pytest.raises(Pysrim2DeprecationWarning):
        warnings.warn("old name", Pysrim2DeprecationWarning, stacklevel=1)

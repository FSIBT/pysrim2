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

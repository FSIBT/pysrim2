"""Helpers for the deprecations of 0.15 (everything deprecated is removed in 1.0)."""

from __future__ import annotations

import functools
import inspect
import os
import sys
import warnings

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__)) + os.sep


class Pysrim2DeprecationWarning(DeprecationWarning):
    """The category of every deprecation warning that pysrim2 raises."""


def caller_stacklevel() -> int:
    """The ``stacklevel`` that attributes a warning to the first frame outside the ``srim`` package.

    Call it directly from the function that calls :func:`warnings.warn`. Python shows a
    ``DeprecationWarning`` only when it is attributed to user code, so the level is computed from
    the stack, not counted by hand (``skip_file_prefixes`` needs Python 3.12).
    """
    level = 2  # the caller of the function that warns
    frame = sys._getframe(2)  # the caller of the function that warns
    while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(_PACKAGE_DIR):
        frame = frame.f_back
        level += 1
    return level


def warn_renamed(old: str, new: str, *, stacklevel: int | None = None) -> None:
    """Warn that ``old`` is deprecated in favour of ``new`` (removed in 1.0).

    The warning is attributed to the first frame outside the ``srim`` package unless an explicit
    ``stacklevel`` is given.
    """
    warnings.warn(
        f"{old} is deprecated; use {new} (removed in 1.0)",
        Pysrim2DeprecationWarning,
        stacklevel=caller_stacklevel() if stacklevel is None else stacklevel,
    )


def warn_file_key(old: str, new: str) -> None:
    """Warn that a file uses the old key ``old``; files with it keep reading in every 1.x."""
    warnings.warn(
        f"{old}: in a file is now written {new}:; files with {old}: keep reading",
        Pysrim2DeprecationWarning,
        stacklevel=caller_stacklevel(),
    )


def keyword_only(n_positional: int, names: tuple[str, ...]):
    """Decorator: accept the arguments after ``n_positional`` positionally, with a warning.

    Extra positional arguments are mapped onto ``names`` in order. Giving one of them as a
    keyword as well raises :class:`TypeError`.
    """

    def decorate(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if len(args) > n_positional:
                extra = args[n_positional:]
                if len(extra) > len(names):
                    raise TypeError(
                        f"{fn.__qualname__}() takes at most {n_positional + len(names)} "
                        f"positional arguments ({len(args)} given)"
                    )
                used = names[: len(extra)]
                for name in used:
                    if name in kwargs:
                        raise TypeError(
                            f"{fn.__qualname__}() got multiple values for argument {name!r}"
                        )
                warnings.warn(
                    f"passing {', '.join(used)} positionally is deprecated; pass them by keyword"
                    " (removed in 1.0)",
                    Pysrim2DeprecationWarning,
                    stacklevel=caller_stacklevel(),
                )
                kwargs.update(zip(used, extra, strict=True))
                args = args[:n_positional]
            return fn(*args, **kwargs)

        wrapper.__signature__ = inspect.signature(fn)
        return wrapper

    return decorate


def deprecated_alias(new_attr: str, old: str):
    """A property that reads and writes ``new_attr`` and warns that ``old`` is deprecated."""

    def get(self):
        warn_renamed(old, new_attr)
        return getattr(self, new_attr)

    def set_(self, value):
        warn_renamed(old, new_attr)
        setattr(self, new_attr, value)

    return property(get, set_, doc=f"Deprecated alias of ``{new_attr}``.")

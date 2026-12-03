"""Helpers for the deprecations of 0.15 (everything deprecated is removed in 1.0)."""

from __future__ import annotations

import functools
import inspect
import warnings


class Pysrim2DeprecationWarning(DeprecationWarning):
    """The category of every deprecation warning that pysrim2 raises."""


def warn_renamed(old: str, new: str, *, stacklevel: int = 3) -> None:
    """Warn that ``old`` is deprecated in favour of ``new`` (removed in 1.0)."""
    warnings.warn(
        f"{old} is deprecated; use {new} (removed in 1.0)",
        Pysrim2DeprecationWarning,
        stacklevel=stacklevel,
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
                    stacklevel=2,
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

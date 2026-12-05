"""The app's settings file: ``<data dir>/app/settings.json``.

A missing or broken file, or a field that is of the wrong type or not an allowed value, gives
the default for that field, so the app always starts. Writes go through a temporary file so a
crash never leaves half a file behind.
"""

import json
import math
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from srim.app.routes import ROUTES
from srim.paths import data_dir

THEMES = ("system", "light", "dark")
#: the calculations whose ions-per-second rate the app remembers (as text, the JSON keys)
RATE_KEYS = tuple(str(n) for n in range(1, 8))
#: the run view's refresh interval, in whole seconds
REFRESH_RANGE = (1, 3600)
#: the agent's ask-first limit on a run's estimated time, in whole minutes (one week at most)
AGENT_MINUTES_RANGE = (1, 10080)


@dataclass
class AppSettings:
    route: str | None = None
    theme: str = "system"
    #: the last measured ions per second of each calculation, keyed "1".."7"
    ions_per_s: dict[str, float] = field(default_factory=dict)
    refresh_seconds: int = 5
    #: a run the agent starts that is estimated longer than this (minutes) needs the user's OK
    agent_max_minutes: int = 30
    #: a run the agent starts that wants more than this share of the cores needs the OK
    agent_max_core_fraction: float = 0.5
    #: whether ``pysrim2 mcp`` lets the open app's window take the agent's requests
    agent_socket: bool = True


#: the version the app writes in its JSON files
FILE_VERSION = 1


def _file_version(data: dict) -> int:
    """The ``version`` of a loaded file; a missing or bad one counts as the current version.

    A file written by a newer pysrim2 keeps its higher version when the app saves it.
    """
    version = data.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version >= FILE_VERSION:
        return version
    return FILE_VERSION


def read_envelope(
    path: Path, key: str, *, strict: bool = False
) -> tuple[int, dict, list | None]:
    """Read a list file: ``(version, other top-level keys, the list)``.

    The old bare list reads as version 1 with no other keys. A missing or broken file, or one
    whose ``key`` is not a list, gives ``None`` for the list. Only a missing file counts as no
    file: with ``strict`` (what a save uses) any other :class:`OSError` is raised, so a
    temporary read failure never leads to a rewrite that drops a newer version's data.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return FILE_VERSION, {}, None
    except OSError:
        if strict:
            raise
        return FILE_VERSION, {}, None
    except ValueError:
        return FILE_VERSION, {}, None
    if isinstance(data, list):
        return FILE_VERSION, {}, data
    if not isinstance(data, dict):
        return FILE_VERSION, {}, None
    extras = {k: v for k, v in data.items() if k not in ("version", key)}
    items = data.get(key)
    return _file_version(data), extras, items if isinstance(items, list) else None


def write_envelope(path: Path, key: str, version: int, extras: dict, items: list, prefix: str):
    """Write ``{"version": ..., <extras>, key: items}`` atomically."""
    _write_json_atomic(path, {"version": version, **extras, key: items}, prefix)


def settings_path() -> Path:
    return data_dir() / "app" / "settings.json"


def _valid(data: dict) -> AppSettings:
    settings = AppSettings()
    route = data.get("route")
    if route is None or (isinstance(route, str) and route in ROUTES):
        settings.route = route
    theme = data.get("theme")
    if isinstance(theme, str) and theme in THEMES:
        settings.theme = theme
    rates = data.get("ions_per_s")
    if isinstance(rates, dict):
        for key, value in rates.items():
            if key in RATE_KEYS and _positive(value):
                settings.ions_per_s[key] = float(value)
    refresh = data.get("refresh_seconds")
    low, high = REFRESH_RANGE
    if isinstance(refresh, int) and not isinstance(refresh, bool) and low <= refresh <= high:
        settings.refresh_seconds = refresh
    minutes = data.get("agent_max_minutes")
    low, high = AGENT_MINUTES_RANGE
    if isinstance(minutes, int) and not isinstance(minutes, bool) and low <= minutes <= high:
        settings.agent_max_minutes = minutes
    fraction = data.get("agent_max_core_fraction")
    if _positive(fraction) and fraction <= 1:
        settings.agent_max_core_fraction = float(fraction)
    socket = data.get("agent_socket")
    if isinstance(socket, bool):
        settings.agent_socket = socket
    return settings


def _positive(value) -> bool:
    """True for a finite number above zero (a bool is not a number here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value) and value > 0


def load_settings(path: Path | None = None) -> AppSettings:
    """Return the saved settings, or the defaults for anything missing or broken."""
    path = path or settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppSettings()
    if not isinstance(data, dict):
        return AppSettings()
    return _valid(data)


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    """Write ``settings`` to ``path`` (default: the settings file), atomically."""
    path = path or settings_path()
    data: dict = {}
    version = FILE_VERSION
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        old = None
    if isinstance(old, dict):
        data = dict(old)
        version = _file_version(old)
    data.update(asdict(settings))
    data["version"] = version
    _write_json_atomic(path, {"version": data.pop("version"), **data}, ".settings-")


def _write_json_atomic(path: Path, data, prefix: str) -> None:
    """Write ``data`` as JSON to ``path`` through a temporary file in the same folder.

    The file is replaced in one step, so a crash never leaves half a file behind. The app's
    other JSON files (the user materials) are written the same way.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=prefix, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

"""Set up a private wine prefix that can run SRIM on Linux.

The prefix is pysrim2's own (``srim.paths.wine_prefix()``). The user's
``$WINEPREFIX`` and ``~/.wine`` are never read or modified, and
``WINEPREFIX`` is only ever set in the environment of child processes.

SRIM needs the Visual Basic 5 runtime (``msvbvm50.dll``) and ``comcat.dll``.
They are taken from Microsoft's ``msvbvm50.exe`` self-extractor; winetricks
is not used because its ``vb5run`` verb is broken on current Debian wine.
"""

import hashlib
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from srim.installer.srim_install import _download
from srim.paths import data_dir, wine_prefix

MSVBVM50_URL = "https://download.microsoft.com/download/vb50pro/utility/1/win98/en-us/msvbvm50.exe"
MSVBVM50_NAME = "msvbvm50.exe"
MSVBVM50_SHA256 = "b5f8ea5b9d8b30822a2be2cdcb89cda99ec0149832659ad81f45360daa6e6965"
WINETRICKS_TAG = "20260125"
WINETRICKS_URL = (
    f"https://raw.githubusercontent.com/Winetricks/winetricks/{WINETRICKS_TAG}/src/winetricks"
)
WINETRICKS_SHA256 = "431f82fc74000e6c864409f1d8fb495d696c03928808e3e8acffc45179312a7b"
WINETRICKS_VERBS = ("comdlg32ocx", "msflxgrd", "richtx32", "comctl32ocx", "tabctl32")
SETUP_TIMEOUT_SECONDS = 600
OUTPUT_TAIL_LINES = 20
KILL_TIMEOUT_SECONDS = 15
SHUTDOWN_TIMEOUT_SECONDS = 60
# Off: the controller, USB and Bluetooth drivers (SRIM needs none; they crash without SDL
# on some distros and keep wineserver alive) and winemenubuilder, which would register
# file associations and menu entries for this prefix in the user's desktop. No Mono or
# Gecko install prompts.
DLL_OVERRIDES = "winebus.sys,wineusb.sys,winebth.sys,winemenubuilder.exe=d;mscoree,mshtml="
AEDEBUG_KEY = r"HKLM\Software\Microsoft\Windows NT\CurrentVersion\AeDebug"
DLLS = ("msvbvm50.dll", "comcat.dll")
MARKER_NAME = ".pysrim2-vb5"
# wine's headless display driver: SRIM's windows are drawn into nothing, so no X
# server (Xvfb) is needed. The key as it is written in the prefix's user.reg.
DRIVERS_SECTION = b"[Software\\\\Wine\\\\Drivers]"
HEADLESS_VALUE = b'"Graphics"="null"'
WINE_DOCS = "https://wiki.winehq.org/Download"
WINE_MANUAL_HINT = f"install wine (32-bit support) with your package manager, see {WINE_DOCS}"


class WineSetupError(RuntimeError):
    """The wine prefix could not be set up."""


class WineTimeoutError(WineSetupError):
    """A wine command did not finish in time."""


@dataclass(frozen=True)
class WineStatus:
    wine: str | None
    extractor: str | None
    winetricks: str | None
    downloader: str | None
    prefix_ready: bool


def _find_extractor() -> str | None:
    for name in ("7z", "7zz", "cabextract"):
        if shutil.which(name):
            return name
    return None


def _find_downloader() -> str | None:
    for name in ("wget", "curl", "aria2c"):
        if shutil.which(name):
            return name
    return None


def _system32(prefix: Path) -> Path:
    return Path(prefix) / "drive_c" / "windows" / "system32"


def _syswow64(prefix: Path) -> Path:
    return Path(prefix) / "drive_c" / "windows" / "syswow64"


def _dll_dir(prefix: Path) -> Path:
    """Where SRIM's 32-bit DLLs go: ``syswow64`` in a 64-bit prefix, else ``system32``."""
    return _syswow64(prefix) if _syswow64(prefix).is_dir() else _system32(prefix)


# Library folders that wine builds install their ``<arch>-unix`` folders under.
WINE_LIB_ROOTS = (
    "/usr/lib",
    "/usr/lib64",
    "/usr/lib32",
    "/usr/local/lib",
    "/opt/wine-stable/lib",
    "/opt/wine-devel/lib",
    "/opt/wine-staging/lib",
)


def wine_is_wow64() -> bool:
    """Return True when the installed wine runs 32-bit programs only through WoW64.

    Such builds (Arch, Fedora, Hangover on arm64) have no ``i386-unix`` folder and
    refuse ``WINEARCH=win32``; pysrim2 then makes a 64-bit prefix, and SRIM's
    32-bit DLLs live in its ``syswow64``. Unknown layouts count as classic wine.
    """
    roots = [Path(root) for root in WINE_LIB_ROOTS]
    exe = shutil.which("wine")
    if exe:
        top = Path(os.path.realpath(exe)).parent.parent
        roots += [top / "lib", top / "lib64", top / "lib32"]
    folders = []
    for root in roots:
        folders.append(root / "wine")
        try:
            folders += root.glob("*-linux-gnu/wine")
        except OSError:
            pass
    has_unix = any((f / f"{arch}-unix").is_dir() for f in folders for arch in ("x86_64", "aarch64"))
    has_i386 = any((f / "i386-unix").is_dir() for f in folders)
    return has_unix and not has_i386


def _prefix_ready(prefix: Path) -> bool:
    prefix = Path(prefix)
    return (prefix / MARKER_NAME).is_file() and all(
        (_dll_dir(prefix) / dll).is_file() for dll in DLLS
    )


def _pinned_winetricks() -> str | None:
    """Return the path of the downloaded, verified winetricks, or None if not fetched yet."""
    script = _winetricks_script()
    try:
        return str(script) if script.is_file() and _sha256(script) == WINETRICKS_SHA256 else None
    except OSError:
        return None


def wine_status() -> WineStatus:
    """Report which wine tools are on PATH and whether the prefix is ready."""
    return WineStatus(
        wine=shutil.which("wine"),
        extractor=_find_extractor(),
        winetricks=_pinned_winetricks(),
        downloader=_find_downloader(),
        prefix_ready=_prefix_ready(wine_prefix()),
    )


def wine_env(prefix: Path) -> dict[str, str]:
    """Return a copy of ``os.environ`` that points wine at ``prefix``."""
    env = dict(os.environ)
    env["WINEPREFIX"] = str(prefix)
    # No window ever reaches the user's desktop (the prefix uses the null driver).
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    # An existing prefix keeps its kind; a new one is 32-bit unless wine is WoW64-only.
    if _syswow64(prefix).is_dir():
        env["WINEARCH"] = "win64"
    elif _system32(prefix).is_dir():
        env["WINEARCH"] = "win32"
    else:
        env["WINEARCH"] = "win64" if wine_is_wow64() else "win32"
    env["WINEDEBUG"] = "-all"
    overrides = os.environ.get("WINEDLLOVERRIDES")
    overrides = (overrides or "").rstrip(";")
    ours = f"{overrides};{DLL_OVERRIDES}" if overrides else DLL_OVERRIDES
    env["WINEDLLOVERRIDES"] = ours
    return env


def setup_wine_prefix(prefix: Path, progress: Callable[[str], None] | None = None) -> None:
    """Create a wine prefix at ``prefix`` with what SRIM needs installed.

    The prefix is 32-bit, or 64-bit with WoW64 when wine has no 32-bit Unix side
    (see :func:`wine_is_wow64`).

    That is the OCX components (via winetricks) and the VB5 runtime. Does
    nothing if the prefix was already set up by this function. ``progress`` is
    called with one line of text as each sub-step starts.
    """
    note = progress or (lambda _line: None)
    prefix = Path(prefix)
    if _prefix_ready(prefix):
        return
    if not shutil.which("wine"):
        raise WineSetupError(f"wine is not installed; see {WINE_DOCS}")
    if not _find_downloader():
        install = distro_wine_commands()
        hint = f"; install the packages with: {' && '.join(install)}" if install else ""
        raise WineSetupError(
            f"none of wget, curl or aria2c is installed (winetricks needs one){hint}"
        )
    extractor = _find_extractor()
    if not extractor:
        raise WineSetupError("none of 7z, 7zz or cabextract is installed")

    env = wine_env(prefix)
    with tempfile.TemporaryDirectory(prefix="pysrim2-vb5-") as tmp:
        # Fetch everything first so a network problem fails before wine is touched.
        work = Path(tmp)
        installer = work / MSVBVM50_NAME
        _fetch(MSVBVM50_URL, installer, MSVBVM50_SHA256, MSVBVM50_NAME)
        winetricks = _winetricks_command()
        extracted = work / "out"
        extracted.mkdir()
        _extract(extractor, installer, extracted)
        found = {p.name.lower(): p for p in extracted.rglob("*") if p.is_file()}
        missing = [dll for dll in DLLS if dll not in found]
        if missing:
            raise WineSetupError(f"{missing[0]} not found in {MSVBVM50_NAME}")

        prefix.mkdir(parents=True, exist_ok=True)
        try:
            note("  - creating wine prefix (wineboot)…")
            _run(["wineboot", "-i"], env)
            _disable_crash_debugger(env)
            _wait_for_wineserver(env, note)
            note(
                "  - installing OCX controls with winetricks (downloads; can take several minutes)…"
            )
            cache = data_dir() / "cache" / "winetricks"
            cache.mkdir(parents=True, exist_ok=True)
            _run([*winetricks, "-q", *WINETRICKS_VERBS], {**env, "W_CACHE": str(cache)})
            _wait_for_wineserver(env, note)
        except BaseException:
            # Failure or Ctrl-C: do not leave this prefix's wine processes running.
            _kill_wineserver(env)
            raise

        note("  - installing VB5 runtime DLLs…")
        dll_dir = _dll_dir(prefix)
        dll_dir.mkdir(parents=True, exist_ok=True)
        for dll in DLLS:
            shutil.copyfile(found[dll], dll_dir / dll)
    set_headless(prefix)
    (prefix / MARKER_NAME).write_text("1\n")


def set_headless(prefix: Path) -> bool:
    """Make wine in ``prefix`` use its null display driver, so no X server is needed.

    Writes ``HKCU\\Software\\Wine\\Drivers`` ``Graphics="null"`` straight into the
    prefix's ``user.reg`` (atomically, without starting wine), replacing another
    ``Graphics`` value. Wine must not be running in ``prefix`` (it would write its
    own copy back). Returns whether the file was changed; a prefix without
    ``user.reg`` is left alone.
    """
    reg = Path(prefix) / "user.reg"
    try:
        lines = reg.read_bytes().split(b"\n")
    except FileNotFoundError:
        return False
    header = next(
        (i for i, line in enumerate(lines) if line.split(b" ")[0].rstrip(b"\r") == DRIVERS_SECTION),
        None,
    )
    if header is None:
        if lines and lines[-1] == b"":
            lines.pop()
        stamp = str(int(time.time())).encode()
        lines += [b"", DRIVERS_SECTION + b" " + stamp, HEADLESS_VALUE, b""]
    else:
        end = header + 1
        while end < len(lines) and lines[end].strip() and not lines[end].startswith(b"["):
            end += 1
        values = range(header + 1, end)
        graphics = next((i for i in values if lines[i].startswith(b'"Graphics"=')), None)
        if graphics is None:
            lines.insert(end, HEADLESS_VALUE)
        elif lines[graphics].rstrip(b"\r") == HEADLESS_VALUE:
            return False
        else:
            lines[graphics] = HEADLESS_VALUE
    tmp = reg.with_name(reg.name + ".pysrim2-tmp")
    tmp.write_bytes(b"\n".join(lines))
    os.replace(tmp, reg)
    return True


WINESERVER_PATHS = (
    "/usr/lib/wine/wineserver",
    "/usr/lib/wine/wineserver32",
    "/usr/lib/wine/wineserver64",
    "/usr/lib/x86_64-linux-gnu/wine/wineserver",
    "/usr/lib/i386-linux-gnu/wine/wineserver",
    "/opt/wine-stable/bin/wineserver",
)


def _wineserver() -> str | None:
    """Return the path of ``wineserver``: on PATH, else a known distro location."""
    found = shutil.which("wineserver")
    if found:
        return found
    for candidate in WINESERVER_PATHS:
        if os.access(candidate, os.X_OK) and Path(candidate).is_file():
            return candidate
    return None


def _kill_wineserver(env: dict[str, str]) -> bool:
    """Stop the wineserver of the private prefix in ``env`` (``wineserver -k``); never raises.

    Returns whether a kill was attempted (a wineserver executable was found).
    """
    server = _wineserver()
    if not server:
        return False
    try:
        subprocess.run(
            [server, "-k"],
            env=env,
            timeout=KILL_TIMEOUT_SECONDS,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        pass
    return True


def _disable_crash_debugger(env: dict[str, str]) -> None:
    """Empty wine's ``AeDebug`` debugger so a crashing wine process never waits on winedbg.

    Best effort: a failure here is not an error (Ctrl-C still propagates).
    """
    cmd = ["wine", "reg", "add", AEDEBUG_KEY, "/v", "Debugger", "/t", "REG_SZ"]
    try:
        _run([*cmd, "/d", "", "/f"], env, timeout=SHUTDOWN_TIMEOUT_SECONDS)
    except WineSetupError:
        pass


def _wait_for_wineserver(env: dict[str, str], note: Callable[[str], None] | None = None) -> None:
    """Wait until wine's background processes finish (``wineserver -w``).

    Ubuntu does not put ``wineserver`` on PATH; if it cannot be found, ask
    wine to end its session instead. If wine does not shut down within
    ``SHUTDOWN_TIMEOUT_SECONDS`` (a crashed driver host can keep it alive),
    stop it with ``wineserver -k`` and carry on.
    """
    server = _wineserver()
    try:
        if server:
            _run([server, "-w"], env, timeout=SHUTDOWN_TIMEOUT_SECONDS)
        else:
            _run(["wine", "wineboot", "--end-session"], env, timeout=SHUTDOWN_TIMEOUT_SECONDS)
            _wait_until_no_wineserver()
    except WineTimeoutError:
        killed = _kill_wineserver(env)
        if note:
            note(
                "  - wine did not shut down by itself; "
                + ("stopped it" if killed else "carrying on (no wineserver found to stop)")
            )


def _wait_until_no_wineserver(timeout: float = 30.0) -> None:
    """Poll (at most ``timeout`` seconds) until no ``wineserver`` process is left.

    Needs ``pgrep``; without it there is nothing to poll and we return. It may
    also wait for servers of other prefixes, which is harmless: it is capped.
    """
    pgrep = shutil.which("pgrep")
    if not pgrep:
        return
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = subprocess.run([pgrep, "-x", "wineserver"], stdout=subprocess.DEVNULL)
        if found.returncode != 0:
            return
        time.sleep(0.5)


def _run(cmd: list[str], env: dict[str, str], timeout: float = SETUP_TIMEOUT_SECONDS) -> None:
    """Run ``cmd``; on failure raise WineSetupError with the tail of its output.

    Output goes to a temporary file, not a pipe: wine starts ``wineserver`` as a
    daemon that inherits the child's stdout, and a pipe would stay open (and
    block us) until that daemon exits.
    """
    with tempfile.TemporaryFile() as log:
        try:
            subprocess.run(
                cmd,
                env=env,
                check=True,
                timeout=timeout,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            message = f"{' '.join(cmd)} failed: {exc}"
            log.seek(0)
            output = log.read().decode(errors="replace")
            if not output.strip():
                output = getattr(exc, "output", None) or ""
                if isinstance(output, bytes):
                    output = output.decode(errors="replace")
            if output.strip():
                tail = "\n".join(output.strip().splitlines()[-OUTPUT_TAIL_LINES:])
                message += f"\nLast output:\n{tail}"
            error = (
                WineTimeoutError if isinstance(exc, subprocess.TimeoutExpired) else WineSetupError
            )
            raise error(message) from exc


def _winetricks_script() -> Path:
    """Return where pysrim2's pinned copy of winetricks lives (it may not exist yet)."""
    return data_dir() / "cache" / f"winetricks-{WINETRICKS_TAG}"


def _winetricks_command() -> list[str]:
    """Return the command that runs winetricks: always our pinned, verified copy.

    A winetricks on PATH is never used: old copies do not know the verbs we need.
    """
    script = _winetricks_script()
    if not script.is_file() or _sha256(script) != WINETRICKS_SHA256:
        script.parent.mkdir(parents=True, exist_ok=True)
        _fetch(WINETRICKS_URL, script, WINETRICKS_SHA256, "winetricks")
    bash = shutil.which("bash")
    if not bash:
        raise WineSetupError("bash is required to run winetricks but was not found")
    return [bash, str(script)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fetch(url: str, target: Path, sha256: str, name: str) -> None:
    """Download ``url`` to ``target`` and check its SHA-256."""
    part = target.with_name(target.name + ".part")
    try:
        _download(url, part)
        actual = _sha256(part)
        if actual != sha256:
            raise WineSetupError(f"SHA-256 mismatch for {name}: expected {sha256}, got {actual}")
        os.replace(part, target)
    except (OSError, ValueError) as exc:
        raise WineSetupError(f"could not download {url}: {exc}") from exc
    finally:
        part.unlink(missing_ok=True)


def _extract(extractor: str, installer: Path, out: Path) -> None:
    if extractor == "cabextract":
        cmd = [extractor, "-q", "-d", str(out), str(installer)]
    else:
        cmd = [extractor, "e", "-y", f"-o{out}", str(installer), "MSVBVM50.DLL", "COMCAT.DLL"]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, timeout=SETUP_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as exc:
        raise WineSetupError(f"could not extract {MSVBVM50_NAME} with {extractor}: {exc}") from exc


def distro_ids(os_release: Path = Path("/etc/os-release")) -> list[str]:
    """Return the ``ID`` and ``ID_LIKE`` words of ``os_release`` (empty if unreadable)."""
    ids: list[str] = []
    try:
        text = Path(os_release).read_text()
    except OSError:
        return []
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key in ("ID", "ID_LIKE"):
            ids += value.strip().strip("\"'").lower().split()
    return ids


def distro_wine_commands(os_release: Path = Path("/etc/os-release")) -> list[str]:
    """Return the shell commands that install wine on this distribution.

    The list is empty for distributions we do not know; see ``WINE_DOCS``.
    """
    ids = distro_ids(os_release)
    if "debian" in ids or "ubuntu" in ids:
        return [
            "sudo dpkg --add-architecture i386",
            "sudo apt-get update",
            "sudo apt-get install -y wine wine32:i386 7zip cabextract unzip curl",
        ]
    if "fedora" in ids:
        return ["sudo dnf install -y wine cabextract unzip curl"]
    # IDs seen: opensuse-tumbleweed, opensuse-leap; ID_LIKE "opensuse suse".
    if any(i.startswith("opensuse") or "suse" in i for i in ids):
        return ["sudo zypper install -y wine cabextract unzip curl"]
    # Arch: untested, package names taken from the Arch wiki/package list.
    if "arch" in ids:
        return ["sudo pacman -S --needed wine cabextract unzip curl"]
    return []

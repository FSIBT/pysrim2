"""Time SRIM runs and fingerprint their output, for comparing wine set-ups.

    python bench.py LABEL [--cases boron200,boron2000,ni_cascade] [--repeat 3] [--out DIR]
                          [--display xvfb|null] [--parallel N]

Writes ``<out>/<label>.json``: per case the wall time of each repeat (the whole
``TRIM.run()``: prefix clone, wine start, TRIM, parsing) and a fingerprint of the
output. With a fixed seed, identical fingerprints mean bit-identical physics; a
different hash with close summary numbers points at floating point (x87) differences.

``--display null`` is for pysrim2 0.12 and older, which ran wine under
``xvfb-run`` (newer versions are always headless). It runs wine without any X
server: ``xvfb-run`` is hidden from pysrim2 and a copy of the wine prefix gets
wine's headless driver
(``HKCU\\Software\\Wine\\Drivers``, ``Graphics=null``); the label gets ``-null``.
The prefix pysrim2 normally uses is never changed. ``--parallel N`` starts N copies
of the case at once (like a scan with N workers) and times the whole batch; the
label gets ``-pN``.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from srim import TRIM, Ion, Layer, Target
from srim.analysis import implant_summary

CASES = {
    # The reference case of the README (mean depth about 282 A).
    "boron200": dict(
        ion=("B", 20e3),
        layers=[("Au", 19.3, 1000.0), ("Si", 2.33, 10000.0)],
        ions=200,
        calculation=1,
        angle=7.0,
    ),
    "boron2000": dict(
        ion=("B", 20e3),
        layers=[("Au", 19.3, 1000.0), ("Si", 2.33, 10000.0)],
        ions=2000,
        calculation=1,
        angle=7.0,
    ),
    # Full cascades: most time is spent in TRIM's own physics loop.
    "ni_cascade": dict(
        ion=("Ni", 500e3), layers=[("Ni", 8.9, 20000.0)], ions=100, calculation=2, angle=0.0
    ),
}
SEED = 12345
NULL_DISPLAY = "PYSRIM2_BENCH_NULL_DISPLAY"


def _hide_xvfb() -> None:
    """Make pysrim2 run ``wine`` directly (it uses ``xvfb-run`` only when it finds one)."""
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        os.environ.pop(name, None)
    which = shutil.which
    shutil.which = lambda name, *a, **k: None if name == "xvfb-run" else which(name, *a, **k)


if os.environ.get(NULL_DISPLAY):  # also in the --parallel worker processes
    _hide_xvfb()


def null_display_prefix(workdir: Path) -> Path:
    """A copy of pysrim2's wine prefix that uses wine's headless (null) display driver."""
    from srim.installer.wine import _kill_wineserver, wine_env
    from srim.paths import wine_prefix

    prefix = workdir / "wine"
    shutil.copytree(wine_prefix(), prefix, symlinks=True)
    env = wine_env(prefix)
    key = r"HKCU\Software\Wine\Drivers"
    subprocess.run(
        ["wine", "reg", "add", key, "/v", "Graphics", "/d", "null", "/f"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=300,
    )
    _kill_wineserver(env)
    return prefix


def _data_rows(path: Path) -> bytes:
    """The numeric rows of an output file (no header: it holds dates and timings)."""
    rows = []
    for line in path.read_bytes().splitlines():
        parts = line.split()
        if parts and all(_is_number(p) for p in parts):
            rows.append(b" ".join(parts))
    return b"\n".join(rows)


def _is_number(token: bytes) -> bool:
    try:
        float(token.replace(b",", b"."))
    except ValueError:
        return False
    return True


def _find(directory: Path, name: str) -> Path | None:
    for path in (directory / name, directory / "SRIM Outputs" / name):
        if path.is_file():
            return path
    return None


def run_case(name: str) -> tuple[float, dict]:
    case = CASES[name]
    target = Target([Layer.from_formula(f, density=d, width=w) for f, d, w in case["layers"]])
    trim = TRIM(
        target,
        Ion(case["ion"][0], energy=case["ion"][1]),
        number_ions=case["ions"],
        calculation=case["calculation"],
        angle_ions=case["angle"],
        ranges=1,
        random_seed=SEED,
    )
    start = time.perf_counter()
    results = trim.run()
    seconds = time.perf_counter() - start
    directory = Path(results.directory)
    hashes = {}
    for out in ("RANGE_3D.txt", "RANGE.txt", "VACANCY.txt", "IONIZ.txt"):
        path = _find(directory, out)
        hashes[out] = hashlib.sha256(_data_rows(path)).hexdigest()[:16] if path else None
    summary = implant_summary(results.range3d.df)
    finger = {
        "hashes": hashes,
        "mean_depth_A": summary["mean_depth_A"],
        "straggle_depth_A": summary["straggle_depth_A"],
        "n_ions": summary["n_ions"],
    }
    return seconds, finger


def run_batch(name: str, parallel: int) -> tuple[float, dict]:
    """Run ``parallel`` copies of a case at once; the wall time of the whole batch."""
    if parallel == 1:
        return run_case(name)
    with ProcessPoolExecutor(parallel, mp_context=get_context("spawn")) as pool:
        list(pool.map(_noop, range(parallel)))  # start the workers before the clock
        start = time.perf_counter()
        done = list(pool.map(run_case, [name] * parallel))
        seconds = time.perf_counter() - start
    fingers = [finger for _, finger in done]
    if any(f != fingers[0] for f in fingers):
        raise RuntimeError("the parallel copies gave different results")
    return seconds, fingers[0]


def _noop(_):
    return None


def environment() -> dict:
    env = {"machine": platform.machine(), "python": platform.python_version()}
    for cmd, key in ((["wine", "--version"], "wine"),):
        try:
            env[key] = subprocess.run(
                cmd, capture_output=True, text=True, timeout=60
            ).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            env[key] = None
    try:
        env["cpu"] = next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith(("model name", "Model"))
        )
    except (OSError, StopIteration):
        env["cpu"] = platform.processor()
    return env


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("--cases", default="boron200,boron2000,ni_cascade")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out", default="results")
    parser.add_argument("--display", choices=("xvfb", "null"), default="xvfb")
    parser.add_argument("--parallel", type=int, default=1)
    args = parser.parse_args()
    if args.display == "null":
        args.label += "-null"
        # Next to the real prefix, so the runs' clones can hard-link (same file system).
        from srim.paths import wine_prefix

        workdir = Path(tempfile.mkdtemp(prefix="bench-", dir=wine_prefix().parent))
        os.environ["PYSRIM2_WINEPREFIX"] = str(null_display_prefix(workdir))
        os.environ[NULL_DISPLAY] = "1"
        _hide_xvfb()
    if args.parallel > 1:
        args.label += f"-p{args.parallel}"
    report = {
        "label": args.label,
        "env": environment(),
        "display": args.display,
        "parallel": args.parallel,
        "cases": {},
    }
    for name in args.cases.split(","):
        times, fingers = [], []
        for i in range(args.repeat):
            try:
                seconds, finger = run_batch(name, args.parallel)
            except Exception as exc:  # report and go on: a failing set-up is a result too
                report["cases"][name] = {"error": f"{type(exc).__name__}: {exc}"[:2000]}
                print(f"{args.label} {name}: FAILED {exc}", flush=True)
                break
            times.append(round(seconds, 2))
            fingers.append(finger)
            print(
                f"{args.label} {name} #{i + 1}: {seconds:.1f} s "
                f"mean depth {finger['mean_depth_A']:.2f} A",
                flush=True,
            )
        else:
            same = all(f == fingers[0] for f in fingers)
            report["cases"][name] = {
                "seconds": times,
                "best": min(times),
                "repeatable": same,
                "fingerprint": fingers[0],
            }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{args.label}.json").write_text(json.dumps(report, indent=2) + "\n")
    shutil.rmtree(Path("__pycache__"), ignore_errors=True)
    if args.display == "null":
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()

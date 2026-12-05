"""Split a calculation into batches with recorded seeds and merge the results.

``run_batches(spec, n_ions=10000, batch_ions=1000, seed=1)`` runs ten TRIM calculations
of 1000 ions, each with its own deterministic seed, and returns a :class:`MergedResults`
that behaves like :class:`srim.output.Results` for the table extractors
(``to_dataframes()``, ``.range3d.df`` ...).
"""

import contextlib
import hashlib
import math
import os
import random
import shutil
import tempfile
import time
from concurrent.futures import (
    FIRST_EXCEPTION,
    ProcessPoolExecutor,
    ThreadPoolExecutor,
    wait,
)
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .._deprecation import deprecated_alias, keyword_only, warn_renamed
from .._renames import translate_frame, written_before_015
from ..output._names import RENAMED_ATTRIBUTES
from ..output._names import TABLES as _TABLES

#: largest seed handed to SRIM (a signed 32-bit integer; pysrim2 itself accepts any
#: non-negative integer, but SRIM's own limit is undocumented, so this stays conservative)
MAX_SEED = 2**31 - 1

#: the files of a batched point's folder (see :func:`write_point_record`)
RUN_FILE = "run.yaml"
UNITS_FILE = "units.csv"
BINS_FILE = "beam_bins.csv"
BATCHES_DIR = "batches"
UNIT_COLUMNS = ("unit", "beam_batch", "bin", "n_ions", "seed")
#: the live record of a batched point while it runs (the same files, with ``.live``): it lists
#: the finished units so far, and the final record replaces it (see :func:`write_point_record`)
RUN_LIVE_FILE = "run.live.yaml"
UNITS_LIVE_FILE = "units.live.csv"
BINS_LIVE_FILE = "beam_bins.live.csv"
LIVE_FILES = (RUN_LIVE_FILE, UNITS_LIVE_FILE, BINS_LIVE_FILE)

_PER_ION = ("range3d", "exyz", "backscat", "transmit", "sputter")
_PROFILES = ("ioniz", "vacancy", "novac", "e2recoil", "phonon", "range")


def derive_seed(base_seed, batch_index):
    """Seed of batch ``batch_index`` for the base seed ``base_seed``.

    ``int(SHA-256(f"{base_seed}:{batch_index}"))`` of the first 8 bytes, modulo
    ``2**31 - 1``, plus one: a value in ``1 .. 2**31 - 1``. It only uses integer
    arithmetic and a fixed hash, so it is the same on every Python version and platform.
    Batch 0 does *not* reuse ``base_seed``: all batches are derived the same way, which
    makes them independent of the number of batches.
    """
    if int(base_seed) < 0 or int(batch_index) < 0:
        raise ValueError("base_seed and batch_index must be non-negative")
    digest = hashlib.sha256(f"{int(base_seed)}:{int(batch_index)}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % MAX_SEED + 1


@dataclass
class BatchInfo:
    """One batch: its ``index``, ``seed``, number of ions and ``summary``
    (:func:`srim.analysis.implant_summary` of its ``RANGE_3D.txt``; ``None`` without).

    ``columns`` are extra columns of the merged per-ion tables, put right after ``batch`` in
    the order given (a binned beam's unit has its beam batch, bin and bin value)."""

    index: int
    seed: int
    n_ions: int
    summary: dict | None = None
    directory: str | None = field(default=None, repr=False)
    columns: dict | None = field(default=None, repr=False)


#: Windows refuses :func:`os.replace` while a reader has the file open: the replace is tried
#: again this many times, :data:`_REPLACE_DELAY` seconds apart, before the write fails
_REPLACE_RETRIES = 3
_REPLACE_DELAY = 0.05


def _write_atomic(path, write):
    """Write ``path`` as a whole: ``write(temporary)`` writes a file in the same folder, which
    then replaces ``path`` in one step (:func:`os.replace`), so a reader never sees half of it.
    The temporary file is removed when the write fails."""
    path = Path(path)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        write(temporary)
        for attempt in range(_REPLACE_RETRIES + 1):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == _REPLACE_RETRIES:
                    raise
                time.sleep(_REPLACE_DELAY)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_run_file(folder, spec, provenance=None) -> None:
    """Record a point that is not batched: its ``run.yaml``, the spec it ran, written atomically.

    Readers find a point's outputs by this file (or by ``units.csv``, which a batched point has),
    so an unbatched point has it too. A ``run.yaml`` that is already there is kept as it is: the
    run wrote it with its provenance (the SRIM build, the times), which a rewrite would lose.
    """
    folder = Path(folder)
    if (folder / RUN_FILE).is_file():
        return
    folder.mkdir(parents=True, exist_ok=True)
    _write_atomic(folder / RUN_FILE, lambda path: spec.to_yaml(path, provenance=provenance))


def write_point_record(folder, spec, units, beam_bins=None, provenance=None, live=False):
    """Record a batched point in its folder, so that :func:`srim.beam.open_results` can merge it.

    Writes ``run.yaml`` (``spec``: the point's run spec with the total ions and the point's
    seed), ``units.csv`` and, with ``beam_bins`` (the table of
    :func:`srim.beam.binned.bins_frame`), ``beam_bins.csv``. ``units`` lists the finished units
    as ``(unit, beam_batch, bin, n_ions, seed)``; ``bin`` is None for a plain batch (an empty
    cell), and a plain batch is its own beam batch.

    With ``live``, the same records are written under the names in :data:`LIVE_FILES` (the
    live record of a point that is still running). Every file is replaced atomically, so a
    reader sees the previous version of a file or the new one. The files are written in the
    order spec, bins, units, so a reader that reads the units first, then the spec and bins,
    never has units newer than the spec and bins it reads. The final record is written without
    ``live``; the caller removes the live files then (:func:`remove_live_files`).
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    run_name, units_name, bins_name = (
        (RUN_LIVE_FILE, UNITS_LIVE_FILE, BINS_LIVE_FILE)
        if live
        else (RUN_FILE, UNITS_FILE, BINS_FILE)
    )
    _write_atomic(folder / run_name, lambda path: spec.to_yaml(path, provenance=provenance))
    if beam_bins is not None:
        _write_atomic(folder / bins_name, lambda path: beam_bins.to_csv(path, index=False))
    frame = pd.DataFrame(list(units), columns=list(UNIT_COLUMNS))
    frame = frame.astype("Int64")
    # the units are written last: a reader that reads them first never sees them newer than
    # the spec and bins it reads after (see :func:`srim.beam.open_results`)
    _write_atomic(folder / units_name, lambda path: frame.to_csv(path, index=False))


def has_live_record(folder) -> bool:
    """True when the folder of a batched point has its live record (its run and units)."""
    folder = Path(folder)
    return (folder / RUN_LIVE_FILE).is_file() and (folder / UNITS_LIVE_FILE).is_file()


def remove_live_files(folder) -> None:
    """Remove the live record of a point's folder, if it has one, and the temporary files a
    crashed write left beside it (see :func:`_write_atomic`)."""
    folder = Path(folder)
    for name in LIVE_FILES:
        (folder / name).unlink(missing_ok=True)
        for leftover in folder.glob(f"{name}.*.tmp"):
            leftover.unlink(missing_ok=True)


def _check_same_bins(frames, name):
    first = frames[0]
    for frame in frames[1:]:
        if list(frame.columns) != list(first.columns) or len(frame) != len(first):
            raise ValueError(f"cannot merge {name!r}: the batches have different columns or bins")
        if not np.allclose(frame["depth_nm"], first["depth_nm"], rtol=1e-9, atol=0.0):
            raise ValueError(f"cannot merge {name!r}: the batches have different depth bins")


def _split(frame, chunk_rows):
    """``frame`` in consecutive pieces of ``chunk_rows`` rows (one piece if it is empty)"""
    if len(frame) == 0:
        return iter([frame])
    return (frame.iloc[start : start + chunk_rows] for start in range(0, len(frame), chunk_rows))


def _as_merged(frame, info, offset):
    """A batch's rows as part of the merged table: ``ion_number`` numbered from ``offset``, the
    ``batch`` index and the batch's columns (bins) after it. Copies ``frame``."""
    frame = frame.copy()
    frame["ion_number"] = frame["ion_number"] + offset
    frame.insert(1, "batch", info.index)
    for position, (name, value) in enumerate((info.columns or {}).items(), start=2):
        frame.insert(position, name, value)
    return frame


class _MergedTable:
    """Merged output with the ``.df`` / ``.metadata`` interface of the single-run outputs."""

    def __init__(self, merged, name, kind):
        self._merged = merged
        self._name = name
        self._kind = kind
        self._df = None

    def _parts(self):
        return [getattr(p, self._name) for p in self._merged._parts]

    @property
    def df(self):
        """Merged :class:`pandas.DataFrame` (built on first access, then cached; each call
        returns a copy, so a caller's edit does not change later calls)"""
        if self._df is None:
            self._df = self._build()
        return self._df.copy()

    def _build(self):
        parts = self._parts()
        frames = [p.df for p in parts]
        if self._kind == "profile":
            _check_same_bins(frames, self._name)
            weights = np.array([b.n_ions for b in self._merged.batches], dtype=float)
            weights /= weights.sum()
            result = frames[0].copy()
            for column in result.columns:
                if column != "depth_nm":
                    result[column] = sum(
                        w * f[column].to_numpy() for w, f in zip(weights, frames, strict=True)
                    )
            return result
        offset = 0
        out = []
        for info, frame in zip(self._merged.batches, frames, strict=True):
            out.append(_as_merged(frame, info, offset))
            offset += info.n_ions
        return pd.concat(out, ignore_index=True)

    def iter_chunks(self, chunk_rows=50_000):
        """The merged table in chunks of up to ``chunk_rows`` rows, as ``.df`` (the chunks of
        the batches in batch order, see :meth:`srim.output.Range3D.iter_chunks`).

        Batches whose bin columns differ (no scan makes such batches) are merged by
        :attr:`df`, which unions their columns and may change their dtypes; then the whole
        table is built once and only the writing is in chunks. Depth profiles are small and
        come as one chunk."""
        if int(chunk_rows) < 1:
            raise ValueError("chunk_rows must be a positive integer")
        if self._kind == "profile":
            return iter([self.df])
        if not self._same_batch_columns():
            return _split(self.df, chunk_rows)
        return self._chunks(chunk_rows)

    def _same_batch_columns(self):
        """True when every batch adds the same columns, with the same value types, so that
        the chunks of each batch have the columns of the merged table"""
        layouts = {
            tuple((name, type(value).__name__) for name, value in (info.columns or {}).items())
            for info in self._merged.batches
        }
        return len(layouts) <= 1

    def _chunks(self, chunk_rows):
        offset = 0
        rows = 0
        for info, part in zip(self._merged.batches, self._parts(), strict=True):
            for frame in part.iter_chunks(chunk_rows):
                frame = _as_merged(frame, info, offset)
                frame.index = pd.RangeIndex(rows, rows + len(frame))
                rows += len(frame)
                yield frame
            offset += info.n_ions

    @property
    def metadata(self):
        """Metadata of the first batch with the total ``n_ions``, all ``seeds`` and
        the ``source`` of every batch"""
        parts = self._parts()
        meta = dict(parts[0].metadata)
        meta["n_ions"] = self._merged.n_ions
        meta["seeds"] = self._merged.seeds
        meta["source"] = [p.metadata.get("source") for p in parts]
        return meta

    @property
    def n_ions(self):
        return self._merged.n_ions

    num_ions = deprecated_alias("n_ions", "num_ions")


class _MergedCollision:
    """``collision`` of all batches, streamed: events are read batch after batch."""

    def __init__(self, merged):
        self._merged = merged

    def iter_events(self):
        """Events of every batch in order; ``ion_number`` is the global ion number and
        ``batch`` the batch index."""
        offset = 0
        for info, part in zip(self._merged.batches, self._merged._parts, strict=True):
            for event in part.collision.iter_events():
                event = dict(event)
                event["ion_number"] += offset
                event["batch"] = info.index
                event.update(info.columns or {})
                yield event
            offset += info.n_ions

    @property
    def df(self):
        """All events as one DataFrame (loads everything; prefer :meth:`iter_events`)"""
        return pd.DataFrame(list(self.iter_events()))

    @property
    def metadata(self):
        return {
            "source": [p.collision.metadata.get("source") for p in self._merged._parts],
            "seeds": self._merged.seeds,
            "n_ions": self._merged.n_ions,
        }


class MergedResults:
    """Results of :func:`run_batches`, with the surface of :class:`srim.output.Results`.

    Attributes ``ioniz``, ``vacancy``, ``novac``, ``e2recoil``, ``phonon``, ``range``
    (depth profiles: ion-count-weighted means of the batches, which must have identical
    depth bins) and ``range3d``, ``exyz``, ``backscat``, ``transmit``, ``sputter``
    (per-ion tables: concatenated; ``ion_number`` is the global ion number, ``batch`` the batch
    index) each have ``.df`` and ``.metadata``; an output that is absent is ``None``.
    ``collision`` is streamed over the batches (``collision.iter_events()``).
    ``etorecoils`` and ``phonons`` are deprecated aliases of ``e2recoil`` and ``phonon``.

    ``batches`` lists the :class:`BatchInfo`, ``seeds`` the seeds, ``spec`` the run spec
    (dict) with the total ion count and the base seed. Use ``close()`` or ``with`` to
    release the underlying results (and delete their run directories).
    """

    def __init__(self, folder):
        """Open a finished batched point folder (``<scan folder>/points/<id>``).

        The folder holds ``run.yaml``, ``units.csv``, optionally ``beam_bins.csv`` and the
        batches in ``batches/<unit>/``, exactly as :func:`srim.beam.open_results` reads them.

        Raises
        ------
        ValueError
            when ``folder`` is not a finished batched point (no ``units.csv`` or ``run.yaml``)
        """
        folder = Path(folder)
        missing = [n for n in (RUN_FILE, UNITS_FILE) if not (folder / n).is_file()]
        if missing:
            raise ValueError(
                f"{folder} is not a finished batched point: no {' and no '.join(missing)}"
            )
        parts, infos, spec, bins = _read_point(folder, RUN_FILE, UNITS_FILE, BINS_FILE)
        self._setup(parts, infos, spec.to_dict(), spec.seed, True, None, bins)

    @classmethod
    def _from_batches(
        cls,
        parts,
        batches,
        spec=None,
        base_seed=None,
        keep_per_ion=True,
        tmpdir=None,
        beam_bins=None,
    ):
        """Merge already opened ``parts`` (``Results``-like) described by ``batches``.

        What :func:`run_batches`, the scan executor and the beam runner use; ``spec`` is the
        run spec as a dict, ``tmpdir`` a folder that :meth:`close` deletes.
        """
        self = cls.__new__(cls)
        self._setup(parts, batches, spec, base_seed, keep_per_ion, tmpdir, beam_bins)
        return self

    def _setup(self, parts, batches, spec, base_seed, keep_per_ion, tmpdir, beam_bins):
        self._parts = list(parts)
        self.batches = list(batches)
        self.spec = spec
        self.base_seed = base_seed
        #: the bins of a binned beam (:func:`srim.beam.binned.bins_frame`), None otherwise
        self.beam_bins = beam_bins
        self._tmpdir = tmpdir
        self._tables = {}
        for name in _PROFILES + _PER_ION:
            if name in _PER_ION and not keep_per_ion:
                continue
            attribute = _TABLES[name]
            if all(getattr(p, attribute, None) is not None for p in self._parts):
                kind = "profile" if name in _PROFILES else "per_ion"
                self._tables[name] = _MergedTable(self, attribute, kind)
        if keep_per_ion and all(getattr(p, "collision", None) is not None for p in self._parts):
            self._tables["collision"] = _MergedCollision(self)

    def __getattr__(self, name):
        tables = self.__dict__.get("_tables")
        if tables is not None:
            if name in RENAMED_ATTRIBUTES:
                warn_renamed(name, RENAMED_ATTRIBUTES[name])
                name = RENAMED_ATTRIBUTES[name]
            if name in tables:
                return tables[name]
            if name in _PROFILES + _PER_ION + ("collision",):
                return None
        raise AttributeError(name)

    @property
    def seeds(self):
        """Seed of every batch, in order"""
        return [b.seed for b in self.batches]

    @property
    def n_ions(self):
        """Total number of ions"""
        return sum(b.n_ions for b in self.batches)

    @property
    def metadata(self):
        return {
            "n_ions": self.n_ions,
            "base_seed": self.base_seed,
            "seeds": self.seeds,
            "batch_ions": [b.n_ions for b in self.batches],
        }

    @keyword_only(1, ("include",))
    def to_dataframes(self, *, include=None):
        """Tables as DataFrames; same selection rules as
        :meth:`srim.output.Results.to_dataframes`"""
        from .._export import _select

        return {name: out.df for name, out in _select(self, include).items()}

    @keyword_only(2, ("spec", "include", "chunk_rows"))
    def to_parquet(self, directory, *, spec=None, include=None, chunk_rows=100_000):
        """As :meth:`srim.output.Results.to_parquet`"""
        from .._export import results_to_parquet

        return results_to_parquet(
            self, directory, self.spec if spec is None else spec, include, chunk_rows
        )

    @keyword_only(2, ("spec", "include", "chunk_rows"))
    def to_hdf5(self, path, *, spec=None, include=None, chunk_rows=100_000):
        """As :meth:`srim.output.Results.to_hdf5`"""
        from .._export import results_to_hdf5

        return results_to_hdf5(self, path, self.spec if spec is None else spec, include, chunk_rows)

    @keyword_only(2, ("spec", "include", "chunk_rows"))
    def to_csv(self, directory, *, spec=None, include=None, chunk_rows=100_000):
        """As :meth:`srim.output.Results.to_csv`"""
        from .._export import results_to_csv

        return results_to_csv(
            self, directory, self.spec if spec is None else spec, include, chunk_rows
        )

    def close(self):
        """Close every underlying result (deleting their run directories)"""
        parts, self._parts = self._parts, []
        for part in parts:
            close = getattr(part, "close", None)
            if close is not None:
                close()
        tmpdir, self._tmpdir = self._tmpdir, None
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _bin_columns(row, bins):
    """The per-ion columns of a binned unit (None for a plain batch)."""
    from ..spec import SpecError

    if bins is None:
        return None
    if pd.isna(row.bin):
        raise SpecError(f"unit {row.unit} of a binned point has no bin")
    k = int(row.bin)
    match = bins.loc[bins["bin"] == k]
    if match.empty:
        raise SpecError(f"bin {k} of unit {row.unit} is not in {BINS_FILE}")
    return {
        "beam_batch": int(row.beam_batch),
        "bin": k,
        "bin_energy_keV": float(match["energy_keV"].iloc[0]),
        "bin_angle_deg": float(match["angle_deg"].iloc[0]),
    }


def _read_point(folder, run_name, units_name, bins_name):
    """``(parts, infos, spec, bins)`` of a batched point folder (the one reader).

    The units are read first, then the spec and the bins (the writer replaces them in the
    order spec, bins, units): the spec and bins read are never older than the units.
    """
    from ..output import Results
    from ..spec import RunSpec

    # tables of a point written before 0.15 have the old names and units: translate them here,
    # the one reader of batched points (open_results and MergedResults(folder) both use it)
    old = written_before_015(folder / run_name)  # newer points are read as they are
    units = pd.read_csv(folder / units_name)
    units = translate_frame(units) if old else units
    spec = RunSpec.from_yaml(folder / run_name)
    bins = pd.read_csv(folder / bins_name) if (folder / bins_name).is_file() else None
    if bins is not None and old:
        bins = translate_frame(bins)
    parts, infos = [], []
    try:
        for row in units.itertuples(index=False):
            directory = folder / BATCHES_DIR / str(int(row.unit))
            columns = _bin_columns(row, bins)
            parts.append(Results(str(directory)))
            infos.append(
                BatchInfo(
                    int(row.unit),
                    int(row.seed),
                    int(row.n_ions),
                    directory=str(directory),
                    columns=columns,
                )
            )
    except BaseException:
        for part in parts:
            part.close()
        raise
    return parts, infos, spec, bins


def _default_runner(spec):
    from ..srim import TRIM

    return TRIM.from_spec(spec).run()


def _run_to_directory(spec_dict, directory, runner=None):
    """Worker of the process pool: run, leave the outputs in ``directory``.

    Results objects cannot cross process boundaries, so the parent re-opens the directory.
    A custom ``runner`` (must be picklable) returns a ``Results``; its directory is copied.
    """
    from ..spec import RunSpec

    spec = RunSpec.from_dict(spec_dict)
    if runner is None:
        from ..srim import TRIM

        TRIM.from_spec(spec).run(output_dir=directory).close()
    else:
        results = runner(spec)
        try:
            shutil.copytree(results.directory, directory)
        finally:
            results.close()
    return directory


def run_batches(
    spec,
    n_ions,
    batch_ions,
    seed=None,
    *,
    runner=None,
    workers=None,
    keep_per_ion=True,
    parallel=None,
    pool=None,
):
    """Run ``n_ions`` ions as batches of ``batch_ions`` ions and merge the results.

    Parameters
    ----------
    spec : :class:`srim.spec.RunSpec`
        the calculation; its ``number_ions`` and ``seed`` are replaced per batch
    n_ions, batch_ions : :obj:`int`
        total ions and ions per batch; there are ``ceil(n_ions / batch_ions)`` batches,
        the last one smaller if needed
    seed : :obj:`int`, optional
        base seed; batch ``i`` runs with ``derive_seed(seed, i)``. Default: a random
        base seed (recorded in the result)
    runner : callable, optional
        ``runner(spec) -> Results`` (anything with the output attributes and ``close()``).
        Default: ``TRIM.from_spec(spec).run()``; for tests or custom back ends. With
        ``workers > 1`` it is called from several threads and must be thread-safe.
    workers : :obj:`int` or executor, optional
        number of batches running at once (default: one after the other). The default
        runner uses a process pool, a custom ``runner`` a thread pool. Instead of a
        number, pass a :class:`concurrent.futures.Executor` (or anything with ``submit``): the
        batches are submitted to it and it is left running afterwards. A
        :class:`~concurrent.futures.ProcessPoolExecutor` needs a picklable ``runner`` (whose
        results have a ``directory`` that is copied) and, on macOS, Windows and Python 3.14
        (spawn or forkserver), the calling script must be guarded by
        ``if __name__ == "__main__":``. When the first batch fails, batches that have not
        started are cancelled; running ones finish.
    keep_per_ion : :obj:`bool`
        if False the per-ion tables (``range3d``, ``exyz`` ...) and ``collision`` are not
        provided by the result (``None``); the batch summaries are still computed.
    parallel : :obj:`int`, optional
        deprecated, use ``workers``.
    pool : ``"thread"`` or ``"process"``, optional
        deprecated, pass an executor as ``workers`` instead.

    Returns
    -------
    :class:`MergedResults`
        its tables' ``metadata["n_ions"]`` is the *requested* total, whereas the tables'
        own unique-ion counts can differ slightly (SRIM may omit a few ions).

    Raises
    ------
    Exception
        the first failing batch's exception, with a note naming the batch and its seed.
    """
    if parallel is not None:
        warn_renamed("run_batches(parallel=)", "run_batches(workers=)")
        if workers is not None:
            raise TypeError("run_batches() got both workers and the deprecated parallel")
        workers = parallel
    if pool is not None:
        warn_renamed("run_batches(pool=)", "run_batches(workers=<an executor>)")
    n_ions, batch_ions = int(n_ions), int(batch_ions)
    if n_ions < 1 or batch_ions < 1:
        raise ValueError("n_ions and batch_ions must be positive")
    borrowed = None
    if hasattr(workers, "submit"):  # an executor, or anything shaped like one
        borrowed, workers = workers, None
    elif workers is not None and (isinstance(workers, bool) or int(workers) < 1):
        raise ValueError("workers must be positive")
    if pool not in (None, "thread", "process"):
        raise ValueError("pool must be 'thread' or 'process'")
    base = random.randrange(0, MAX_SEED) if seed is None else int(seed)
    count = math.ceil(n_ions / batch_ions)
    sizes = [min(batch_ions, n_ions - i * batch_ions) for i in range(count)]
    seeds = [derive_seed(base, i) for i in range(count)]
    specs = [
        spec.with_overrides([f"number_ions={n}", f"seed={s}"])
        for n, s in zip(sizes, seeds, strict=True)
    ]
    n_workers = min(int(workers or 1), count)
    if borrowed is not None:
        kind = "process" if isinstance(borrowed, ProcessPoolExecutor) else "thread"
    else:
        kind = pool or ("process" if runner is None else "thread")

    def annotate(exc, i):
        exc.add_note(f"batch {i} of {count}, seed {seeds[i]}, ions {sizes[i]}")

    tmpdir = None
    results = []
    try:
        if borrowed is None and n_workers <= 1:
            run = runner or _default_runner
            for i, one in enumerate(specs):
                try:
                    results.append(run(one))
                except BaseException as exc:
                    annotate(exc, i)
                    raise
        elif kind == "thread":
            with contextlib.ExitStack() as stack:
                executor = borrowed or stack.enter_context(ThreadPoolExecutor(n_workers))
                futures = [executor.submit(runner or _default_runner, one) for one in specs]
                results.extend(
                    _collect(executor, futures, annotate, lambda r: r, owned=borrowed is None)
                )
        else:
            from ..output import Results

            tmpdir = tempfile.mkdtemp(prefix="pysrim2-batches-")
            dirs = [f"{tmpdir}/batch-{i}" for i in range(count)]
            with contextlib.ExitStack() as stack:
                executor = borrowed or stack.enter_context(ProcessPoolExecutor(n_workers))
                futures = [
                    executor.submit(_run_to_directory, one.to_dict(inline=True), d, runner)
                    for one, d in zip(specs, dirs, strict=True)
                ]
                results.extend(
                    _collect(executor, futures, annotate, Results, owned=borrowed is None)
                )
        total = spec.with_overrides([f"number_ions={n_ions}", f"seed={base}"])
        batches = [
            BatchInfo(i, s, n, _summary(r))
            for i, (s, n, r) in enumerate(zip(seeds, sizes, results, strict=True))
        ]
        return MergedResults._from_batches(
            results, batches, total.to_dict(), base, keep_per_ion, tmpdir
        )
    except BaseException:
        for r in results:
            close = getattr(r, "close", None)
            if close is not None:
                close()
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)
        raise


def _collect(executor, futures, annotate, convert, owned=True):
    """Results in submission order. On the first failure the batches that have not
    started are cancelled, running ones are awaited (and their results closed), and the
    failure is raised with a note naming its batch."""
    wait(futures, return_when=FIRST_EXCEPTION)
    failed = next((i for i, f in enumerate(futures) if f.done() and f.exception()), None)
    if failed is None:
        return [convert(f.result()) for f in futures]
    if owned:
        executor.shutdown(wait=True, cancel_futures=True)
    else:  # an executor the caller keeps using: cancel what has not started, await the rest
        for f in futures:
            f.cancel()
        wait([f for f in futures if not f.cancelled()])
    for f in futures:
        if f.done() and not f.cancelled() and f.exception() is None:
            close = getattr(convert(f.result()), "close", None)
            if close is not None:
                close()
    exc = futures[failed].exception()
    annotate(exc, failed)
    raise exc


#: rows of RANGE_3D read at a time for a batch's summary
_SUMMARY_CHUNK_ROWS = 50_000


def _summary(results):
    """The implant summary of a batch's ions, read from RANGE_3D in chunks (never ``.df``)."""
    range3d = getattr(results, "range3d", None)
    if range3d is None:
        return None
    from ..analysis import implant_summary_chunks

    return implant_summary_chunks(range3d.iter_chunks(chunk_rows=_SUMMARY_CHUNK_ROWS))

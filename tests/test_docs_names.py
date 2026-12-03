"""No user-facing text may use a name from before 0.15 (the docs build also runs with
pysrim2's own deprecation warnings as errors, which catches the executable ones)."""

from __future__ import annotations

import re
from pathlib import Path

from srim._renames import COLUMN_RENAMES

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("docs", "README.md", "AGENTS.md", "examples", "skills")
SUFFIXES = {".md", ".rst", ".py", ".yaml", ".yml", ".ipynb", ".txt"}
SKIP_PARTS = {"superpowers", "_build", "__pycache__", "images", "_static", "paper"}
#: files that discuss the old names on purpose
SKIP_FILES = {"CHANGELOG.md", "docs/compatibility.md"}
#: files scanned only from a heading on (the lines before it are history)
SCAN_FROM = {"docs/changes-from-pysrim.md": "## Migration"}

_OLD_COLUMNS = sorted(
    (name for name in COLUMN_RENAMES if name not in {"ion", "energy_eV"}), key=len, reverse=True
)
_OLD_COLUMNS_RE = r"(?<![\w.])(?:" + "|".join(map(re.escape, _OLD_COLUMNS)) + r")(?!\w)"

PATTERNS = {
    "Ion(...) with a bare energy": re.compile(r"\bIon\([^)]*\d(e\d)?\s*[,)]"),
    "width=": re.compile(r"\bwidth=\d"),
    "positional layer width": re.compile(
        r"from_formula\(\s*[\"'][^\"']+[\"'],\s*[\d.]+\s*,\s*[\d.e]+\s*[,)]"
    ),
    "angle_ions": re.compile(r"angle_ions"),
    "old column name": re.compile(_OLD_COLUMNS_RE + r"|_per_A|\w+_(?:depth|range|straggle)_A\b"),
    "bare energy_eV": re.compile(r"(?<![\w.])energy_eV(?!\w)"),
    "num_ions": re.compile(r"num_ions"),
    "etorecoils": re.compile(r"etorecoils"),
    "phonons": re.compile(r"\.phonons\b"),
    "range: in a distribution": re.compile(r"\brange:\s*(?:[\[{]|$)"),
    "/tmp/srim": re.compile(r"/tmp/srim"),
    "srim.config": re.compile(r"srim\.config"),
    "multi-value --set": re.compile(r"--set \S+=\S+ \S+="),
}
#: lines that are fine although a pattern matches
ALLOWED = {
    "Ion(...) with a bare energy": re.compile(r"energy_keV|mass_amu"),
    "/tmp/srim": re.compile(
        r"PYSRIM2_SRIM_DIR|not used|this variable|no longer searched|If you ran pysrim"
    ),
}
#: (file, line pattern) pairs that excuse a label in that one file only
ALLOWED_IN = {
    "multi-value --set": ("docs/cli.md", re.compile(r"The older form with several values")),
}


def _files():
    for entry in SCANNED:
        path = ROOT / entry
        found = [path] if path.is_file() else sorted(path.rglob("*"))
        for item in found:
            rel = item.relative_to(ROOT)
            if (
                item.is_file()
                and item.suffix in SUFFIXES
                and not SKIP_PARTS & set(rel.parts)
                and rel.as_posix() not in SKIP_FILES
            ):
                yield item


def test_no_old_names_in_user_facing_text():
    hits = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        started = rel not in SCAN_FROM
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if not started:
                started = line.startswith(SCAN_FROM[rel])
            if not started:
                continue
            for label, pattern in PATTERNS.items():
                allowed_here = ALLOWED_IN.get(label)
                excused = (label in ALLOWED and ALLOWED[label].search(line)) or (
                    allowed_here and rel == allowed_here[0] and allowed_here[1].search(line)
                )
                if pattern.search(line) and not excused:
                    hits.append(f"{path.relative_to(ROOT)}:{number}: {label}: {line.strip()[:100]}")
    assert not hits, f"{len(hits)} old names:\n" + "\n".join(hits)


def test_the_old_name_list_is_not_empty():
    assert "depth_A" in _OLD_COLUMNS and "num_ions" in _OLD_COLUMNS

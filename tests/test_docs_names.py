"""No user-facing text may use a name from before 0.15 (the docs build also runs with
pysrim2's own deprecation warnings as errors, which catches the executable ones)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from srim._renames import COLUMN_RENAMES

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("docs", "README.md", "AGENTS.md", "examples", "skills")
SUFFIXES = {".md", ".rst", ".py", ".yaml", ".yml", ".ipynb", ".txt"}
#: only generated or binary directories are skipped (the suffix filter drops the binary files of
#: ``docs/paper``, its text files are scanned)
SKIP_PARTS = {"superpowers", "_build", "__pycache__", "images", "_static"}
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


# -- Python code, parsed: multi-line calls and attribute access --------------------------------

_FENCE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<ticks>`{3,}|~{3,})\s*(?:\{code-(?:block|cell)\}\s*)?"
    r"(?:python|py|ipython)\b[^\n]*\n(?P<body>.*?)^(?P=indent)(?P=ticks)\s*$",
    re.DOTALL | re.MULTILINE,
)
_RST_BLOCK = re.compile(
    r"^\.\. (?:code-block|sourcecode):: python\s*\n(?P<body>(?:\n|[ \t]+.*\n)+)", re.M
)

_OLD_ATTRIBUTES = {*_OLD_COLUMNS, "num_ions", "etorecoils", "phonons"}
_SHAPES = {"Fixed", "Gaussian", "Uniform", "Triangular", "LogNormal", "Histogram", "Function"}
_OLD_KEYWORDS = {
    "Ion": {"energy", "mass"},
    "Layer": {"width"},
    "from_formula": {"width"},
    "TRIM": {"angle_ions"},
    "TRIMSettings": {"angle_ions"},
    "SR": {"energy_min"},
    "SRSettings": {"energy_min"},
    "from_centres": {"range"},
    "from_file": {"range"},
    **{name: {"range"} for name in _SHAPES},
}
#: callables whose positional arguments past this count are the deprecated old positions
_MAX_POSITIONAL = {"Ion": 1, "Layer": 2, "from_formula": 2}


def _name_of(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def old_names_in(tree: ast.AST) -> list[tuple[int, str]]:
    """``(line, what)`` of every old name in parsed code: keywords, positions, attributes, strings."""
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _name_of(node.func)
            for keyword in node.keywords:
                if keyword.arg in _OLD_KEYWORDS.get(name, ()):
                    hits.append((node.lineno, f"{name}({keyword.arg}=...)"))
            limit = _MAX_POSITIONAL.get(name)
            if limit is not None and len(node.args) > limit:
                hits.append((node.lineno, f"{name}() with more than {limit} positional arguments"))
        elif isinstance(node, ast.Attribute) and node.attr in _OLD_ATTRIBUTES:
            hits.append((node.lineno, f"attribute .{node.attr}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if PATTERNS["old column name"].search(node.value):
                hits.append((node.lineno, f"string {node.value[:40]!r}"))
    return hits


def _blocks(path: Path):
    """``(first line, source)`` of each piece of Python in ``path``."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".py":
        yield 1, text
    elif path.suffix == ".ipynb":
        for cell in json.loads(text).get("cells", []):
            if cell.get("cell_type") == "code":
                source = "".join(cell["source"])
                yield (
                    1,
                    "\n".join(
                        "" if line.lstrip().startswith(("%", "!")) else line
                        for line in source.splitlines()
                    ),
                )
    elif path.suffix == ".md":
        for match in _FENCE.finditer(text):
            yield text[: match.start("body")].count("\n") + 1, match.group("body")
    elif path.suffix == ".rst":
        for match in _RST_BLOCK.finditer(text):
            body = match.group("body")
            indent = min(len(row) - len(row.lstrip()) for row in body.splitlines() if row.strip())
            code = "\n".join(line[indent:] for line in body.splitlines())
            yield text[: match.start("body")].count("\n") + 1, code


def test_no_old_names_in_python_code_even_across_lines():
    hits, parsed, skipped = [], 0, []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        for first, source in _blocks(path):
            try:
                tree = ast.parse(source)
            except SyntaxError:
                skipped.append(f"{rel}:{first}")
                continue
            parsed += 1
            for line, what in old_names_in(tree):
                hits.append(f"{rel}:{first + line - 1}: {what}")
    assert parsed > 20, "the code blocks were not found"
    assert not hits, f"{len(hits)} old names in code:\n" + "\n".join(hits)
    # a fragment that does not parse is checked with its lines joined, so a call split over lines
    # is still seen by the regular expressions of the line-based test
    joined = []
    for path in _files():
        rel = path.relative_to(ROOT).as_posix()
        for first, source in _blocks(path):
            if f"{rel}:{first}" not in skipped:
                continue
            flat = re.sub(r"\s+", " ", source)
            for label in ("Ion(...) with a bare energy", "width=", "angle_ions", "old column name"):
                if PATTERNS[label].search(flat) and not (
                    label in ALLOWED and ALLOWED[label].search(flat)
                ):
                    joined.append(f"{rel}:{first}: {label}")
    assert not joined, "\n".join(joined)


def test_the_code_check_sees_what_it_is_meant_to_see():
    tree = ast.parse(
        "Ion(\n    'He',\n    energy=2e6,\n)\n"
        "x = df.depth_A + df['mean_depth_A']\n"
        "Layer({'Si': 1}, 2.3,\n      100)\n"
        "Gaussian(5, 1,\n  range=(1, 9))\n"
        "Ion('He', energy_keV=2000)\n"
    )
    found = {what for _, what in old_names_in(tree)}
    assert found == {
        "Ion(energy=...)",
        "attribute .depth_A",
        "string 'mean_depth_A'",
        "Layer() with more than 2 positional arguments",
        "Gaussian(range=...)",
    }

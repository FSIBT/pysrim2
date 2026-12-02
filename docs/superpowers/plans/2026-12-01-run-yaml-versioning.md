# run.yaml Schema Versioning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** run.yaml files carry a `major.minor` schema version: the writer stamps the lowest version that can read the file, the reader refuses files newer than it knows, and CI fails when a key is added without a version entry.

**Architecture:** Three small functions in `srim/spec.py` (parse, compute-required, format) plus a feature table. `RunSpec.to_yaml` and `Scan.to_yaml` stamp the computed version; `_build` parses whatever version it gets and then normalises to the in-memory int `1` so `spec_hash` is unchanged. A snapshot test pins every accepted key.

**Tech Stack:** Python, PyYAML, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-run-yaml-versioning-design.md`

## Global Constraints

- Version form: `major.minor`; written as int `1` for 1.0 and as a quoted string `"1.N"` for N ≥ 1 (YAML reads bare `1.1` as a float).
- Reader accepts int `1`, `"1"`, `"1.N"`; newest readable schema in this release: `1.1`.
- 1.1 introduces: `ion.azimuth_deg`, `ion.position`, `beam`, distributions (a shaped quantity given as a mapping), `scan:` section.
- `RunSpec.version` and `RunSpec.to_dict()["version"]` stay int `1` (spec_hash / point ids / cache keys must not change).
- Out of scope: `settings.json`, scan result folders, internal job file, export `metadata.yaml`.

## Review Focus

- A 0.9–0.13 file that says `version: 1` but uses azimuth/beam/scan → must still load (no "declared too low" error).
- `version: 1.1` written unquoted by a human (float) → clear error saying to quote it, not "not supported".
- Loading a `"1.1"` file then hashing → same `spec_hash` as the same spec loaded from `version: 1` (test in Task 1).
- App save of a plain document → still `version: 1`; app save with a scan → `"1.1"` (covered by Task 2 via `to_yaml`, the app has no own writer).
- Round trip: write → read → write gives identical text.

---

### Task 1: Version parsing, required-version computation, stamping (spec.py)

**Files:**
- Modify: `srim/spec.py` (near `SCHEMA_VERSION` line 52; `to_yaml` ~327; `from_yaml` ~343; `_build` ~519)
- Test: `tests/test_spec_schema.py` (new); update `tests/test_spec.py:244` expected message.

**Interfaces — Produces:**
- `SCHEMA: tuple[int, int] = (1, 1)` — newest schema this pysrim2 reads/writes.
- `SCHEMA_FEATURES: dict[tuple[int, int], tuple[str, ...]] = {(1, 1): ("ion.azimuth_deg", "ion.position", "beam", "distributions", "scan")}`
- `parse_schema(value, where: str = "version") -> tuple[int, int]` — raises `SpecError`.
- `required_schema(spec: dict, scan: bool = False) -> tuple[int, int]` — `spec` is `RunSpec.to_dict()` output.
- `schema_text(version: tuple[int, int]) -> int | str` — `(1, 0)` → `1`, `(1, 1)` → `"1.1"`.
- `SCHEMA_VERSION = 1` stays (in-memory major).

- [ ] **Step 1: Write failing tests** in `tests/test_spec_schema.py`:
  - `parse_schema(1) == (1, 0)`, `parse_schema("1") == (1, 0)`, `parse_schema("1.1") == (1, 1)`.
  - `parse_schema(1.1)` raises `SpecError` matching `quote it`; `parse_schema("x")`, `parse_schema(True)`, `parse_schema("1.-1")` raise matching `version`.
  - `parse_schema("1.2")` raises matching `needs schema 1.2` and `reads up to 1.1` and `upgrade pysrim2`; `parse_schema(2)` raises matching `needs schema 2.0`.
  - `required_schema` of a plain spec dict → `(1, 0)`; with `ion.azimuth_deg`, with `ion.position`, with `beam`, with `ion.energy_keV` as a gaussian mapping, and plain with `scan=True` → each `(1, 1)`.
  - `schema_text((1, 0)) == 1`, `schema_text((1, 1)) == "1.1"`.
  - Writing a plain spec with `to_yaml` gives a file whose text contains `version: 1\n`; a spec with azimuth gives `version: '1.1'`; reading the 1.1 file back → `spec.version == 1` and `spec_hash` equal to the same spec read from a file with `version: 1` (import `spec_hash` from `srim.scan.spec`).
  - Loading a file with `version: 1` that uses `ion.azimuth_deg` succeeds.
  - write → read → write gives identical text.
- [ ] **Step 2:** `uv run pytest tests/test_spec_schema.py -q` → FAIL (names not defined).
- [ ] **Step 3: Implement.** `parse_schema`: int (not bool) → `(n, 0)`; str matching `^(\d+)(?:\.(\d+))?$` → tuple; float → error "write the version quoted, e.g. version: \"1.1\" (quote it)"; anything else → error naming the value. Then if `> SCHEMA` → `SpecError(f"{where}: this file needs schema {M}.{m}; this pysrim2 ({__version__}) reads up to 1.1 — upgrade pysrim2")` (format SCHEMA, don't hardcode). Major below 1 also an error. `required_schema`: 1.1 if any 1.1 feature present (distributions = any `_SHAPED` value in `spec["ion"]` that is a `dict`), else `(1, 0)`; implement as a loop over `SCHEMA_FEATURES` with one detector per feature name in a private dict `_FEATURE_DETECTORS` so a feature without a detector fails a test (see Task 2). `to_yaml`: `"version": schema_text(required_schema(spec))` after popping the in-memory version. `_build`: replace the `!=` check with `parse_schema(top.get("version", SCHEMA_VERSION), f"{prefix}version")` and keep `version = SCHEMA_VERSION`; `_TOP["version"]` type must accept str too (change to `object` or skip `_typed` for it — pick whichever `_typed` supports). Update `tests/test_spec.py:244` case to `("version", 2, "needs schema 2.0")`.
- [ ] **Step 4:** `uv run pytest tests/test_spec_schema.py tests/test_spec.py -q` → PASS.
- [ ] **Step 5:** Commit `feat: stamp run.yaml with the lowest schema version that reads it`.

### Task 2: Scan files, key snapshot guard

**Files:**
- Modify: `srim/scan/spec.py` `Scan.to_yaml` (~446)
- Test: `tests/scan/test_scan_spec.py` (add), `tests/test_spec_schema.py` (add snapshot)

**Interfaces — Consumes:** `required_schema`, `schema_text`, `SCHEMA_FEATURES`, `_FEATURE_DETECTORS` from Task 1.

- [ ] **Step 1: Write failing tests:**
  - `test_scan_file_is_schema_1_1`: `scan.to_yaml(path)`; `yaml.safe_load(...)["version"] == "1.1"`; `Scan.from_yaml(path)` loads.
  - `test_accepted_keys_snapshot`: build the set of accepted dotted keys from `_TOP`, `_ION`, `_ELEMENT`, `_LAYER`, `SETTINGS_SCHEMA`, `_BEAM`, `_BINS`, `_POSITION`, `_SHAPE_PARAMS` (as `shape.<name>.<param>`), and `srim.scan.spec._SECTION_KEYS` (as `scan.<key>`); assert equal to a literal set written in the test. Failure message: "A run.yaml key was added or removed. Add the feature to srim.spec.SCHEMA_FEATURES under a new minor version, bump SCHEMA, document it in docs/run-spec.md, then update this snapshot."
  - `test_every_feature_has_a_detector`: `set(_FEATURE_DETECTORS) == {f for fs in SCHEMA_FEATURES.values() for f in fs}`.
  - `test_newest_schema_has_features`: `max(SCHEMA_FEATURES) == SCHEMA`.
- [ ] **Step 2:** run them → scan test FAILs (writes 1); snapshot passes once the literal is filled from the current tables (fill it, then temporarily remove one key to watch it fail).
- [ ] **Step 3:** `Scan.to_yaml`: `"version": schema_text(required_schema(spec, scan=True))`. Fix any existing scan tests that assert the written version is 1.
- [ ] **Step 4:** `uv run pytest tests/test_spec_schema.py tests/scan tests/app tests/integration/test_run_yaml.py -q` → PASS (integration may skip without SRIM).
- [ ] **Step 5:** Commit `feat: scan files are run.yaml schema 1.1; guard new keys with a snapshot`.

### Task 3: Docs and changelog

**Files:** `docs/run-spec.md`, `CHANGELOG.md`, `skills/pysrim2/SKILL.md` (only if it states `version: 1` as the only value).

- [ ] **Step 1:** In `docs/run-spec.md`: replace "Schema (version 1)" with a "Schema versions" section: the scheme (major.minor, quoted), the writer rule, the table 1.0 = 0.8 baseline / 1.1 = the five features, the refusal message, and the compatibility promise "every pysrim2 reads all older 1.x files; a 2.0 would be converted on load". Mark the five 1.1 keys "(schema 1.1)" where documented.
- [ ] **Step 2:** CHANGELOG Unreleased → Changed: "run.yaml files now carry a `major.minor` schema version — `1` for plain runs, `"1.1"` for files using azimuth, position, beam, distributions or a scan section — and pysrim2 refuses files from a newer schema with a clear message."
- [ ] **Step 3:** `uv run pytest -q -x` (full suite) and `uv run ruff check . && uv run ruff format --check .` → green.
- [ ] **Step 4:** Commit `docs: run.yaml schema versions and compatibility promise`. No push until the user asks.

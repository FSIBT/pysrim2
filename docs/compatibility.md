# Compatibility

This page says what in pysrim2 you can rely on, and how it may change. From 1.0 on, pysrim2
follows [semantic versioning](https://semver.org/) for everything listed as public here. 0.15
renames many things to reach that state: old names that can alias still work in 0.15 and warn
with `Pysrim2DeprecationWarning`; they are removed in 1.0.

## What is public

These are covered by the rules below:

- the names in `__all__` of each public module and the names on the {doc}`API pages <api/index>`;
- DataFrame column names and metadata keys;
- `run.yaml` and `scan.yaml` keys and values (see {doc}`run-spec`);
- CLI commands, flags, exit codes and the events of `--ui json` (see {doc}`cli`);
- the check names of `pysrim2 doctor --json`;
- the `PYSRIM2_*` environment variables, except those marked test-only;
- MCP tool names, parameters, result keys and status values (see {doc}`agents`);
- the fields of `activity.jsonl` and the keys of `settings.json`.

## What is not public

These may change in any release:

- names that start with an underscore, and private modules (`srim._rundir`, `srim._export`,
  `srim.mcp._limits`, ...);
- human-readable messages and what is printed on stdout or stderr;
- the socket between the app and the MCP server, and `agent.json`;
- the layout of files inside run folders.

## Versions

- A patch release (0.15.1) contains fixes only.
- A minor release (0.16, 1.1) may add things: names, optional parameters, result keys, DataFrame
  columns and minor schema versions. Code that reads results must ignore keys and columns it
  does not know.
- Removing or renaming anything public needs a major release.
- A deprecated name warns for at least one minor release before the next major release removes
  it.

The category of every deprecation warning is `srim.Pysrim2DeprecationWarning`. To find the old
names a script still uses, turn it into an error at the top of the script:

```python
import warnings
from srim import Pysrim2DeprecationWarning

warnings.filterwarnings("error", category=Pysrim2DeprecationWarning)
```

In pytest, put `filterwarnings = ["error::srim.Pysrim2DeprecationWarning"]` under
`[tool.pytest.ini_options]` (or pass `-W error::srim.Pysrim2DeprecationWarning`). Python's own
`-W` option and `PYTHONWARNINGS` cannot name this category: they resolve it at start-up, before
`srim` can be imported, and ignore the filter. `python -W error::DeprecationWarning` works, but
also turns the deprecations of your other libraries into errors.

Two kinds of deprecation differ in how long they last. The Python names (keywords, attributes,
positional arguments) are removed in 1.0. The `range:` key of a distribution in a file is
still read in every 1.x release (it warns, once, and suggests `bounds:`), because old files
must stay readable; the same holds for the old column names of folders written before 0.15.

## run.yaml

The schema rules of {doc}`run-spec` apply: the writer stamps the lowest version that can read the
file, and a reader refuses a newer file with a message that asks you to upgrade. Every 1.x
release reads every older file. The documentation of a feature says which schema version it
needs.

## Numbers

The same inputs and the same seed give the same results within a major version, and `spec_hash`
(the id of a scan point) does not change within a major version.

## What changed in 0.15

The renames of 0.15, for code written for 0.14 or earlier. The full list is in the
[changelog](changelog.md).

| Before | 0.15 |
|---|---|
| `Ion("B", energy=20e3)` (eV) | `Ion("B", energy_keV=20)` |
| `Layer(..., width=1000.0)` (Angstrom) | `Layer(..., thickness_nm=100)` |
| `TRIM(..., angle_ions=7.0)` | `TRIM(..., angle_deg=7.0)` |
| `SR(..., energy_min=...)` (eV) | `SR(..., energy_min_keV=...)` |
| `depth_A`, `y_A`, `z_A`, `mean_depth_A`, ... | `depth_nm`, `y_nm`, `z_nm`, `mean_depth_nm`, ... (divide by 10) |
| `..._per_A_per_ion`, `electronic_stopping_eV_per_A` | `..._per_nm_per_ion`, `electronic_stopping_eV_per_nm` (multiply by 10) |
| `ion` (a column), `num_ions` and `ion` (metadata) | `ion_number`, `n_ions` and `ion_symbol` |
| `energy_eV` (ion energy in event tables and metadata) | `energy_keV` |
| `Results.etorecoils`, `Results.phonons` | `Results.e2recoil`, `Results.phonon` |
| `SRResults.data`, `.ion`, `.target`, `.units` | `SRResults.df` and `.metadata` |
| `range:` of a distribution | `bounds:` (schema 1.2) |
| element keys `E_d`, `lattice`, `surface` | `displacement_eV`, `lattice_eV`, `surface_eV` |
| `--set a=1 b=2` | `--set a=1 --set b=2` |
| `srim.config`, `srim.rundir`, `srim.mcp.limits` | `srim.paths.srim_dir()`, private modules |
| MCP status `not started` | `not_started` (all statuses use underscores) |
| MCP `export(fmt=...)` | `export(format=...)` |
| MCP `summary` returning `{"items": [row]}` | the row itself |

The raw array properties of the output tables (`.depth`, `.ions`, ...) keep SRIM's own units,
Angstrom and eV, so they are 10 times the nm values of the `.df`; see {doc}`dataframes`.

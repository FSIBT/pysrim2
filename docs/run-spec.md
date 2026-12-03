# run.yaml

A `run.yaml` describes a TRIM run completely. It round-trips to `TRIM.IN`: a
`TRIM` object, its spec and the `TRIM.IN` written from the spec are
equivalent (byte-identical text for typical values). The file has a schema
`version` (see [Schema versions](#schema-versions)), a `spec:` section (everything needed to regenerate
`TRIM.IN`) and an informational `provenance:` section.

## Example

```yaml
version: 1
spec:
  ion: {symbol: B, energy_keV: 20.0, angle_deg: 7.0}
  number_ions: 200
  calculation: 1
  seed: 12345
  settings: {description: pysrim run, ranges: 1}
  target:
    - name: Au
      thickness_nm: 100.0
      density_g_cm3: 19.3
      phase: 0
      elements:
        - {symbol: Au, stoich: 1.0, displacement_eV: 25.0, lattice_eV: 0.0, surface_eV: 3.0}
provenance:
  pysrim2_version: 0.8.0
  srim_sha256: ...
  platform: linux
  backend: wine
  started_utc: "2026-11-04T10:00:00Z"
  finished_utc: "2026-11-04T10:00:41Z"
  host: mybox
  seed: 12345
```

## Schema versions

The `version` is `major.minor`. Write `1` or a quoted string such as `"1.1"`;
an unquoted `1.1` is read as a float and refused with a "quote it" message.

pysrim2 writes the lowest version that holds what the file uses.

| Version | Adds |
|---|---|
| `1` (1.0) | the baseline of pysrim2 0.8: `ion`, `target`, `number_ions`, `calculation`, `seed`, `settings` |
| `"1.1"` | `ion.azimuth_deg`, `ion.position`, `beam`, a distribution (a shaped quantity written as a mapping), and a `scan:` section |
| `"1.2"` | `bounds` on a distribution (the 0.15 name of `range`) |

A file that uses none of the 1.1 features is written as `version: 1`. A file
that uses any of them is written as `version: '1.1'`, and one that uses `bounds` as
`version: '1.2'`. A file marked with an older version that uses newer features still loads.
A distribution may still give `range` (it warns and means `bounds`); giving both is an
error. `spec_hash` and `cache_key` treat `bounds` as `range`, so ids and cache keys of
runs made before 0.15 stay valid.

A file from a newer schema is refused:

```
version: this file needs schema 1.3; this pysrim2 (0.15.0) reads up to 1.2 — upgrade pysrim2
```

pysrim2 0.9 to 0.13 cannot read a `"1.1"` file, even though they understand its
features: they need an integer and stop with `spec.version must be an integer`.
pysrim2 0.14.0 and newer read them. To share such a file with 0.9 to 0.13, change the
line to `version: 1` by hand; those versions accept `version: 1` with these features.

Every pysrim2 from 0.14.0 on reads all older 1.x files. A 2.0 would be converted on load.

Contributors: adding a key to the schema needs a new minor version (see
`test_accepted_keys_snapshot` in `tests/test_spec_schema.py`).

## Schema (version 1.2)

Units are part of the key names. Unknown keys are rejected.

Top level of `spec:`

| Key | Type | Default | Meaning |
|---|---|---|---|
| `ion` | mapping | required | the projectile |
| `target` | list of layers | required, at least one | layers from the surface inwards |
| `number_ions` | int | 1000 | ions to simulate (> 0) |
| `calculation` | int | 1 | TRIM calculation type, 1 to 7 (1 = quick Kinchin-Pease, 2 = full cascade) |
| `seed` | int | picked at load | random seed (>= 0), see [Seed](#seed) |
| `settings` | mapping | `{}` | `srim.srim.TRIMSettings` values that differ from the defaults |
| `beam` | mapping | absent | (schema 1.1) how a distributed beam runs: `mode` (`exact` or `binned`), `bins`, `max_bins`; see [Beam distributions](beam.md) |

`ion`

| Key | Type | Default | Meaning |
|---|---|---|---|
| `symbol` | str | required | element symbol |
| `mass_amu` | float | from the element table | mass in amu (> 0); written only if it differs from the table |
| `energy_keV` | float or distribution | required | energy in keV (> 0); a number or a distribution (see below) |
| `angle_deg` | float or distribution | 0.0 | angle of incidence in degrees, `0 <= angle < 90`; a number or a distribution |
| `azimuth_deg` | float or distribution | absent | (schema 1.1) direction around the beam axis in degrees, `0 <= azimuth < 360` |
| `position` | mapping | absent | (schema 1.1) start position: `y_nm`, `z_nm` and `depth_nm` (numbers or distributions, default 0); exact mode only |

A beam is *distributed* when `energy_keV` or `angle_deg` is a distribution, or when
`azimuth_deg` or `position` is given. A distributed beam is run with `run_beam` (or
`pysrim2 run`), not with a plain `TRIM` run: the sampled ions are written to `TRIM.DAT`
(exact mode) or the bins become runs (binned mode). A spec without a distribution is a single
beam, as before.

A distribution is a one-key mapping, such as `{gaussian: {mean: 20.0, sigma: 1.0}}`. The
kinds are `fixed`, `gaussian`, `uniform`, `triangular`, `lognormal`, `histogram` (a `file`,
or `edges` with `counts`, or `centres` with `counts`) and `function` (`ref:
python:<module>:<name>` with `bounds`). Each takes an optional `bounds: [low, high]` (`range` is the deprecated name: it still reads, with a warning). The
physical limits (energy above 0, angle in `[0, 90)`, depth inside the target) are applied
before sampling; see [Beam distributions](beam.md).

```yaml
ion:
  symbol: B
  energy_keV: {gaussian: {mean: 20.0, sigma: 1.0, bounds: [17.0, 23.0]}}
  angle_deg: {uniform: {low: 0.0, high: 5.0}}
  position:
    depth_nm: 0.0
    y_nm: {gaussian: {mean: 0.0, sigma: 50.0}}
```

`beam`

| Key | Type | Default | Meaning |
|---|---|---|---|
| `mode` | str | `exact` | `exact`: every ion is in a `TRIM.DAT` file; `binned`: one run per bin |
| `bins` | mapping | 10 energy bins, 6 angle bins | `energy_keV` and/or `angle_deg`: an int (equal-probability bins) or a list of edges (binned mode only) |
| `max_bins` | int | 2000 | binned mode refuses more combined bins than this |

`beam` is refused when no beam parameter is a distribution. In exact mode, `calculation` must be
1 or 2 (SRIM 4 or 5); a `position` distribution or a non-uniform azimuth needs exact mode.

Each entry of `target` (a layer)

| Key | Type | Default | Meaning |
|---|---|---|---|
| `name` | str | element symbols joined by `+`, like `Layer` (`Si+C`) | layer name (no double quote) |
| `thickness_nm` | float | required | thickness in nm (> 0) |
| `density_g_cm3` | float | required | density in g/cm3 (> 0) |
| `phase` | int | 0 | 0 solid, 1 gas |
| `elements` | list | required, at least one | the elements of the layer |

Each entry of `elements`

| Key | Type | Default | Meaning |
|---|---|---|---|
| `symbol` | str | required | element symbol |
| `stoich` | float | required | stoichiometry, any positive number (> 0) |
| `displacement_eV` | float | 25.0 | displacement energy in eV (>= 0) |
| `lattice_eV` | float | 0.0 | lattice binding energy in eV (>= 0) |
| `surface_eV` | float | 3.0 | surface binding energy in eV (>= 0) |
| `mass_amu` | float | from the element table | mass in amu; written only if it differs from the table (as in many SRIM-written `TRIM.IN` files) |

`settings` (keys of `srim.srim.TRIMSettings`; the defaults are the values below)

| Key | Type | Default | Meaning |
|---|---|---|---|
| `description` | str | `pysrim run` | run title (no double quote); always written |
| `ranges` | int 0/1 | 0 | write `RANGE_3D.txt`; always written |
| `backscattered` | int 0/1 | 0 | write `BACKSCAT.txt` |
| `transmit` | int 0/1 | 0 | write `TRANSMIT.txt` |
| `sputtered` | int 0/1 | 0 | write `SPUTTER.txt` |
| `collisions` | int 0, 1, 2 | 0 | `COLLISON.txt`: 1 ion collisions, 2 with recoils |
| `exyz` | int | 0 | `EXYZ.txt` energy increment in eV (0 = off) |
| `reminders` | int 0/1 | 0 | SRIM reminders |
| `autosave` | int | 0 | autosave every N ions |
| `plot_mode` | int 0..5 | 5 | SRIM plot window (5 = no plot) |
| `plot_xmin`, `plot_xmax` | float | 0.0 | plot depth range in Angstrom (`xmin <= xmax`) |
| `bragg_correction` | float | 1.0 | Bragg correction |
| `version` | int 0/1 | 0 | SRIM version flag |

`settings` lists only values that differ from the defaults, plus
`description` and `ranges`. The angle is `ion.angle_deg` and the random seed
is the top-level `seed` (neither is in `settings`).

Other details:

- Unit conversion (nm to Angstrom, keV to eV) is done in decimal arithmetic;
  values with a short decimal form round-trip exactly. A width such as
  `0.1 + 0.2` Angstrom, which has no short form, may differ in the last digit.
- A `run.yaml` is read with `RunSpec.from_yaml`; `provenance:` is ignored when
  loading, so a file written by `TRIM.run()` is a valid input.

## Validation errors

Invalid files raise `srim.spec.SpecError` (a `ValueError`) naming the dotted key
at fault. `pysrim2 run` and `pysrim2 import` print the message and exit with
code 2, without running anything. Examples:

```text
spec.target[0].thickness_nm must be > 0, got 0.0
unknown key 'spec.ion.energy' (allowed: angle_deg, energy_keV, mass_amu, symbol)
missing required key 'spec.ion.energy_keV'
spec.ion.symbol 'Xx' is not a chemical element symbol
spec.calculation must be 1..7, got 9
spec.ion.angle_deg must be in [0, 90), got 95.0
spec.settings.ranges has an invalid value 2 (must be 0 or 1)
```

Errors for `--set` assignments name the key without the `spec.` prefix
(`ion.angle_deg must be in [0, 90), got 95.0`). Types are checked too (`number_ions must be an integer, got 'many'`);
booleans are not accepted where numbers are expected.

## Seed

TRIM draws all randomness from the seed in `TRIM.IN`.

- A `seed` in the file is used as given.
- Without one, pysrim2 picks a random seed when the file is loaded and records
  it in the spec, so the run that follows can be repeated exactly.
- `TRIM.to_spec()` and `TRIM.run()` always record the seed that was used, in
  `spec.seed` and in `provenance.seed`.
- `pysrim2 import` keeps the seed found in the `TRIM.IN` (SRIM's own files
  often have 0).

## Provenance

`provenance:` records how a file was produced and never affects what is run:

| Key | Meaning |
|---|---|
| `pysrim2_version` | version of pysrim2 |
| `srim_sha256` | SHA-256 of the SRIM download that was installed (from the `.pysrim2-installed` marker; `null` if unknown) |
| `platform` | `sys.platform` (`linux`, `win32`, `darwin`) |
| `backend` | `wine` or `native` |
| `started_utc`, `finished_utc` | start and end of the run, ISO 8601 UTC |
| `host` | host name of the machine |
| `seed` | the seed that was used |

The host name only appears in `run.yaml` (it identifies a machine, so it is
kept out of everything that is shared): `Results.spec` is the spec without
provenance, and the Parquet, HDF5 and CSV exports contain the spec but never the
provenance or host (see {doc}`export`).

## Python

```python
trim = TRIM.from_yaml("run.yaml")  # or TRIM.from_spec(RunSpec / dict)
trim.to_yaml("run.yaml")  # trim.to_spec() gives the RunSpec
results = trim.run()  # writes run.yaml (with provenance) into the run directory
results.to_parquet("out")  # the spec (not the provenance or host) goes into the metadata
```

`TRIM.run(write_spec=False)` skips the file. `run.yaml` is written into the
SRIM directory next to the outputs (the directory the results are read from);
`TRIM.copy_output_files` copies it along with them. `RunSpec.with_overrides`
applies the same `key=value` assignments as `--set`.

## Scan section

A `run.yaml` with a `scan:` section (schema 1.1, next to `spec:`) is a scan, read with
`Scan.from_yaml`. Its keys are described in [Scans](scans.md):

| Key | Meaning |
|---|---|
| `grid` | mapping of dotted keys to lists of values (cartesian product) |
| `points` | list of mappings, one row per point (zipped) |
| `extract` | extractors (names, `{name: params}`, or `python:` references) |
| `ions` | ions per point, or `precision` (a precision goal) instead |
| `batch_ions` | split each point into batches of this many ions |
| `seed` | base seed of the scan (recorded in `scan.yaml`) |
| `keep_seed` | `true`: a one-point scan runs that point with `seed` itself (no derived seed); written only when set |

### The live option of a single run

The desktop app's **Show results while the run goes** option (see {doc}`app`) is saved as the
scan section of a single run: `batch_ions` is a tenth of the ions (rounded up, at least 1, at most
99 999), `extract: []`, and nothing else (no `grid`, `points`, `precision` or `keep_seed`). The
app reads a section of exactly that shape back as the option, and `Scan.from_yaml` reads it as the
same batched scan, so a hand-written section of that shape gives the same numbers. Running the file
with `pysrim2 scan run run.yaml` runs the batches; a plain `pysrim2 run run.yaml` ignores the
`scan:` section and runs one TRIM run. The batches use seeds derived from `seed`, so the results
agree statistically with one run, not point for point.

## Command line

See {doc}`cli`.

```shell
pysrim2 run run.yaml [--set KEY=VALUE]... [--output DIR]
pysrim2 import TRIM.IN -o run.yaml
```

`--set` takes dotted keys into the `spec:` section and converts the value with
the schema (`ion.energy_keV=30` is a float, `number_ions=500` an integer).
Items of a list are addressed by index, either with brackets or with a dot:

```shell
pysrim2 run run.yaml --set 'target[0].thickness_nm=50'
pysrim2 run run.yaml --set target.0.thickness_nm=50 --set target.0.elements.0.stoich=0.5
```

(quote the bracket form in shells that expand `[...]`). The index must exist;
you cannot add layers or elements with `--set`, edit the file for that.

Changing a symbol with `--set` also drops the old mass: after
`--set ion.symbol=Au` the ion has the element table's mass for gold (196.967
amu), not the boron mass that was in the file. The same goes for
`target.N.elements.M.symbol`. Set `ion.mass_amu` (or the element's `mass_amu`)
in the same call to use a different mass (an isotope); the explicit value then
wins.

`pysrim2 import TRIM.IN -o run.yaml` converts an existing `TRIM.IN` (written by
SRIM or pysrim): thicknesses go from Angstrom to nm, masses that differ from the
element table are kept as `mass_amu`. A `TRIM.IN` that SRIM wrote is not always
reproduced byte for byte by the spec (SRIM formats numbers its own way), but
importing it, writing `TRIM.IN` from the spec and importing that again gives
the same spec.

## Reproducibility

The same spec with the same seed on the same machine gives identical ion
positions (`results.range3d.df`); the integration tests assert this. Across
platforms it is not guaranteed. What CI observed for the reference case
(boron in gold, 200 ions, seed 12345), comparing a digest of the sorted
`RANGE_3D` table:

- Linux under wine and the container image gave bit-identical per-ion results.
  The container runs the same SRIM binary under wine.
- Native Windows gave a different per-ion result, but the same summary: mean
  depth 28.1977 nm and 147 stopped ions.

So the same machine, spec and seed give identical results, and results from
other platforms should agree statistically (and for this case in the summary
numbers) but not ion by ion. The `repro-report` job in `ci.yml` compares the
Linux (wine) and Windows digests in its job summary; the container workflow
uploads its own digest separately. The comparison is informational and never
fails the build.

# DataFrames

Every SRIM output that pysrim2 reads has a `.df` attribute: a
{class}`pandas.DataFrame` with snake_case column names and the unit as a suffix
(`depth_nm`, `energy_keV`, `y_nm`, ...). Lengths are nm, ion energies keV and
stopping and densities per nm (eV/nm); recoil energies stay in eV. SRIM writes
Angstrom, and the parsers convert (divide lengths by 10).

```{important}
The `.df` columns and the raw array properties are in different units. The array
properties (`.depth`, `.ions`, `.energy`, `.y`, ...) keep SRIM's own units: Angstrom and eV.
A length from `.df` is therefore 10 times smaller than the same length from the array
(`results.ioniz.df["depth_nm"]` against `results.ioniz.depth`). Only `.df`, `.metadata`,
the summaries and `iter_events` are in nm, keV and eV/nm.
```

```python
from srim.output import Results

results = Results("test_files/1")  # a folder with SRIM output files
results.ioniz.df.head()
results.ioniz.metadata  # {'ion_symbol': 'Ni', 'energy_keV': 5000.0, 'n_ions': 1000, 'source': ...}
dfs = results.to_dataframes()  # dict: table name -> DataFrame, only the outputs that exist
```

`Results.to_dataframes()` returns the keys `ioniz`, `vacancy`, `novac`,
`e2recoil`, `phonon`, `range`, `range3d`, `exyz`, `backscat`, `transmit` and
`sputter`. An output whose file is missing is left out (for
example `novac`, which is typically absent for quick Kinchin-Pease runs). Because `collision`
can have millions of rows, it is not included by default; ask for it with
`results.to_dataframes(include=["collision"])` (the same `include=` selection as the
exports; naming a table that is not available raises `ValueError`), or stream it (see
[below](#collision-the-event-stream)).

## Lazy loading

The depth profiles (`ioniz`, `vacancy`, `novac`, `e2recoil`, `phonon`, `range`)
are read when `Results` is created. The large per-ion files (`range3d`, `exyz`,
`backscat`, `transmit`, `sputter`, `collision`) are opened on first access of the
attribute and cached. Opening a per-ion file reads it once to count its rows and
keeps none of them: `.df` and the array properties read every row on first use, and
`iter_chunks(chunk_rows)` streams them chunk by chunk (the export does this, see
{doc}`export`). A broken file raises (or warns) at that access. A file changed after
the first access is not re-read; create a new `Results`. The attribute is `None` if
the file is absent.

## Depth profiles

TRIM normally writes these six files (`novac` is absent for Kinchin-Pease runs). All have `depth_nm` as first column
(upper edge of the depth bin, nm; the first bin starts at 0) and one row per depth bin. `.metadata`
holds `ion_symbol`, `energy_keV`, `n_ions` and `source` (the file read). `n_ions`
is SRIM's ion count rounded to the nearest integer; the raw value SRIM writes (e.g.
`59.93` for a run of 60 ions) is `ions_calculated` when the file has it.
Values are normalised per ion, so they do not depend on the number of ions.

The element columns are named after the elements of the target (`Ni`, `Si`,
`C`, ...), in the order SRIM lists them. In a multi-element target the element
names come from the table header; if they cannot be read, pysrim2 warns and
falls back to `1`, `2`, ... . The tables below show a single-element target
(Ni); `<el>` stands for an element symbol.

### How the column names are built

Wide-format column names are `<quantity>_<unit>`, with the element where there is one
(`vacancies_Ni_per_nm_per_ion`, `absorbed_Si_eV_per_nm_per_ion`, `Ni_atoms_per_cm3_per_atoms_per_cm2`).
The element is the symbol from the SRIM table header, in file order. An element that
is repeated in the table header keeps its first
name and the later ones get a suffix: `Si`, `Si_2`, `Si_3`, ... . Per-ion columns end in the
unit (`depth_nm`, `energy_keV`), the ion's number is `ion_number` and the table's own ion symbol
is `ion_symbol` in the metadata.

### `ioniz` (IONIZ.txt)

Energy lost to electrons (ionisation) by depth.

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `ions_eV_per_nm_per_ion` | eV/nm/ion | ionisation by the primary ions |
| `recoils_eV_per_nm_per_ion` | eV/nm/ion | ionisation by recoil atoms |

### `vacancy` (VACANCY.txt)

Vacancy production by depth.

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `knock_ons_per_nm_per_ion` | 1/nm/ion | knock-on atoms (ion-to-atom collisions) |
| `vacancies_<el>_per_nm_per_ion` | 1/nm/ion | vacancies of element `<el>`, one column per element |

### `novac` (NOVAC.txt)

Replacement collisions. Typically absent for quick Kinchin-Pease
calculations (`calculation=1`), present for full cascades.

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `replacements_per_nm_per_ion` | 1/nm/ion | replacement collisions |

### `e2recoil` (E2RECOIL.txt)

Energy transferred to recoil atoms by depth.

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `ions_eV_per_nm_per_ion` | eV/nm/ion | energy lost by the primary ions to recoils |
| `absorbed_<el>_eV_per_nm_per_ion` | eV/nm/ion | energy absorbed by recoils of element `<el>` |

### `phonon` (PHONON.txt)

Phonons (heat) produced by depth, in Phonons/(nm-Ion) (SRIM's plots treat them as energy).

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `ions_phonons_per_nm_per_ion` | Phonons/(nm ion) | phonons from the primary ions |
| `recoils_phonons_per_nm_per_ion` | Phonons/(nm ion) | phonons from recoils |

### `range` (RANGE.txt)

Final-position (implantation) profile of the ions, and of the recoils of each
element.

| Column | Unit | Meaning |
|---|---|---|
| `depth_nm` | nm | depth |
| `ions_atoms_per_cm3_per_atoms_per_cm2` | (atoms/cm3)/(atoms/cm2) | stopped ions |
| `<el>_atoms_per_cm3_per_atoms_per_cm2` | (atoms/cm3)/(atoms/cm2) | recoils of element `<el>` that came to rest |

Multiply by the fluence in atoms/cm2 to get a concentration in atoms/cm3.

`Range.summary` is a dict with the quantities SRIM prints in the header of
`RANGE.txt`: `mean_depth_nm` (projected range), `straggle_depth_nm`,
`lateral_range_nm`, `lateral_straggle_nm`, `radial_range_nm`, `radial_straggle_nm`,
`skewness` and `kurtosis`. SRIM prints them with 4 significant digits.

## Per-ion tables

### `range3d` (RANGE_3D.txt)

Final position of every ion. Written when `ranges=1` in the settings (`TRIM(..., ranges=1)`, or `settings: {ranges: 1}` in `run.yaml`; the default is 0).
The file is also found in the `SRIM Outputs` subfolder. `.metadata`: as above
with `n_ions` the number of rows (SRIM can leave out a few ions).

| Column | Unit | Meaning |
|---|---|---|
| `ion_number` | | ion number |
| `depth_nm` | nm | final depth (x, along the beam) |
| `y_nm` | nm | final lateral position y |
| `z_nm` | nm | final lateral position z |

Pass `max_rows=n` to read only the first `n` rows (for example `Range3D(folder, max_rows=n)`, or `Backscat(folder, max_rows=n)` for the event files); `truncated` is then True when rows were left out. The default reads every row.

### `exyz` (EXYZ.txt)

Energy, position and stopping of each ion along its path, sampled every time
the ion has lost another `exyz` eV (the setting is the energy increment in eV;
0 switches the file off). `.metadata` has `ion_symbol`, `energy_keV`,
`energy_interval_eV`, `n_ions` and `source`. The parser is based on work by
philis-johan.

| Column | Unit | Meaning |
|---|---|---|
| `ion_number` | | ion number |
| `energy_keV` | keV | ion energy at this point |
| `depth_nm` | nm | depth |
| `y_nm`, `z_nm` | nm | lateral position |
| `electronic_stopping_eV_per_nm` | eV/nm | electronic stopping at this point |
| `last_recoil_energy_eV` | eV | energy given to the last recoil |

### `backscat`, `transmit`, `sputter` (BACKSCAT.txt, TRANSMIT.txt, SPUTTER.txt)

One row per atom leaving the target: backscattered ions (`backscattered=1`),
transmitted ions (`transmit=1`) and sputtered target atoms (`sputtered=1`;
sputtering needs a full cascade, `calculation=2`, to be meaningful). All three
have the same columns. `.metadata` has `ion_symbol`, `energy_keV`, `num_events` and
`source`. A file with only headers gives an empty frame; a zero-byte file gives
an empty frame and a warning.

| Column | Unit | Meaning |
|---|---|---|
| `ion_number` | | number of the ion that caused the event |
| `atomic_number` | | atomic number of the atom that left |
| `energy_keV` | keV | energy when leaving |
| `depth_nm` | nm | depth (see the note) |
| `y_nm`, `z_nm` | nm | lateral position |
| `cos_x`, `cos_y`, `cos_z` | | direction cosines |

SRIM writes the depth of these files as an integer mantissa with an exponent
(`5020011E-04` is 502.0011 A), and for backscattered ions with a minus sign
separated from the digits (`-  6202433E-06` is -6.202433 A). pysrim2 decodes
both.

## `collision`: the event stream

`COLLISON.txt` (setting `collisions=1` for the ion's own collisions, `2` to add
the recoils of full cascades) records every collision. It can be gigabytes, so
it is never read as a whole. `Collision(directory)` reads only the header;
`iter_events()` streams the file line by line, and `.df` builds the DataFrame
chunk-wise from that stream.

```python
results = Results("test_files/SiC-C")
total = 0
for event in results.collision.iter_events():  # flat dicts, constant memory
    if event["kind"] == "recoil" and event["vacancy"]:
        total += 1
df = results.collision.df  # everything; large files give large frames
```

One row/dict per event, in file order: each ion collision (`kind="ion"`) is
followed by the recoils of its cascade (`kind="recoil"`). Fields that do not
apply to a kind are `None` in the dicts and `NaN` in the DataFrame.

| Column | Unit | `ion` events | `recoil` events |
|---|---|---|---|
| `ion_number` | | ion number | ion number |
| `kind` | | `"ion"` | `"recoil"` |
| `energy_keV` | keV | ion energy | none |
| `depth_nm` | nm | depth of the collision | depth of the recoil |
| `y_nm`, `z_nm` | nm | lateral position | lateral position |
| `atom` | | symbol of the atom hit | symbol of the recoil |
| `recoil_energy_eV` | eV | energy given to the atom hit | recoil energy |
| `target_displacements` | | displacements of the whole cascade of this collision | none |
| `target_vacancies` | | vacancies of the cascade | none |
| `target_replacements` | | replacements of the cascade | none |
| `target_interstitials` | | interstitials of the cascade | none |
| `atomic_number` | | none | Z of the recoil |
| `electronic_stopping_eV_per_nm` | eV/nm | electronic stopping Se | none |
| `vacancy` | | none | 1 if the recoil left a vacancy |
| `replacement` | | none | 1 if it was a replacement |

SRIM prints cascade positions (recoils) with fewer digits than the collision
lines (`2718.E+00` against `27179.E-01`).

`Collision.metadata` holds `source`. Per-ion access also works:
`len(collision)` is the number of ions and `collision[i]` a dict with the
collisions of ion `i` and its totals.

### Skipped lines

SRIM sometimes writes recoil lines that belong to no collision (the cascade
header line was lost) and cascade summaries without a collision. They cannot be
attributed to an ion, so they are skipped, counted, and reported by one warning
per `Collision` after the first complete pass.
`Collision.skipped_lines` is the dict `{"recoil": n, "summary": m}` (counted
over the whole file; the first access streams the file once if needed).

## Implantation summaries

`Range.summary` (parsed from the `RANGE.txt` header) is what SRIM reports.
`srim.analysis.implant_summary(df)` computes the same quantities from the
per-ion positions of `range3d.df` (`depth_nm`, `y_nm`, `z_nm`):

```python
from srim.analysis import implant_summary

implant_summary(results.range3d.df)
# {'n_ions': 996, 'mean_depth_nm': ..., 'straggle_depth_nm': ..., 'lateral_range_nm': ...,
#  'lateral_straggle_nm': ..., 'radial_range_nm': ..., 'radial_straggle_nm': ...,
#  'skewness': ..., 'kurtosis': ...}
```

For a large `RANGE_3D.txt`, `implant_summary_chunks(results.range3d.iter_chunks())` gives the same
dictionary (the same values and types) reading one chunk of rows at a time.

| Key | Definition |
|---|---|
| `n_ions` | number of ions (rows) |
| `mean_depth_nm` | projected range: mean of `depth_nm` |
| `straggle_depth_nm` | projected straggling: sample standard deviation (`ddof=1`) of `depth_nm` |
| `lateral_range_nm` | mean of `(|y| + |z|) / 2` |
| `lateral_straggle_nm` | sample standard deviation of the signed `y` and `z` values taken together (`ddof=1`) |
| `radial_range_nm` | mean of `r = sqrt(y^2 + z^2)` |
| `radial_straggle_nm` | sample standard deviation of `r` |
| `skewness`, `kurtosis` | third and fourth standardised moments of `depth_nm` (kurtosis is 3 for a Gaussian) |

SRIM does not document how it computes the lateral straggling. The definition
above is inferred; on the reference case it agrees with the `RANGE.txt` header
to within about 1 % (14.64, 24.18 and 15.49 nm against SRIM's 14.59, 23.82 and
15.44 nm for the depth, lateral and radial straggling), so do not expect exact
equality. The small differences also come from SRIM's 4-digit header and from
ions missing in `RANGE_3D.txt`.

Note that the root-mean-square radial distance (about 34.2 nm for the reference
case) is a different quantity from SRIM's lateral or radial straggling.

## Stopping tables (`SRResults`)

`SR(...).run()` returns an `SRResults` with `.df`, one row per energy, and `.metadata`.

```python
results = SR(layer, ion, output_type=1).run()
results.df.head()
results.metadata  # {'ion_symbol': 'He', 'ion_mass_amu': 4.0026, 'density_g_cm3': 2.33, ...}
```

| Column | Unit | Meaning |
|---|---|---|
| `energy_keV` | keV | ion energy (each row is converted from its own unit: eV, keV or MeV) |
| `electronic_stopping_<unit>`, `nuclear_stopping_<unit>` | see below | stopping power |
| `projected_range_nm` | nm | projected range (each row is converted from its own unit: Å, um, mm, ...) |
| `longitudinal_straggling_nm` | nm | longitudinal straggling |
| `lateral_straggling_nm` | nm | lateral straggling |

The stopping columns follow `output_type`. Types 1-3 (eV/Å, keV/um, MeV/mm) are converted to
`_eV_per_nm`. The other types keep SR's own unit in the name; stopping is never converted
through the density:

| `output_type` | SR unit | Column suffix |
|---|---|---|
| 1, 2, 3 | eV/Å, keV/um, MeV/mm | `_eV_per_nm` |
| 4 | keV/(ug/cm2) | `_keV_per_ug_cm2` |
| 5 | MeV/(mg/cm2) | `_MeV_per_mg_cm2` |
| 6 | keV/(mg/cm2) | `_keV_per_mg_cm2` |
| 7 | eV/(1E15 atoms/cm2) | `_eV_per_1e15_atoms_cm2` |
| 8 | L.S.S. reduced units | `_lss_reduced` |

`.metadata` has `ion_symbol`, `ion_mass_amu`, `density_g_cm3`, `density_atoms_cm3`,
`output_type` and `stopping_unit` (SR's own text, e.g. `MeV/(mg/cm2)`). The old `.data`,
`.ion`, `.target` and `.units` attributes still work but are deprecated (removed in 1.0).

## Beam distributions

These tables exist for distributed runs (see {doc}`beam`).

### Merged per-ion tables

A result of several units (a batched exact beam, or a binned beam) is a `MergedResults`.
Its per-ion tables (`range3d`, `exyz`, `backscat`, `transmit`, `sputter`) are concatenated.
`ion_number` is the global ion number, and these columns come after it:

| Column | Present | Meaning |
|---|---|---|
| `batch` | every merged result | index of the unit (batch) the ion came from |
| `beam_batch` | binned beams | the beam batch the bin's unit belongs to (a point's ions are planned in beam batches: one without `batch_ions` or a precision target, several with them) |
| `bin` | binned beams | index of the bin (row of `beam_bins`) |
| `bin_energy_keV` | binned beams | the bin's energy (the value the bin's run used) |
| `bin_angle_deg` | binned beams | the bin's angle |

### `beam_bins` (binned beams)

`results.beam_bins` has one row per bin (the bins of `srim.beam.binned.bins_frame`). It is
also written as `beam_bins.csv` in the point folder.

| Column | Unit | Meaning |
|---|---|---|
| `bin` | | bin index |
| `energy_keV` | keV | the bin's energy (mean of the bin's interval) |
| `angle_deg` | deg | the bin's angle |
| `energy_low_keV`, `energy_high_keV` | keV | bin edges; NaN when the energy is fixed |
| `angle_low_deg`, `angle_high_deg` | deg | bin edges; NaN when the angle is fixed |
| `probability` | | the bin's probability under the defined distribution |
| `n_ions` | | ions run in this bin |

### `sampled_ions(results)` (exact beams)

`srim.beam.sampled_ions(results)` reads the ions an exact run ran from its `TRIM.DAT`
file, one row per ion. The values are read back from the file (7 significant digits).

| Column | Unit | Meaning |
|---|---|---|
| `ion_number` | | ion number (the global number for a merged result) |
| `batch` | | unit index; only for a merged result (it comes after `ion_number`) |
| `energy_keV` | keV | ion energy |
| `angle_deg` | deg | angle of incidence, `arccos(cos_x)` |
| `azimuth_deg` | deg | direction around the axis, in `[0, 360)` |
| `y_nm`, `z_nm`, `depth_nm` | nm | start position |
| `cos_x`, `cos_y`, `cos_z` | | direction cosines (`cos_x > 0`, into the target) |

## Exporting

Parquet, HDF5 and CSV export of all these tables is described in {doc}`export`.

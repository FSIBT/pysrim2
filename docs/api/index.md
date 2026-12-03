# API reference

One page per part of the library. Each object is documented on one page only.

- {doc}`srim`: `TRIM`, `SR`, `Ion`, `Layer`, `Target`, `Element` and `Material`.
- {doc}`output`: the parsed SRIM outputs (`Results` and the output tables).
- {doc}`spec`: `RunSpec` and the parts of a `run.yaml`.
- {doc}`scan`: scans over many runs and their results.
- {doc}`scan-events` and {doc}`scan-extract`: the events of a scan run, and the extractors that turn a run into the columns of a scan row.
- {doc}`paths`: where pysrim2 keeps its data, the SRIM install and the wine prefix.
- {doc}`notebook`: `load_run`, which reads a run or scan folder for a notebook, finished or not.
- {doc}`beam`: beam distributions and their runs.
- {doc}`analysis`: `implant_summary`.
- {doc}`core`: the natural isotopes and the common materials with their formulas.
- {doc}`export`: Parquet, HDF5 and CSV export.
- {doc}`mcp`: the agent server's config snippets and activity log.
- {doc}`plot`: the plots of a `Results` object.

```{toctree}
:maxdepth: 1
:hidden:

srim
output
spec
scan
scan-events
scan-extract
paths
notebook
beam
analysis
core
export
plot
mcp
```

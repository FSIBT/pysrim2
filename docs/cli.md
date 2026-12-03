# Command line

The `pysrim2` command runs SRIM and scans, and sets SRIM up. It is installed with the
package (also available as `python -m srim`).

```shell
pysrim2 --version
pysrim2 install [COMPONENT ...] [--dry-run] [--yes] [--agent claude|all] [--scope user|project]
pysrim2 doctor [--json]
pysrim2 app
pysrim2 mcp [--print-config claude|codex|gemini|cursor|vscode|generic]
pysrim2 run run.yaml [--set KEY=VALUE]... [-o/--output DIR]
pysrim2 run-job DIR
pysrim2 import TRIM.IN [-o/--output run.yaml]
pysrim2 clean runs [--older-than DAYS] [--dry-run]
pysrim2 scan run scan.yaml [--set KEY=VALUE]... [--workers N] [--retries N]
               [--backend local|container] [--image REF]
               [--ui plot|dashboard|web|plain|json] [--no-wait] [--host HOST] [--port PORT]
               [--plot X,Y[,HUE]] [-o/--output DIR] [--cache DIR | --no-cache]
pysrim2 scan prepare scan.yaml -o/--output DIR [--jobs N] [--set KEY=VALUE]...
pysrim2 scan collect DIR [--cache DIR | --no-cache]
pysrim2 scan clean [DIR] [--cache DIR] [--all] [--dry-run]
```

## `pysrim2 install`

Installs what pysrim2 needs to run SRIM. Without component names it picks a
default set for your platform:

| Platform | Default components |
|---|---|
| Windows | `srim`, `vb5`, `skill` |
| Linux with wine, or without a container runtime | `wine`, `srim`, `skill` |
| Linux or macOS with Podman/Docker | `image`, `skill` |
| macOS without a runtime | `runtime`, `image`, `skill` |

Components: `srim` (download SRIM-2013, verify its checksum, keep
`LEGAL.rtf` next to it), `vb5` (Windows: Visual Basic 5 runtime and OCX
controls), `wine` (Linux: wine packages and the private prefix), `runtime`
(Podman), `image` (pull `ghcr.io/fsibt/pysrim2`, see {doc}`container`), `skill`
(see {doc}`agents`) and `app` (the desktop app's extra into this pysrim2 install, with the notebook
tools and the Chromium of the PDF export; see {doc}`app`). Steps already satisfied print `[ok] ...: already
installed`.

Options:

`--dry-run`
: Print every step with its exact commands and change nothing.

`--yes`
: Run steps that need admin rights (package installs, `regsvr32`) without
  asking, and overwrite an agent skill pysrim2 did not write.

`--agent claude|all`, `--scope user|project`
: Where the agent skill goes (default `claude`, `user`).

Without `--yes`, a step that needs admin rights asks `[y/N]` on a terminal
and is skipped (with its commands printed) otherwise.

## `pysrim2 app`

Opens the desktop app (see {doc}`app`): a window with a guided setup for the three routes
(native, wine or container), a status bar that says what to do next, and a dark or light
theme. It needs the `app` extra; without it the command prints
`the desktop app is not installed (or incomplete); run: pysrim2 install app` and exits with 2. Install the
extra with `pysrim2 install app`.

## `pysrim2 doctor`

Checks Python, SRIM (`TRIM.exe`, `LEGAL.rtf`), on Linux wine,
an archive extractor, a downloader and the private prefix, the optional agent
skill, and (when native SRIM is not possible) the container runtime and
image. Failing checks print a `fix:` line.

`--json` prints:

```json
{
  "checks": [
    {"name": "trim-exe", "ok": true, "detail": "/home/me/.local/share/pysrim2/srim/TRIM.exe", "fix": ""},
    {"name": "wine", "ok": false, "detail": "not found", "fix": "run: pysrim2 install wine"}
  ]
}
```

Each check has `name`, `ok` (boolean), `detail` (what was found) and `fix`
(empty when `ok`).

## `pysrim2 run`

Runs TRIM from a `run.yaml` (see {doc}`run-spec`), using the SRIM install that
`pysrim2 doctor` reports. The outputs, `TRIM.IN` and a `run.yaml` with the
provenance of the run (including the seed that was used) are copied to the
`--output` directory (default `./srim-output-<UTC timestamp>`, e.g.
`srim-output-20261104T101500Z`).

`--set KEY=VALUE` changes a value before the run; repeat it for each value. Keys are dotted
paths into the `spec:` section, list items are addressed by index, and values are converted by
the schema:

```shell
pysrim2 run run.yaml --set ion.energy_keV=30 --set target.0.thickness_nm=50 --set number_ions=500
```

The older form with several values after one `--set` (`--set a=1 b=2`) still works, but prints
`pysrim2: --set with several values is deprecated; repeat --set for each` on stderr.

An invalid file or `--set` is reported with the dotted key at fault and
nothing is run.

## `pysrim2 import`

Reads a `TRIM.IN` (written by SRIM or pysrim) and writes the equivalent
`run.yaml` (default `./run.yaml`; an existing file is only overwritten with an
explicit `-o`). Layer thicknesses are converted from Angstrom to nm; element
masses that differ from pysrim2's element table are kept as `mass_amu`; the
random seed in the file is kept (SRIM's own files often have 0).

## `pysrim2 clean runs`

Removes the run directories of `TRIM.run()` and `pysrim2 run` that no process uses. With
`--older-than DAYS` only those unused for that long; without it, every unused one (folders
younger than a minute are kept). `--dry-run` lists them. See {doc}`concurrency`.

## `pysrim2 run-job`

Runs the units of a job folder that are not done yet (`job.yaml`, outputs in `out/`).
It is what the container back end and a Slurm array task run. See {doc}`scans`.

## `pysrim2 scan`

Parameter scans: `run` runs a `scan.yaml` on this machine (local workers, or one container
per unit), `prepare` writes the job folders and `submit.sbatch` for a Slurm array, `collect`
builds the result once the tasks are done, and `clean` removes cache entries or a whole scan
folder. `--ui` picks the live view (`plot`, `dashboard`, `web`, `plain` or `json`; see
{doc}`scans`). Scan options: `--workers`, `--backend`, `--image` (container), `--output` (the
scan folder, default `./scan-<UTC time>`), `--cache` or `--no-cache`, `--retries` (default 1),
`--host` and `--port` (web view, default `127.0.0.1:8000`), `--plot X,Y[,HUE]` (plot view),
`--no-wait` (the views close when the scan has finished instead of staying open until q or
Ctrl-C), and `--set` (changes the scan's base run). The web view has no authentication: see the note in
{doc}`scans`.

```shell
pysrim2 scan run scan.yaml --ui plain --output my-scan
pysrim2 scan clean my-scan --dry-run
```

## `pysrim2 mcp`

Runs the MCP server (see {doc}`agents`) over stdio, for an AI agent. The client that
starts it talks to it through standard input and output; nothing listens on a port. It needs
the `mcp` extra (`uv tool install "pysrim2[mcp]"`); without it the command prints how to
install the extra and exits with 2.

`--print-config CLIENT` prints the config that starts the server for a client and exits
without starting it. `CLIENT` is `claude`, `codex`, `gemini`, `cursor`, `vscode` or `generic`.
The config goes to standard output alone, so it can be redirected; the file it belongs in is
printed on standard error:

```shell
pysrim2 mcp --print-config gemini > pysrim2-gemini.json   # its place is printed on stderr
pysrim2 mcp --print-config claude                          # then run the printed line
```

The server's relative paths are resolved from its working directory, which the client sets.

## Exit codes

One table for every command:

| Code | Meaning |
|---|---|
| 0 | ok (`doctor`: all checks ok; `scan run`: every point done or cached) |
| 1 | failed: a run, an install step or a scan point failed (or is missing), or a `doctor` check failed |
| 2 | bad input or usage: an invalid file, `--set` value or scan folder, an output file that already exists (`import` without `-o`), nothing could start (no SRIM, no container runtime), or `app` / `mcp` without their extra |
| 3 | `install` finished but skipped an admin step (rerun with `--yes`, or run the printed commands) |
| 130 | cancelled with Ctrl-C (a partial scan result is written) |

The details of each `scan` command and `run-job` are in {doc}`scans`.

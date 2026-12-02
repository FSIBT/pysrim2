# Benchmarks: SRIM under different wine set-ups

Times real SRIM runs in different set-ups (host wine, container images, CPU
architectures) and checks that they give the same numbers. Not part of the test
suite; run by hand when a wine, image or platform change is on the table.

- `bench.py LABEL` runs the cases with pysrim2 in the current environment and
  writes `<out>/<LABEL>.json`: the wall time of every repeat (the whole
  `TRIM.run()`: prefix clone, wine start, TRIM, parsing) and a fingerprint of the
  output (hashes of the numeric rows of `RANGE_3D.txt`, `RANGE.txt`, `VACANCY.txt`,
  `IONIZ.txt`; the mean depth). With the fixed seed, the same hashes mean
  bit-identical results.
- `run.sh LABEL [bench.py options]` runs `bench.py` in one set-up (host or an image)
  and writes to `results/<os>-<arch>/` (e.g. `linux-x86_64`, `darwin-arm64`).
- `compare.py results/<os>-<arch>/*.json` prints a table; the first file is the
  reference for "same".
- `images/<name>.Dockerfile`: images for set-ups that are not the published one.
  Build them from the repository root, so they install the pysrim2 of the checkout.

Since 0.13.0 pysrim2 runs wine headless (its null display driver, no Xvfb);
`--display null` gives the same for set-ups with an older pysrim2 (0.12 and older
used `xvfb-run`), such as a published image built before that change.

Cases (seed 12345): `boron200` (the README reference case, mean depth about 282 Å),
`boron2000` (quick K-P, 2000 ions), `ni_cascade` (500 keV Ni in Ni, full cascades,
100 ions: mostly TRIM's own physics). Pick with `--cases`, repeats with `--repeat`.

## Set-ups

| label | what |
|---|---|
| `host` | the host's wine, native (Linux) |
| `image-main` | `ghcr.io/fsibt/pysrim2:main`: `linux/amd64`, Debian wine 10, classic 32-bit wine |
| `wow64-amd64` | `images/wow64-amd64.Dockerfile`: Arch wine, pure WoW64 (no i386 Unix side), 64-bit prefix |
| `arm64-box64` | `images/arm64-hangover.Dockerfile`: Debian arm64 + Hangover 11.16 (Wine 11), SRIM's x86 code through Box64 |
| `arm64-fex` | the same image, SRIM's x86 code through FEX (`HODLL=libwow64fex.dll`) |

To add a set-up: add `images/<name>.Dockerfile` and a line in `run.sh`.

## Linux x86_64

```sh
podman build --platform linux/amd64 -f benchmarks/images/wow64-amd64.Dockerfile -t pysrim2-bench:wow64-amd64 .
cd benchmarks
./run.sh host; ./run.sh image-main; ./run.sh wow64-amd64
python3 compare.py results/linux-x86_64/*.json
```

The arm64 image cannot be used here: wine segfaults at once under qemu-user.

## macOS (Apple Silicon)

Needs Podman (`brew install podman; podman machine init; podman machine start`) or
Docker Desktop. Wine on arm64 needs 4 KiB pages: `podman machine ssh getconf PAGESIZE`
should print 4096.

```sh
podman build --platform linux/arm64 -f benchmarks/images/arm64-hangover.Dockerfile -t pysrim2-bench:arm64-hangover .
podman pull --platform linux/amd64 ghcr.io/fsibt/pysrim2:main
cd benchmarks
./run.sh arm64-box64; ./run.sh arm64-fex
./run.sh image-main --repeat 1   # slow under emulation
python3 compare.py results/darwin-arm64/image-main.json results/darwin-arm64/arm64-*.json
```

## Results

### 2026-12-01, Linux x86_64 (i9-14900K), best of 3

| set-up | wine | boron200 | boron2000 | ni_cascade | output |
|---|---|---|---|---|---|
| image-main | 10.0 (Debian), classic | 2.0 s | 14.1 s | 43.3 s | reference |
| host | 11.22 (openSUSE), classic | 6.8 s | 18.5 s | 49.3 s | identical |
| wow64-amd64 | 11.23 (Arch), WoW64 | 5.2 s | 17.3 s | 56.0 s | identical |

- SRIM runs in a WoW64 wine with a 64-bit prefix (needed pysrim2's WoW64 support,
  `wine_is_wow64` in `srim/installer/wine.py`), with bit-identical output.
- Most of the host's extra time is `xvfb-run`: openSUSE's and Arch's script start
  Xvfb and then `sleep 3`; Debian's waits for Xvfb's ready signal (about 20 ms).
  WoW64 is about 15 to 30 % slower than classic wine in the cascade case.

### 2026-12-01, Linux x86_64: Xvfb against wine's null display driver

`--display null`; `-p8` is the wall time of 8 copies started at once (best of 2).

| set-up | boron200 | boron2000 | ni_cascade | p8 boron200 | p8 boron2000 |
|---|---|---|---|---|---|
| image-main, Xvfb | 2.0 s | 14.1 s | 43.3 s | 3.1 s | 20.9 s |
| image-main, null | 1.8 s | 10.7 s | 41.0 s | 2.4 s | 17.6 s |
| host, Xvfb | 6.8 s | 18.5 s | 49.3 s | 6.1 s | 23.6 s |
| host, null | 1.8 s | 11.4 s | 44.4 s | 2.7 s | 17.9 s |
| wow64-amd64, Xvfb | 5.2 s | 17.3 s | 56.0 s | 6.3 s | 24.6 s |
| wow64-amd64, null | 1.9 s | 12.0 s | 51.3 s | 2.6 s | 18.8 s |

- All outputs are bit-identical to `image-main` with Xvfb.
- The null driver is faster everywhere, also where Xvfb starts at once: TRIM draws
  its plots during the run, and drawing to nothing is cheaper (boron2000: -24 %).
- SR Module (He 1 MeV in Si) runs headless too: 0.5 s against 3.6 s, identical table.
- A new prefix (wineboot, winetricks' OCX installers, VB5) sets up with no X server
  at all, and TRIM runs in it with the null driver.
- Unrelated: SR Module with B 20 keV in Si (`energy_min` 1 keV) hung after writing
  most of its table, with Xvfb and with the null driver. SR Module hangs for any
  table that ends below 33 keV; since 0.13.0 pysrim2 asks for at least 33 keV and
  cuts the table back.

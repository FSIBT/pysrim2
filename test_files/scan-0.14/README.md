# scan-0.14

A finished two-point scan folder written by 0.14.1 code (commit 4a863f2, code identical to
v0.14.1). It is the fixture for the 0.15 migration of old scan folders (old `scan.csv` columns).

How it was made: `srim.scan.run_scan` with `runner=tests.app.runners.fixture_runner` (the
outputs of `test_files/1`, no SRIM), `PYSRIM2_SCAN_RUNNER` unset, `workers=1`, `ions=100`, the
boron on gold on silicon base spec (20 keV B, 7 degrees, 100 nm Au on 1000 nm Si, seed 12345),
grid `{"ion.energy_keV": [10, 20]}` and
`extract=["implant_summary", "peak_vacancy_depth", {"vacancy_at": {"depth_nm": 50}}, "energy_to_recoils"]`.
The `cache/` folder and the lock files were deleted.

Do not regenerate with newer code: the point is that the files are what 0.14 wrote.

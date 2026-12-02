# run.yaml schema versioning — short design (approved 2026-12-01)

- **Why:** run.yaml files outlive the pysrim2 that wrote them and get shared. Today every file says
  `version: 1`, although files using features added since 0.8 (azimuth, position, beam, distributions,
  scans) can't be read by 0.8. An older pysrim2 should refuse such a file with a clear message instead
  of a confusing key error, and every new feature must bump the version.
- **Scheme:** `major.minor`. Minor = a new key or value; major = a breaking change (a newer pysrim2
  converts the old form on load). Written quoted (`version: "1.1"`) because YAML reads `1.1` as a float.
- **Reader:** accepts `1` (int) and the strings `"1"` / `"1.N"`. A file needing a newer schema than this
  pysrim2 knows is refused: `run.yaml needs schema 1.2; this pysrim2 reads up to 1.1 — upgrade pysrim2`.
  A wrong type or form (`1.1` as a float, `"x"`) is a clear error too.
- **Writer:** stamps the lowest version that covers the features the file uses. A plain run stays
  `version: 1`, so 0.8–0.13 can still read it.
- **1.1 =** everything after 0.8: `ion.azimuth_deg`, `ion.position`, the `beam` section, distributions
  (shaped quantities given as mappings), and the `scan:` section.
- **Feature table** in `srim/spec.py`: each schema version → what it introduced; the writer's
  detection and the docs both use it.
- **Guard:** a snapshot test of every accepted key (spec tables, settings, beam, position, shape params,
  scan section keys). Adding a key without updating the snapshot *and* the feature table fails CI.
- **Hash stability:** `RunSpec.version` and `to_dict()["version"]` stay int `1`, because `spec_hash`
  hashes `to_dict()`; changing it would change point ids and cache keys. The stamped version is
  computed only when writing the file.
- **In scope:** `RunSpec.to_yaml`/`from_yaml`, `Scan.to_yaml`, the app's new document, `docs/run-spec.md`
  (scheme plus a compatibility promise: a pysrim2 reads every older 1.x file), CHANGELOG.
- **Not in scope:** `settings.json`, scan result folders, the internal job file, export `metadata.yaml`.
- **Approaches considered:** A (always stamp the newest version — simple, but makes plain files
  unreadable by older pysrim2), B (lowest version that can read the file — picked), C (per-feature flags
  list in the file — more precise, more noise).

# EW-002 · E02 shared representation / restoration pilot

2026-12-13. No Codex used. Private repository gate: mcbbugu/elastic-workspace exists and has push access, but visibility was public when checked; no upload allowed. E01 preserved. PTS 0.5.4 baseline inherited from EW-001, not freshly fully audited or executed.

## KA and ODC
- Nix 2.34.9 store optimise: https://nix.dev/manual/nix/2.34.9/command-ref/nix-store/optimise — existing deduplication by NAR equivalence, including executable bit. Not a novel mechanism.
- pnpm node-modules settings: https://pnpm.io/13.x/settings/node-modules — copy, hardlink, clone, and clone-or-copy; writable build inputs need separation. Direct competitor to naïve shared mutable files.
- Extend task restoration across tool boundaries only if a real advantage over these existing mechanisms can be demonstrated. Filesystem-native CoW remains a competitor not tested here.

## Method
Run `python experiments/e02.py > results/e02-container.json` in an isolated environment with Python 3.13.5. 100 actual standard library source files, 3 constructed project trees with deterministic version differences on 10 files in each of two trees; 3 repeats. Baseline independent file copies vs dedup by hash and mode using hardlinks vs content-addressed object store plus per-path manifest. Materialized copies have independent inodes. Verify SHA-256 and mode for each regular file before testing failure. Test in-place mutation, absent object, corrupt object and successful retry. All storage figures sum allocated file blocks once per inode, exclude directory/FS overhead, are not physical volume delta. Folded includes manifest. No live user assets touched.

## Results
Independent: 9,510,912 B; hardlinks: 3,874,816 B (59.26% reduction); folded CAS: 3,862,528 B (59.39% reduction); fully restored: 9,510,912 B. Each repeat 300 paths, 119 objects. Median times: hardlinks 33.84 ms; fold 49.02 ms; restore 67.52 ms. Timings for prototype only, not comparisons to real package managers. All three hardlink tests propagated mutation across projects. All three restored-copy tests isolated mutation; 6/6 missing/corrupt object trials refused publication and cleaned staging; 3/3 retries verified. Error handling is exception-level, not crash/power-loss durability. Read-only mode bits do not enforce immutability against privileged writers. No claim of all metadata or arbitrary manifest safety. Restore assumes trusted generated manifest, no symlink/ACL/xattrs/ownership/timestamps tested. No energy/write telemetry.

## CYM / AR
Evidence supports separating logical identity from representation for bounded regular-file fixtures. It does not establish general workspace equivalence, superiority to Nix/pnpm, or minimal information. A folded representation is only useful if available and intact, with space for rehydration. Restoring all files returns to full allocation; peak space and partial restore now deserve priority over further compression tests. Reject shared writable hardlinks for generic mutable projects. Use existing CAS/CoW mechanisms rather than inventing a new storage layer. No PTS change.

## Next
E03 test staged partial restoration with an explicit required-file set, missing dependency detection, manifest trust and write-space budget; compare full restore against actual task execution and incremental restoration. Mac baseline and APFS measurements remain pending; do not call Codex. Test crash/disk-full in isolated fixtures before considering any real resource changes. Keep repository private before upload.

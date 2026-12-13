# EW-005 / E03c: transactional mutable overlay
2026-12-13. Linux isolated runtime, Python 3.13.5, SQLite 3.46.1. No author Mac, user data or Codex.

## KA
- https://docs.kernel.org/filesystems/overlayfs.html — lower/upper layers, copy-up and whiteouts. Existing mechanism; not mounted/tested here.
- https://www.sqlite.org/atomiccommit.html — rollback journal atomic transactions; process-exit tests below are not proof of hardware durability.

## Method and evidence
`experiments/e03c.py`: 86 real stdlib source paths, three initially identical workspaces A/B/C, compressed ZIP base + local manifest + SQLite overlay (FULL synchronous, DELETE journal). Explicit byte reads, tombstones, workspace revision checks, a scratch path with explicit commit, independent ordinary files as content reference. Three repeats, 14 boolean checks each, 42/42 true. Full logical content comparison with ordinary copies before crash injection, including added file, deletion/recreation and divergent modifications. A new small Python source executes via compile/exec, not a full import system or IDE. Simulated unauthorized traversal path and changed overlay BLOB with original digest refused. Pre/post commit hard process exit via os._exit(73), reopening SQLite and verifying expected state, 6/6; not during commit, disk-full or power-loss testing. Base digest unchanged. No hostile concurrent actors, symlinks, ACLs, xattrs, directory operations or ordinary arbitrary writable path interface tested. Scratch writeback is explicit; stale revision test is sequential, not simultaneous editor integration. Revision is workspace-wide and may reject independent edits; no merging.

Initial ordinary file allocation 5,500,928 B vs elastic 475,136 B (91.36% reduction). After regular mutations 5,505,024 B vs 528,384 B (90.40%). Scratch allocation snapshot 503,808 B (not peak). All three repeats same space figures. File st_blocks*512 incl base, manifest, DB, and scratch when present; not volume net savings; excludes directory metadata, external runtime, loader. No peak journal usage, SSD writes, energy, RAM or standalone speed comparison; normal timing includes both overlay and reference operations plus checks. Ordinary copies deliberately share no deduplication/compression, not comparison to APFS clones or native overlayfs.

`experiments/e03c_sensitivity.py`: 3 repeats * 4 fractions; deterministic random replacements of equal lengths, independent per workspace; all full content comparisons asserted (36 workspace snapshots). Not actual source edits. Median allocations (B):

| Fraction by path count | Changed paths/workspace | Ordinary | Elastic | Median savings |
|---|---:|---:|---:|---:|
|0|0|5500928|475136|91.36%|
|0.1|9|5500928|958464|82.58%|
|0.5|43|5500928|3035136|44.83%|
|1|86|5500928|5644288|-2.61%|

The last point is a negative result: a retained base plus three divergent uncompressed overlays can exceed the independent baseline. Retaining original base allows historical recovery not offered by the ordinary copies; comparison is equal current content, not equal historical retention. No universal break-even inferred. Random replacements intentionally stress low compressibility, not typical development behavior. No automatic compaction, migration or deletion proposed on this evidence alone.

## CYM / AR / CCP
E03 bounded proof of concept sufficient to move to E04 (agent state recovery); avoid further overlay feature expansion until actual workload requires it. Candidate insight: resource representation must account for divergence and retained historical recovery obligations, not only immediate workspace size. Later E06 compare checkpoint/history/replay cost, and E07 test ENOSPC and interruptions during commit. No new PTS mechanism. Repository rechecked public, push=true, size=0; no upload. PTS main ref verified unchanged at be3a861f6274491748c0b88fe838c131ce6b5dca. All raw data included. No claim of full PTS executor run.

# EW-003 / E03 — task-selective materialization
2026-12-13. Linux isolation, no user data, no Codex. PTS main tree be3a861f6274491748c0b88fe838c131ce6b5dca (remote tree query; not re-reading every function). Repo private gate remains blocked: public, push true.

## KA/ODC
Git partial clone (https://git-scm.com/docs/partial-clone) already supports demand-fetch of promised objects and distinguishes corruption; batching, offline availability and provider cost matter. Bazel remote caching (https://bazel.googlesource.com/bazel/+/refs/heads/error-details/site/docs/remote-caching.md) distinguishes action inputs/results from CAS. The experiment uses Python import interception as a bounded demonstration, not a novel general filesystem or replacement for these mechanisms. No exhaustive literature review.

## Protocol and evidence
86 actual stdlib Python source files across eight namespaces, 85 unique byte objects, three repetitions, four small synthetic tasks using real library code. Full and lazy materialization from same local CAS in fresh subprocesses, alternating order by repeat. Verified hashes on every materialization; compared output pairs (12/12). Python outside the selected namespaces remains available from the installed runtime; the runner uses json before removing its namespace, so not a cold or hermetic dependency closure. Only controlled namespace imports intercepted, not arbitrary filesystem accesses. No pyc, no actual user projects. Timing excludes subprocess startup, corpus preparation and cleanup. File allocation st_blocks*512 excludes directories, process RSS, underlying filesystem sharing, runner, and system runtime. Peak materialized file allocation sampled after each staging write; no eviction, so peak equals final in successful runs. No physical SSD/energy measurements. Raw file includes source manifest hashes.

Full materialization 1,830,912 bytes (1788 KiB); CAS + manifest 1,843,200 bytes (1800 KiB).

| Task | Materialized paths | Lazy KiB | Workspace saving | Full ms median | Lazy ms median | Local total excess vs standalone full KiB |
|---|---:|---:|---:|---:|---:|---:|
| json | 4/86 | 52 | 97.09% | 17.95 | 6.53 | 64 |
| email | 17/86 | 272 | 84.79% | 63.61 | 35.44 | 284 |
| xml | 10/86 | 148 | 91.72% | 35.90 | 29.73 | 160 |
| late | 7/86 | 156 | 91.28% | 32.60 | 26.17 | 168 |

39 executions: 24 paired normal, 3 restricted prediction failures on data-driven import, 3 zero-budget refusals, 3 missing object and 3 corrupt object failures, 3 successful retries after restoration. All assertions passed. Zero-budget is a policy gate, not ENOSPC or quota verification; no crash durability or general metadata recovery. Prediction strategy deliberately permits only json; this demonstrates incomplete prediction, not a benchmark of dependency prediction algorithms. No actual remote transfer. This is a sufficiency witness for each observed task, not proof of minimality or future task coverage. Union of observed imports: 34 paths.

## CYM/AR
Positive: lazy restore reduces transient materialization vs full restore from same local store; late dependencies can be resolved in controlled import channel. Negative: same-disk local CAS plus copied active files costs more than standalone full source storage, for all four tasks. Do not claim overall disk savings from workspace-only measurements. The next design must compare total unique local allocation and recovery availability, including storage tier, compression, deduplication, copies and metadata. Prefer existing mechanisms (Git partial clone, APFS clones, CAS) over custom generalized runtime. No upstream change.

## Next
E03b compare local compressed CAS vs uncompressed CAS, direct execution from read-only representation where feasible, and demand fetch from isolated provider (separate accounting, not pretend remote is free). Measure local + provider cost, cumulative task switching, missing provider, and recovery headroom. E04-E08 remain pending. Real Mac evidence pending. CCP: preserve this report, code, raw measurements and prior E01/E02 assets. No upload while public.

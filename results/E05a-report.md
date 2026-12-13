# E05a — Bounded userspace memory/storage/recompute comparison (EW-008)
2026-12-13. Inherits EW-007 archive (CRC check passed). PTS main a5e3984d79bd9a4dae17ef8105a48efce163a6f6, confirmed branches/main; delta from ed3fb64 only THOUGHT_UNIVERSE.md bounded six-book review, no applicable contract change. GitHub elastic-workspace public, push true, size 0; no upload. No Codex, no real user data or changes to PTS.

## Method and provenance
Linux x86_64 Python 3.13.5, stdlib only, `python -S experiments/e05a.py results/e05a-container.json`. Three 8 MiB synthetic deterministic payloads (repeating pattern, SHAKE-256 fixed seed, PBKDF2 240000 iterations then SHAKE-256), four modes, three independent processes per case, three recoveries per process. Randomized order within repeat. All 108 recoveries match SHA-256 and size, across modes/repeats; same generator is the oracle, not independently verified algorithm. Each worker limited to 256 MiB address space, 16 MiB single-file size, 10 s soft CPU limit, 20 s subprocess timeout; sequential, checks free disk and available memory/cgroup headroom. No host pressure injection, no system config edits, no cache flush. Temporary files only, raw disk writes fsynced. RAM modes not durable across restart. Regeneration assumes immutable known recipe and seed already in code; not an arbitrary user asset replacement. Initial generation measured separately. All modes release temporary buffers and call gc and malloc_trim at phase boundaries; explicit experiment policy, not default allocator behavior. RSS/PSS/anonymous/Swap from smaps_rollup; ru_maxrss lifetime high-water includes setup and may differ from sampled smaps counters; not a phase-specific peak. No observed swap in restore samples. st_blocks*512 measures allocated file blocks not physical SSD writes. OS page cache excluded from process RSS; disk reads warm, no cold read claims. Hash verification cost measured separately. Timing sums exclude initial generation, initial digest, memory sampling, trim, process launch/cleanup. CPU process time not energy; no wall-time equivalence or statistical significance claims.

Initial run failed before valid results: normal Python startup preloaded environment modules (~416 MB virtual size, ~95 MB RSS, 10 threads), exceeded 256 MiB cap during SHAKE allocation; cleanup failed for two empty temp dirs. Reproduced, checked directories and removed only those empty dirs with rmdir. Changed runner to `-S` (minimal Python startup; ~14 MB virtual at initial probe) and corrected repeated pattern sizing to use its actual length before final run. No aborted-run timing included. Never increased cap. Final 36 workers completed.

## Measured medians
Anonymous delta relative to own baseline; live RSS is median of per-run max sampled restore RSS. Peak RSS lifetime high-water; allocation MiB. Time values ms. Restore per-read pooled median (9 observations); total = fold + 3 restore + 3 verify, per-run median. CPU and wall separately measured; individual clocks/host scheduling may vary.

| Payload | Mode | Idle anon delta MiB | Idle RSS MiB | Live RSS MiB | Lifetime peak RSS MiB | Disk MiB | Fold wall / CPU ms | Restore wall / CPU ms | Total wall / CPU ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| repeated | resident | 8.008 | 20.781 | 20.789 | 28.750 | 0.000 | 0.003 / 0.000 | 0.001 / 0.000 | 15.427 / 15.955 |
| repeated | compressed_ram | 0.027 | 12.855 | 28.949 | 28.898 | 0.000 | 25.789 / 28.006 | 9.394 / 11.916 | 70.440 / 71.902 |
| repeated | disk | 0.004 | 12.781 | 20.789 | 28.750 | 8.000 | 8.194 / 4.095 | 2.686 / 3.981 | 30.850 / 28.142 |
| repeated | regenerate | 0.004 | 12.777 | 28.781 | 28.750 | 0.000 | 0.004 / 0.000 | 4.617 / 4.008 | 32.443 / 36.151 |
| cheap_prng | resident | 8.008 | 20.773 | 20.781 | 20.750 | 0.000 | 0.004 / 0.000 | 0.001 / 0.000 | 16.699 / 19.977 |
| cheap_prng | compressed_ram | 8.008 | 20.844 | 36.918 | 37.000 | 0.000 | 216.828 / 215.968 | 8.124 / 8.002 | 268.661 / 271.894 |
| cheap_prng | disk | 0.004 | 12.781 | 20.789 | 20.754 | 8.000 | 6.211 / 4.643 | 2.741 / 2.715 | 32.296 / 30.180 |
| cheap_prng | regenerate | 0.004 | 12.773 | 20.777 | 20.750 | 0.000 | 0.004 / 0.000 | 19.364 / 20.020 | 73.174 / 76.000 |
| costly_prng | resident | 8.008 | 20.797 | 20.805 | 20.750 | 0.000 | 0.004 / 0.000 | 0.001 / 0.000 | 14.947 / 15.778 |
| costly_prng | compressed_ram | 8.008 | 20.867 | 36.941 | 37.000 | 0.000 | 193.473 / 191.979 | 7.631 / 8.006 | 230.300 / 227.974 |
| costly_prng | disk | 0.004 | 12.805 | 20.812 | 20.754 | 8.000 | 8.421 / 4.750 | 2.572 / 2.522 | 31.688 / 30.953 |
| costly_prng | regenerate | 0.004 | 12.801 | 20.805 | 20.754 | 0.000 | 0.004 / 0.000 | 59.700 / 59.937 | 202.092 / 203.988 |

## KA and ODC
- Apple Activity Monitor memory pressure, compression, swap and file cache: https://support.apple.com/en-lamr/guide/activity-monitor/actmntr1004/mac (official documentation, not measurement of author's Mac).
- Linux zswap compressed RAM cache and CPU/I/O tradeoff: https://kernel.org/doc/html/v5.18/admin-guide/mm/zswap.html (version-specific docs, conceptual inheritance only; no claim about actual kernel configuration).
- Linux proc accounting: https://www.kernel.org/doc/html/latest/filesystems/proc.html?highlight=smaps_rollup (RSS/PSS measurement semantics; excludes unmapped file cache).
ODC: VM, storage, algorithmic regeneration, allocator, observability and safety. Missing production workloads, Mac VM/APFS, system-level page cache, device energy and disk wear; no exhaustive research or claimed novelty.

## Findings and next decision
Repeated payload compresses to 20,389 bytes; pseudorandom expands to 8,391,174 bytes. Compression can increase live memory (cheap PRNG 36.918 vs resident 20.781 MiB). Disk offload reduces measured anonymous idle footprint but requires 8 MiB allocated file and can shift memory to kernel cache. Cheap regeneration has no stored payload and may be reasonable when disk is constrained; costly regeneration trades higher CPU/latency (59.700 ms median restore vs 2.572 ms warm disk). Neither recipe restores arbitrary user data. No global optimum; policy requires peak transition memory budget and valid recovery constraints, not only target idle footprint. CYM: avoid additional single-object compression benchmarks, move to bounded multi-object scheduling under simulated budgets, compare static LRU / always compress vs adaptive eligible choices; record misses and unsafe/refused transitions, real resource use, total costs, oracle for tiny cases if practical. Keep E05a pilot distinct from real Mac pressure and system-wide scheduling. AR: no new PTS layer. CCP: preserve source, raw JSON, summary, failure record, next task. E04 real agent recovery, E06-E08 not completed.

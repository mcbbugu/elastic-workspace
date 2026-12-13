# EW-009 / E05b — Bounded multi-object scheduling
2026-12-13. PTS main a5e3984d79bd9a4dae17ef8105a48efce163a6f6 confirmed unchanged; EW-008 cumulative archive CRC verified. Remote mcbbugu/elastic-workspace public, push true, size zero; no upload. No Codex, no user data or upstream changes.

## Method and limitations
Linux isolated userspace, Python stdlib. `python -S experiments/e05b.py results/e05b-container.json`. Eight 1 MiB deterministic objects; 3 repeat, 2 cheap SHAKE, 3 costly PBKDF2+SHAKE. All recipes valid for fixture only; oracle SHA-256 precomputed by same generator outside timed trace. All policies share LRU victim selection, start recipe-only, verify disk spill before dropping original, and have regeneration fallback. Adaptive knows fixture class (not inferred online), compresses repeat, prefers disk for costly and discards cheap to recipe; fixed attempts compression and rejects ratio >=0.9; LRU disk first. Compressed victims can be discarded to verified recipe. No future accesses used. No live arbitrary-data, durability, dirty state, deadline or production filesystem test. No claims of optimality.

54 sequential workers: 3 repeats × 3 policies × 3 traces × 2 budgets, 36 accesses each. 1944/1944 content-verified requests; 432/432 final-object hash checks. 27/27 separate tight-budget pinned-object refusal probes preserved state; all 54 traces meet model steady payload, reserved transition and allocated disk limits. 256 MiB RLIMIT_AS, 4 MiB per-file RLIMIT_FSIZE, 10 s CPU soft/12 hard, 20 s subprocess timeout; initial free disk, MemAvailable and cgroup checks where exposed. No system resource pressure or configuration changes. Normal payload 3 MiB+64 KiB, transition 5 MiB+256 KiB, disk 2 MiB; tight same steady, transition 3 MiB+256 KiB, disk 1 MiB. Reservation includes currently tracked bytes and explicit temporary allowances (compression/decompression 2 MiB+128 KiB; other restore 1 MiB+128 KiB; write 128 KiB). This is a model, not a verified bound on real allocator, libraries, file cache, or local references; sampled RSS includes Python overhead. RSS samples at operation boundaries; not exact transient peaks. Lifetime HWM through validation includes setup and final checks. Disk st_blocks measures file allocation; writes are application payload bytes; page cache and physical SSD/energy unknown. Times include instrumentation, hash and fsync, exclude process launch, oracle prep, final verification and pinned probes. No cache flush or cold I/O claims; no confidence intervals; 3 repeats only.

## First pilot retained
36 workers, 1296/1296 accesses, 18 pinned probes. Exactly 3 MiB steady payload caused compressed objects to be discarded immediately when they prevented a full new raw object from fitting; zero compression hits. Preserved source `e05b_first_pilot.py` and raw `e05b-first-pilot.json`, excluded from final performance table. Increased steady payload allowance by 64 KiB equally for all strategies and added compress_loop trace. This is an explicit post-pilot design adjustment, not evidence of general performance. Corrected redundant disk-allocation expression and HWM field name. No increased process limit.

## Final results (medians, per 36 requests)
| Budget | Trace | Policy | Wall ms | CPU ms | p95 request ms | File writes MiB | Peak disk MiB | Mean post-access payload MiB | Model peak MiB | Sampled RSS MiB | Guard declines | ZIP hits |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | mixed | lru_disk | 195.097 | 183.74 | 18.246 | 11.0 | 2.0 | 2.917 | 3.125 | 18.234 | 0 | 0 |
| normal | mixed | fixed_compress | 702.839 | 680.751 | 43.179 | 11.0 | 2.0 | 2.919 | 5.13 | 19.324 | 0 | 2 |
| normal | mixed | adaptive | 184.027 | 174.194 | 16.333 | 9.0 | 2.0 | 2.919 | 5.13 | 18.367 | 0 | 2 |
| normal | shift | lru_disk | 92.727 | 89.106 | 16.397 | 2.0 | 2.0 | 2.917 | 3.125 | 17.188 | 0 | 0 |
| normal | shift | fixed_compress | 115.056 | 116.023 | 16.812 | 1.0 | 1.0 | 2.917 | 5.125 | 18.895 | 0 | 0 |
| normal | shift | adaptive | 74.732 | 76.03 | 15.574 | 0.0 | 0.0 | 2.917 | 5.125 | 17.234 | 0 | 0 |
| normal | compress_loop | lru_disk | 132.786 | 107.448 | 6.125 | 33.0 | 2.0 | 2.917 | 3.125 | 18.164 | 0 | 0 |
| normal | compress_loop | fixed_compress | 318.084 | 309.81 | 28.507 | 8.0 | 1.0 | 2.92 | 5.13 | 20.008 | 0 | 24 |
| normal | compress_loop | adaptive | 135.046 | 123.939 | 6.352 | 8.0 | 1.0 | 2.92 | 5.13 | 18.734 | 0 | 24 |
| tight | mixed | lru_disk | 228.782 | 227.431 | 17.568 | 5.0 | 1.0 | 2.917 | 3.125 | 18.203 | 0 | 0 |
| tight | mixed | fixed_compress | 230.675 | 227.283 | 17.862 | 5.0 | 1.0 | 2.917 | 3.125 | 18.207 | 33 | 0 |
| tight | mixed | adaptive | 170.506 | 166.855 | 15.38 | 6.0 | 1.0 | 2.917 | 3.125 | 18.203 | 14 | 0 |
| tight | shift | lru_disk | 79.8 | 78.888 | 15.201 | 1.0 | 1.0 | 2.917 | 3.125 | 17.188 | 0 | 0 |
| tight | shift | fixed_compress | 80.819 | 78.555 | 15.274 | 1.0 | 1.0 | 2.917 | 3.125 | 17.188 | 3 | 0 |
| tight | shift | adaptive | 70.642 | 72.0 | 13.686 | 0.0 | 0.0 | 2.917 | 3.125 | 17.18 | 2 | 0 |
| tight | compress_loop | lru_disk | 217.915 | 197.346 | 20.124 | 17.0 | 1.0 | 2.917 | 3.125 | 18.168 | 0 | 0 |
| tight | compress_loop | fixed_compress | 203.786 | 190.799 | 17.542 | 17.0 | 1.0 | 2.917 | 3.125 | 18.164 | 33 | 0 |
| tight | compress_loop | adaptive | 81.552 | 73.359 | 5.059 | 8.0 | 1.0 | 2.917 | 3.125 | 18.234 | 25 | 0 |

Across final workers, maximum sampled RSS 20.008 MiB, zero swap in samples, 330 candidate-transition guard declines (not failed main requests). Final probes and post-access allocations separately validated. Fixed compression normal mixed ~3.60x LRU wall, adaptive normal mixed ~5.7% lower than LRU, normal compress loop 24 ZIP hits and 8 vs 33 MiB writes but slightly slower. Tight compress loop zero ZIP hits, adaptive fallback to recipes for cheap/repeat and disk for expensive; 81.552 vs 217.915 ms and 8 vs 17 MiB writes. Tight mixed adaptive writes 6 vs LRU 5 MiB, illustrating a tradeoff. No general weighted net benefit because weights are unknown and all assets synthetic, reconstructible, known class.

## KA / ODC
- Linux zswap official versioned docs: https://www.kernel.org/doc/html/v6.7/admin-guide/mm/zswap.html (compression, LRU backing swap; not system configuration proof).
- Cao and Irani, Cost-Aware WWW Proxy Caching Algorithms, USITS 1997: https://www.usenix.org/conference/usits-97/cost-aware-www-proxy-caching-algorithms and https://static.usenix.org/publications/library/proceedings/usits97/full_papers/cao/cao_html/node8.html (locality, cost and size; not applying competitive bound to this scheduler).
ODC: caching, VM, resource accounting, transaction safety, recomputation. Missing non-reconstructible assets, online uncertain costs, unequal sizes, system page cache, macOS, energy.

## CYM / AR / CCP
No new PTS layer. Evidence supports resource policy conditional on transition feasibility, not universal superiority. Next EW-010/E06a: calibrate cost including initial folding, retention and reuse, compare against a small offline oracle and test uncertain future demand, non-regenerable protected objects and distribution shifts; no real host exhaustion; do not automate user-data changes. E07/E08 actual durability and real workload pending. Real agent recovery still unverified. Continue button per author.

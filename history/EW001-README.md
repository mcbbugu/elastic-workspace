# Elastic Workspace

Independent private research candidate. Hypothesis: ownership, residency and current work requirements may be separated subject to recovery, availability and integrity constraints. Safety and work continuity take priority over resource savings. E01 pilot, not a product.

## Reproduce
`python3 experiments/e01.py > e01-local.json` runs a bounded Python installation sample and generated controls inside a new temp directory, removes only its own fixtures. Requires Python 3.9+; no network or extra packages. Check free space before execution (allow at least 100 MiB); do not run on a critically full volume. `bash experiments/mac-baseline.sh` is read-only, Darwin only, aggregate baseline; inspect before sharing. Results from each environment must remain distinct.

## KA (initial, not exhaustive)
- Apple APFS cloning: https://developer.apple.com/documentation/foundation/about-apple-file-system
- File Provider data residency: https://developer.apple.com/documentation/fileprovider/synchronizing-the-file-provider-extension ; eviction restrictions: https://developer.apple.com/documentation/fileprovider/nsfileprovidermanager/evictitem(identifier:completionhandler:)
- Nix store dedup: https://nix.dev/manual/nix/2.34/command-ref/new-cli/nix3-store-optimise.html
- pnpm store: https://pnpm.io/symlinked-node-modules-structure
- Denning 1968 working set (bibliographic/abstract): https://doi.org/10.1145/363095.363141
- Codex CLI resume/fork: https://learn.chatgpt.com/docs/cli/reference (logical continuation does not imply process snapshot equivalence).
- Remaining KA gaps: APFS transparent compression implementation, CRIU, Bazel, reproducible builds, cross-host scheduling, incremental computation and recent research.

## E01 result
See raw results JSON for source/packed allocated bytes, compression/restoration wall and CPU time across three trials. gzip-6 vs xz-3 identical allocated size for source samples, xz costs more time. Random data expands; already-compressed data has zero allocated savings. Byte-identical recovery confirmed; metadata and crash recovery not tested. No claims about author Mac or real disk reclamation. A byte hash alone cannot prove full workspace recovery.

## Policy candidate
Only consider a strategy if integrity, rights, dependency availability and recovery-time constraints are satisfied. Compare allocated space saving, temporary peak disk requirement, wall/CPU time, energy, writes, risk, maintenance and interruption. Keep vector metrics until tradeoff weights are measured or specified; do not invent a universal efficiency score. Preserve irreplaceable state. No automatic change to actual user data.

See RESUME.md for next work unit and blockers.

# EW-004 / E03b: verified direct execution from archive
2026-12-13. Linux isolated runtime, Python 3.13.5. No Codex or user Mac.

## KA
- https://docs.python.org/3/library/zipimport.html: existing archive imports for Python source/bytecode, excludes native dynamic modules. Not a claim of novelty.
- https://docs.python.org/3/library/importlib.html: custom loader contract.
- https://www.kernel.org/doc/html/latest/filesystems/erofs.html and https://kernel.org/doc/html/v6.10/filesystems/squashfs.html: existing compressed read-only filesystems, not tested here.

## Method
86 real standard library source paths, 4 synthetic task types, sequence JSON/email/XML/dynamic HTML import/JSON in fresh processes with retained workspace. Three repeats rotating strategy order; 4 strategies; path-access probe after sequence, missing and changed-valid-ZIP-member faults on direct mode. Custom loader verifies SHA-256 against local manifest before compilation; native runtime and dependencies outside roots remain external. No pyc writes. File-backed modes verify bytes then use ordinary import; no concurrent mutation tested. Archive creation and initial ordinary file provisioning excluded from timed sequence. All allocations count regular-file st_blocks*512 for fixture including manifest and archive; not whole-volume physical savings, no directory/metadata/runtime/loader footprint. Timings include loader setup inside worker, not subprocess launch, filesystem scan or fixture creation. OS cache not controlled. RSS recorded but all strategy sequence maxima identical (97932 KiB); no useful memory conclusion. No real disk writes/energy/remote provider measured. Raw JSON and reproduction script accompany report.

## Evidence
78 actual runs: 60 normal sequence tasks (45 comparisons against plain, all equal); 12 path probes (9 success, direct 3 expected NotADirectoryError); 6 direct fault runs rejected (3 missing, 3 changed member with valid ZIP CRC). All assertions passed.

| Strategy | first task allocation KiB | after sequence KiB | median sequence wall ms | CPU ms | newly written source paths |
|---|---:|---:|---:|---:|---:|
| plain |1796|1796|86.72|86.25|0|
| full |2232|2232|116.33|116.10|86|
| lazy |496|1020|90.71|90.71|34|
| direct |444|444|87.66|87.66|0|

Direct vs plain: (1796-444)/1796=75.28% allocation reduction. Archive contains all corpus; not proof all paths verified at runtime. On-demand verification does not establish integrity of unvisited members or protection against manifest tampering. Direct execution is not universal: path-based consumer cannot open synthetic ZIP origin. Compressed read-only filesystem may bridge compatibility gap but is not evaluated. A separate physical/network provider was deferred in favor of tested local direct mechanism; no remote performance conclusions.

## CYM / AR
E03a demonstrated local raw CAS duplication defeats total-space benefits; E03b shows a bounded alternative removes duplicate file materialization, but path semantics matter. Do not build universal runtime or add PTS layers. Next E03c compare immutable base with narrow writable overlay and path-demand fallback against full copies, account all local bytes and mutation isolation, test deletion/reappearance semantics. E04 onward pending. No real user mutations, upstream writes or Codex usage. Repo still public, uploads prohibited.

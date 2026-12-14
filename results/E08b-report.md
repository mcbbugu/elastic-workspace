# EW-015 / E08b — heterogeneous projects and idle build artifacts
2026-12-14. PTS main a5e3984d79bd9a4dae17ef8105a48efce163a6f6; base 9a4010739da4074763d8a8c92cfe8f993f765f9f. No Codex or user-data changes. Public repository authorization applies.

## Method
Four synthetic projects, six real Python 3.13.5 stdlib source files and four synthetic modified variants (not upstream releases). All arms share immutable content-addressed dependency files, source backup and identity, dependency lock, artifact identity, and an actually allocated 512 KiB reserve. The generated project-specific table of 4096 SHA-256 strings plus app source is compiled, marshalled and actually executed; dependency content hashes affect output but dependencies are not imported as production libraries. Expected build identity generated during setup for all arms and during edit; included in respective time. Four arms: keep all build artifacts, LRU1, LRU2, idle2 (LRU2 plus age >=4 request steps); three traces, three repeats, rotated order. 256 MiB address-space and 2 MiB individual file limits; sampled file allocation cap 16 MiB; isolated temporary directory. 36 workers / 624 task outputs match across arms within traces; 5904 dependency hash checks. 36/36 bad-backup refusals and 36/36 modeled quota refusals without changing protected source. Each worker restores a deleted fixture source; corruption injected only if cache artifact resident. Safety probes separate from normal timing and peak; no actual disk exhaustion. Reserve hash checked. Build outputs verified by hash and execution.

## Measurements
Medians of 3; step-weighted allocated space, not time weighted. File blocks include all artifacts, backup, identity, reserve; peak sampled including staging. Workload wall and CPU exclude setup and separate probes; writes are application bytes, not SSD writes; RSS is worker process.
|Trace|Arm|Initial KiB|Final KiB|Peak KiB|Mean KiB|Wall ms|CPU ms|Rebuild ms|Setup ms|Workload builds|Writes MiB|Peak RSS MiB|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|cold|keep|1904|1904|2172|1904|209.712|178.037|64.957|370.042|2|0.516|22.035|
|cold|lru1|832|1100|1368|1100|402.832|352.030|274.925|221.082|9|2.322|24.066|
|cold|lru2|832|1368|1636|1352.235|367.979|325.639|235.073|215.554|8|2.064|24.055|
|cold|idle2|832|1368|1636|1226.118|366.357|324.117|249.704|225.054|8|2.064|24.047|
|churn|keep|1904|1904|2172|1904|200.673|182.430|67.734|339.974|2|0.516|22.062|
|churn|lru1|832|1100|1368|1100|597.911|517.046|494.504|212.992|17|4.386|24.035|
|churn|lru2|832|1368|1636|1352.235|558.826|493.049|448.059|222.142|17|4.386|24.031|
|churn|idle2|832|1368|1636|1352.235|542.727|456.634|450.837|200.464|17|4.386|24.035|
|return|keep|1904|1904|2172|1904|209.334|184.147|66.945|350.966|2|0.516|21.215|
|return|lru1|832|1100|1368|1100|446.988|327.519|314.822|236.374|9|2.322|21.137|
|return|lru2|832|1368|1636|1353.111|267.407|227.716|130.419|244.332|4|1.032|21.137|
|return|idle2|832|1368|1636|1278.667|281.640|249.698|169.102|213.686|6|1.548|21.133|

Keep has 4 additional setup builds; other arms zero persisted setup builds. Cold idle2 mean -9.33% vs LRU2, equal builds. Return -5.50% mean but +2 builds and +50% writes. Churn equal space/build count vs LRU2; keep faster during workload, not universally best including setup. No meaningful RAM benefit; no universal scalar ROI. No production application, native dependency builds, real Mac/APFS, actual energy/SSD writes, independent failure domain, real ENOSPC or power loss verified. Per-file fsync and rename not joint source/backup transaction; directory fsync absent. Modeled quota uses 4 KiB payload rounding, not a proven filesystem bound. Reserve adequacy unverified. Synthetic idle threshold not optimum.

## KA and CYM
ccache manual https://ccache.dev/manual/latest.html (age, size, recency), Bazel https://docs.bazel.build/command-line-reference.html (disk cache size/age/idle collection): basic eviction already exists. No novelty claim. Next synthesize E01-E08 and design macOS read-only inventory + decision contract; avoid further synthetic expansion unless it changes a specific decision.

## Reproduction and records
python -S experiments/e08b.py /tmp/e08b-results.json
The original raw JSON (268796 bytes, SHA256 3cf69bc5773ddfdee5bf3ae07d25f27c03efc72169e1c2945e6bf3ab5ed11a18) was packed losslessly by column and dictionary to results/e08b-packed.json.xz; all measurement/record values compared equal after decode (pretty-print ordering not retained). Source blob 00235fd8eee9811ed78692e17f65147f7c8946c3; packed blob 1c7ac18b3c773bc0f7c838e889b211274cf9b04d. Decoder:
```python
import json,lzma
from pathlib import Path
x=json.loads(lzma.decompress(Path('results/e08b-packed.json.xz').read_bytes()))
def decode(fields,vals):
    return {k:(x['output_dictionary'][v] if k=='output' else v/1e6 if k.endswith('_ms') else v) for k,v in zip(fields,vals)}
runs=[]
for vals,events in x['runs']:
    r=decode(x['fields'],vals)
    r['rows']=[decode(x['event_fields'],e) for e in events]
    runs.append(r)
print(json.dumps(dict(platform=x['platform'],python=x['python'],runs=runs),indent=2))
```

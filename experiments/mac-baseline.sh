#!/bin/bash
# Read-only aggregate metrics; no personal file paths, credentials, process arguments or session contents.
set -u
if [ "$(uname -s)" != Darwin ]; then echo 'Requires macOS' >&2; exit 2; fi
export LC_ALL=C
printf '=== OS ===\n'; sw_vers; uname -m
printf '\n=== Hardware ===\n'; sysctl hw.memsize hw.ncpu hw.model 2>/dev/null
printf '\n=== Filesystem capacity ===\n'; df -k / /System/Volumes/Data 2>/dev/null
printf '\n=== Memory ===\n'; vm_stat; sysctl vm.swapusage; memory_pressure -Q 2>/dev/null || true
printf '\n=== APFS container aggregate capacity (bytes) ===\n'
diskutil apfs list -plist 2>/dev/null | python3 -c 'import plistlib,sys; d=plistlib.load(sys.stdin); print([{k:c.get(k) for k in ("CapacityCeiling","CapacityFree")} for c in d.get("Containers",[])])' 2>/dev/null || true
printf '\n=== Selected process group RSS (KiB; shared pages may be counted repeatedly) ===\n'
ps -axo rss=,comm= | awk '{r=$1; $1=""; s=tolower($0); if(s ~ /codex/) k="codex"; else if(s ~ /simulator|coresimulator/) k="simulator"; else if(s ~ /xcode|swift|clang/) k="build_tools"; else if(s ~ /visual studio code|cursor|idea/) k="ide"; else next; sum[k]+=r; n[k]++} END {for(k in sum) print k,n[k],sum[k]}'

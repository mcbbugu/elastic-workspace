#!/usr/bin/env python3
"""Read-only sample collection from Python installation; writes only a new temporary dir.
No user project access. Optional output is stdout. No network or dependencies."""
import gzip, lzma, hashlib, json, os, platform, resource, shutil, statistics, sys, sysconfig, tempfile, time, zlib
from pathlib import Path

def allocated(p): return p.stat().st_blocks * 512

def run():
    root=Path(sysconfig.get_path('stdlib'))
    samples={}
    for name, patterns in [('python_source',('*.py',)),('compiled_bytecode',('__pycache__/*.pyc',)),('native_extensions',('lib-dynload/*.so','lib-dynload/*.dylib'))]:
        paths=sorted({p for pat in patterns for p in root.glob(pat) if p.is_file() and not p.is_symlink()})[:64]
        if paths: samples[name]=[(p.name,p.read_bytes()) for p in paths]
    # deterministic controls, not representative user data
    import random
    rng=random.Random(20261213)
    raw=rng.randbytes(1024*1024)
    samples['random_control']=[('random',raw)]
    samples['precompressed_control']=[('gzip',gzip.compress(raw,mtime=0))]
    samples['json_log_fixture']=[('events',b''.join((json.dumps({'seq':i,'event':'build','status':'ok','module':'example'})+'\n').encode() for i in range(20000)))]
    methods={'gzip6':(lambda b:gzip.compress(b,compresslevel=6,mtime=0),gzip.decompress),'xz3':(lambda b:lzma.compress(b,preset=3),lzma.decompress)}
    result={'environment':{'platform':platform.platform(),'machine':platform.machine(),'python':sys.version.split()[0],'zlib':zlib.ZLIB_VERSION,'cpu_count':os.cpu_count()},'scope':'Python runtime files and generated controls; not author Mac; 3 warm repeated trials, per-file compression','metrics_note':'allocated bytes = st_blocks*512 for files only; excludes metadata and external storage; wall and process CPU include file reads/writes plus codec and hash verification on restore; physical SSD writes and energy unknown','rows':[]}
    with tempfile.TemporaryDirectory(prefix='ew-e01-') as tmp:
        base=Path(tmp)
        result['environment']['temp_free_bytes']=shutil.disk_usage(base).free
        for cat, entries in samples.items():
            d=base/cat; d.mkdir(); source=d/'original'; source.mkdir()
            for i,(_,b) in enumerate(entries): (source/str(i)).write_bytes(b)
            hashes=[hashlib.sha256(b).hexdigest() for _,b in entries]
            source_bytes=sum(len(b) for _,b in entries); source_alloc=sum(allocated(p) for p in source.iterdir())
            for method,(enc,dec) in methods.items():
                trials=[]
                for trial in range(3):
                    out=d/f'{method}-{trial}'; out.mkdir(); restored=out/'restored';restored.mkdir(); pack=out/'packed';pack.mkdir()
                    w=time.perf_counter();c=time.process_time()
                    for i in range(len(entries)): (pack/str(i)).write_bytes(enc((source/str(i)).read_bytes()))
                    fold_ms=(time.perf_counter()-w)*1000; fold_cpu=(time.process_time()-c)*1000
                    w=time.perf_counter();c=time.process_time()
                    for i in range(len(entries)):
                        p=restored/str(i);p.write_bytes(dec((pack/str(i)).read_bytes()));assert hashlib.sha256(p.read_bytes()).hexdigest()==hashes[i]
                    restore_ms=(time.perf_counter()-w)*1000; restore_cpu=(time.process_time()-c)*1000
                    trials.append({'fold_ms':fold_ms,'fold_cpu_ms':fold_cpu,'restore_ms':restore_ms,'restore_cpu_ms':restore_cpu,'packed_bytes':sum(p.stat().st_size for p in pack.iterdir()),'packed_allocated_bytes':sum(allocated(p) for p in pack.iterdir()),'restored_allocated_bytes':sum(allocated(p) for p in restored.iterdir()),'bytes_verified':source_bytes,'file_hashes_verified':len(entries)})
                    shutil.rmtree(out) # only self-created isolated data
                result['rows'].append({'category':cat,'codec':method,'files':len(entries),'source_bytes':source_bytes,'source_allocated_bytes':source_alloc,'trials':trials,'median':{k:statistics.median(t[k] for t in trials) for k in trials[0]}})
    return result
if __name__=='__main__': print(json.dumps(run(),indent=2))

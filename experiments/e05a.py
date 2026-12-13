#!/usr/bin/env python3
"""Bounded Linux userspace resource tradeoff pilot. No system pressure injection."""
import ctypes, gc, hashlib, json, os, platform, random, resource, shutil, subprocess, sys, tempfile, time, zlib
from pathlib import Path
SIZE=8*1024**2
KINDS=('repeated','cheap_prng','costly_prng')
MODES=('resident','compressed_ram','disk','regenerate')
REPEATS=3
READS=3
LIMIT=256*1024**2

def make(kind):
    seed=b'elastic-workspace/E05a/v1'
    if kind=='repeated':
        pattern=b'event: reusable workspace state\n'; return (pattern*((SIZE//len(pattern))+1))[:SIZE]
    if kind=='costly_prng':
        seed=hashlib.pbkdf2_hmac('sha256',seed,b'ew008-fixed-salt',240000)
    return hashlib.shake_256(seed).digest(SIZE)

def digest(x): return hashlib.sha256(x).hexdigest()
def mem():
    d={}
    for l in Path('/proc/self/smaps_rollup').read_text().splitlines():
        if ':' in l:
            k,v=l.split(':',1)
            if v.strip().endswith('kB'): d[k]=int(v.split()[0])
    return {k:d[k] for k in ('Rss','Pss','Anonymous','Swap')}

def trim():
    gc.collect(); ctypes.CDLL(None).malloc_trim(0)
def timed(fn):
    t=time.perf_counter_ns(); c=time.process_time_ns(); result=fn()
    return result, {'wall_ms':(time.perf_counter_ns()-t)/1e6,'cpu_ms':(time.process_time_ns()-c)/1e6}

def worker(kind, mode):
    resource.setrlimit(resource.RLIMIT_AS,(LIMIT,LIMIT))
    resource.setrlimit(resource.RLIMIT_FSIZE,(16*1024**2,16*1024**2))
    resource.setrlimit(resource.RLIMIT_CPU,(10,11))
    with tempfile.TemporaryDirectory(prefix='ew008-') as d:
        path=Path(d)/'state.bin'; trim(); baseline=mem()
        source,gen=timed(lambda:make(kind)); assert len(source)==SIZE
        expected=digest(source)
        def fold():
            if mode=='resident': return source
            if mode=='compressed_ram': return zlib.compress(source,6)
            if mode=='disk':
                with path.open('wb') as f:
                    f.write(source); f.flush(); os.fsync(f.fileno())
                return None
            return None # fixed recipe already in code; not general user data
        stored,fold_time=timed(fold)
        del source; trim(); idle=mem()
        allocated=path.stat().st_blocks*512 if path.exists() else 0
        logical=path.stat().st_size if path.exists() else 0
        stored_bytes=len(stored) if isinstance(stored,bytes) else 0
        readings=[]
        for _ in range(READS):
            def restore():
                if mode=='resident': return stored
                if mode=='compressed_ram': return zlib.decompress(stored)
                if mode=='disk': return path.read_bytes()
                return make(kind)
            payload,read=timed(restore)
            live=mem(); actual,check=timed(lambda:digest(payload))
            assert len(payload)==SIZE and actual==expected
            del payload; trim(); after=mem()
            readings.append({'restore':read,'verify':check,'live_kib':live,'after_kib':after,'digest':actual})
        return {'kind':kind,'mode':mode,'baseline_kib':baseline,'initial_generation':gen,'fold':fold_time,'idle_kib':idle,'disk_allocated_bytes':allocated,'disk_logical_bytes':logical,'stored_payload_ram_bytes':stored_bytes,'process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'reads':readings,'expected_digest':expected}

def main(out):
    if shutil.disk_usage(tempfile.gettempdir()).free<64*1024**2: raise RuntimeError('insufficient disk headroom')
    available=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
    if available<LIMIT*2: raise RuntimeError('insufficient available memory')
    # cgroup v2, if present; no writes to cgroup or system configuration.
    cg=Path('/sys/fs/cgroup')
    if (cg/'memory.max').exists():
        mx=(cg/'memory.max').read_text().strip()
        if mx!='max' and int(mx)-int((cg/'memory.current').read_text())<LIMIT*2: raise RuntimeError('insufficient cgroup headroom')
    runs=[]
    for rep in range(REPEATS):
        jobs=[(k,m) for k in KINDS for m in MODES]; random.Random(800+rep).shuffle(jobs)
        for k,m in jobs:
            p=subprocess.run([sys.executable,'-S',__file__,'--worker',k,m],capture_output=True,text=True,timeout=20,check=True)
            r=json.loads(p.stdout); r['repeat']=rep; runs.append(r)
    for k in KINDS:
        group=[r for r in runs if r['kind']==k]
        assert len({r['expected_digest'] for r in group})==1
        assert all(x['digest']==group[0]['expected_digest'] for r in group for x in r['reads'])
    Path(out).write_text(json.dumps({'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},'size_bytes':SIZE,'repeat_count':REPEATS,'reads_per_run':READS,'address_space_limit_bytes':LIMIT,'runs':runs},indent=2)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='--worker': print(json.dumps(worker(*sys.argv[2:])))
    else: main(sys.argv[1])

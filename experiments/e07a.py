import os, sys, json, hashlib, zlib, tempfile, subprocess, time, errno, resource
from pathlib import Path

# All mutation is confined to newly created temporary directories. No system quota changes.
N=65536
H=lambda b: hashlib.sha256(b).hexdigest()
def syncdir(d):
    fd=os.open(d,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)
def put(p,b):
    with p.open('wb') as f:
        f.write(b); f.flush(); os.fsync(f.fileno())
def manifest(name, digest):
    body=json.dumps({'name':name,'sha256':digest},sort_keys=True).encode()
    return json.dumps({'body':body.decode(),'checksum':H(body)},sort_keys=True).encode()
def readrep(d,name,h):
    if name not in ('old.bin','new.z'): raise ValueError('unknown representation')
    b=(d/name).read_bytes()
    if name=='new.z': b=zlib.decompress(b)
    if len(b)!=N or H(b)!=h: raise ValueError('bad content')
    return b
def current(d,expected):
    o=json.loads((d/'current.json').read_bytes()); b=o['body'].encode()
    if H(b)!=o['checksum']: raise ValueError('bad metadata')
    m=json.loads(b)
    if m['sha256']!=expected: raise ValueError('unexpected identity')
    readrep(d,m['name'],expected); return m['name']
def install(d,name,h):
    put(d/'manifest.tmp',manifest(name,h)); os.replace(d/'manifest.tmp',d/'current.json'); syncdir(d)
def recover(d,h):
    try: return 'current:'+current(d,h)
    except (OSError,ValueError,KeyError,TypeError,zlib.error): pass
    # Independent trusted identity supplied by test harness; no guessing from damaged manifest.
    for name in ('old.bin','new.z'):
        try: readrep(d,name,h)
        except (OSError,ValueError,zlib.error): continue
        install(d,name,h); return 'repair:'+name
    return 'refused'
def worker(d,fault,policy):
    resource.setrlimit(resource.RLIMIT_AS,(128*1024**2,128*1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE,(1024**2,1024**2))
    raw=(d/'old.bin').read_bytes(); h=H(raw); packed=zlib.compress(raw)
    def stop(tag):
        if fault==tag: os._exit(77)
    if policy=='naive':
        (d/'old.bin').unlink(); syncdir(d); stop('after_delete')
    if fault=='quota_data':
        put(d/'data.tmp',packed[:len(packed)//2]); raise OSError(errno.ENOSPC,'injected payload quota')
    put(d/'data.tmp',packed); stop('after_data_write')
    os.replace(d/'data.tmp',d/'new.z'); syncdir(d); stop('after_data_publish')
    readrep(d,'new.z',h)
    m=manifest('new.z',h)
    if fault=='quota_meta':
        put(d/'manifest.tmp',m[:len(m)//2]); raise OSError(errno.ENOSPC,'injected metadata quota')
    put(d/'manifest.tmp',m); stop('after_meta_write')
    os.replace(d/'manifest.tmp',d/'current.json'); stop('after_commit_rename')
    syncdir(d); stop('after_commit_sync')
    current(d,h)
    if policy=='compact': (d/'old.bin').unlink(); syncdir(d)
    stop('after_cleanup')
def allocation(d): return sum(p.stat().st_blocks*512 for p in d.iterdir() if p.is_file())
def run():
    rows=[]
    cases=[('retain',x) for x in ('normal','after_data_write','after_data_publish','after_meta_write','after_commit_rename','after_commit_sync','after_cleanup','quota_data','quota_meta','corrupt_payload','corrupt_meta','missing_payload','missing_meta','both_corrupt')]
    cases += [('compact',x) for x in ('normal','after_cleanup','corrupt_payload','corrupt_meta','missing_payload','missing_meta','both_corrupt')]+[('naive','after_delete'),('naive','quota_data')]
    for rep in range(3):
        for policy,fault in cases:
            with tempfile.TemporaryDirectory(prefix='ew012-') as tmp:
                d=Path(tmp); raw=os.urandom(4096)+b'A'*(N-4096); h=H(raw)
                put(d/'old.bin',raw); install(d,'old.bin',h); before=allocation(d)
                t=time.perf_counter_ns(); proc=subprocess.run([sys.executable,'-S',__file__,'worker',tmp,fault,policy],capture_output=True,timeout=5); elapsed=time.perf_counter_ns()-t
                after=allocation(d)
                if fault in ('corrupt_payload','both_corrupt'):
                    p=d/'new.z'; b=bytearray(p.read_bytes()); b[len(b)//2]^=255; put(p,b)
                    if fault=='both_corrupt' and (d/'old.bin').exists(): put(d/'old.bin',b'broken')
                if fault in ('corrupt_meta','both_corrupt'): put(d/'current.json',b'{bad')
                if fault=='missing_payload': (d/'new.z').unlink()
                if fault=='missing_meta': (d/'current.json').unlink()
                try: pre=current(d,h)
                except (OSError,ValueError,KeyError,TypeError,zlib.error): pre='invalid'
                t=time.perf_counter_ns(); status=recover(d,h); recover_ns=time.perf_counter_ns()-t
                final=current(d,h) if status!='refused' else None
                expect_refused=(policy=='naive' or fault=='both_corrupt' or (policy=='compact' and fault in ('corrupt_payload','missing_payload')))
                assert (status=='refused')==expect_refused,(policy,fault,status)
                expected_rc=77 if fault.startswith('after_') else 75 if fault.startswith('quota_') else 0
                assert proc.returncode==expected_rc,(policy,fault,proc.returncode,proc.stderr)
                if policy=='retain' and fault in ('after_data_write','after_data_publish','after_meta_write','quota_data','quota_meta'): assert final=='old.bin'
                if fault in ('after_commit_rename','after_commit_sync','after_cleanup') and policy!='naive': assert final=='new.z'
                rows.append(dict(rep=rep,policy=policy,fault=fault,rc=proc.returncode,pre=pre,status=status,final=final,expected_refused=expect_refused,old_exists=(d/'old.bin').exists(),before_alloc=before,post_worker_alloc=after,after_recovery_alloc=allocation(d),worker_ns=elapsed,recover_ns=recover_ns,identity=h))
    return {'environment':{'platform':sys.platform,'python':sys.version.split()[0],'payload_bytes':N,'repeats':3,'quota':'injected partial write + ENOSPC; not real disk quota','scope':'single writer, trusted external digest, no power-loss claim'},'rows':rows}
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker':
        try: worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
        except OSError as e:
            if e.errno!=errno.ENOSPC: raise
            sys.exit(75)
    else: print(json.dumps(run(),indent=2))

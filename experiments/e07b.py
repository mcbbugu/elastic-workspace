#!/usr/bin/env python3
"""Bounded synthetic recovery trials; never accepts a user data path as a fixture."""
import hashlib, hmac, json, os, pathlib, platform, resource, sqlite3, subprocess, sys, tempfile, time
N=65536

def digest(b): return hashlib.sha256(b).hexdigest()
def connect(root):
    c=sqlite3.connect(root/'state.db',timeout=3,isolation_level=None)
    c.execute('PRAGMA synchronous=FULL')
    return c

def snapshot(root):
    with connect(root) as c:
        rev,b,d=c.execute('SELECT rev,payload,digest FROM state').fetchone()
        return [rev,digest(b),d,c.execute('PRAGMA integrity_check').fetchone()[0]]

def manifest(root, data, rev=1):
    body={'object':'fixture','rev':rev,'size':len(data),'digest':digest(data)}
    raw=json.dumps(body,sort_keys=True,separators=(',',':')).encode()
    tag=hmac.new((root/'identity/key').read_bytes(),raw,'sha256').hexdigest()
    (root/'identity/manifest.json').write_text(json.dumps({'body':body,'tag':tag}))

def setup(root):
    (root/'identity').mkdir(); (root/'backup').mkdir()
    data=os.urandom(N); (root/'backup/object').write_bytes(data)
    (root/'identity/key').write_bytes(os.urandom(32)); manifest(root,data)
    with connect(root) as c:
        c.execute('PRAGMA journal_mode=DELETE')
        c.execute('CREATE TABLE state(rev INTEGER,payload BLOB,digest TEXT)')
        c.execute('INSERT INTO state VALUES(1,?,?)',(b'bad',digest(data)))
    return data

def authenticate(root):
    m=json.loads((root/'identity/manifest.json').read_text()); b=m['body']
    raw=json.dumps(b,sort_keys=True,separators=(',',':')).encode()
    if not hmac.compare_digest(m['tag'],hmac.new((root/'identity/key').read_bytes(),raw,'sha256').hexdigest()): raise ValueError('identity')
    data=(root/'backup/object').read_bytes()
    if b['object']!='fixture' or b['rev']!=1 or b['size']!=N or len(data)!=N or digest(data)!=b['digest']: raise ValueError('backup/version')
    return data

def crash(point,here):
    if point==here: os._exit(77)

def worker(root,point,quota,unsafe):
    resource.setrlimit(resource.RLIMIT_AS,(256*1024**2,256*1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE,(2*1024**2,2*1024**2))
    try: data=authenticate(root)
    except (OSError,ValueError,KeyError,TypeError): return 21
    crash(point,'before_tx')
    c=connect(root)
    try:
        c.execute('BEGIN IMMEDIATE'); crash(point,'after_begin')
        rev,payload,stored=c.execute('SELECT rev,payload,digest FROM state').fetchone()
        if not unsafe and rev!=1:
            c.rollback(); return 10 if rev==2 and digest(payload)==digest(data)==stored else 22
        # Write only a bounded prefix; simulate ENOSPC without changing host capacity.
        prefix=data[:min(quota,N//2)]
        c.execute('UPDATE state SET payload=?',(prefix,)); crash(point,'after_partial')
        if quota<N: c.rollback(); return 23
        c.execute('UPDATE state SET rev=2,payload=?,digest=?',(data,digest(data))); crash(point,'after_update')
        c.commit(); crash(point,'after_commit'); return 0
    finally: c.close()

def launch(root,point='none',quota=N,unsafe=False):
    return subprocess.Popen([sys.executable,'-S',__file__,'worker',str(root),point,str(quota),str(int(unsafe))],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)

def collect(p):
    try: _,err=p.communicate(timeout=8)
    except subprocess.TimeoutExpired: p.kill(); p.communicate(); raise
    if err: raise RuntimeError(err.decode())
    return p.returncode

def run(root,**kw):
    t=time.perf_counter_ns(); p=launch(root,**kw); rc=collect(p)
    return {'rc':rc,'wall_ns':time.perf_counter_ns()-t}

def allocated(root): return sum(p.stat().st_blocks*512 for p in root.rglob('*') if p.is_file())

def experiment():
    rows=[]
    cases=['before_tx','after_begin','after_partial','after_update','after_commit','quota0','quota_half','quota_exact','backup_corrupt','backup_missing','manifest_tamper','manifest_missing','key_missing','wrong_version','concurrent','stale','unsafe_stale']
    for case in cases:
        for rep in range(3):
            with tempfile.TemporaryDirectory(prefix='ew013-') as td:
                root=pathlib.Path(td); data=setup(root); d=digest(data); before=snapshot(root); initial_bytes=allocated(root); steps=[]; mid=None; edited=None
                if case in cases[:5]:
                    steps.append(run(root,point=case)); mid=snapshot(root); steps.append(run(root)); expected=[77,10 if case=='after_commit' else 0]; assert mid==([2,d,d,'ok'] if case=='after_commit' else before)
                elif case.startswith('quota'):
                    q={'quota0':0,'quota_half':N//2,'quota_exact':N}[case]; steps.append(run(root,quota=q)); mid=snapshot(root); expected=[0] if q==N else [23,0]
                    if q<N: assert mid==before; steps.append(run(root))
                elif case=='concurrent':
                    a=launch(root); b=launch(root); steps=[{'rc':collect(a)},{'rc':collect(b)}]; expected=[0,10]
                elif case in ('stale','unsafe_stale'):
                    new=os.urandom(N); edited=digest(new)
                    with connect(root) as c: c.execute('UPDATE state SET rev=2,payload=?,digest=?',(new,edited))
                    steps.append(run(root,unsafe=case=='unsafe_stale')); expected=[0 if case=='unsafe_stale' else 22]
                else:
                    if case=='backup_corrupt': (root/'backup/object').write_bytes(b'x'*N)
                    if case=='backup_missing': (root/'backup/object').unlink()
                    if case=='manifest_tamper':
                        p=root/'identity/manifest.json'; m=json.loads(p.read_text()); m['body']['digest']='0'*64; p.write_text(json.dumps(m))
                    if case=='manifest_missing': (root/'identity/manifest.json').unlink()
                    if case=='key_missing': (root/'identity/key').unlink()
                    if case=='wrong_version': manifest(root,data,rev=0)
                    steps.append(run(root)); expected=[21]
                final=snapshot(root); codes=[x['rc'] for x in steps]
                assert (sorted(codes)==sorted(expected) if case=='concurrent' else codes==expected),(case,codes,expected)
                if case in ('backup_corrupt','backup_missing','manifest_tamper','manifest_missing','key_missing','wrong_version'): assert final==before; outcome='refused'
                elif case=='stale': assert final==[2,edited,edited,'ok']; outcome='new_edit_preserved'
                elif case=='unsafe_stale': assert final==[2,d,d,'ok'] and edited!=d; outcome='lost_new_edit_negative_control'
                else: assert final==[2,d,d,'ok']; outcome='restored'
                rows.append(dict(case=case,rep=rep,steps=steps,before=before,mid=mid,final=final,expected_digest=d,edited_digest=edited,outcome=outcome,initial_alloc=initial_bytes,final_alloc=allocated(root)))
    return {'platform':platform.system(),'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'payload_bytes':N,'rows':rows}

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='worker': sys.exit(worker(pathlib.Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]),bool(int(sys.argv[5]))))
    print(json.dumps(experiment(),indent=2))

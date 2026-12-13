#!/usr/bin/env python3
"""Isolated deterministic source analysis and crash/retry pilot. No external writes."""
import ast, hashlib, json, os, pathlib, platform, sqlite3, subprocess, sys, sysconfig, tempfile, time, collections
P=pathlib.Path

def enc(x): return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def sha(x): return hashlib.sha256(x).hexdigest()
def db(path):
    c=sqlite3.connect(path); c.execute('PRAGMA synchronous=FULL'); c.execute('PRAGMA journal_mode=DELETE'); return c

def analyze(data, version):
    t=ast.parse(data); counts=collections.Counter(type(n).__name__ for n in ast.walk(t)); return {'nodes':sum(counts.values()),'types':dict(counts),'version':version,'digest':sha(data)}

def run(root, cache=None, version=1, stop=None):
    start=time.perf_counter_ns(); cpu=time.process_time_ns(); hit=miss=bad=0; out={}; c=None
    if cache is not None:
        c=db(cache); c.execute('CREATE TABLE IF NOT EXISTS cache(k TEXT PRIMARY KEY,v BLOB NOT NULL,d TEXT NOT NULL)'); c.commit()
    for f in sorted(P(root).glob('*.py')):
        data=f.read_bytes(); k=sha(enc([version,platform.python_version(),sha(data)])); row=c.execute('SELECT v,d FROM cache WHERE k=?',(k,)).fetchone() if c else None
        if row and sha(row[0])==row[1]: v=json.loads(row[0]); hit+=1
        else:
            bad+=int(row is not None); v=analyze(data,version); miss+=1
            if c:
                b=enc(v); c.execute('INSERT OR REPLACE INTO cache VALUES(?,?,?)',(k,b,sha(b))); c.commit()
        out[f.name]=v
        if stop is not None and len(out)==stop: os._exit(73)
    if c: c.close()
    return {'wall_ms':(time.perf_counter_ns()-start)/1e6,'cpu_ms':(time.process_time_ns()-cpu)/1e6,'hits':hit,'misses':miss,'bad':bad,'digest':sha(enc(out)),'files':len(out),'cache_alloc_bytes':P(cache).stat().st_blocks*512 if cache else 0}

def effect(root,mode,crash):
    root=P(root); l=db(root/'local.db'); l.execute('CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY)'); l.commit()
    if l.execute('SELECT 1 FROM receipts WHERE id=?',('operation-1',)).fetchone(): return
    r=db(root/'external.db'); r.execute('CREATE TABLE IF NOT EXISTS effects(id TEXT, payload TEXT)');
    if mode=='dedup': r.execute('CREATE UNIQUE INDEX IF NOT EXISTS once_key ON effects(id)'); r.execute('INSERT OR IGNORE INTO effects VALUES(?,?)',('operation-1','test-payload'))
    else: r.execute('INSERT INTO effects VALUES(?,?)',('operation-1','test-payload'))
    r.commit(); r.close()
    if crash: os._exit(74)
    l.execute('INSERT INTO receipts VALUES(?)',('operation-1',)); l.commit(); l.close()

def child(*args): return subprocess.run([sys.executable,__file__,*map(str,args)],capture_output=True,check=False)

def pilot():
    source=P(sysconfig.get_path('stdlib')); files=[]; seen=set()
    for p in sorted(source.glob('*.py')):
        b=p.read_bytes()
        if 1024<=len(b)<=180000:
            try: ast.parse(b)
            except SyntaxError: continue
            if sha(b) in seen: continue
            seen.add(sha(b)); files.append((p.name,b))
    files=files[:64]; assert len(files)==64
    res={'environment':{'platform':platform.system(),'machine':platform.machine(),'python':platform.python_version(),'sqlite':sqlite3.sqlite_version},'fixture':[{'name':n,'bytes':len(b),'sha256':sha(b)} for n,b in files],'runs':[],'effects':[]}
    for rep in range(3):
        with tempfile.TemporaryDirectory(prefix='ew04a-') as tmp:
            root=P(tmp); src=root/'src'; src.mkdir(); cache=root/'cache.db'
            for n,b in files: (src/n).write_bytes(b)
            # actual abrupt exit after 48 durable records; time excludes pre-crash work
            crash=child('checkpoint',src,cache,48); assert crash.returncode==73,crash.stderr
            with db(cache) as c: count=c.execute('SELECT COUNT(*) FROM cache').fetchone()[0]
            assert count==48
            stages=[]
            def pair(label,version=1):
                # alternate order by repeat to reduce fixed warm-cache bias
                if rep%2: inc=run(src,cache,version); full=run(src,None,version)
                else: full=run(src,None,version); inc=run(src,cache,version)
                assert full['digest']==inc['digest'],label
                stages.append({'stage':label,'full':full,'incremental':inc})
                return inc
            assert pair('resume_after_48')['misses']==16
            assert pair('unchanged')['misses']==0
            for i,(n,b) in enumerate(files[:4]): (src/n).write_bytes(b+f'\nEW_TEST_VALUE_{i} = {i}\n'.encode())
            (src/files[4][0]).unlink(); (src/'ew_new.py').write_bytes(b'added = 123\n')
            assert pair('changed_4_deleted_1_added_1')['misses']==5
            # stale path-indexed results on changed source are different; compare actual full outputs
            old=analyze(files[0][1],1); new=analyze((src/files[0][0]).read_bytes(),1); assert old!=new
            assert pair('algorithm_version_changed',2)['misses']==64
            # damage one current result, preserving its original checksum
            n=files[0][0]; k=sha(enc([2,platform.python_version(),sha((src/n).read_bytes())]));
            c=db(cache); c.execute('UPDATE cache SET v=? WHERE k=?',(b'{"damaged":true}',k)); c.commit(); c.close()
            repaired=pair('corrupt_checkpoint',2); assert repaired['bad']==1 and repaired['misses']==1
            res['runs'].append({'repeat':rep,'crash_exit':crash.returncode,'saved_records':count,'stale_path_cache_differs':True,'stages':stages})
            for mode in ('naive','dedup'):
                d=root/mode; d.mkdir(); a=child('effect',d,mode,1); assert a.returncode==74
                b=child('effect',d,mode,0); assert b.returncode==0,b.stderr
                c=child('effect',d,mode,0); assert c.returncode==0,c.stderr
                with db(d/'external.db') as ec: effects=ec.execute('SELECT COUNT(*) FROM effects').fetchone()[0]
                with db(d/'local.db') as lc: receipts=lc.execute('SELECT COUNT(*) FROM receipts').fetchone()[0]
                assert receipts==1 and effects==(2 if mode=='naive' else 1)
                res['effects'].append({'repeat':rep,'mode':mode,'exit_after_external_commit':a.returncode,'effects':effects,'receipts':receipts})
    return res

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='checkpoint': run(sys.argv[2],sys.argv[3],stop=int(sys.argv[4]))
    elif len(sys.argv)>1 and sys.argv[1]=='effect': effect(sys.argv[2],sys.argv[3],bool(int(sys.argv[4])))
    else: print(json.dumps(pilot(),indent=2))

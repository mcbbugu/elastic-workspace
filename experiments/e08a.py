"""E08a: bounded synthetic multi-project workload with real stdlib dependencies.
Run: python -S e08a.py results.json. No external packages/network/user files.
"""
import ast, hashlib, json, os, pathlib, platform, resource, shutil, subprocess, sys, sysconfig, tempfile, time, zipfile
P=pathlib.Path
PACKAGES=('json','email','html','xml')
PROJECTS=('a','b','c')
TRACES={'mixed':['a:test','b:test','a:edit','c:audit','b:build','a:test','c:test','b:audit','a:recover','a:test'], 'path_heavy':['a:audit','b:audit','c:audit','a:edit','a:audit','b:build','c:audit','b:audit','a:recover','a:test']}
APP='''import sys
sys.path.insert(0,sys.argv[1])
import json, html
from email.parser import Parser
import email
assert all(m.__file__.startswith(sys.argv[1]+"/") for m in (json,html,email))
VALUE = {value}
assert json.loads(json.dumps({{"v":VALUE}}))["v"] == VALUE
assert html.escape("<x>") == "&lt;x&gt;"
assert Parser().parsestr("Subject: test\\n\\nbody")["Subject"] == "test"
print(VALUE)
'''
def sha(b): return hashlib.sha256(b).hexdigest()
def alloc(root):
    return sum(p.stat().st_blocks*512 for p in root.rglob('*') if p.is_file())
def cpu():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+r.ru_utime+r.ru_stime
def atomic(p,b):
    t=p.with_name(p.name+'.tmp')
    with t.open('wb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
    os.replace(t,p)
def run(arm,trace):
    resource.setrlimit(resource.RLIMIT_AS,(256*1024**2,256*1024**2)); resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024**2,8*1024**2))
    with tempfile.TemporaryDirectory(prefix='ew014-') as td:
        root=P(td); store=root/'deps.zip'; src=P(sysconfig.get_path('stdlib')); files={str(p.relative_to(src)):p.read_bytes() for n in PACKAGES for p in sorted((src/n).rglob('*.py'))}; manifest={n:sha(b) for n,b in files.items()}
        assert 0<len(files)<100 and sum(map(len,files.values()))<4*1024**2
        peaks=[]; rows=[]; active=None; restores=0; values={p:i+1 for i,p in enumerate(PROJECTS)}; deps_written=0
        def sample():
            v=alloc(root); assert v<32*1024**2; peaks.append(v); return v
        def verify_zip():
            with zipfile.ZipFile(store) as z:
                assert set(z.namelist())==set(manifest)
                for n,h in manifest.items(): assert sha(z.read(n))==h
        def extract(dest):
            nonlocal deps_written
            staging=dest.with_name(dest.name+'.staging'); staging.mkdir()
            with zipfile.ZipFile(store) as z:
                for n,h in manifest.items():
                    b=z.read(n); assert sha(b)==h; p=staging/n; p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(b); deps_written+=len(b)
            sample(); os.replace(staging,dest); sample()
        def verify_path(dest):
            for n,h in manifest.items(): assert sha((dest/n).read_bytes())==h
        def save(p,v):
            b=APP.format(value=v).encode(); a=root/p/'app.py'; backup=root/'backup'/p; backup.mkdir(exist_ok=True); atomic(backup/'app.py',b); atomic(backup/'identity',sha(b).encode()); atomic(a,b); sample()
        def checked_source(p):
            b=(root/'backup'/p/'app.py').read_bytes(); assert sha(b)==(root/'backup'/p/'identity').read_text(); return b
        start=time.perf_counter_ns(); c0=cpu()
        with zipfile.ZipFile(store,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for n,b in files.items(): z.writestr(n,b)
        (root/'manifest.json').write_text(json.dumps(manifest,sort_keys=True)); (root/'backup').mkdir()
        for p in PROJECTS: (root/p).mkdir(); save(p,values[p])
        verify_zip()
        if arm=='independent':
            for p in PROJECTS: extract(root/p/'vendor')
        elif arm=='shared': extract(root/'vendor')
        setup_ms=(time.perf_counter_ns()-start)/1e6; setup_cpu=(cpu()-c0)*1e3; initial=sample(); start=time.perf_counter_ns(); c0=cpu()
        for event in TRACES[trace]:
            p,op=event.split(':'); tick=time.perf_counter_ns(); c=cpu(); restore_ms=0.; before=deps_written
            verify_zip() # equal validation of common recovery source on every event
            if op=='edit': values[p]+=10; save(p,values[p]); op='test'
            if op=='recover':
                (root/p/'app.py').unlink(); atomic(root/p/'app.py',checked_source(p)); restores+=1; op='test'; sample()
            assert (root/p/'app.py').read_bytes()==checked_source(p)
            if arm=='independent': dest=root/p/'vendor'
            elif arm=='shared': dest=root/'vendor'
            elif op=='audit':
                t=time.perf_counter_ns()
                if active!=p:
                    # Keep old disposable dependency projection until new one verified.
                    dest=root/p/'vendor'; extract(dest); verify_path(dest)
                    if active is not None: shutil.rmtree(root/active/'vendor')
                    active=p; restores+=1
                dest=root/p/'vendor'; restore_ms=(time.perf_counter_ns()-t)/1e6
            else: dest=store
            if dest!=store: verify_path(dest)
            if op=='audit':
                selected=[next(n for n in manifest if n.startswith(pkg+'/')) for pkg in PACKAGES]
                count=sum(len(list(ast.walk(ast.parse((dest/n).read_bytes())))) for n in selected)
                expected=sum(len(list(ast.walk(ast.parse(files[n])))) for n in selected); assert count==expected
            else:
                if op=='build':
                    subprocess.run([sys.executable,'-S','-B','-c','import py_compile,sys;py_compile.compile(sys.argv[1],cfile=sys.argv[2],doraise=True)',str(root/p/'app.py'),str(root/p/'build.pyc')],check=True,stdout=subprocess.DEVNULL,timeout=5); sample()
                out=subprocess.check_output([sys.executable,'-S','-B',str(root/p/'app.py'),str(dest)],timeout=5,text=True); assert int(out)==values[p]; count=int(out)
            rows.append({'event':event,'output':count,'wall_ms':round((time.perf_counter_ns()-tick)/1e6,4),'cpu_ms':round((cpu()-c)*1e3,4),'restore_ms':round(restore_ms,4),'dep_written':deps_written-before,'allocated':sample()})
        elapsed=(time.perf_counter_ns()-start)/1e6; consumed=(cpu()-c0)*1e3
        # Final protected-source corruption check: refuse bad backup; no source overwrite.
        a=root/'a'/'app.py'; old=a.read_bytes(); backup=root/'backup'/'a'/'app.py'; good=backup.read_bytes(); backup.write_bytes(b'bad')
        try: checked_source('a')
        except AssertionError: refused=True
        else: refused=False
        assert refused and a.read_bytes()==old; atomic(backup,good); assert checked_source('a')==old
        return {'arm':arm,'trace':trace,'files':len(files),'logical_dep_bytes':sum(map(len,files.values())),'setup_ms':round(setup_ms,4),'setup_cpu_ms':round(setup_cpu,4),'initial_bytes':initial,'final_bytes':rows[-1]['allocated'],'sampled_peak_bytes':max(peaks),'wall_ms':round(elapsed,4),'cpu_ms':round(consumed,4),'driver_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'child_peak_rss_kib':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,'dep_written_bytes':deps_written,'restores':restores,'bad_backup_refused':refused,'events':rows}
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='worker': print(json.dumps(run(sys.argv[2],sys.argv[3])))
    else:
        results=[]
        for rep in range(3):
            for trace in TRACES:
                for arm in ('independent','shared','elastic'):
                    r=json.loads(subprocess.check_output([sys.executable,'-S',__file__,'worker',arm,trace],timeout=25)); r['repeat']=rep; results.append(r)
        for trace in TRACES:
            seqs=[[e['output'] for e in r['events']] for r in results if r['trace']==trace]; assert all(s==seqs[0] for s in seqs)
        P(sys.argv[1]).write_text(json.dumps({'platform':platform.system()+' '+platform.machine(),'python':platform.python_version(),'traces':TRACES,'results':results},indent=2)+'\n')

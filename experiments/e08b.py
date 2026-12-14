"""EW-015: shared immutable dependencies + disposable project build cache.
Run python -S e08b.py output.json; Linux, no user files or network.
"""
import hashlib,json,marshal,os,pathlib,platform,resource,subprocess,sys,sysconfig,tempfile,time
P=pathlib.Path
PROJECTS='abcd'
ARMS=('keep','lru1','lru2','idle2')
TRACES={'cold':'a b c d a a a a a a a a a:edit a:restore a:corrupt b a'.split(), 'churn':'a b c d a b c d a b c d a:edit b:restore c:corrupt d a'.split(), 'return':'a b a a a a a a b a a a a a b a:restore a:edit b:corrupt'.split()}
CAP=16*1024**2; RESERVE=512*1024; BLOCK=4096
sha=lambda b:hashlib.sha256(b).hexdigest()
def worker(arm,trace):
 resource.setrlimit(resource.RLIMIT_AS,(256*1024**2,)*2); resource.setrlimit(resource.RLIMIT_FSIZE,(2*1024**2,)*2)
 with tempfile.TemporaryDirectory(prefix='ew015-') as td:
  root=P(td); peaks=[]; rows=[]; last={}; builds=0; writes=0; checks=0; expected={}; evictions=0
  def alloc():return sum(p.stat().st_blocks*512 for p in root.rglob('*') if p.is_file())
  def sample():
   n=alloc();peaks.append(n);assert n<=CAP;return n
  def atomic(p,b,limit=CAP):
   nonlocal writes
   # Conservative file-payload admission for this 4KiB test filesystem; actual sample afterward.
   if alloc()+((len(b)+BLOCK-1)//BLOCK)*BLOCK>limit: raise OSError('modeled quota')
   t=p.with_name(p.name+'.tmp');assert not t.exists()
   with t.open('wb') as f:f.write(b);f.flush();os.fsync(f.fileno())
   writes+=len(b);sample();os.replace(t,p);sample()
  start=time.perf_counter_ns();c0=time.process_time_ns()
  for n in ('deps','projects','backup','build'): (root/n).mkdir()
  atomic(root/'reserve',os.urandom(RESERVE)); reserve_hash=sha((root/'reserve').read_bytes())
  # Real stdlib source bytes; variants are deliberately synthetic modifications, not upstream versions.
  std=P(sysconfig.get_path('stdlib')); names=['json/decoder.py','json/encoder.py','email/parser.py','email/policy.py','html/parser.py','xml/etree/ElementTree.py']; groups={}
  for i,n in enumerate(names):
   raw=(std/n).read_bytes()
   for v in (range(2) if i>=2 else range(1)):
    b=raw+(b'\n# synthetic dependency variant 1\nEW_VARIANT=1\n' if v else b'');h=sha(b)
    atomic(root/'deps'/h,b);groups[i,v]=h
  deps={p:[groups[i,0 if i<2 else ((j>>(i%2))&1)] for i in range(len(names))] for j,p in enumerate(PROJECTS)}
  atomic(root/'dependency-lock.json',json.dumps(deps,sort_keys=True).encode());lockhash=sha((root/'dependency-lock.json').read_bytes())
  def save(p,v):
   b=f'VALUE={v}\nassert VALUE >= 0\n'.encode();d=root/'backup'/p;d.mkdir(exist_ok=True)
   atomic(d/'source',b);atomic(d/'identity',sha(b).encode());atomic(root/'projects'/p,b)
  def trusted(p):
   d=root/'backup'/p;b=(d/'source').read_bytes()
   if sha(b)!=(d/'identity').read_text():raise ValueError('bad backup')
   return b
  def inputs(p):
   nonlocal checks
   b=(root/'projects'/p).read_bytes();assert b==trusted(p);assert sha((root/'dependency-lock.json').read_bytes())==lockhash
   for h in deps[p]:assert sha((root/'deps'/h).read_bytes())==h;checks+=1
   return b
  def product(p,b):
   seed=sha(b+''.join(deps[p]).encode()+p.encode()); table=[sha((seed+str(i)).encode()) for i in range(4096)]
   # Actual compile/execute workload: generated per-project lookup table + app source.
   code=compile(b.decode()+'\nTABLE='+repr(table)+'\n','generated.py','exec');return marshal.dumps(code),seed
  values={p:i for i,p in enumerate(PROJECTS)}
  for p in PROJECTS:
   save(p,values[p]);expected[p]=sha(product(p,inputs(p))[0])
  atomic(root/'build-identity.json',json.dumps(expected,sort_keys=True).encode())
  def build(p,b):
   nonlocal builds
   data,seed=product(p,b);assert sha(data)==expected[p];atomic(root/'build'/p,data);builds+=1
  if arm=='keep':
   for p in PROJECTS:build(p,inputs(p));last[p]=-1
  setup=(time.perf_counter_ns()-start)/1e6;setupcpu=(time.process_time_ns()-c0)/1e6;initial=sample();setupbuilds=builds;setupwrites=writes
  for i,event in enumerate(TRACES[trace]):
   p,_,op=event.partition(':');t=time.perf_counter_ns();c=time.process_time_ns();oldbuilds=builds;oldwrites=writes;artifact=root/'build'/p
   if op=='edit':
    values[p]+=10;save(p,values[p]);expected[p]=sha(product(p,inputs(p))[0]);atomic(root/'build-identity.json',json.dumps(expected,sort_keys=True).encode())
   if op=='restore':
    (root/'projects'/p).unlink();atomic(root/'projects'/p,trusted(p))
   if op=='corrupt' and artifact.exists():artifact.write_bytes(b'bad');sample()
   b=inputs(p);hit=artifact.exists() and sha(artifact.read_bytes())==expected[p];r0=time.perf_counter_ns()
   if not hit:build(p,b)
   restore=(time.perf_counter_ns()-r0)/1e6 if not hit else 0.0
   data=artifact.read_bytes();assert sha(data)==expected[p];ns={};exec(marshal.loads(data),ns);assert ns['VALUE']==values[p] and len(ns['TABLE'])==4096
   seed=sha(b+''.join(deps[p]).encode()+p.encode());assert ns['TABLE'][123]==sha((seed+'123').encode());output=sha(str(ns['VALUE']).encode()+''.join(ns['TABLE']).encode());last[p]=i
   if arm!='keep':
    cap=1 if arm=='lru1' else 2
    for q in list(last):
     if arm=='idle2' and q!=p and i-last[q]>=4:
      (root/'build'/q).unlink();last.pop(q);evictions+=1
    while len(last)>cap:
     q=min(last,key=last.get);(root/'build'/q).unlink();last.pop(q);evictions+=1
   rows.append(dict(event=event,output=output,hit=hit,builds=builds-oldbuilds,written=writes-oldwrites,wall_ms=(time.perf_counter_ns()-t)/1e6,cpu_ms=(time.process_time_ns()-c)/1e6,restore_ms=restore,allocated=sample(),resident=sorted(last)))
  final=sample();normalpeak=max(peaks);assert sha((root/'reserve').read_bytes())==reserve_hash
  # Separate safety probes, excluded from workload timing and peak.
  p='a';a=root/'projects'/p;old=a.read_bytes();bp=root/'backup'/p/'source';good=bp.read_bytes();bp.write_bytes(b'bad')
  try:trusted(p);refused=False
  except ValueError:refused=True
  assert refused and a.read_bytes()==old;atomic(bp,good)
  quota=False
  try:atomic(a,old,limit=alloc())
  except OSError:quota=True
  assert quota and a.read_bytes()==old and not a.with_name(a.name+'.tmp').exists()
  for p in PROJECTS:assert inputs(p)==trusted(p)
  return dict(arm=arm,trace=trace,setup_ms=setup,setup_cpu_ms=setupcpu,initial=initial,final=final,peak=normalpeak,reserve=RESERVE,setup_builds=setupbuilds,setup_writes=setupwrites,builds=builds-setupbuilds,evictions=evictions,checks=checks,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,refused=refused,quota=quota,rows=rows)
if __name__=='__main__':
 if len(sys.argv)==4: print(json.dumps(worker(sys.argv[2],sys.argv[3])))
 else:
  out=P(sys.argv[1]);runs=[]
  for rep in range(3):
   for trace in TRACES:
    for arm in ARMS[rep:]+ARMS[:rep]:
     r=json.loads(subprocess.check_output([sys.executable,'-S',__file__,'worker',arm,trace],timeout=20));r['repeat']=rep;runs.append(r);out.write_text(json.dumps(dict(platform=platform.platform(),python=platform.python_version(),runs=runs),indent=2)+'\n')
  for trace in TRACES:
   seq=[[e['output'] for e in r['rows']] for r in runs if r['trace']==trace];assert all(s==seq[0] for s in seq)

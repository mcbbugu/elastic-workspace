"""Bounded userspace object scheduler. Run python -S e05b.py OUT.json."""
import os, sys, time, json, zlib, hashlib, tempfile, subprocess, resource, random, shutil, statistics, math
from pathlib import Path
N=1024*1024; K=1024
KINDS=['repeat','repeat','cheap','cheap','costly','costly','repeat','costly']
POLICIES=['lru_disk','fixed_compress','adaptive']
TRACES={'mixed':[0,2,4,1,5,3,0,4,6,2,7,1]*3,'shift':[0,1,2,0,1,2]*3+[4,5,7,4,5,7]*3,'compress_loop':[0,1,6,4]*9}
# Different budgets: steady payload, transient payload+reserved scratch, allocated disk.
BUDGETS={'normal':(3*N+64*K,5*N+256*K,2*N),'tight':(3*N+64*K,3*N+256*K,N)}

def generate(i):
    s=('ew009-object-%d'%i).encode(); kind=KINDS[i]
    if kind=='repeat': return (s*((N+len(s)-1)//len(s)))[:N]
    if kind=='costly': s=hashlib.pbkdf2_hmac('sha256',s,b'ew009',65000)
    return hashlib.shake_256(s).digest(N)
def digest(b): return hashlib.sha256(b).hexdigest()
def rss():
    d={}
    for l in Path('/proc/self/smaps_rollup').read_text().splitlines():
        if ':' in l:
            k,v=l.split(':',1); a=v.split()
            if a and a[0].isdigit(): d[k]=int(a[0])*1024
    return d
class Scheduler:
    def __init__(self,root,policy,budget,oracle):
        self.root=Path(root); self.policy=policy; self.ram,self.trans,self.disk=budget; self.oracle=oracle
        self.states={i:('recipe',None) for i in range(len(KINDS))}; self.last={i:-1 for i in self.states}; self.events=[]; self.denied=0; self.writes=0; self.reads=0; self.peak_model=0; self.peak_disk=0; self.peak_rss=0; self.peak_anon=0; self.guard_reasons={}; self.pinned=set(); self.samples=[]
    def path(self,i): return self.root/str(i)
    def mem(self): return sum(len(b) for m,b in self.states.values() if m in ('raw','zip'))
    def ds(self): return sum(p.stat().st_blocks*512 for p in self.root.iterdir())
    def record(self):
        d=rss(); self.peak_rss=max(self.peak_rss,d['Rss']); self.peak_anon=max(self.peak_anon,d['Anonymous']); self.peak_disk=max(self.peak_disk,self.ds()); self.samples.append({'rss':d['Rss'],'anon':d['Anonymous'],'swap':d.get('Swap',0),'payload':self.mem(),'disk':self.ds()})
        assert self.ds()<=self.disk
    def guard(self,extra,reason):
        need=self.mem()+extra
        if need>self.trans:
            self.denied+=1; self.guard_reasons[reason]=self.guard_reasons.get(reason,0)+1; return False
        self.peak_model=max(self.peak_model,need); return True
    def change(self,i,mode,b=None):
        old=self.states[i][0]; self.states[i]=(mode,b); self.events.append([i,old,mode]); self.record()
    def spill(self,i,b):
        if self.ds()+N>self.disk: return False
        p=self.path(i)
        try:
            with p.open('xb') as f: f.write(b); f.flush(); os.fsync(f.fileno())
            self.writes+=len(b)
            if self.ds()>self.disk: raise ValueError('allocation budget')
            # Verify persisted bytes with bounded buffer, do not create another full object.
            h=hashlib.sha256()
            with p.open('rb') as f:
                while block:=f.read(64*K): h.update(block)
            assert h.hexdigest()==self.oracle[i]
        except BaseException:
            p.unlink(missing_ok=True); raise
        self.change(i,'disk'); return True
    def evict(self,i):
        mode,b=self.states[i]
        if mode=='zip':
            # All fixtures have verified immutable recipes. No user data eviction.
            self.change(i,'recipe'); return
        assert mode=='raw'
        try_zip=self.policy=='fixed_compress' or (self.policy=='adaptive' and KINDS[i]=='repeat')
        # Conservative policy reservation (not proof of actual process peak): 2N+128KiB.
        if try_zip and self.guard(2*N+128*K,'compress'):
            c=zlib.compress(b,1); self.record()
            if len(c)<len(b)*0.9:
                self.change(i,'zip',c); return
        # Adaptive skips disk for cheap regenerable payload, prefers disk for costly.
        if not (self.policy=='adaptive' and KINDS[i]!='costly'):
            if self.guard(128*K,'disk_write') and self.spill(i,b): return
        self.change(i,'recipe')
    def get(self,i,t):
        if self.states[i][0]=='raw':
            assert digest(self.states[i][1])==self.oracle[i]; self.last[i]=t; return True,'raw'
        # Re-evaluate budget after every eviction; never use future trace.
        mode,b=self.states[i]; oldsize=len(b) if mode=='zip' else 0
        scratch=2*N+128*K if mode=='zip' else N+128*K
        while self.mem()-oldsize+N>self.ram or self.mem()+scratch>self.trans:
            victims=[j for j,(m,_) in self.states.items() if m in ('raw','zip') and j!=i and j not in self.pinned]
            if not victims:
                self.denied+=1; self.guard_reasons['request']=self.guard_reasons.get('request',0)+1; return False,mode
            self.evict(min(victims,key=lambda j:(self.last[j],j)))
        assert self.guard(scratch,'restore')
        if mode=='zip': out=zlib.decompress(b)
        elif mode=='disk': out=self.path(i).read_bytes(); self.reads+=len(out)
        else: out=generate(i)
        self.record(); assert len(out)==N and digest(out)==self.oracle[i]
        if mode=='disk': self.path(i).unlink()
        self.change(i,'raw',out); self.last[i]=t
        assert self.mem()<=self.ram
        return True,mode

def worker(policy,trace,budget,repeat):
    resource.setrlimit(resource.RLIMIT_AS,(256*N,256*N)); resource.setrlimit(resource.RLIMIT_FSIZE,(4*N,4*N)); resource.setrlimit(resource.RLIMIT_CPU,(10,12))
    oracle={i:digest(generate(i)) for i in range(len(KINDS))}
    with tempfile.TemporaryDirectory(prefix='ew009-') as root:
        s=Scheduler(root,policy,BUDGETS[budget],oracle); base=rss(); records=[]
        start=time.perf_counter_ns(); cpu=time.process_time_ns()
        for t,i in enumerate(TRACES[trace]):
            a=time.perf_counter_ns(); c=time.process_time_ns(); ok,mode=s.get(i,t); wall=(time.perf_counter_ns()-a)/1e6; cp=(time.process_time_ns()-c)/1e6
            s.record(); assert s.mem()<=s.ram
            records.append(dict(i=i,ok=ok,source=mode,wall_ms=wall,cpu_ms=cp,ram=s.mem(),disk=s.ds()))
        elapsed=(time.perf_counter_ns()-start)/1e6; cpu=(time.process_time_ns()-cpu)/1e6
        # Verify every final representation against independent expected digest (outside timed trace).
        for i,(m,b) in s.states.items():
            out=b if m=='raw' else zlib.decompress(b) if m=='zip' else s.path(i).read_bytes() if m=='disk' else generate(i)
            assert digest(out)==oracle[i]
            del out
        result=dict(policy=policy,trace=trace,budget=budget,repeat=repeat,wall_ms=elapsed,cpu_ms=cpu,records=records,events=s.events,samples=s.samples,guard_reasons=s.guard_reasons,denied=s.denied,writes=s.writes,reads=s.reads,peak_model=s.peak_model,peak_disk=s.peak_disk,peak_rss=s.peak_rss,peak_anon=s.peak_anon,baseline=base,worker_hwm_through_validation=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,final_verified=8)
        # Separate adversarial probe: pin two raw objects; requested third cannot fit transient budget.
        # No modifications to main state. Check refusal preserves all pinned payloads and recipes.
        if budget=='tight':
            with tempfile.TemporaryDirectory(prefix='ew009-probe-') as p:
                q=Scheduler(p,policy,(2*N,2*N+256*K,N),oracle)
                assert q.get(0,0)[0] and q.get(2,1)[0]; q.pinned={0,2}; before=dict(q.states); ok,_=q.get(4,2)
                assert not ok and q.states==before and q.ds()==0
                result['pinned_refusal_verified']=True
        return result
if __name__=='__main__':
    if sys.argv[1]=='--worker': print(json.dumps(worker(*sys.argv[2:5],int(sys.argv[5])))); sys.exit()
    # Small fixed upper bounds; never alter host cache or swap. One worker at a time.
    assert shutil.disk_usage(tempfile.gettempdir()).free>64*N
    avail=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
    assert avail>384*N
    cg=Path('/sys/fs/cgroup/memory.max'); cur=Path('/sys/fs/cgroup/memory.current')
    if cg.exists() and cur.exists() and cg.read_text().strip()!='max': assert int(cg.read_text())-int(cur.read_text())>256*N
    cases=[(p,t,b,r) for r in range(3) for p in POLICIES for t in TRACES for b in BUDGETS]; random.Random(909).shuffle(cases)
    out=[]
    for p,t,b,r in cases:
        x=subprocess.run([sys.executable,'-S',__file__,'--worker',p,t,b,str(r)],capture_output=True,text=True,timeout=20,check=True); out.append(json.loads(x.stdout))
    Path(sys.argv[1]).write_text(json.dumps(dict(n=N,kinds=KINDS,traces=TRACES,budgets=BUDGETS,workers=out),indent=2))

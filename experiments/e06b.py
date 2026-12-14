"""E06b: measured microbenchmarks + finite-state replay, not live OS scheduler."""
import hashlib, heapq, itertools, json, os, platform, random, statistics, sys, tempfile, time, zlib
from pathlib import Path
SLOT=65536
IDS='ABU'; SIZES=(2,3,2); INITIAL='GGD'
TRACES={'cycle':'ABU'*6,'shift':'AAAAAABBBBBBUUUUUU','mixed':'ABUABBAUABUABBAUAB','late_B':'AUAAUAAUABBBBBBBBB'}
BUDGETS={'normal':(4,7,4),'tight':(3,5,2)}

def generate(i,phase):
    if i==0: return b'elastic-workspace\n'*(SIZES[i]*SLOT//18)+b'x'*(SIZES[i]*SLOT%18)
    if i==1:
        # Controlled computational cost shift, output unchanged.
        if phase: hashlib.pbkdf2_hmac('sha256',b'fixture',b'cost-shift',18000)
        return random.Random(81).randbytes(SIZES[i]*SLOT)
    raise ValueError('protected: no regeneration')

def measure():
    data=[generate(0,0),generate(1,0),os.urandom(SIZES[2]*SLOT)]
    assert [len(x) for x in data]==[x*SLOT for x in SIZES]
    hashes=[hashlib.sha256(x).hexdigest() for x in data]
    packed=[zlib.compress(x,3) for x in data]
    csize=[(len(x)+SLOT-1)//SLOT for x in packed]
    raw=[]; checks=0
    with tempfile.TemporaryDirectory(prefix='ew011-') as td:
        for phase in (0,1):
            for rep in range(7):
                for i,x in enumerate(data):
                    p=Path(td)/str(i)
                    def write():
                        with p.open('wb') as f: f.write(x); f.flush(); os.fsync(f.fileno())
                    ops={'RC':lambda:zlib.compress(x,3),'CR':lambda:zlib.decompress(packed[i]),'RD':write,'DR':p.read_bytes}
                    if i!=2: ops['GR']=lambda:generate(i,phase)
                    for op,fn in ops.items():
                        t=time.perf_counter_ns(); cpu=time.process_time_ns(); y=fn(); elapsed=time.perf_counter_ns()-t; c=time.process_time_ns()-cpu
                        if op=='RC': y=zlib.decompress(y)
                        if op=='RD': y=p.read_bytes()
                        assert hashlib.sha256(y).hexdigest()==hashes[i]; checks+=1
                        raw.append(dict(phase=phase,rep=rep,obj=IDS[i],op=op,ns=elapsed,cpu_ns=c))
    tables=[]
    for phase in (0,1):
        tables.append({(i,op):max(1,int(statistics.median(r['ns'] for r in raw if r['phase']==phase and r['obj']==IDS[i] and r['op']==op))) for i in range(3) for op in ('RC','CR','RD','DR','GR') if i!=2 or op!='GR'})
    return raw,checks,csize,hashes,tables,[len(x) for x in packed]

def solve(csize,tables):
    rows=[]; checks=[]
    for budget,(steady,peak,disk) in BUDGETS.items():
        def usage(s): return (sum(SIZES[i] if m=='R' else csize[i] if m=='C' else 0 for i,m in enumerate(s)),sum(SIZES[i] for i,m in enumerate(s) if m=='D'))
        modes=[('RDG'+('C' if csize[i]<SIZES[i] else '')) if i!=2 else 'RD'+('C' if csize[i]<SIZES[i] else '') for i in range(3)]
        states=[''.join(s) for s in itertools.product(*modes) if usage(s)[0]<=peak and usage(s)[1]<=disk]
        adj={s:[] for s in states}; ends={ch:[s for s in states if s[i]=='R' and usage(s)[0]<=steady] for i,ch in enumerate(IDS)}
        for s in states:
            m,d=usage(s)
            for i,f in enumerate(s):
                for t in modes[i]:
                    op=f+t; dest=s[:i]+t+s[i+1:]; p=m;q=d
                    if f==t or dest not in adj: continue
                    if t=='G': pass
                    elif op=='RC': p+=csize[i]+1
                    elif op=='RD': p+=1;q+=SIZES[i]
                    elif op=='CR': p+=SIZES[i]+1
                    elif op in ('DR','GR'): p+=SIZES[i]
                    else: continue
                    if p<=peak and q<=disk: adj[s].append((dest,i,op,p,q))
        def cost(table,i,op): return 1 if op.endswith('G') else table[i,op]
        def shortest(start,table):
            ds={start:0}; paths={start:[]}; heap=[(0,start)]
            while heap:
                v,s=heapq.heappop(heap)
                if v!=ds[s]:continue
                for e in adj[s]:
                    dst,i,op,*_=e; nv=v+cost(table,i,op)
                    if nv<ds.get(dst,float('inf')):ds[dst]=nv;paths[dst]=paths[s]+[e];heapq.heappush(heap,(nv,dst))
            return ds,paths
        for hold_scale in (1,10):
            def hold(s):m,d=usage(s);return hold_scale*(10000*m+5000*d)
            # Evaluation is a piecewise-stationary median model, not observed live costs.
            caches=[{s:shortest(s,t) for s in states} for t in tables]
            for name,trace in TRACES.items():
                def phase(t):return int(t>=len(trace)//2)
                dp={INITIAL:(0,[])}
                for t,ch in enumerate(trace):
                    nxt={}
                    for s,(val,hist) in dp.items():
                        ds,ps=caches[phase(t)][s]
                        for dst in ends[ch]:
                            if dst not in ds:continue
                            v=val+ds[dst]+hold(dst)
                            if dst not in nxt or v<nxt[dst][0]:nxt[dst]=(v,hist+[(dst,ps[dst])])
                    dp=nxt
                opt,plan=min(dp.values(),key=lambda x:x[0])
                for policy in ('offline','static','adaptive','myopic'):
                    est=dict(tables[0]);s=INITIAL;total=0;trans=0;ret=0;steps=[];freq={ch:1 for ch in IDS};updates=0
                    for t,ch in enumerate(trace):
                        real=tables[phase(t)];freq[ch]+=1
                        if policy=='offline':dst,path=plan[t]
                        else:
                            ds,ps=shortest(s,est)
                            def future(dst):
                                if policy=='myopic':return 0
                                return sum(freq[k]/sum(freq.values())*(0 if m=='R' else est[i,m+'R']) for i,(k,m) in enumerate(zip(IDS,dst)))*2
                            dst=min((v for v in ends[ch] if v in ds),key=lambda v:(ds[v]+hold(v)+future(v),v));path=ps[dst]
                        step=0
                        for edge in path:
                            assert edge in adj[s];s,i,op,p,q=edge;assert s[2]!='G' and p<=peak and q<=disk
                            v=cost(real,i,op);step+=v
                            if policy=='adaptive' and not op.endswith('G'):
                                est[i,op]=max(1,round(.5*est[i,op]+.5*v));updates+=1
                        assert s==dst and s in ends[ch];h=hold(s);trans+=step;ret+=h;total+=step+h
                        steps.append({'request':ch,'phase':phase(t),'state':s,'path':path,'transition_ns':step,'holding_units':h})
                    assert total>=opt and (policy!='offline' or total==opt)
                    rows.append(dict(budget=budget,hold_scale=hold_scale,trace=name,policy=policy,cost=total,transition=trans,holding=ret,oracle=opt,updates=updates,steps=steps))
        # No state can service U under a one-slot steady limit; U never has G mode.
        assert all(s[2]!='G' for s in states) and all(usage(s)[0]>=SIZES[2] for s in ends['U'])
        checks.append({'budget':budget,'states':len(states),'protected_never_G':True,'one_slot_U_refused_by_capacity':True})
    return rows,checks

def main():
    raw,verified,cs,hashes,tables,packed=measure();rows,checks=solve(cs,tables)
    result={'environment':{'system':platform.system(),'machine':platform.machine(),'python':platform.python_version()},'slot_bytes':SLOT,'sizes':SIZES,'compressed_bytes':packed,'compressed_slots':cs,'fixture_hashes':hashes,'measurement_checks':verified,'samples':raw,'median_ns':[{IDS[i]+op:v for (i,op),v in t.items()} for t in tables],'budgets':BUDGETS,'traces':TRACES,'checks':checks,'rows':rows}
    Path(sys.argv[1]).write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    for k,g in itertools.groupby(sorted(rows,key=lambda r:(r['budget'],r['hold_scale'],r['policy'])),key=lambda r:(r['budget'],r['hold_scale'],r['policy'])):
        g=list(g);print(k,sum(r['cost'] for r in g),sum(r['oracle'] for r in g))
    print('measurements',verified,'medians',result['median_ns'],'compressed',packed,'runs',len(rows),'checks',checks)
if __name__=='__main__':main()

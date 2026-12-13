#!/usr/bin/env python3
"""Synthetic evidence workflow, no external AI, no network, no user files."""
import copy, hashlib, json, platform, sqlite3, tempfile, time
from pathlib import Path

def canon(x): return json.dumps(x, sort_keys=True, separators=(',', ':'))
def digest(x): return hashlib.sha256(canon(x).encode()).hexdigest()

def fixture():
    return {'sources': {k: {'value': v, 'status': 'active', 'rev': 1, 'note': 'initial', 'expires': 10} for k,v in [('A',80),('B',60),('C',95),('D',40)]}, 'threshold':70,'scope':['A','B'],'now':1}

def scenarios():
    s=fixture(); yield 'initial',copy.deepcopy(s)
    yield 'unchanged',copy.deepcopy(s)
    s['sources']['A'].update(note='typographical correction',rev=2); yield 'metadata_only',copy.deepcopy(s)
    s['sources']['A'].update(value=65,rev=3); yield 'numeric_correction',copy.deepcopy(s)
    s['sources']['A'].update(status='retracted',rev=4); yield 'retraction_same_value',copy.deepcopy(s)
    s['threshold']=55; yield 'threshold_change',copy.deepcopy(s)
    s['scope']=['A','B','C']; yield 'scope_expansion',copy.deepcopy(s)
    s['sources']['D'].update(value=99,rev=2); yield 'outside_scope',copy.deepcopy(s)
    del s['sources']['B']; yield 'missing_evidence',copy.deepcopy(s)
    s['sources']['B']={'value':60,'status':'active','rev':2,'note':'restored','expires':10}; yield 'restoration',copy.deepcopy(s)
    s['now']=11; yield 'expiry',copy.deepcopy(s)
    s['scope']=['C']; yield 'scope_reduction',copy.deepcopy(s)

# Explicit independent reference, does not call the evaluator or use cache.
def oracle(s):
    rows={}; audit={}
    for k in s['scope']:
        r=s['sources'].get(k)
        if r is None: result='unknown'
        elif r['status']!='active' or s['now']>r['expires']: result='unqualified'
        else: result='supported' if r['value']>=s['threshold'] else 'not_supported'
        rows[k]=result
        audit[k]=None if r is None else {'rev':r['rev'],'digest':digest(r)}
    return {'decisions':rows,'audit':audit}

class Engine:
    def __init__(self, mode, path):
        self.mode=mode; self.db=sqlite3.connect(path)
        self.db.execute('CREATE TABLE cache (node TEXT PRIMARY KEY, k TEXT, val TEXT, checksum TEXT)'); self.db.commit()
    def run(self,s):
        stats={'recomputed':[],'hits':[],'corrupt':[]}; t=time.perf_counter_ns(); c=time.process_time_ns()
        def leaf(v): return (v,digest(v))
        def node(name, deps, fn, bad_deps=None):
            vals=[d[0] for d in deps]
            # Lineage deliberately propagates every declared input change; value mode prunes unchanged output.
            selected=deps if self.mode!='incomplete' or bad_deps is None else [deps[i] for i in bad_deps]
            key=digest(['v1',name,[d[1] if self.mode=='lineage' else digest(d[0]) for d in selected]])
            row=None if self.mode=='full' else self.db.execute('SELECT k,val,checksum FROM cache WHERE node=?',(name,)).fetchone()
            if row and row[0]==key:
                if hashlib.sha256(row[1].encode()).hexdigest()==row[2]:
                    v=json.loads(row[1]); stats['hits'].append(name); return (v,key if self.mode=='lineage' else digest(v))
                stats['corrupt'].append(name)
            v=fn(*vals); stats['recomputed'].append(name)
            if self.mode!='full':
                text=canon(v); self.db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?)',(name,key,text,hashlib.sha256(text.encode()).hexdigest()))
            return (v,key if self.mode=='lineage' else digest(v))
        assessments=[]; audits=[]
        for k in s['scope']:
            raw=leaf(s['sources'].get(k)); now=leaf(s['now']); threshold=leaf(s['threshold'])
            numeric=node(k+'/numeric',[raw],lambda r:None if r is None else r['value'])
            eligible=node(k+'/eligible',[raw,now],lambda r,t:'unknown' if r is None else ('valid' if r['status']=='active' and t<=r['expires'] else 'unqualified'))
            audit=node(k+'/audit',[raw],lambda r:None if r is None else {'rev':r['rev'],'digest':digest(r)})
            # Deliberately incomplete cache key ignores eligibility AND threshold, though computation reads both.
            assess=node(k+'/assess',[numeric,eligible,threshold],lambda v,e,t:e if e!='valid' else ('supported' if v>=t else 'not_supported'),bad_deps=[0])
            assessments.append(assess); audits.append(audit)
        keys=leaf(s['scope'])
        decisions=node('decisions',[keys]+assessments,lambda ks,*vs:dict(zip(ks,vs)))
        trace=node('provenance',[keys]+audits,lambda ks,*vs:dict(zip(ks,vs)))
        final=node('report',[decisions,trace],lambda d,a:{'decisions':d,'audit':a})
        self.db.commit()
        return {'output':final[0],**stats,'wall_ms':(time.perf_counter_ns()-t)/1e6,'cpu_ms':(time.process_time_ns()-c)/1e6}
    def close(self): self.db.close()

def main():
    results=[]; hidden=[]; isolated=[]
    with tempfile.TemporaryDirectory(prefix='ew-e04b-') as td:
        for repeat in range(3):
            modes=['full','lineage','precise','incomplete']; modes=modes[repeat:]+modes[:repeat]
            engines={m:Engine(m,Path(td)/f'{repeat}-{m}.db') for m in modes}
            for case,s in scenarios():
                expected=oracle(s)
                for mode in modes:
                    e=engines[mode]; r=e.run(s); r.update(repeat=repeat,mode=mode,case=case,expected=expected,fixture=s,match=r['output']==expected)
                    results.append(r)
                    if mode!='incomplete': assert r['match'],r
            # Isolated counterexample: system is fed stale evidence, all declared deps match.
            e=engines['precise']; snap=fixture(); e.run(snap)
            actual=copy.deepcopy(snap); actual['sources']['A'].update(status='retracted',rev=2)
            r=e.run(snap); expected=oracle(actual); assert r['output']!=expected
            hidden.append({'repeat':repeat,'case':'unobserved_external_retraction','snapshot':snap,'actual':actual,'output':r['output'],'expected':expected,'recomputed':r['recomputed'],'hits':r['hits']})
            for fault in ['retraction','threshold','expiry','metadata']:
                before=fixture(); after=copy.deepcopy(before)
                if fault=='retraction': after['sources']['A'].update(status='retracted',rev=2)
                elif fault=='threshold': after['threshold']=55
                elif fault=='expiry': after['now']=11
                else: after['sources']['A'].update(note='corrected note',rev=2)
                for mode in ['precise','incomplete']:
                    e=Engine(mode,Path(td)/f'{repeat}-{fault}-{mode}.db'); e.run(before); r=e.run(after); e.close()
                    r.update(repeat=repeat,mode=mode,fault=fault,expected=oracle(after),match=r['output']==oracle(after))
                    assert r['match']==(mode=='precise' or fault=='metadata'),r
                    isolated.append(r)
            for e in engines.values(): e.close()
    return {'environment':{'platform':platform.platform(),'python':platform.python_version(),'sqlite':sqlite3.sqlite_version},'results':results,'hidden_evidence':hidden,'isolated_faults':isolated}
if __name__=='__main__': print(json.dumps(main(),indent=2))

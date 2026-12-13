#!/usr/bin/env python3
"""E03: task-selective source materialization. Temporary synthetic workspace only."""
import sys, sysconfig, pathlib, tempfile, hashlib, json, time, subprocess, platform, statistics, shutil
from pathlib import Path
ROOTS=('email','xml','html','unittest','logging','urllib','http','json')
TASKS={
 'json': "import json; result=json.loads(json.dumps({'a':[1,2,3]}))",
 'email': "from email.parser import Parser; m=Parser().parsestr('Subject: hello\\n\\nworld'); result=[m['Subject'],m.get_payload()]",
 'xml': "from xml.dom import minidom; result=minidom.parseString('<a><b>hello</b></a>').getElementsByTagName('b')[0].firstChild.data",
 'late': "import json; x=json.loads('{\"module\":\"html.parser\"}'); import importlib; m=importlib.import_module(x['module']); p=m.HTMLParser(); p.feed('<p>ok</p>'); result=p.get_starttag_text()",
}
def sha(b): return hashlib.sha256(b).hexdigest()
def alloc(p): return p.stat().st_blocks*512
def worker(base, strategy, task, fault):
 import importlib.abc, importlib.util
 base=Path(base); store=base/'store'; dst=base/'work'; dst.mkdir(); manifest=json.loads((base/'manifest.json').read_text()); used=0; peak=0; paths=[]; budget=0 if fault=='budget' else None
 # A preloaded namespace would bypass the finder: reject rather than conceal it.
 pre=[n for n in sys.modules if n.split('.')[0] in ROOTS and n!='json' and not n.startswith('json.')]
 if pre: raise RuntimeError('preloaded: '+str(pre))
 # json is used for manifest parsing: remove only the already loaded json namespace.
 for n in list(sys.modules):
  if n.split('.')[0]=='json': del sys.modules[n]
 def get(rel):
  nonlocal used,peak
  target=dst/rel
  if target.exists(): return target
  record=manifest[rel]; b=(store/record['sha']).read_bytes()
  if sha(b)!=record['sha']: raise RuntimeError('digest mismatch')
  if budget == 0: raise RuntimeError('budget refused')  # zero-budget gate only; no general quota claim
  target.parent.mkdir(parents=True,exist_ok=True); tmp=target.with_suffix('.tmp')
  tmp.write_bytes(b); peak=max(peak,used+alloc(tmp)); tmp.replace(target); used+=alloc(target); paths.append(rel)
  return target
 class Finder(importlib.abc.MetaPathFinder):
  def find_spec(self, fullname, path=None, target=None):
   if fullname.split('.')[0] not in ROOTS:return None
   stem=fullname.replace('.','/')
   for rel in (stem+'/__init__.py',stem+'.py'):
    if rel in manifest:
     if strategy=='prediction' and not (rel.startswith('json/')): raise RuntimeError('unpredicted dependency: '+rel)
     p=get(rel); return importlib.util.spec_from_file_location(fullname,p,submodule_search_locations=[str(p.parent)] if rel.endswith('/__init__.py') else None)
   raise RuntimeError('unmanifested module: '+fullname)
 sys.meta_path.insert(0,Finder()); sys.dont_write_bytecode=True
 t=time.perf_counter(); cpu=time.process_time(); result=None; error=None
 try:
  if strategy=='full':
   for rel in manifest:get(rel)
  ns={}; exec(TASKS[task],ns); result=ns['result']
 except Exception as e: error=type(e).__name__+': '+str(e)
 print(json.dumps(dict(strategy=strategy,task=task,fault=fault,result=result,error=error,paths=paths,allocated=used,peak=peak,wall_ms=(time.perf_counter()-t)*1000,cpu_ms=(time.process_time()-cpu)*1000)))
def main():
 std=Path(sysconfig.get_path('stdlib')); rows=[]; corpus={}
 with tempfile.TemporaryDirectory(prefix='ew03-') as td:
  base=Path(td); store=base/'store'; store.mkdir(); manifest={}
  for root in ROOTS:
   for p in sorted((std/root).rglob('*.py')):
    if not p.is_file() or p.is_symlink():continue
    b=p.read_bytes(); h=sha(b); rel=str(p.relative_to(std)); manifest[rel]={'sha':h,'size':len(b)}; (store/h).write_bytes(b)
  (base/'manifest.json').write_text(json.dumps(manifest,sort_keys=True)); corpus={'files':len(manifest),'objects':len(list(store.iterdir())),'store_allocated':sum(alloc(p) for p in store.iterdir())+alloc(base/'manifest.json'),'manifest':manifest}
  def run(strategy,task,fault='none',rep=0):
   p=subprocess.run([sys.executable,'-I','-S','-B',__file__,'worker',str(base),strategy,task,fault],capture_output=True,text=True,check=True); r=json.loads(p.stdout);r['repeat']=rep; rows.append(r); shutil.rmtree(base/'work'); return r
  for rep in range(3):
   for task in TASKS:
    for strategy in (('full','lazy') if rep%2==0 else ('lazy','full')):run(strategy,task,rep=rep)
   run('prediction','late',rep=rep); run('lazy','json','budget',rep)
   obj=store/manifest['json/__init__.py']['sha']; b=obj.read_bytes()
   obj.unlink();run('lazy','json','missing',rep);obj.write_bytes(b+b'bad');run('lazy','json','corrupt',rep);obj.write_bytes(b);run('lazy','json','retry',rep)
  for task in TASKS:
   for rep in range(3):
    a,b=[r for r in rows if r['task']==task and r['repeat']==rep and r['fault']=='none' and r['strategy'] in ('full','lazy')]; assert a['error'] is None and b['error'] is None and a['result']==b['result'],(a,b)
  for r in rows:
   if r['fault'] in ('missing','corrupt','budget') or r['strategy']=='prediction':assert r['error'],r
   if r['fault']=='retry':assert not r['error'],r
 print(json.dumps({'environment':{'platform':platform.platform(),'python':sys.version},'corpus':corpus,'rows':rows},indent=2))
if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='worker':worker(*sys.argv[2:])
 else:main()

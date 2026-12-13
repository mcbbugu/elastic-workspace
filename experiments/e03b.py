#!/usr/bin/env python3
"""Compare verified archive-direct execution with materialization; temporary fixtures only."""
import sys,sysconfig,tempfile,subprocess,zipfile,json,hashlib,time,platform,resource,importlib.util,importlib.abc
from pathlib import Path
ROOTS=('email','xml','html','unittest','logging','urllib','http','json')
TASKS={'json':"import json; result=json.loads(json.dumps({'a':[1,2,3]}))",'email':"from email.parser import Parser; m=Parser().parsestr('Subject: hello\\n\\nworld'); result=[m['Subject'],m.get_payload()]",'xml':"from xml.dom import minidom; result=minidom.parseString('<a><b>hello</b></a>').getElementsByTagName('b')[0].firstChild.data",'late':"import json,importlib; m=importlib.import_module(json.loads('{\"module\":\"html.parser\"}')['module']); p=m.HTMLParser(); p.feed('<p>ok</p>'); result=p.get_starttag_text()",'path':"import json; from pathlib import Path; result=__import__('hashlib').sha256(Path(json.__file__).read_bytes()).hexdigest()"}
def sha(b):return hashlib.sha256(b).hexdigest()
def alloc(p):return p.stat().st_blocks*512
def tree(p):return sum(alloc(f) for f in p.rglob('*') if f.is_file())
def worker(base,mode,task):
 base=Path(base); work=base/'work'; manifest=json.loads((base/'manifest.json').read_text()); reads=[]; writes=[]; result=None; error=None
 for n in list(sys.modules):
  if n.split('.')[0] in ROOTS: del sys.modules[n]
 t=time.perf_counter(); cpu=time.process_time()
 try:
  z=zipfile.ZipFile(base/'store.zip') if mode!='plain' else None
  def verified(rel):
   p=work/rel; b=p.read_bytes() if p.exists() else z.read(rel)
   if sha(b)!=manifest[rel]:raise ValueError('digest mismatch: '+rel)
   reads.append(rel);return b
  def materialize(rel):
   p=work/rel;b=verified(rel)
   if not p.exists():p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);writes.append(rel)
   return p
  class Loader(importlib.abc.Loader):
   def __init__(self,rel):self.rel=rel
   def create_module(self,spec):return None
   def exec_module(self,m):exec(compile(verified(self.rel),m.__file__,'exec'),m.__dict__)
  class Finder(importlib.abc.MetaPathFinder):
   def find_spec(self,name,path=None,target=None):
    if name.split('.')[0] not in ROOTS:return None
    stem=name.replace('.','/')
    for rel in (stem+'/__init__.py',stem+'.py'):
     if rel not in manifest:continue
     pkg=rel.endswith('/__init__.py')
     if mode=='direct':
      origin=str(base/'store.zip'/rel);return importlib.util.spec_from_file_location(name,origin,loader=Loader(rel),submodule_search_locations=[str(Path(origin).parent)] if pkg else None)
     p=materialize(rel);return importlib.util.spec_from_file_location(name,p,submodule_search_locations=[str(p.parent)] if pkg else None)
    raise ImportError('outside manifest: '+name)
  if mode=='full':
   for rel in manifest:materialize(rel)
  sys.meta_path.insert(0,Finder());sys.dont_write_bytecode=True
  ns={};exec(TASKS[task],ns);result=ns['result']
 except Exception as e:error=type(e).__name__+': '+str(e)
 elapsed=(time.perf_counter()-t)*1000; c=(time.process_time()-cpu)*1000
 if z:z.close()
 print(json.dumps(dict(mode=mode,task=task,result=result,error=error,wall_ms=elapsed,cpu_ms=c,peak_rss_raw=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,read_paths=reads,written_paths=writes,work_alloc=tree(work),total_alloc=tree(base))))
def main():
 std=Path(sysconfig.get_path('stdlib')); corpus={str(p.relative_to(std)):p.read_bytes() for root in ROOTS for p in sorted((std/root).rglob('*.py')) if p.is_file() and not p.is_symlink()}; manifest={k:sha(v) for k,v in corpus.items()}; rows=[]
 with tempfile.TemporaryDirectory(prefix='ew03b-') as tmp:
  def setup(mode,variant='normal'):
   base=Path(tempfile.mkdtemp(dir=tmp));work=base/'work';work.mkdir();(base/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
   if mode=='plain':
    for k,b in corpus.items():p=work/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
   else:
    with zipfile.ZipFile(base/'store.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
     for k,b in corpus.items():
      if k=='json/__init__.py' and variant=='missing':continue
      z.writestr(k,b+b'\n# changed' if k=='json/__init__.py' and variant=='corrupt' else b)
   return base
  def run(base,mode,task,rep,kind):
   r=json.loads(subprocess.check_output([sys.executable,'-I','-S','-B',__file__,'worker',str(base),mode,task],text=True));r.update(repeat=rep,kind=kind);rows.append(r);return r
  modes=['plain','full','lazy','direct']
  for rep in range(3):
   for mode in (modes[rep:]+modes[:rep]):
    base=setup(mode)
    for task in ('json','email','xml','late','json','path'):run(base,mode,task,rep,'sequence')
   for variant in ('missing','corrupt'):
    base=setup('direct',variant);run(base,'direct','json',rep,variant)
  for rep in range(3):
   seq=[r for r in rows if r['repeat']==rep and r['kind']=='sequence'];plain=[r for r in seq if r['mode']=='plain']
   for mode in modes:
    other=[r for r in seq if r['mode']==mode]
    for a,b in zip(plain,other):
     assert a['error'] is None,a
     if mode=='direct' and b['task']=='path':assert b['error'],b
     else:assert b['error'] is None and a['result']==b['result'],(a,b)
  assert all(r['error'] for r in rows if r['kind']!='sequence')
  print(json.dumps(dict(environment={'platform':platform.platform(),'python':sys.version,'rss_unit':'KiB on Linux; bytes on macOS'},corpus={'files':len(corpus),'logical_bytes':sum(map(len,corpus.values())),'manifest':manifest},rows=rows),indent=2))
if __name__=='__main__':
 if len(sys.argv)>1:worker(*sys.argv[2:])
 else:main()

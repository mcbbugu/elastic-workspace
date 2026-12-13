#!/usr/bin/env python3
"""Bounded userspace transactional overlay experiment; temporary fixtures only."""
import hashlib,json,os,platform,sqlite3,statistics,subprocess,sys,sysconfig,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
ROOTS=('email','xml','html','unittest','logging','urllib','http','json')
KEY='json/__init__.py'; OTHER='html/parser.py'; NEW='local/new.py'
def sha(b):return hashlib.sha256(b).hexdigest()
def alloc(p):return sum(f.stat().st_blocks*512 for f in p.rglob('*') if f.is_file())
def pathcheck(k):
 p=PurePosixPath(k)
 if not k or p.is_absolute() or '..' in p.parts or str(p)!=k:raise ValueError('unsafe path')
class Overlay:
 def __init__(self,root):
  self.root=Path(root);self.man=json.loads((self.root/'manifest.json').read_text());self.z=zipfile.ZipFile(self.root/'base.zip');self.db=sqlite3.connect(self.root/'overlay.db',isolation_level=None);self.db.execute('PRAGMA synchronous=FULL');self.db.execute('PRAGMA journal_mode=DELETE');self.db.execute('CREATE TABLE IF NOT EXISTS edits (ws TEXT,k TEXT, data BLOB, digest TEXT, PRIMARY KEY(ws,k))');self.db.execute('CREATE TABLE IF NOT EXISTS rev (ws TEXT PRIMARY KEY,n INTEGER)')
 def close(self):self.db.close();self.z.close()
 def revision(self,w):
  r=self.db.execute('SELECT n FROM rev WHERE ws=?',(w,)).fetchone();return r[0] if r else 0
 def read(self,w,k):
  pathcheck(k);r=self.db.execute('SELECT data,digest FROM edits WHERE ws=? AND k=?',(w,k)).fetchone()
  if r:
   b,h=r
   if b is None:raise FileNotFoundError(k)
  else:
   if k not in self.man:raise FileNotFoundError(k)
   b=self.z.read(k);h=self.man[k]
  if sha(b)!=h:raise ValueError('digest mismatch')
  return b
 def stage(self,w,expected,changes):
  self.db.execute('BEGIN IMMEDIATE')
  try:
   if self.revision(w)!=expected:raise RuntimeError('stale revision')
   for k,b in changes.items():
    pathcheck(k);self.db.execute('INSERT OR REPLACE INTO edits VALUES(?,?,?,?)',(w,k,b,sha(b) if b is not None else None))
   self.db.execute('INSERT OR REPLACE INTO rev VALUES(?,?)',(w,expected+1))
  except BaseException:self.db.rollback();raise
 def apply(self,w,expected,changes):self.stage(w,expected,changes);self.db.commit()
def snapshot(o,w,keys):
 d={}
 for k in keys:
  try:d[k]=sha(o.read(w,k))
  except FileNotFoundError:pass
 return d
def absent(o,w,k):
 try:o.read(w,k)
 except FileNotFoundError:return True
 return False
def crash(root,phase):
 o=Overlay(root);o.stage('A',o.revision('A'),{KEY:b'# crash transaction\n',NEW:b'new transaction'})
 if phase=='after':o.db.commit()
 os._exit(73)
def main():
 std=Path(sysconfig.get_path('stdlib'));corpus={str(p.relative_to(std)):p.read_bytes() for r in ROOTS for p in sorted((std/r).rglob('*.py')) if p.is_file() and not p.is_symlink()};manifest={k:sha(v) for k,v in corpus.items()}; keys=set(corpus)|{NEW};rows=[]
 with tempfile.TemporaryDirectory(prefix='ew03c-') as tmp:
  for rep in range(3):
   root=Path(tmp)/str(rep);root.mkdir();plain=root/'plain';plain.mkdir();base=root/'elastic';base.mkdir();(base/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
   with zipfile.ZipFile(base/'base.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for k,b in corpus.items():z.writestr(k,b)
   base_digest=sha((base/'base.zip').read_bytes());o=Overlay(base)
   for w in ('A','B','C'):
    for k,b in corpus.items():p=plain/w/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
   (plain/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
   row={'repeat':rep,'initial_plain_bytes':alloc(plain),'initial_elastic_bytes':alloc(base),'checks':{}};c=row['checks'];t=time.perf_counter();cpu=time.process_time()
   def both(w,changes):
    o.apply(w,o.revision(w),changes)
    for k,b in changes.items():
     p=plain/w/k
     if b is None:p.unlink(missing_ok=True)
     else:p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
   both('A',{KEY:corpus[KEY]+b'\nEW_MARKER=42\n',OTHER:None,NEW:b'value=7\n'})
   c['isolation']=o.read('B',KEY)==corpus[KEY] and o.read('C',OTHER)==corpus[OTHER]
   c['tombstone']=absent(o,'A',OTHER);c['new_file_isolated']=absent(o,'B',NEW)
   # Execute actual source from overlay without writing an entity: use standalone added source.
   ns={};exec(compile(o.read('A',NEW),NEW,'exec'),ns);c['direct_execution']=ns['value']==7
   # Explicit path fallback with workspace-wide optimistic revision; scratch stays in measured root.
   rev=o.revision('A');scratch=base/'scratch.py';scratch.write_bytes(o.read('A',KEY));row['scratch_bytes']=alloc(base);scratch.write_bytes(scratch.read_bytes()+b'\nEW_SECOND=8\n');both('A',{KEY:scratch.read_bytes()});scratch.unlink()
   try:o.apply('A',rev,{KEY:b'stale write'});c['stale_refused']=False
   except RuntimeError:c['stale_refused']=True
   both('A',{OTHER:corpus[OTHER]});c['recreate']=o.read('A',OTHER)==corpus[OTHER]
   both('B',{KEY:corpus[KEY]+b'\nEW_MARKER=13\n'});
   c['full_manifest_equivalence']=all(snapshot(o,w,keys)=={k:sha((plain/w/k).read_bytes()) for k in keys if (plain/w/k).is_file()} for w in ('A','B','C'))
   row['normal_wall_ms']=(time.perf_counter()-t)*1000;row['normal_cpu_ms']=(time.process_time()-cpu)*1000;row['final_plain_bytes']=alloc(plain);row['final_elastic_bytes']=alloc(base)
   before=snapshot(o,'A',keys);before_rev=o.revision('A');o.close()
   for phase in ('before','after'):
    proc=subprocess.run([sys.executable,__file__,'crash',str(base),phase]);assert proc.returncode==73
    o=Overlay(base)
    if phase=='before':c['precommit_exit']=snapshot(o,'A',keys)==before and o.revision('A')==before_rev
    else:c['postcommit_exit']=o.read('A',KEY)==b'# crash transaction\n' and o.read('A',NEW)==b'new transaction' and o.revision('A')==before_rev+1
    c['sqlite_integrity_'+phase]=o.db.execute('PRAGMA integrity_check').fetchone()[0]=='ok';o.close()
   o=Overlay(base);c['base_unchanged']=sha((base/'base.zip').read_bytes())==base_digest
   try:o.apply('A',o.revision('A'),{'../escape':b'x'});c['traversal_refused']=False
   except ValueError:c['traversal_refused']=True
   o.db.execute('UPDATE edits SET data=? WHERE ws=? AND k=?',(b'corrupt','A',NEW))
   try:o.read('A',NEW);c['corrupt_overlay_refused']=False
   except ValueError:c['corrupt_overlay_refused']=True
   o.close();assert all(c.values()),c;rows.append(row)
 print(json.dumps({'environment':{'platform':platform.platform(),'python':sys.version,'sqlite':sqlite3.sqlite_version},'files':len(corpus),'logical_bytes':sum(map(len,corpus.values())),'rows':rows},indent=2))
if __name__=='__main__':
 if len(sys.argv)>1:crash(sys.argv[2],sys.argv[3])
 else:main()

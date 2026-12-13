#!/usr/bin/env python3
"""Mutation-density sensitivity; deterministic incompressible replacement, not production edits."""
from e03c import *
import random
std=Path(sysconfig.get_path('stdlib'));corpus={str(p.relative_to(std)):p.read_bytes() for r in ROOTS for p in sorted((std/r).rglob('*.py')) if p.is_file() and not p.is_symlink()};manifest={k:sha(v) for k,v in corpus.items()}; rows=[]
with tempfile.TemporaryDirectory(prefix='ew03c-density-') as tmp:
 for rep in range(3):
  order=list(corpus);random.Random(rep).shuffle(order)
  for fraction in (0,.1,.5,1):
   root=Path(tempfile.mkdtemp(dir=tmp));base=root/'elastic';base.mkdir();plain=root/'plain';plain.mkdir();(base/'manifest.json').write_text(json.dumps(manifest,sort_keys=True));(plain/'manifest.json').write_text(json.dumps(manifest,sort_keys=True))
   with zipfile.ZipFile(base/'base.zip','w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for k,b in corpus.items():z.writestr(k,b)
   o=Overlay(base);n=round(len(order)*fraction)
   for i,w in enumerate(('A','B','C')):
    rng=random.Random(1000*rep+i);changes={k:rng.randbytes(len(corpus[k])) for k in order[:n]}
    if changes:o.apply(w,0,changes)
    expected=corpus|changes
    for k,b in expected.items():p=plain/w/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    assert snapshot(o,w,expected)=={k:sha(b) for k,b in expected.items()}
   o.close();rows.append(dict(repeat=rep,fraction=fraction,changed_per_workspace=n,plain_bytes=alloc(plain),elastic_bytes=alloc(base)))
print(json.dumps(rows,indent=2))

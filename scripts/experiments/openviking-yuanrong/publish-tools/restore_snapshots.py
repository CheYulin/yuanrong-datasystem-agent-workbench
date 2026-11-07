#!/usr/bin/env python3
"""Verify lossless Git representations, and optionally restore only absent original files."""
import argparse,gzip,hashlib,io,json,os,tempfile
from pathlib import Path,PurePosixPath
CHUNK=1024*1024

def digest(path):
 h=hashlib.sha256()
 with path.open('rb')as f:
  for b in iter(lambda:f.read(CHUNK),b''):h.update(b)
 return h.hexdigest()
def safe(name):
 p=PurePosixPath(name)
 assert not p.is_absolute()and'..'not in p.parts and str(p)==name and name not in{'','.'}and'\\'not in name and not any(ord(c)<32 for c in name),name
 return name
def reject_symlink_ancestors(path):
 path=Path(path).absolute();current=Path(path.anchor)
 for part in path.parts[1:]:
  current=current/part;assert not current.is_symlink(),'Symlink ancestor forbidden '+str(current)
 return path
def contained(root,name):
 p=reject_symlink_ancestors(root/safe(name));assert p.resolve().is_relative_to(root.resolve()),name
 return p
class Joined(io.RawIOBase):
 def __init__(self,paths):self.paths=iter(paths);self.current=None
 def readable(self):return True
 def readinto(self,b):
  while True:
   if self.current is None:
    try:self.current=next(self.paths).open('rb')
    except StopIteration:return 0
   n=self.current.readinto(b)
   if n:return n
   self.current.close();self.current=None
 def close(self):
  if self.current:self.current.close()
  super().close()
def verify(root,manifest,require_html=False,restore=False):
 root=reject_symlink_ancestors(Path(root).absolute()).resolve();manifest=Path(manifest).absolute();assert manifest.is_relative_to(root);manifest=contained(root,manifest.relative_to(root).as_posix())
 d=json.loads(manifest.read_text());assert d['schema_version']==1
 records=d['files'];assert len({x['original_path']for x in records})==len(records)
 checked=[];pending=[]
 for row in records:
  target=contained(root,row['original_path']);parts=[]
  for part in row['gzip_parts']:
   path=contained(root,part['path']);assert path.is_file()and path.stat().st_size==part['bytes']and digest(path)==part['sha256'],str(path);assert path.stat().st_size<100000000;parts.append(path)
  if row.get('body_text'):
   body=contained(root,row['body_text']['path']);assert digest(body)==row['body_text']['sha256']and body.stat().st_size==row['body_text']['bytes']
  h=hashlib.sha256();size=0
  with io.BufferedReader(Joined(parts))as joined,gzip.GzipFile(fileobj=joined,mode='rb')as f:
   for b in iter(lambda:f.read(CHUNK),b''):size+=len(b);h.update(b)
  assert size==row['original_bytes']and h.hexdigest()==row['original_sha256'],'Decompressed original mismatch '+row['original_path']
  if target.exists():assert target.is_file()and target.stat().st_size==size and digest(target)==row['original_sha256'],'Refuse differing existing file '+row['original_path']
  else:
   assert not require_html,'Required original absent '+row['original_path'];pending.append((row,target,parts))
  checked.append(row['original_path'])
 # Validate every representation and all existing targets before restoring anything.
 if restore:
  for row,target,parts in pending:
   target.parent.mkdir(parents=True,exist_ok=True)
   with tempfile.NamedTemporaryFile(dir=target.parent,prefix='.'+target.name+'.restore-',delete=False)as out:
    temp=Path(out.name)
    try:
     with io.BufferedReader(Joined(parts))as joined,gzip.GzipFile(fileobj=joined,mode='rb')as src:
      for b in iter(lambda:src.read(CHUNK),b''):out.write(b)
     out.flush();os.fsync(out.fileno());assert digest(temp)==row['original_sha256'];os.chmod(temp,0o644)
     # Hard link refuses a target appearing concurrently; never replace unrelated bytes.
     os.link(temp,target)
    finally:temp.unlink(missing_ok=True)
 return {'status':'passed','checked':len(checked),'restored':len(pending)if restore else 0,'original_bytes':sum(x['original_bytes']for x in records),'snapshot_parts':sum(len(x['gzip_parts'])for x in records),'all_values_preserved':True}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--require-originals',action='store_true');p.add_argument('--restore',action='store_true');a=p.parse_args();print(json.dumps(verify(a.root,a.manifest,a.require_originals,a.restore)))
if __name__=='__main__':main()

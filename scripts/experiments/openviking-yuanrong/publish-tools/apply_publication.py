#!/usr/bin/env python3
"""Validate/apply an exact prepared package. Default is check-only; no implicit deployment."""
import argparse,datetime,fcntl,gzip,json,os,shutil,subprocess,tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
from common import *
from restore_snapshots import verify as verify_snapshots
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args])
def atomic_install(target,source=None,data=None):
 fd,name=tempfile.mkstemp(dir=target.parent,prefix='.'+target.name+'.ovyr-');temporary=Path(name);owned=os.fstat(fd);installed=False
 try:
  with os.fdopen(fd,'wb')as out:
   if source is not None:
    with source.open('rb')as src:shutil.copyfileobj(src,out,1024*1024)
   else:out.write(data)
   out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
  os.replace(temporary,target);installed=True
 finally:
  if not installed:
   try:current=temporary.lstat()
   except FileNotFoundError:pass
   else:
    if(current.st_dev,current.st_ino)==(owned.st_dev,owned.st_ino):temporary.unlink()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--webroot',type=Path,default=Path('/var/www/html'));p.add_argument('--package',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--apply',action='store_true');a=p.parse_args();root=a.webroot.resolve();package=a.package.resolve();plan=json.loads((package/'plan.json').read_text());incoming=package/'incoming';assert not package.is_relative_to(root);assert plan['page']==NEW_PAGE and plan['assets']==NEW_ASSETS and set(plan['related_paths'])==set(RELATED);written=[]
 with open('/tmp/yche-homepage-publication.lock','a+')as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  assert not(root/plan['assets']).exists(),'New asset directory must be absent'
  inventory={}
  for f in incoming.rglob('*'):
   assert not f.is_symlink(),'Incoming symlink forbidden'
   if f.is_file():inventory[str(f.relative_to(incoming))]=file_sha(f)
  assert inventory==plan['incoming_hashes'],'Unmanifested incoming file or changed payload'
  for n,h in plan['incoming_hashes'].items():safe_path(n);f=incoming/n;assert f.is_file()and not f.is_symlink()and file_sha(f)==h,'Incoming mismatch '+n
  for n,h in plan['expected_baselines'].items():
   safe_path(n);f=root/n;assert not f.is_symlink(),n;assert(file_sha(f)if f.exists()else None)==h,'Concurrent site modification: '+n
  assert git(root,'branch','--show-current').decode().strip()==plan['baseline_branch'];date=datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat();assert date==plan['entry']['d'],'Publication date changed; refresh artifact header and plan'
  assert any(x['k']==plan['entry']['g']and x['n']==plan['metadata']['group']for x in sc_groups((root/'index.html').read_text())['perf'])
  text_before=(root/'index.html').read_text();meta_before=(root/META).read_text();home=home_patch(text_before,plan['entry'],date).encode();meta=meta_patch(meta_before,plan['page'],plan['metadata'],date).encode()
  if plan.get('snapshots'):verify_snapshots(incoming,incoming/plan['snapshots']['manifest_path'],require_html=True)
  # Explicitly inspect site ignore policy before staging can happen.
  ignored={}
  for n in plan['new_paths']:
   r=subprocess.run(['git','-C',str(root),'check-ignore','--no-index','--',n],capture_output=True)
   if r.returncode==0:
    ignored[n]='external'if n in plan['external_artifacts']else'snapshot_original'if n in(plan.get('snapshots')or{}).get('original_paths',[])else'processed_csv'if n.endswith('.csv')else'UNAPPROVED'
    assert ignored[n]!='UNAPPROVED','Ignored artifact requires explicit policy: '+n
    if ignored[n]=='processed_csv':(incoming/n).read_bytes().decode('utf-8-sig');assert(incoming/n).stat().st_size<=16*1024*1024
  result={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'page':plan['page'],'published_manifest_sha256':plan['published_manifest_sha256'],'new_files':len(plan['new_paths']),'pipeline_files':len(plan['pipeline_paths']),'ignored_policies':ignored,'unrelated_index_entries_preserved':True,'unrelated_metadata_preserved':True,'applied':False}
  if not a.apply:print(json.dumps(result,ensure_ascii=False));return
  assert not(package/'publication.json').exists(),'Publication receipt already exists; inspect it instead of replaying'
  backup=package/'backup';backup.mkdir(exist_ok=False)
  writes={n:(incoming/n).read_bytes()for n in plan['related_paths']}
  writes.update({n:(incoming/n).read_bytes()for n in plan['related_paths'].values()})
  if plan.get('snapshots'):writes['.gitignore']=(incoming/'.gitignore').read_bytes()
  writes.update({'index.html':home,'index.html.gz':gzip.compress(home,mtime=0),META:meta})
  if(root/(META+'.gz')).exists():writes[META+'.gz']=gzip.compress(meta,mtime=0)
  for page in RELATED:
   if(root/(page+'.gz')).exists():writes[page+'.gz']=gzip.compress(writes[page],mtime=0)
  for n in writes:
   f=root/n
   if f.exists():b=backup/n;b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,b)
  backup_inventory={str(f.relative_to(backup)):file_sha(f)for f in backup.rglob('*')if f.is_file()};(package/'backup-manifest.json').write_text(json.dumps(backup_inventory,indent=2)+'\n')
  staging=root/Path(plan['assets']).parent/('.'+Path(plan['assets']).name+'-incoming')
  assert not staging.exists();shutil.copytree(incoming/plan['assets'],staging)
  for f in staging.rglob('*'):os.chmod(f,0o755 if f.is_dir()else 0o644)
  os.chmod(staging,0o755)
  try:
   os.replace(staging,root/plan['assets']);written.append(plan['assets']+'/')
   page=root/plan['page'];atomic_install(page,source=incoming/plan['page']);written.append(plan['page'])
   for n,data in writes.items():
    f=root/n;atomic_install(f,data=data);written.append(n)
   for n,h in plan['incoming_hashes'].items():assert file_sha(root/n)==h,n
   assert gzip.decompress((root/'index.html.gz').read_bytes())==home
   if(root/(META+'.gz')).exists():assert gzip.decompress((root/(META+'.gz')).read_bytes())==meta
   result.update(applied=True,entry=plan['entry'],metadata=plan['metadata'],written_paths=written,deploy_hashes={n:file_sha(root/n)for n in plan['incoming_hashes']},shared_hashes={n:file_sha(root/n)for n in writes},backup=str(backup),external_artifacts=plan['external_artifacts'],pushed=False)
   (package/'publication.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
  except BaseException as error:
   # Preserve a precise recovery receipt. Never delete/overwrite unknown concurrent content.
   recovery={'error':str(error),'written_paths':written,'backup':str(backup),'rollback_performed':False,'instruction':'Hold publication lock, compare known hashes, restore only listed backup files; remove new directory only after exact inventory verification.'};(package/'publication-failure.json').write_text(json.dumps(recovery,indent=2)+'\n');raise
if __name__=='__main__':main()

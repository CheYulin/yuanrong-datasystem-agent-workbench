#!/usr/bin/env python3
"""CAS-apply a prepared owned-file addendum. Default is read-only check; never updates global index files."""
import argparse,copy,datetime,fcntl,gzip,json,os,shutil
from pathlib import Path
from common import *
from apply_publication import atomic_install
from restore_snapshots import contained
VALIDATION=NEW_ASSETS+'/validation'
VALIDATION_FILES=['reproducible-scripts-final.tar.gz','README.md','verification.json','validate_public_homepage.cjs']

def write_new(path,value):
 with path.open('x',encoding='utf-8')as stream:
  json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())

def current_hash(root,name):
 p=contained(root,safe_path(name))
 if not p.exists():return None
 assert p.is_file(),name
 return file_sha(p)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--webroot',type=Path,default=Path('/var/www/html'));p.add_argument('--package',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--apply',action='store_true');a=p.parse_args()
 root=a.webroot.resolve();package=a.package.resolve();assert not package.is_relative_to(root)and not root.is_relative_to(package)
 delta=json.loads((package/'delta.json').read_text());plan=json.loads((package/'plan.json').read_text());old=json.loads((package/'base-plan.json').read_text());initial=json.loads((package/'initial-publication.json').read_text());payload=package/'delta-payload'
 assert delta['schema_version']==1 and delta['kind']=='owned_delivery_addendum'and delta['format_check']=='passed'
 assert delta['base_plan_sha256']==file_sha(package/'base-plan.json')and delta['new_plan_sha256']==file_sha(package/'plan.json')and delta['initial_publication_sha256']==file_sha(package/'initial-publication.json')
 assert initial['applied']is True and initial['published_manifest_sha256']==old['published_manifest_sha256']
 assert plan['page']==old['page']==NEW_PAGE and plan['assets']==old['assets']==NEW_ASSETS and set(plan['related_paths'])==set(old['related_paths'])==set(RELATED)
 for key in ['entry','metadata','source_manifest_sha256','baseline_head','baseline_branch','related_paths','snapshots','pipeline_paths']:assert plan[key]==old[key],'Unexpected addendum change '+key
 assert plan['validation_addendum']['parent_plan_sha256']==delta['base_plan_sha256']
 expected_new={VALIDATION+'/'+name for name in VALIDATION_FILES};allowed_existing={NEW_PAGE,NEW_ASSETS+'/SHA256SUMS',*RELATED,*old['related_paths'].values()};gz_names={page+'.gz'for page in RELATED};forbidden={'index.html','index.html.gz',META,META+'.gz','.gitignore'}
 assert set(plan['incoming_hashes'])==set(old['incoming_hashes'])|expected_new
 assert set(plan['new_paths'])==set(old['new_paths'])|expected_new
 assert all(plan['incoming_hashes'][n]==h for n,h in old['incoming_hashes'].items()if n not in allowed_existing),'Immutable original asset changed'
 final_archive=VALIDATION+'/reproducible-scripts-final.tar.gz';assert plan['external_artifacts']=={**old['external_artifacts'],final_archive:plan['incoming_hashes'][final_archive]}
 changed={n for n,h in old['incoming_hashes'].items()if plan['incoming_hashes'][n]!=h};assert changed<=allowed_existing
 assert set(delta['updated_hashes'])==set(delta['expected_current'])==changed|expected_new|set(delta['related_gzip'])
 assert not set(delta['updated_hashes'])&forbidden
 assert delta['new_directories']==[VALIDATION]and set(delta['related_gzip_baselines'])==gz_names
 for n,h in delta['expected_current'].items():
  safe_path(n)
  if n in gz_names:assert n in delta['related_gzip']and h==initial['shared_hashes'].get(n)
  else:assert h==old['incoming_hashes'].get(n)and delta['updated_hashes'][n]==plan['incoming_hashes'][n]
 inventory={}
 for f in payload.rglob('*'):
  assert not f.is_symlink(),'Payload symlink forbidden'
  if f.is_file():inventory[f.relative_to(payload).as_posix()]=file_sha(f)
 assert inventory==delta['updated_hashes'],'Unmanifested or changed delta payload'
 for n in delta['related_gzip']:
  assert gzip.decompress((payload/n).read_bytes())==(payload/n[:-3]).read_bytes(),'Related gzip/HTML mismatch'
 with open('/tmp/yche-homepage-publication.lock','a+')as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  for n,h in old['incoming_hashes'].items():assert current_hash(root,n)==h,'Concurrent owned-file modification '+n
  for n,h in delta['expected_current'].items():assert current_hash(root,n)==h,'Concurrent delta target modification '+n
  for n,h in delta['related_gzip_baselines'].items():assert current_hash(root,n)==h,'Concurrent related gzip modification '+n
  new_dir=contained(root,VALIDATION);assert not new_dir.exists(),'Validation directory must be absent'
  result={'schema_version':1,'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kind':'owned_delivery_addendum','page':NEW_PAGE,'applied':False,'updated_files':len(inventory),'expected_current':delta['expected_current'],'updated_hashes':inventory,'base_plan_sha256':delta['base_plan_sha256'],'new_plan_sha256':delta['new_plan_sha256'],'initial_publication_sha256':delta['initial_publication_sha256'],'global_index_metadata_ignore_written':False}
  if not a.apply:print(json.dumps(result,ensure_ascii=False));return
  assert not(package/'delta-application.json').exists()and not(package/'publication.json').exists()and not(package/'delta-failure.json').exists(),'Preserve prior application/recovery receipts'
  backup=package/'backup-delta';backup.mkdir(exist_ok=False)
  for n,h in delta['expected_current'].items():
   if h is not None:
    dest=backup/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(contained(root,n),dest)
  backup_hashes={f.relative_to(backup).as_posix():file_sha(f)for f in backup.rglob('*')if f.is_file()};write_new(package/'backup-delta-manifest.json',backup_hashes)
  written=[]
  try:
   new_dir.mkdir(mode=0o755)
   for n in sorted(inventory,key=lambda name:(name not in expected_new,name)):
    target=contained(root,n);atomic_install(target,source=payload/n);written.append(n)
   for n,h in plan['incoming_hashes'].items():assert current_hash(root,n)==h,'Final complete incoming mismatch '+n
   for n,h in delta['updated_hashes'].items():assert current_hash(root,n)==h,'Final delta mismatch '+n
   result.update(applied=True,written_paths=written,backup=str(backup),backup_hashes=backup_hashes,complete_new_plan_incoming_verified=True,published_manifest_sha256=plan['published_manifest_sha256'])
   write_new(package/'delta-application.json',result)
   aggregate=copy.deepcopy(initial);aggregate.update(checked_at=result['checked_at'],published_manifest_sha256=plan['published_manifest_sha256'],new_files=len(plan['new_paths']),deploy_hashes=dict(plan['incoming_hashes']),external_artifacts=dict(plan['external_artifacts']),initial_backup=initial.get('backup'),backup=str(backup),validation_addendum=plan['validation_addendum'],initial_publication_receipt_sha256=delta['initial_publication_sha256'],delta_receipt_sha256=file_sha(package/'delta-application.json'),written_paths=list(initial.get('written_paths',[]))+written)
   for n,h in inventory.items():
    if n in aggregate['shared_hashes']or n in gz_names:aggregate['shared_hashes'][n]=h
   write_new(package/'publication.json',aggregate)
   print(json.dumps({'status':'applied','updated_files':len(written),'complete_new_plan_incoming_verified':True,'aggregate_receipt':str(package/'publication.json'),'initial_receipt_preserved':True,'global_index_metadata_ignore_written':False,'pushed':False},ensure_ascii=False))
  except BaseException as error:
   write_new(package/'delta-failure.json',{'error':str(error),'written_paths':written,'created_directory':VALIDATION,'backup':str(backup),'backup_hashes':backup_hashes,'automatic_rollback':False,'instruction':'Preserve initial/delta receipts. Under publication lock compare known hashes before restoring only these backups; do not delete unknown files.'});raise
if __name__=='__main__':main()

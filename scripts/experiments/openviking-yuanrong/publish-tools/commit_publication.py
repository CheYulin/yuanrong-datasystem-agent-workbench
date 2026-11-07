#!/usr/bin/env python3
"""Commit only this publication. Shared/related patches derive from HEAD, preserving dirty worktree bytes."""
import argparse,fcntl,json,subprocess
from pathlib import Path
from common import *
from large_snapshots import ignore_patch
from restore_snapshots import verify as verify_snapshots
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--webroot',type=Path,default=Path('/var/www/html'));p.add_argument('--package',type=Path,default=Path(__file__).resolve().parent);p.add_argument('--commit',action='store_true');a=p.parse_args();root=a.webroot.resolve();package=a.package.resolve();plan=json.loads((package/'plan.json').read_text());receipt=json.loads((package/'publication.json').read_text());assert receipt['applied']
 def git(*args,data=None):return subprocess.run(['git',*args],cwd=root,input=data,capture_output=True,check=True).stdout
 with open('/tmp/yche-homepage-publication.lock','a+')as lock:
  fcntl.flock(lock,fcntl.LOCK_EX);assert not git('diff','--cached','--name-only').strip(),'Preserve unrelated staging';before=git('rev-parse','HEAD').decode().strip();assert git('branch','--show-current').decode().strip()==plan['baseline_branch']
  for n,h in{**receipt['deploy_hashes'],**receipt['shared_hashes']}.items():assert file_sha(root/n)==h,'Deployed artifact changed '+n
  snapshots=plan.get('snapshots')or{};excluded=set(snapshots.get('original_paths',[]))
  if snapshots:verify_snapshots(root,root/snapshots['manifest_path'],require_html=True)
  stage={n:root/n for n in plan['new_paths']if n not in plan['external_artifacts']and n not in excluded}
  if snapshots:stage['.gitignore']=ignore_patch(git('show','HEAD:.gitignore').decode(),snapshots['original_paths']).encode()
  for n,h in plan['external_artifacts'].items():assert file_sha(root/n)==h
  # HEAD-derived patches avoid committing unrelated unpublished shared/related edits.
  stage['index.html']=home_patch(git('show','HEAD:index.html').decode(),receipt['entry'],receipt['entry']['u']).encode();stage[META]=meta_patch(git('show','HEAD:'+META).decode(),plan['page'],receipt['metadata'],receipt['entry']['u']).encode()
  for page,manifest in plan['related_paths'].items():
   html=related_patch(git('show','HEAD:'+page).decode(),plan['backlink_href']).encode();stage[page]=html;stage[manifest]=manifest_patch(git('show','HEAD:'+manifest).decode(),Path(page).name,sha(html)).encode()
  result={'prepared_paths':sorted(stage),'external_artifacts_with_digest':plan['external_artifacts'],'lossless_snapshot_originals_excluded':sorted(excluded),'snapshot_verification':'passed'if snapshots else'not_requested','head_before':before,'unrelated_worktree_bytes_preserved':True,'commit_created':False,'pushed':False}
  if not a.commit:print(json.dumps(result,ensure_ascii=False));return
  assert not(package/'git-record.json').exists(),'Commit receipt exists; do not replay'
  for n,data in stage.items():
   if isinstance(data,Path):
    assert data.stat().st_size<100000000,'Git blob exceeds 100MB: '+n;blob=git('hash-object','-w',str(data)).decode().strip()
   else:blob=git('hash-object','-w','--stdin',data=data).decode().strip()
   git('update-index','--add','--cacheinfo','100644',blob,n)
  staged=git('diff','--cached','--name-only').decode().splitlines();assert set(staged)==set(stage);git('diff','--cached','--check');assert git('rev-parse','HEAD').decode().strip()==before
  print(git('commit','-m','docs: publish OpenViking Yuanrong build and Trace experiment').decode());result.update(commit_created=True,commit=git('rev-parse','HEAD').decode().strip(),committed_paths=staged)
  (package/'git-record.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Integration check in a disposable local /tmp Git site; never contacts or changes remote webroot."""
import argparse,hashlib,json,shutil,subprocess,sys
from pathlib import Path
from common import *
T=Path(__file__).resolve().parent;p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,default=T/'baseline-initial');p.add_argument('--artifact-root',type=Path,default=T/'local-test-artifact');p.add_argument('--snapshot-threshold',type=int,default=0);p.add_argument('--work-dir',type=Path,default=T/'local-check-v3');args=p.parse_args();W=args.work_dir;W.mkdir(exist_ok=False);root=W/'webroot';shutil.copytree(args.baseline/'files',root);git=lambda *a,**k:subprocess.check_output(['git','-C',str(root),*a],**k)
git('init','-q','-b','master');git('config','user.email','publication-test@invalid');git('config','user.name','Publication tool test');tracked=['index.html',META,*RELATED,*[str(Path(x).with_suffix(''))+'/SHA256SUMS'for x in RELATED],'.gitignore'];git('add','--',*tracked);git('commit','-qm','Local-only baseline')
# Model pre-existing unrelated dirty shared entries; they must survive deploy and remain uncommitted.
home=(root/'index.html').read_text();m=__import__('re').search(r'var P\s*=\s*\[',home);assert m;sentinel={'t':'Local test unrelated entry','p':'perf/local-only-unrelated.html','d':'2026-11-06','u':'2026-11-06','c':'perf','g':'bench','e':'local test fixture; never deployed','tg':[]};home=home[:m.end()]+'\n'+json.dumps(sentinel,separators=(',',':'))+','+home[m.end():];(root/'index.html').write_text(home);meta=json.loads((root/META).read_text());meta[sentinel['p']]={'c':'perf','g':'bench','group':'压测与性能基线','d':'2026-11-06','u':'2026-11-06','title':sentinel['t'],'parent':None};(root/META).write_text(json.dumps(meta,ensure_ascii=False,indent=2))
(root/'.gitignore').write_text((root/'.gitignore').read_text()+'\n# unrelated dirty ignore sentinel\n')
baseline=W/'baseline';shutil.copytree(args.baseline,baseline);files=baseline/'files';state=json.loads((baseline/'baseline.json').read_text())
for n in state['files']:
 if(root/n).exists():shutil.copy2(root/n,files/n);state['files'][n]=sha((root/n).read_bytes())
state.update(head=git('rev-parse','HEAD').decode(),branch='master\n',new_page_exists=False,new_assets_exists=False);(baseline/'baseline.json').write_text(json.dumps(state));artifact=args.artifact_root;mh=sha((artifact/NEW_ASSETS/'SHA256SUMS').read_bytes());package=W/'package';subprocess.run([sys.executable,str(T/'prepare_publication.py'),'--baseline',str(baseline),'--artifact-root',str(artifact),'--expected-manifest-sha',mh,'--output',str(package),'--snapshot-large-html-threshold',str(args.snapshot_threshold)],check=True)
second=W/'cas-site';shutil.copytree(root,second);
before={n:sha((root/n).read_bytes())for n in tracked};subprocess.run([sys.executable,str(package/'apply_publication.py'),'--webroot',str(root),'--package',str(package)],check=True);assert before=={n:sha((root/n).read_bytes())for n in tracked},'check-only changed site';
# Unknown stale temporary files and a symlink must survive the actual apply untouched.
stale_page=(root/NEW_PAGE).with_name('.'+Path(NEW_PAGE).name+'.incoming');stale_page.parent.mkdir(parents=True,exist_ok=True);stale_page.write_bytes(b'unknown stale page temp')
stale_meta=(root/META).with_name('.'+Path(META).name+'.ovyr-incoming');stale_meta.write_bytes(b'unknown stale metadata temp')
victim=root/'unrelated-temp-victim.txt';victim.write_bytes(b'unrelated target preserved');stale_link=root/'.index.html.ovyr-incoming';stale_link.symlink_to(victim);link_inode=stale_link.lstat().st_ino
subprocess.run([sys.executable,str(package/'apply_publication.py'),'--webroot',str(root),'--package',str(package),'--apply'],check=True,stdout=subprocess.DEVNULL)
assert stale_page.read_bytes()==b'unknown stale page temp'and stale_meta.read_bytes()==b'unknown stale metadata temp'and stale_link.is_symlink()and stale_link.lstat().st_ino==link_inode and victim.read_bytes()==b'unrelated target preserved'
assert any(x.get('p')==sentinel['p']for x in page_entries((root/'index.html').read_text()));assert sentinel['p']in json.loads((root/META).read_text());assert len([x for x in page_entries((root/'index.html').read_text())if x.get('p')==NEW_PAGE])==1
subprocess.run([sys.executable,str(package/'commit_publication.py'),'--webroot',str(root),'--package',str(package),'--commit'],check=True,stdout=subprocess.DEVNULL);assert sentinel['p']not in git('show','HEAD:index.html').decode();assert sentinel['p']not in json.loads(git('show','HEAD:'+META));assert sentinel['p']in(root/'index.html').read_text();assert not git('diff','--cached','--name-only').strip();assert not any('push'in x for x in json.loads((package/'git-record.json').read_text()).get('committed_paths',[]))
plan=json.loads((package/'plan.json').read_text())
if args.snapshot_threshold:
 assert plan['snapshots']and not any(x in git('ls-tree','-r','--name-only','HEAD').decode().splitlines()for x in plan['snapshots']['original_paths'])
 from restore_snapshots import verify
 clean=W/'clean-clone';subprocess.run(['git','clone','-q',str(root),str(clean)],check=True);v=verify(clean,clean/plan['snapshots']['manifest_path'],restore=True);assert v['restored']==len(plan['snapshots']['original_paths'])
 for n in plan['snapshots']['original_paths']:assert file_sha(clean/n)==file_sha(root/n)
 assert 'unrelated dirty ignore sentinel'not in git('show','HEAD:.gitignore').decode()and'unrelated dirty ignore sentinel'in(root/'.gitignore').read_text()
 assert '.gitignore'in json.loads((package/'git-record.json').read_text())['committed_paths']
# CAS rejects a concurrent shared edit, before any new target is written.
(second/'index.html').write_text((second/'index.html').read_text()+'\n<!-- local concurrent edit -->');r=subprocess.run([sys.executable,str(package/'apply_publication.py'),'--webroot',str(second),'--package',str(package)],capture_output=True,text=True);assert r.returncode!=0 and'Concurrent site modification: index.html'in r.stderr,r.stderr
out={'status':'passed','scope':'local disposable Git site only; no remote webroot mutations','check_only_no_change':True,'one_new_entry':True,'related_patch_and_manifest':True,'unrelated_dirty_entries_preserved_in_worktree':True,'unrelated_dirty_entries_not_committed':True,'cas_rejection':True,'git_scoped_commit':True,'stale_file_and_symlink_temps_preserved':True};(W/'verification.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))

#!/usr/bin/env python3
"""Prepare a reviewable publication package only; never modifies the remote webroot."""
import argparse,hashlib,json,re,shutil,tarfile,subprocess
from pathlib import Path
from zoneinfo import ZoneInfo
import datetime
from common import *
from large_snapshots import create as create_snapshots,ignore_patch
PIPE_SUFFIXES={'.html','.js','.css','.json','.csv','.svg','.txt','.md','.png','.jpg','.jpeg','.webp','.woff','.woff2','.map'}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--artifact-root',type=Path,required=True);p.add_argument('--expected-manifest-sha',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--pipeline-dir',type=Path);p.add_argument('--snapshot-large-html-threshold',type=int,default=0,help='Byte threshold for lossless Git snapshots of large HTML/JSON/JS/CSV and other report text; original deployed bytes stay unchanged');p.add_argument('--external-artifact',action='append',default=[]);p.add_argument('--group',default='trace');p.add_argument('--publish-date',default='auto');p.add_argument('--title',default='OpenViking × Yuanrong：构建、端到端与 Trace 复现实验');p.add_argument('--summary',default='最新 OV 与 Yuanrong 自建 Provider 构建、真实 SDK 与端到端验证、历史参考复现、冷热并发和 PR2485 Trace；保留严格一致性失败、模型 fixture 及资源边界。');a=p.parse_args();baseline=json.loads((a.baseline/'baseline.json').read_text());assert not baseline['new_page_exists']and not baseline['new_assets_exists'];assert len(a.expected_manifest_sha)==64
 files=a.baseline/'files';groups=sc_groups((files/'index.html').read_text())['perf'];group=next((x for x in groups if x['k']==a.group),None);assert group,'Choose an existing canonical perf group'
 source=a.artifact_root;manifest=source/NEW_ASSETS/'SHA256SUMS';assert sha(manifest.read_bytes())==a.expected_manifest_sha,'Final artifact manifest changed'
 a.output.mkdir(parents=True,exist_ok=False);incoming=a.output/'incoming';incoming.mkdir();names=[]
 for row in manifest.read_text().splitlines():
  h,n=row.split('  ',1);n='perf/'+safe_path(n);assert n==NEW_PAGE or n.startswith(NEW_ASSETS+'/');f=source/n;assert f.is_file()and not f.is_symlink()and file_sha(f)==h,n;names.append(n)
 assert NEW_PAGE in names and len(names)==len(set(names));actual={str(x.relative_to(source))for x in(source/NEW_ASSETS).rglob('*')if x.is_file()and x.name!='SHA256SUMS'};assert actual==set(names)-{NEW_PAGE},'Unmanifested or missing final artifact files'
 for n in names:
  assert not re.search(r'(^|/)(credentials?|secrets?|private[-_]?keys?)(/|$)|\.(key|pem|p12|pfx|log)$|(^|/)(ov\.conf|server[-_]?config\.json)$',n,re.I),'Raw secret/config/log artifact forbidden: '+n
  target=incoming/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/n,target)
 pipeline=[]
 if a.pipeline_dir:
  assert a.pipeline_dir.is_dir()and(a.pipeline_dir/'index.html').is_file()
  for f in sorted(a.pipeline_dir.rglob('*')):
   assert not f.is_symlink(),'Pipeline symlink forbidden'
   if not f.is_file():continue
   rel=safe_path(f.relative_to(a.pipeline_dir).as_posix());parts=[x.lower()for x in Path(rel).parts];assert (f.suffix.lower()in PIPE_SUFFIXES or rel in {'SHA256SUMS','THIRD_PARTY/echarts/LICENSE','THIRD_PARTY/echarts/NOTICE','THIRD_PARTY/echarts/licenses/LICENSE-d3'}),rel;assert not any(re.search(r'credential|secret|private|server.?config|^raw[-_]?logs?$|\.key$',x)for x in parts),rel
   n=NEW_ASSETS+'/trace-report/'+rel;target=incoming/n;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target);pipeline.append(n)
 snapshots=create_snapshots(incoming,NEW_ASSETS,a.snapshot_large_html_threshold)
 if snapshots:(incoming/'.gitignore').write_text(ignore_patch((files/'.gitignore').read_text(),snapshots['original_paths']))
 all_new=[NEW_PAGE]+sorted(str(f.relative_to(incoming))for f in(incoming/NEW_ASSETS).rglob('*')if f.is_file()and f!=incoming/NEW_ASSETS/'SHA256SUMS')
 (incoming/NEW_ASSETS/'SHA256SUMS').write_text(''.join(file_sha(incoming/n)+'  '+str(Path(n).relative_to('perf'))+'\n'for n in all_new))
 all_new.append(NEW_ASSETS+'/SHA256SUMS');external=[safe_path(x)for x in a.external_artifact];assert len(external)==len(set(external))
 for n in external:
  assert n in all_new and n.startswith(NEW_ASSETS+'/')and n.endswith(('.tar.gz','.tgz','.zip','.tar','.png','.jpg','.webp')),n
  assert not n.startswith(NEW_ASSETS+'/scripts/'),'Source script cannot be silently excluded from Git'
 # All archive/binary exclusions must be explicit, no suffix-wide ignore bypass.
 for n in all_new:
  if n.endswith(('.tar.gz','.tgz','.zip','.tar','.png','.jpg','.jpeg','.webp','.woff','.woff2')):assert n in external,'Declare exact Git-external artifact '+n
 backlink='../'+NEW_PAGE+'?v='+sha((incoming/NEW_PAGE).read_bytes())[:12]
 changed_related={}
 for page in RELATED:
  patched=related_patch((files/page).read_text(),backlink);dst=incoming/page;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_text(patched);mp=str(Path(page).with_suffix(''))+'/SHA256SUMS';patch=manifest_patch((files/mp).read_text(),Path(page).name,sha(dst.read_bytes()));out=incoming/mp;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(patch);changed_related[page]=mp
 current=datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat();date=current if a.publish_date=='auto'else a.publish_date;assert re.fullmatch(r'\d{4}-\d{2}-\d{2}',date)
 report_data=json.loads((incoming/NEW_ASSETS/'data.json').read_text());assert report_data.get('date')==date,'Artifact publication date differs from actual planned publication date';
 entry={'t':a.title,'p':NEW_PAGE,'d':date,'u':date,'c':'perf','g':a.group,'featured':True,'e':a.summary,'tg':['OpenViking','Yuanrong','Provider','构建','端到端','Trace','PR2485','可复现','性能','一致性']};metadata={'c':'perf','g':a.group,'group':group['n'],'d':date,'u':date,'title':a.title,'parent':RELATED[0]}
 home=home_patch((files/'index.html').read_text(),entry,date);meta=meta_patch((files/META).read_text(),NEW_PAGE,metadata,date);(a.output/'preview-index.html').write_text(home);(a.output/'preview-metadata.json').write_text(meta)
 baseline_names=['.gitignore']+list(RELATED)+[x+'.gz'for x in RELATED]+list(changed_related.values())+['index.html','index.html.gz',META,META+'.gz'];expected={n:baseline['files'].get(n)for n in baseline_names};expected.update({n:None for n in all_new})
 plan={'schema_version':1,'snapshots':snapshots,'page':NEW_PAGE,'assets':NEW_ASSETS,'baseline_head':baseline['head'].strip(),'baseline_branch':baseline['branch'].strip(),'source_manifest_sha256':a.expected_manifest_sha,'published_manifest_sha256':sha((incoming/NEW_ASSETS/'SHA256SUMS').read_bytes()),'new_paths':all_new,'related_paths':changed_related,'expected_baselines':expected,'incoming_hashes':{str(f.relative_to(incoming)):file_sha(f)for f in incoming.rglob('*')if f.is_file()},'entry':entry,'metadata':metadata,'publish_date_policy':a.publish_date,'experiment_start':'2026-11-06','experiment_period':'2026-11-06晚至2026-11-07凌晨','external_artifacts':{n:file_sha(incoming/n)for n in external},'ignored_text_tracking_policy':'Only exact new .csv processed report outputs may be tracked through scoped Git plumbing; no force-all','pipeline_paths':pipeline,'backlink_href':backlink,'not_published':True}
 # Check formatting in an isolated throwaway Git index, never in the real site or workbench.
 check_repo=a.output/'format-check-repo';subprocess.run(['git','init','-q',str(check_repo)],check=True)
 for n,h in plan['incoming_hashes'].items():
  if n in plan['external_artifacts']or n in(snapshots or{}).get('original_paths',[]):continue
  f=incoming/n;assert f.stat().st_size<100000000,'Git blob requires lossless snapshot: '+n;blob=subprocess.check_output(['git','-C',str(check_repo),'hash-object','-w','--stdin'],input=f.read_bytes()).decode().strip();subprocess.run(['git','-C',str(check_repo),'update-index','--add','--cacheinfo','100644',blob,n],check=True)
 checked=subprocess.run(['git','-C',str(check_repo),'diff','--cached','--check'],capture_output=True,text=True);(a.output/'format-check.txt').write_text(checked.stdout+checked.stderr);assert checked.returncode==0,'Formatting check failed before deployment; inspect format-check.txt and rebuild final manifest'
 plan['format_check']='passed';plan['payload_bytes']=sum((incoming/n).stat().st_size for n in plan['incoming_hashes'])
 (a.output/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n')
 scripts=Path(__file__).parent
 for n in ['common.py','apply_publication.py','commit_publication.py','restore_snapshots.py','large_snapshots.py']:shutil.copy2(scripts/n,a.output/n)
 with tarfile.open(a.output/'publication-package.tar.gz','w:gz')as archive:
  for n in ['incoming','plan.json','common.py','apply_publication.py','commit_publication.py','restore_snapshots.py','large_snapshots.py']:archive.add(a.output/n,arcname=n)
 print(json.dumps({'package':str(a.output/'publication-package.tar.gz'),'new_files':len(all_new),'pipeline_files':len(pipeline),'external_artifacts':external,'entry':entry,'webroot_changed':False},ensure_ascii=False))
if __name__=='__main__':main()

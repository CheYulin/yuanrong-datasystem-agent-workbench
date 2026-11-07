#!/usr/bin/env python3
"""Prepare a small owned-file delivery addendum; never modifies source packages or webroot."""
import argparse,copy,gzip,html,json,os,shutil,subprocess,tarfile
from pathlib import Path
from common import *
from apply_publication import atomic_install

VALIDATION=NEW_ASSETS+'/validation'
VALIDATION_FILES=['reproducible-scripts-final.tar.gz','README.md','verification.json','validate_public_homepage.cjs']
ADDENDUM_ID='validation-delivery-addendum-20261107'

def copy_new(source,target):
 assert source.is_file()and not source.is_symlink(),str(source)
 assert not target.exists()and not target.is_symlink(),str(target)
 target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--base-package',type=Path,required=True);p.add_argument('--initial-publication',type=Path,required=True)
 p.add_argument('--source-bundle',type=Path,required=True);p.add_argument('--readme',type=Path,required=True);p.add_argument('--verification',type=Path,required=True);p.add_argument('--validator',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
 a=p.parse_args();base=a.base_package.resolve();out=a.output.absolute();assert not out.exists()and not out.is_symlink()
 assert not out.is_relative_to(base)and not base.is_relative_to(out)
 old=json.loads((base/'plan.json').read_text());assert old['page']==NEW_PAGE and old['assets']==NEW_ASSETS and set(old['related_paths'])==set(RELATED)
 initial=json.loads(a.initial_publication.read_text());assert initial['applied']is True and initial['page']==NEW_PAGE
 assert initial['published_manifest_sha256']==old['published_manifest_sha256']
 for n,h in old['incoming_hashes'].items():
  f=base/'incoming'/safe_path(n);assert f.is_file()and not f.is_symlink()and file_sha(f)==h,'Base incoming changed '+n
  assert initial['deploy_hashes'].get(n)==h,'Initial publication does not bind base incoming '+n
 assert not(base/'incoming'/VALIDATION).exists(),'Validation addendum already exists'
 verification=json.loads(a.verification.read_text());assert isinstance(verification,dict)
 if verification.get('validator_sha256'):assert verification['validator_sha256']==file_sha(a.validator),'Verification/validator mismatch'
 out.mkdir(parents=True);incoming=out/'incoming';shutil.copytree(base/'incoming',incoming,copy_function=os.link)
 before_base={n:h for n,h in old['incoming_hashes'].items()}
 for source,name in zip([a.source_bundle,a.readme,a.verification,a.validator],VALIDATION_FILES):copy_new(source,incoming/VALIDATION/name)
 main_html=incoming/NEW_PAGE;text=main_html.read_text();assert ADDENDUM_ID not in text and text.count('<section id="s6">')==1
 start=text.index('<section id="s6">');end=text.index('</section>',start)
 prefix=Path(NEW_ASSETS).name+'/validation/';source_hash=file_sha(a.source_bundle)
 panel='<div class="detail" id="'+ADDENDUM_ID+'"><h3>最终复现源包与验收修订</h3><p>推荐使用最终源包，包含按实际首页 DOM 修订的公网验收脚本及说明。原始实验包 006 与全部 Trace、模型和实验数据保持原样，失败验收记录保留。</p><p><a href="'+prefix+'reproducible-scripts-final.tar.gz">下载最终复现源包</a> · <a href="'+prefix+'README.md">修订说明</a> · <a href="'+prefix+'verification.json">验收记录</a> · <a href="'+prefix+'validate_public_homepage.cjs">公网验收脚本</a></p><p>最终源包 SHA256：<code>'+html.escape(source_hash)+'</code></p></div>'
 text=text[:end]+panel+text[end:];assert text.count('<h2>')==main_html.read_text().count('<h2>')==6
 atomic_install(main_html,data=text.encode());backlink='../'+NEW_PAGE+'?v='+file_sha(main_html)[:12]
 for page,manifest in old['related_paths'].items():
  f=incoming/page;s=f.read_text();assert s.count(MARKER)==1 and s.count('href="'+old['backlink_href']+'"')==1
  s=s.replace('href="'+old['backlink_href']+'"','href="'+backlink+'"',1);atomic_install(f,data=s.encode())
  atomic_install(incoming/manifest,data=manifest_patch((incoming/manifest).read_text(),Path(page).name,file_sha(f)).encode())
 root_manifest=NEW_ASSETS+'/SHA256SUMS';new_paths=[NEW_PAGE]+sorted(str(f.relative_to(incoming))for f in(incoming/NEW_ASSETS).rglob('*')if f.is_file()and f!=incoming/root_manifest)
 atomic_install(incoming/root_manifest,data=''.join(file_sha(incoming/n)+'  '+str(Path(n).relative_to('perf'))+'\n'for n in new_paths).encode());new_paths.append(root_manifest)
 inventory={str(f.relative_to(incoming)):file_sha(f)for f in incoming.rglob('*')if f.is_file()}
 allowed_existing={NEW_PAGE,root_manifest,*RELATED,*old['related_paths'].values()};changed_existing={n for n,h in before_base.items()if inventory[n]!=h};assert changed_existing<=allowed_existing
 expected_new={VALIDATION+'/'+n for n in VALIDATION_FILES};assert set(inventory)-set(before_base)==expected_new
 assert all(inventory[n]==h for n,h in before_base.items()if n not in allowed_existing)
 for n,h in before_base.items():assert file_sha(base/'incoming'/n)==h,'Hardlink source changed '+n
 plan=copy.deepcopy(old);plan.update(new_paths=new_paths,incoming_hashes=inventory,published_manifest_sha256=file_sha(incoming/root_manifest),backlink_href=backlink,not_published=True,publication_mode='owned_delivery_addendum')
 plan['external_artifacts'][VALIDATION+'/reproducible-scripts-final.tar.gz']=source_hash
 lineage={'schema_version':1,'parent_plan_sha256':file_sha(base/'plan.json'),'initial_publication_sha256':file_sha(a.initial_publication),'parent_published_manifest_sha256':old['published_manifest_sha256'],'original_source_manifest_sha256_preserved':old['source_manifest_sha256'],'final_source_bundle_sha256':source_hash,'verification_sha256':file_sha(a.verification),'validator_sha256':file_sha(a.validator),'changed_existing_paths':sorted(changed_existing),'new_paths':sorted(expected_new),'immutable_scope':'Original 006 archive, complete Trace subtree, data.json/data.js and all other existing incoming files except the listed HTML/manifests remain byte-identical.'}
 plan['validation_addendum']=lineage
 assert plan['entry']==old['entry']and plan['metadata']==old['metadata']and plan['source_manifest_sha256']==old['source_manifest_sha256']
 payload=out/'delta-payload';payload.mkdir();expected={};updated={}
 for n in sorted(changed_existing|expected_new):
  dst=payload/n;dst.parent.mkdir(parents=True,exist_ok=True);os.link(incoming/n,dst);expected[n]=before_base.get(n);updated[n]=inventory[n]
 optional_gzip={};gzip_baselines={}
 for page in RELATED:
  n=page+'.gz';prior=old['expected_baselines'].get(n);gzip_baselines[n]=initial['shared_hashes'].get(n)
  assert (prior is None)==(gzip_baselines[n]is None),'Related gzip presence changed in initial receipt'
  if prior is not None:
   h=initial['shared_hashes'].get(n);assert h,'Initial receipt must bind deployed related gzip '+n
   f=payload/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(gzip.compress((incoming/page).read_bytes(),mtime=0));expected[n]=h;updated[n]=file_sha(f);optional_gzip[n]={'expected_sha256':h,'new_sha256':updated[n]}
 forbidden={'index.html','index.html.gz',META,META+'.gz','.gitignore'};assert not set(updated)&forbidden
 delta={'schema_version':1,'kind':'owned_delivery_addendum','page':NEW_PAGE,'assets':NEW_ASSETS,'base_plan_sha256':lineage['parent_plan_sha256'],'initial_publication_sha256':lineage['initial_publication_sha256'],'expected_current':expected,'updated_hashes':updated,'new_directories':[VALIDATION],'related_gzip':optional_gzip,'related_gzip_baselines':gzip_baselines,'global_files_not_written':sorted(forbidden),'format_check':'pending','not_applied':True}
 (out/'base-plan.json').write_bytes((base/'plan.json').read_bytes());(out/'initial-publication.json').write_bytes(a.initial_publication.read_bytes())
 check=out/'format-check-repo';subprocess.run(['git','init','-q',str(check)],check=True)
 for n in sorted(updated):
  if n in plan['external_artifacts']or n.endswith('.gz'):continue
  f=payload/n;assert f.stat().st_size<100000000,n
  blob=subprocess.check_output(['git','-C',str(check),'hash-object','-w',str(f)]).decode().strip();subprocess.run(['git','-C',str(check),'update-index','--add','--cacheinfo','100644',blob,n],check=True)
 checked=subprocess.run(['git','-C',str(check),'diff','--cached','--check'],capture_output=True,text=True);(out/'format-check.txt').write_text(checked.stdout+checked.stderr);assert checked.returncode==0,'Inspect format-check.txt before publication'
 delta['format_check']='passed';plan['format_check']='passed';plan['payload_bytes']=sum((incoming/n).stat().st_size for n in inventory)
 (out/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n');delta['new_plan_sha256']=file_sha(out/'plan.json');(out/'delta.json').write_text(json.dumps(delta,ensure_ascii=False,indent=2)+'\n')
 scripts=Path(__file__).parent;tool_names=['common.py','apply_publication.py','commit_publication.py','restore_snapshots.py','large_snapshots.py','apply_delivery_delta.py','prepare_delivery_addendum.py']
 for n in tool_names:shutil.copy2(scripts/n,out/n)
 with tarfile.open(out/'delivery-delta.tar.gz','w:gz')as archive:
  for n in ['delta-payload','delta.json','plan.json','base-plan.json','initial-publication.json',*tool_names]:archive.add(out/n,arcname=n)
 print(json.dumps({'status':'prepared_not_applied','package':str(out/'delivery-delta.tar.gz'),'updated_files':len(updated),'new_files':len(expected_new),'immutable_existing_files':len(before_base)-len(changed_existing),'plan_sha256':delta['new_plan_sha256'],'delta_sha256':file_sha(out/'delta.json'),'webroot_changed':False},ensure_ascii=False))
if __name__=='__main__':main()

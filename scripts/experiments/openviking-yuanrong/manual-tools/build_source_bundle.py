#!/usr/bin/env python3
"""Build a deterministic allowlisted source/config/manual bundle; no run-tree packaging."""
import argparse,gzip,hashlib,io,json,re,tarfile
from pathlib import Path
ROOT_FILES={'README.md','manual-repro.md','versions.json','lab.py','fetch_sources.py','build-datasystem.sh','verify-datasystem-build.py','build-plugin.sh','lifecycle.py','test_lifecycle.py','http_e2e.py','workload.py','run_trace_pipeline.py','trace-guide.md','SOURCE_SHA256SUMS'}
SOURCE_DIRS={'plugin','http-tools','reference-tools','runtime-tools','trace-tools','workload-tools','manual-tools','report-tools','analysis-tools','publish-tools'}
BLOCKED={'.git','__pycache__','credentials','node_modules','target','build','dist','output','outputs','runs','logs','evidence','tools','deps','venv','.venv','actual-build-preview','actual-build-preview-v2','preview-public','preview-public-v2','reference'}
JSON_FILES={'versions.json','provenance.json','reference-source-sha256.json'}
SOURCE_SUFFIX={'.py','.sh','.md','.cpp','.cc','.h','.hpp','.cjs','.js'}
REQUIRED_FILES={'versions.json','lab.py','fetch_sources.py','build-datasystem.sh','verify-datasystem-build.py','build-plugin.sh','lifecycle.py','plugin/provider.cpp','plugin/contract_test.cpp','plugin/CMakeLists.txt','plugin/vendor/nlohmann/json.hpp','http-tools/start_http.py','http-tools/bootstrap_account.py','http-tools/run_filesystem.py','http-tools/http_e2e.py','http-tools/semantic_e2e.py','http-tools/model_fixture.py','workload-tools/workload.py','workload-tools/run_matrix.py','workload-tools/monitor.py','trace-tools/run_trace_pipeline.py','trace-tools/trace-guide.md','manual-tools/manual-repro.md','manual-tools/runtime-requirements.txt'}
LOCK_FILES={'reference-tools/locks/root-workspace.Cargo.lock','reference-tools/locks/binding.Cargo.lock','reference-tools/locks/provider.Cargo.lock','reference-tools/locks/SHA256SUMS'}
NOTICE_FILES={'plugin/LICENSE.OpenViking.current','plugin/LICENSE.OpenViking.reference','plugin/LICENSE.OpenViking.crates.current','plugin/LICENSE.OpenViking.crates.reference'}
PATCH_FILES={'trace-tools/patches/'+name for name in ('raw-suite-compat.patch','README.md','test_ds_trace_raw_suite.py','LICENSE.DataSystem','NOTICE.DataSystem','SHA256SUMS','.gitattributes')}
PUBLISH_CORE={'publish-tools/'+name for name in ('README.md','apply_publication.py','commit_publication.py','common.py','prepare_publication.py','public_verify.py','snapshot_site.py','test_publication_local.py')}
PLUGIN_NESTED={'plugin/vendor/nlohmann/json.hpp','plugin/reference-interface/openviking_cache_provider_v1.h'}
REQUIRED_FILES |= LOCK_FILES | NOTICE_FILES | PATCH_FILES | PUBLISH_CORE | {'workload-tools/collect_matrix_trace.py','trace-tools/analyze_matrix.py','trace-tools/run_patched_trace.py','analysis-tools/extract_trace_summary.py','analysis-tools/review_callbacks.py','analysis-tools/build_findings.py','analysis-tools/README.md','analysis-tools/compare_trace_models.py','analysis-tools/compare_trace_archives.py','analysis-tools/finalize_model_comparison.py','analysis-tools/extract_size_classes.py','analysis-tools/link_sdk_history.py'}
REFERENCE_FILES={'report-tools/reference/CLAUDE.md','report-tools/reference/STYLE_GUIDE.md','report-tools/reference/report.css','report-tools/reference/echarts.min.js','report-tools/reference/assets/template.html'}
def allowed(relative):
 if str(relative)in REFERENCE_FILES | LOCK_FILES | NOTICE_FILES | PATCH_FILES | PLUGIN_NESTED:return True
 parts=relative.parts
 if any(p in BLOCKED for p in parts):return False
 if len(parts)==1:return str(relative)in ROOT_FILES
 if parts[0]not in SOURCE_DIRS or len(parts)!=2:return False
 if relative.name in {'CMakeLists.txt','LICENSE','SOURCE-SHA256SUMS','SOURCE_SHA256SUMS','runtime-requirements.txt'}:return True
 if relative.suffix=='.json':return relative.name in JSON_FILES
 return relative.suffix in SOURCE_SUFFIX

def build(source,output):
 source=source.resolve();output=output.resolve();assert source.is_dir();assert not output.exists(),'output already exists; use fresh bundle path';assert source not in output.parents,'bundle output must stay outside source tree'
 members={}
 for path in sorted(source.rglob('*')):
  relative=path.relative_to(source)
  if not allowed(relative):continue
  assert path.is_file(),f'Allowed name is not a regular file: {relative}'
  assert not path.is_symlink()and source in path.resolve().parents,f'Refuse symlink/escape: {relative}'
  data=path.read_bytes();assert (b'ovyr-'+b'local-test-'+b'key')not in data,f'Legacy lab root key in source: {relative}'
  if relative.suffix=='.json':
   obj=json.loads(data)
   def scan(value):
    if isinstance(value,dict):
     for k,v in value.items():
      if re.search(r'(api_key|password|secret|access_key|private_key|user_key)$',k,re.I)and isinstance(v,str):assert not v or(v.startswith('<')and v.endswith('>')),'Non-placeholder credential JSON field in '+str(relative)
      scan(v)
    elif isinstance(value,list):
     for v in value:scan(v)
   scan(obj)
  members['source/'+str(relative)]=data
 missing=sorted('source/'+p for p in REQUIRED_FILES if 'source/'+p not in members);assert not missing,'Incomplete reproduction source set: '+', '.join(missing)
 config={'cache':{'provider':'dynamic','params':{'library':'<TASK_ROOT>/plugin-build/libopenviking_yuanrong_cache.so','host':'127.0.0.1','port':32731,'namespace':'ovyr_new_unique_run','single_host_exclusive':True,'trace_threshold_us':1,'client_log_dir':'<RUN_ROOT>/sdk-client','audit_path':'<RUN_ROOT>/provider-callbacks.jsonl'}},'storage':{'workspace':'<RUN_ROOT>/data','agfs':{'backend':'local','cachefs':{'backend':'cache'},'queuefs':{'backend':'sqlite','db_path':'<RUN_ROOT>/queue.db'},'pathlock':{'provider':'filesystem'}}},'server':{'host':'127.0.0.1','port':32841,'root_api_key':'<GENERATE_LOCALLY_IN_PRIVATE_FILE>'}}
 members['examples/dynamic-provider.config.example.json']=(json.dumps(config,indent=2)+'\n').encode()
 manifest={'scope':'allowlisted source/manual/generated public configuration only','excludes':'credentials, runtime server configs, raw HTTP/admin requests/responses, raw logs, source clones, toolchains, outputs and bytecode','files':[{'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}for name,data in sorted(members.items())]};members['SOURCE-MANIFEST.json']=(json.dumps(manifest,indent=2)+'\n').encode();members['SHA256SUMS']=''.join(hashlib.sha256(data).hexdigest()+'  '+name+'\n'for name,data in sorted(members.items())).encode();output.parent.mkdir(parents=True,exist_ok=True)
 with output.open('xb')as f,gzip.GzipFile(fileobj=f,mode='wb',mtime=0,filename='')as zipped,tarfile.open(fileobj=zipped,mode='w')as archive:
  for name,data in sorted(members.items()):
   info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644;info.mtime=0;archive.addfile(info,io.BytesIO(data))
 return {'files':len(members),'bytes':output.stat().st_size,'sha256':hashlib.sha256(output.read_bytes()).hexdigest(),'output':str(output)}
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();print(json.dumps(build(a.source_root,a.output),indent=2))

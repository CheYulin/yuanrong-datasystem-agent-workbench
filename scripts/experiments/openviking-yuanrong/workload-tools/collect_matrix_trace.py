#!/usr/bin/env python3
"""Copy quiescent full per-Run logs from a completed matrix, never sample Trace IDs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def digest(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--task-root',type=Path,required=True);p.add_argument('--matrix-status',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();root=a.task_root.resolve();matrix=json.loads(a.matrix_status.read_text());out=a.output.resolve()
 if not str(matrix['status']).startswith('finished_'):raise ValueError('Matrix is not terminal; inspect its live job instead of copying changing logs')
 if out.exists():raise ValueError('Collection output exists; preserve it and use a new exact directory')
 out.mkdir(parents=True);receipt={'matrix_status_sha256':digest(a.matrix_status),'source_head':matrix['source_head'],'runtime_revision':matrix['runtime_revision'],'status':'collecting','runs':[]}
 try:
  for record in matrix['runs']:
   run_id=record['run_id'];src=root/'runs'/run_id;deployment=json.loads((src/'deployment.json').read_text())
   if deployment.get('ready')is True:raise ValueError('Run cluster not yet stopped: '+run_id)
   target=out/run_id;target.mkdir();files=[];missing=[]
   groups=[('client',src/'workload/sdk-client'),('worker',src/'worker-logs'),('coordinator',src/'coordinator-logs')]
   for role,source in groups:
    if not source.exists():missing.append({'role':role,'reason':'cacheoff_expected_no_SDK'if role=='client'and record['mode']=='off'else'missing_collected_directory'});continue
    for item in sorted(source.rglob('*')):
     if item.is_symlink():continue
     if not item.is_file():continue
     name=Path(role)/item.relative_to(source);dest=target/name;dest.parent.mkdir(parents=True,exist_ok=True);before=digest(item);shutil.copy2(item,dest)
     if digest(item)!=before or digest(dest)!=before:raise ValueError('Log changed during copy: '+str(item))
     files.append({'role':role,'path':str(name),'source':str(item),'bytes':dest.stat().st_size,'sha256':before})
   for role,names in [('application',['operations.jsonl','mutation-operations.jsonl','summary.json','mutation-checks.json','run.status.json','verification.json']),('provider',['provider-callbacks.jsonl','cache-acceptance.json','effective-provider-params.json'])]:
    for name in names:
     item=src/'workload'/name
     if item.is_file():
      dest=target/role/name;dest.parent.mkdir(parents=True,exist_ok=True);before=digest(item);shutil.copy2(item,dest);assert digest(dest)==before;files.append({'role':role,'path':str(Path(role)/name),'source':str(item),'bytes':dest.stat().st_size,'sha256':before})
   for name in ['deployment.json','ready.json','worker-config.json','coordinator-config.json']:
    item=src/name
    if item.is_file():
     dest=target/'metadata'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(item,dest);files.append({'role':'metadata','path':str(Path('metadata')/name),'source':str(item),'bytes':dest.stat().st_size,'sha256':digest(dest)})
   for item in sorted((src/'workload').glob('*.ov.conf')):
    dest=target/'metadata'/item.name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(item,dest);files.append({'role':'metadata','path':str(Path('metadata')/item.name),'source':str(item),'bytes':dest.stat().st_size,'sha256':digest(dest)})
   row={'id':run_id,'mode':record['mode'],'workload_status':record['workload_status']['status'],'files':files,'missing':missing,'bytes':sum(x['bytes']for x in files)}
   (target/'collection.json').write_text(json.dumps(row,ensure_ascii=False,indent=2)+'\n');receipt['runs'].append(row)
   if record['mode']=='dynamic'and any(x['reason']=='missing_collected_directory'for x in missing):raise ValueError('Dynamic Run has missing SDK or Worker logs: '+run_id)
  receipt['status']='complete';print(json.dumps({'output':str(out),'runs':len(receipt['runs']),'bytes':sum(x['bytes']for x in receipt['runs'])}));return 0
 except Exception as error:
  receipt.update(status='failed',error=str(error));raise
 finally:(out/'collection.receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':raise SystemExit(main())

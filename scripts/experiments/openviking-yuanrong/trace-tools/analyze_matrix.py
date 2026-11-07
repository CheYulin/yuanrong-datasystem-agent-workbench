#!/usr/bin/env python3
"""Collect stopped matrix logs, then invoke the official full Trace pipeline once."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def save(path,value):
 tmp=path.with_name(path.name+'.incoming');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');tmp.replace(path)
def run(argv,cwd,job,label):
 start=time.monotonic()
 with(job/(label+'.stdout.log')).open('w')as out,(job/(label+'.stderr.log')).open('w')as err:p=subprocess.run(argv,cwd=cwd,stdout=out,stderr=err)
 record={'argv':argv,'exit_code':p.returncode,'wall_seconds':time.monotonic()-start};save(job/(label+'.execution.json'),record)
 if p.returncode:raise RuntimeError(label+' failed; inspect '+str(job/(label+'.stderr.log')))
 return record

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--task-root',type=Path,required=True);p.add_argument('--matrix-status',type=Path,required=True);p.add_argument('--input-root',type=Path,required=True);p.add_argument('--work-dir',type=Path,required=True);p.add_argument('--job-dir',type=Path,required=True);p.add_argument('--resume',action='store_true');a=p.parse_args();root=a.task_root.resolve();matrix=json.loads(a.matrix_status.read_text());job=a.job_dir.resolve();job.mkdir(parents=True,exist_ok=True)
 if not matrix['status'].startswith('finished_'):raise ValueError('matrix is not terminal')
 if(job/'analysis-job.receipt.json').exists()and not a.resume:raise ValueError('Existing job receipt requires explicit --resume after checking terminal process')
 result={'status':'running','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'matrix_status_sha256':hashlib.sha256(a.matrix_status.read_bytes()).hexdigest(),'steps':[]}
 try:
  collection=a.input_root/'collection.receipt.json'
  if collection.exists():
   if not a.resume:raise ValueError('Existing input collection requires explicit --resume')
   collected=json.loads(collection.read_text())
   if collected['status']!='complete':raise ValueError('Prior input collection incomplete; preserve and use a new input root')
   for record in collected['runs']:
    for f in record['files']:
     path=a.input_root/record['id']/f['path'];h=hashlib.sha256(path.read_bytes()).hexdigest()
     if h!=f['sha256']:raise ValueError('Collected bytes changed: '+str(path))
  else:
   result['steps'].append(run([sys.executable,str(root/'tools/workload/collect_matrix_trace.py'),'--task-root',str(root),'--matrix-status',str(a.matrix_status),'--output',str(a.input_root)],root,job,'collect'))
  collected=json.loads(collection.read_text());argv=[sys.executable,str(root/'tools/trace/run_trace_pipeline.py'),'--analyzer-source',str(root/'datasystem'),'--source-head',matrix['runtime_revision'],'--source-base','e01cbd102eed17ea5488dca21f3234d2e29884b7','--work-dir',str(a.work_dir),'--jobs','1']
  for r in collected['runs']:argv+=['--run',r['id']+'='+str(a.input_root/r['id'])]
  if a.resume:argv+=['--resume']
  result['steps'].append(run(argv,root,job,'trace-wrapper'));result['status']='generated_browser_pending';return 0
 except Exception as error:
  result.update(status='failed',error=str(error));return 1
 finally:
  result['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save(job/'analysis-job.receipt.json',result);print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':raise SystemExit(main())

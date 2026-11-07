#!/usr/bin/env python3
"""Run six independent real experiments; preserve strict failures and every process/log."""
import argparse
import datetime
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import time


def save(p,d):
 p.parent.mkdir(parents=True,exist_ok=True);q=p.with_name(p.name+'.incoming');q.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');q.replace(p)
def command(argv,stdout,stderr,env=None):
 t=time.monotonic()
 with stdout.open('w')as o,stderr.open('w')as e:p=subprocess.run(argv,stdout=o,stderr=e,env=env,check=False)
 return {'argv':argv,'exit_code':p.returncode,'wall_seconds':time.monotonic()-t,'stdout':str(stdout),'stderr':str(stderr)}
def show(unit):
 p=subprocess.run(['systemctl','show',unit,'--property=ActiveState,MainPID,InvocationID,ControlGroup,Description,CPUQuotaPerSecUSec,MemoryMax,CPUUsageNSec,MemoryPeak'],capture_output=True,text=True);return dict(x.split('=',1)for x in p.stdout.splitlines()if'='in x)

def main():
 p=argparse.ArgumentParser();p.add_argument('--task-root',type=Path,required=True);p.add_argument('--matrix-id',required=True);p.add_argument('--iterations',type=int,default=100);p.add_argument('--repeats',type=int,default=3);p.add_argument('--coordinator-port',type=int,default=32712);p.add_argument('--worker-port',type=int,default=32732);p.add_argument('--source-head',required=True);p.add_argument('--runtime-revision',required=True);a=p.parse_args();root=a.task_root.resolve();matrix=root/'artifacts'/a.matrix_id
 if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,11}',a.matrix_id):raise ValueError('matrix-id must be 1-12 lowercase letters/digits/hyphens')
 if a.iterations<1 or a.repeats<1:raise ValueError('iterations and repeats must be positive')
 if matrix.exists():raise ValueError('Matrix directory exists; never restart an unknown/live matrix')
 matrix.mkdir(parents=True);py=str(root/'venv/bin/python');tools=root/'tools/workload';life=root/'lifecycle.py';env=dict(os.environ);env.update(LD_LIBRARY_PATH=':'.join([str(root/'datasystem/output/cpp/lib'),str(root/'datasystem/output/datasystem/service/lib'),'/opt/rh/gcc-toolset-15/root/usr/lib64']),PYTHONPATH=':'.join([str(root/'openviking-main'),str(root/'openviking-main/openviking/lib')]),DATASYSTEM_LOG_MONITOR_ENABLE='true',DATASYSTEM_LOG_V='1',DATASYSTEM_PERF_TRACE_LOG='true',DATASYSTEM_MAX_LOG_FILE_NUM='0')
 state={'matrix_id':a.matrix_id,'status':'starting','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_head':a.source_head,'runtime_revision':a.runtime_revision,'client_quota':'800% /16G','worker_quota':'800% /16G','coordinator_quota':'400% /4G','monitor_quota':'100% /1G','concurrency':[1,4,16],'iterations':a.iterations,'repeats':a.repeats,'runs':[],'scope':'single-host fixed-quota trace-enabled experiment; no hardware exclusivity claim','port_policy':'distinct coordinator/worker port per independent run; preflight still refuses listeners','script_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in [tools/'run_matrix.py',tools/'workload.py',tools/'monitor.py',life]},'environment':{k:env[k]for k in ['LD_LIBRARY_PATH','PYTHONPATH','DATASYSTEM_LOG_MONITOR_ENABLE','DATASYSTEM_LOG_V','DATASYSTEM_PERF_TRACE_LOG','DATASYSTEM_MAX_LOG_FILE_NUM']}}
 save(matrix/'matrix.status.json',state)
 prep=command([py,str(tools/'workload.py'),'prepare','--root',str(matrix/'corpus'),'--files','512','--bytes','4096','--groups','16'],matrix/'prepare.stdout.log',matrix/'prepare.stderr.log',env);state['prepare']=prep
 if prep['exit_code']:state['status']='preparation_failed';save(matrix/'matrix.status.json',state);return 1
 any_runtime_failure=False
 for repeat in range(1,a.repeats+1):
  for mode in ['off','dynamic']:
   run_id=f'{a.matrix_id}-{mode}-r{repeat:02d}';run=root/'runs'/run_id;record={'run_id':run_id,'mode':mode,'repeat':repeat,'status':'starting','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()};state['runs'].append(record);save(matrix/'matrix.status.json',state)
   life_cmd=[py,str(life),'start','--task-root',str(root),'--run-id',run_id,'--coordinator-port',str(a.coordinator_port+len(state['runs'])-1),'--worker-port',str(a.worker_port+len(state['runs'])-1)]
   result=command(life_cmd,matrix/(run_id+'-start.stdout.log'),matrix/(run_id+'-start.stderr.log'),env);record['start']=result
   if result['exit_code']:
    record['status']='cluster_start_failed';any_runtime_failure=True;save(matrix/'matrix.status.json',state);continue
   deployment=json.loads((run/'deployment.json').read_text());units=[x['name']for x in deployment['units']];unit='ovyr-'+run_id+'-client';monitor_unit='ovyr-'+run_id+'-monitor';monitor=run/'monitor';monitor.mkdir();stop=monitor/'STOP';params={'library':str(root/'plugin-build/libopenviking_yuanrong_cache.so'),'host':'127.0.0.1','port':int(deployment['worker_address'].rsplit(':',1)[1]),'single_host_exclusive':True,'request_timeout_ms':5000,'connect_timeout_ms':10000,'max_state_bytes':33554432,'trace_threshold_us':1};save(run/'provider-params.json',params)
   record['cluster_ready']=deployment['ready'];record['host_before']=subprocess.run(['ps','-eo','pid,ppid,pcpu,pmem,comm','--sort=-pcpu'],capture_output=True,text=True).stdout
   moncmd=['systemd-run','--unit='+monitor_unit,'--service-type=exec','--description=ovyr-matrix-monitor:'+run_id,'--property=CPUQuota=100%','--property=MemoryMax=1G','/usr/bin/bash','-c','exec "$@"','ovyr-monitor',py,str(tools/'monitor.py'),'--output',str(monitor),'--stop-file',str(stop),'--units',*units,unit]
   record['monitor_start']=command(moncmd,run/'monitor-start.stdout.log',run/'monitor-start.stderr.log',env)
   record['monitor_identity']=show(monitor_unit)
   if record['monitor_start']['exit_code'] or record['monitor_identity'].get('ActiveState')not in {'active','activating'}:
    record['status']='monitor_start_failed';any_runtime_failure=True
    record['stop']=command([py,str(life),'stop','--task-root',str(root),'--run-id',run_id],run/'stop.stdout.log',run/'stop.stderr.log',env)
    save(matrix/'matrix.status.json',state);continue
   workcmd=[py,str(tools/'workload.py'),'run','--api','latest','--mode',mode,'--corpus',str(matrix/'corpus'),'--output',str(run/'workload'),'--run-id',run_id,'--source-head',a.source_head,'--runtime-revision',a.runtime_revision,'--concurrency','1','4','16','--iterations',str(a.iterations)]
   if mode=='dynamic':workcmd+=['--provider-params',str(run/'provider-params.json')]
   argv=['systemd-run','--unit='+unit,'--wait','--service-type=exec','--description=ovyr-matrix-client:'+run_id,'--property=CPUQuota=800%','--property=MemoryMax=16G','--property=TasksMax=4096','/usr/bin/bash','-c','task_stdout=$1; task_stderr=$2; shift 2; exec "$@" >"$task_stdout" 2>"$task_stderr"','ovyr-client',str(run/'client.stdout.log'),str(run/'client.stderr.log'),'/usr/bin/env',*[k+'='+env[k]for k in ['LD_LIBRARY_PATH','PYTHONPATH','DATASYSTEM_LOG_MONITOR_ENABLE','DATASYSTEM_LOG_V','DATASYSTEM_PERF_TRACE_LOG','DATASYSTEM_MAX_LOG_FILE_NUM']],*workcmd]
   record['status']='benchmarking';save(matrix/'matrix.status.json',state)
   try:
    record['client']=command(argv,run/'client-launch.stdout.log',run/'client-launch.stderr.log',env)
    record['client_unit_final']=show(unit)
    record['verify']=command([py,str(tools/'workload.py'),'verify','--output',str(run/'workload')],run/'verify.stdout.log',run/'verify.stderr.log',env)
    status_file=run/'workload/run.status.json';record['workload_status']=json.loads(status_file.read_text())if status_file.exists()else {'status':'missing'}
    record['status']='executed_with_findings'if record['client']['exit_code']or record['verify']['exit_code']else'passed'
    if record['workload_status'].get('error')or not(run/'workload/summary.json').exists():any_runtime_failure=True
   except BaseException as error:
    record['status']='orchestration_failed';record['error']=str(error);any_runtime_failure=True
   finally:
    stop.touch();limit=time.monotonic()+15
    while show(monitor_unit).get('ActiveState')in{'active','activating','deactivating'}and time.monotonic()<limit:time.sleep(.2)
    live_monitor=show(monitor_unit)
    if live_monitor.get('ActiveState')in{'active','activating','deactivating'}:
     initial=record['monitor_identity']
     if live_monitor.get('Description')!='ovyr-matrix-monitor:'+run_id or live_monitor.get('InvocationID')!=initial.get('InvocationID'):
      record['monitor_stop_refused']='ownership/invocation differs';any_runtime_failure=True
     else:
      record['forced_owned_monitor_stop']=command(['systemctl','stop',monitor_unit],run/'monitor-stop.stdout.log',run/'monitor-stop.stderr.log',env)
    record['monitor_unit_final']=show(monitor_unit)
    monitor_receipt=monitor/'monitor.receipt.json'
    telemetry={'receipt_present':monitor_receipt.is_file(),'tools':{}}
    if monitor_receipt.is_file():telemetry['receipt']=json.loads(monitor_receipt.read_text())
    for name in ['pidstat','iostat','dstat']:
     path=monitor/(name+'.stdout.log');telemetry['tools'][name]={'nonempty_stdout':path.is_file()and path.stat().st_size>0,'bytes':path.stat().st_size if path.is_file()else None}
    telemetry['valid']=telemetry['receipt_present']and telemetry.get('receipt',{}).get('stop_file_observed')is True and not telemetry.get('receipt',{}).get('timeout')and telemetry.get('receipt',{}).get('samples',0)>0 and all(x['nonempty_stdout']for x in telemetry['tools'].values())and not any(x.get('already_exited_before_stop',False)for x in telemetry.get('receipt',{}).get('tools',[]))
    record['telemetry']=telemetry
    if not telemetry['valid']:any_runtime_failure=True;record['telemetry_failure']=True
    record['stop']=command([py,str(life),'stop','--task-root',str(root),'--run-id',run_id],run/'stop.stdout.log',run/'stop.stderr.log',env)
    record['host_after']=subprocess.run(['ps','-eo','pid,ppid,pcpu,pmem,comm','--sort=-pcpu'],capture_output=True,text=True).stdout;record['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save(matrix/'matrix.status.json',state)
 state['status']='finished_with_runtime_failures'if any_runtime_failure else'finished_with_observations';state['finished_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();save(matrix/'matrix.status.json',state);print(json.dumps({'matrix':str(matrix),'status':state['status'],'runs':len(state['runs'])}));return int(any_runtime_failure)

if __name__=='__main__':raise SystemExit(main())

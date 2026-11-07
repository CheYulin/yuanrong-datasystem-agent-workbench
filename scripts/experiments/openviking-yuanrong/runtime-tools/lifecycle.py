#!/usr/bin/env python3
"""Own one bounded loopback Coordinator/Worker lab deployment; preserve every run."""
import argparse,hashlib,json,os,re,socket,subprocess,sys,time,uuid
from pathlib import Path

def atomic(path,data):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2));os.replace(tmp,path)
def command(args,check=True):return subprocess.run(args,text=True,capture_output=True,check=check)
def show(unit):
 text=command(['systemctl','show',unit,'--property=ActiveState,SubState,MainPID,InvocationID,ExecMainStatus,Description,ControlGroup,CPUQuotaPerSecUSec,MemoryMax,TasksMax'],False).stdout
 return dict(line.split('=',1)for line in text.splitlines()if '='in line)
def ticks(pid):
 try:return Path(f'/proc/{pid}/stat').read_text().split(') ',1)[1].split()[19]
 except (OSError,IndexError):return None
def tcp(port):
 try:
  with socket.create_connection(('127.0.0.1',port),timeout=.2):return True
 except OSError:return False
def identity(unit):
 value=show(unit);pid=int(value.get('MainPID')or 0);return {**value,'start_ticks':ticks(pid),'observed_wall_ns':time.time_ns()}
def stop_units(state):
 results=[]
 for u in reversed(state['units']):
  current=show(u['name'])
  if current.get('ActiveState')in {'active','activating','deactivating'}:
   if current.get('Description')!=state['owner']:raise RuntimeError('Refuse stop of a different unit owner')
   if u.get('invocation_id')and current.get('InvocationID')!=u['invocation_id']:raise RuntimeError('Refuse stop of reused unit')
   result=command(['systemctl','stop',u['name']],False);results.append({'unit':u['name'],'exit':result.returncode,'stderr':result.stderr})
  else:results.append({'unit':u['name'],'already_terminal':True})
 return results
def assert_loopback_port_available(port):
 with socket.socket()as probe:
  probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
  probe.bind(('127.0.0.1',port))

def start(args,root,run):
 if run.exists():raise RuntimeError('Run directory exists; choose a fresh run-id')
 for port in [args.coordinator_port,args.worker_port]:assert_loopback_port_available(port)
 source=Path(getattr(args,'source_root',None)or root/'datasystem').resolve();service=source/'output/datasystem/service';sdk=source/'output/cpp/lib';bins={'coordinator':service/'datasystem_coordinator','worker':service/'datasystem_worker'}
 for binary in bins.values():assert binary.is_file(),binary
 run.mkdir(parents=True,exist_ok=False);uds=root/'u'/hashlib.sha256(str(run).encode()).hexdigest()[:12];uds.mkdir(parents=True,exist_ok=False)
 for name in ['coordinator-logs','coordinator-state','worker-logs','worker-state']:(run/name).mkdir()
 owner='ovyr-lab:'+args.run_id+':'+uuid.uuid4().hex;state={'schema_version':1,'run_id':args.run_id,'owner':owner,'created_wall_ns':time.time_ns(),'run_root':str(run),'uds':str(uds),'coordinator_address':f'127.0.0.1:{args.coordinator_port}','worker_address':f'127.0.0.1:{args.worker_port}','namespace':args.namespace or 'ovyr_'+args.run_id.replace('-','_'),'source_sha':command(['git','-C',str(source),'rev-parse','HEAD']).stdout.strip(),'units':[],'ready':False}
 atomic(run/'deployment.json',state)
 common={'log_monitor':'true','v':'1','minloglevel':'0','enable_perf_trace_log':'true','request_sample_rate':'1','access_sample_rate':'1','diagnostic_sample_rate':'1','slow_log_process_slower_than':'1','slow_log_rpc_slower_than':'1','client_slow_log_process_slower_than':'1','client_slow_log_rpc_slower_than':'1','enable_urma':'false','enable_rdma':'false','brpc_server_num_threads':'4','brpc_max_concurrency':'1024','max_log_file_num':'0'}
 flags={'coordinator':{**common,'coordinator_address':state['coordinator_address'],'coordinator_raft_initial_peers':'','coordinator_raft_data_dir':str(run/'coordinator-state'),'log_dir':str(run/'coordinator-logs')},'worker':{**common,'worker_address':state['worker_address'],'coordinator_address':state['coordinator_address'],'etcd_address':'','cluster_name':'ovyr_'+args.run_id.replace('-','_'),'shared_memory_size_mb':'1024','rocksdb_store_dir':str(run/'worker-state'),'rocksdb_write_mode':'none','l2_cache_type':'none','spill_directory':'','spill_size_limit':'0','log_dir':str(run/'worker-logs'),'health_check_path':str(run/'worker-healthy'),'unix_domain_socket_dir':str(uds),'ipc_through_shared_memory':'true'}}
 ld=':'.join([str(service/'lib'),str(sdk),'/opt/rh/gcc-toolset-15/root/usr/lib64'])
 try:
  for role in ['coordinator','worker']:
   unit='ovyr-'+args.run_id+('-c'if role=='coordinator'else '-w');assert show(unit).get('ActiveState')not in {'active','activating','deactivating'},'Unit already live'
   record={'name':unit,'role':role,'binary':str(bins[role]),'binary_sha256':hashlib.sha256(bins[role].read_bytes()).hexdigest(),'flags':flags[role],'ld_library_path':ld}
   state['units'].append(record);atomic(run/'deployment.json',state);atomic(run/(role+'-config.json'),flags[role]);cpu='400%'if role=='coordinator'else '800%';mem='4G'if role=='coordinator'else '16G'
   argv=['systemd-run','--unit='+unit,'--service-type=exec','--description='+owner,'--property=CPUQuota='+cpu,'--property=MemoryMax='+mem,'--property=TasksMax=4096','--property=TimeoutStopSec=15','--property=WorkingDirectory='+str(run),'/usr/bin/bash','-c','exec "$@"','ovyr-exec','/usr/bin/env','LD_LIBRARY_PATH='+ld,str(bins[role]),*[f'--{k}={v}'for k,v in flags[role].items()]]
   record['argv']=argv;atomic(run/'deployment.json',state);launch=command(argv,False);record['launch_returncode']=launch.returncode;record['launch_stdout']=launch.stdout;record['launch_stderr']=launch.stderr;record['identity']=identity(unit);record['invocation_id']=record['identity'].get('InvocationID');atomic(run/'deployment.json',state)
   if launch.returncode:raise RuntimeError('Service launch failed: '+role+': '+launch.stderr)
   until=time.monotonic()+args.ready_timeout
   while time.monotonic()<until:
    live=identity(unit)
    if live.get('ActiveState')not in {'active','activating'}:raise RuntimeError('Service exited before ready: '+role+': '+str(live))
    port=args.coordinator_port if role=='coordinator'else args.worker_port
    if tcp(port)and(role=='coordinator'or(run/'worker-healthy').is_file()):break
    time.sleep(.1)
   else:raise TimeoutError('Service readiness timed out: '+role)
   record['ready_identity']=live;record['readiness']='TCP and active unit'if role=='coordinator'else'TCP and product health_check_path';atomic(run/'deployment.json',state)
  state['ready']=True;state['ready_wall_ns']=time.time_ns();atomic(run/'deployment.json',state);atomic(run/'ready.json',{'ready':True,'checks':[u['readiness']for u in state['units']],'wall_ns':time.time_ns()});return state
 except BaseException as exc:
  state['startup_error']=str(exc)
  for u in state['units']:
   (run/(u['role']+'-journal.txt')).write_text(command(['journalctl','-u',u['name'],'--no-pager','-n','250'],False).stdout)
  state['cleanup']=stop_units(state);atomic(run/'deployment.json',state);raise

def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['start','status','stop']);p.add_argument('--task-root',default='/home/worktrees/ov-yuanrong-20261106');p.add_argument('--run-id',required=True);p.add_argument('--namespace');p.add_argument('--source-root',help='Explicit SDK/source tree; default is task-root/datasystem');p.add_argument('--coordinator-port',type=int,default=32711);p.add_argument('--worker-port',type=int,default=32731);p.add_argument('--ready-timeout',type=float,default=60);a=p.parse_args();assert re.fullmatch('[a-z0-9][a-z0-9-]{0,35}',a.run_id);assert 1024<a.worker_port<65536 and 1024<a.coordinator_port<65536 and a.worker_port!=a.coordinator_port;root=Path(a.task_root).resolve();run=root/'runs'/a.run_id
 if a.action=='start':value=start(a,root,run)
 else:
  value=json.loads((run/'deployment.json').read_text());assert value['run_id']==a.run_id and value['run_root']==str(run)
  if a.action=='stop':value['stop_results']=stop_units(value);value['ready']=False;value['stopped_wall_ns']=time.time_ns();atomic(run/'deployment.json',value)
  else:value['observed_units']={u['name']:identity(u['name'])for u in value['units']};value['tcp_worker']=tcp(int(value['worker_address'].rsplit(':',1)[1]));value['product_health_file']=(run/'worker-healthy').is_file()
 print(json.dumps(value,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

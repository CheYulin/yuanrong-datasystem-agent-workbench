#!/usr/bin/env python3
"""Launch real installed OpenViking with a models-only deterministic fixture."""
import argparse,hashlib,json,os,secrets,socket,subprocess,time,urllib.request,uuid
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--task-root',default='/home/worktrees/ov-yuanrong-20261106');p.add_argument('--run-id',default='http-main-001');p.add_argument('--port',type=int,default=32841);p.add_argument('--fixture-port',type=int,default=32842);p.add_argument('action',choices=['start','status','stop']);a=p.parse_args();root=Path(a.task_root).resolve();run=root/'http-e2e'/a.run_id;script=root/'http-tools/model_fixture.py';venv=root/'ov-runtime-venv';assert a.run_id.replace('-','').isalnum()and len(a.run_id)<=32

def atomic(path,v):
 tmp=path.with_suffix('.tmp');tmp.touch(mode=0o600,exist_ok=False);tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2));os.replace(tmp,path)
def cmd(argv):return subprocess.run(argv,text=True,capture_output=True)
def show(name):return dict(x.split('=',1)for x in cmd(['systemctl','show',name,'--property=ActiveState,MainPID,InvocationID,Description,ControlGroup,CPUQuotaPerSecUSec,MemoryMax']).stdout.splitlines()if '='in x)
def stop(state):
 for unit in reversed(state['units']):
  v=show(unit['name'])
  if v.get('ActiveState')in{'active','activating','deactivating'}:
   assert v.get('Description')==state['owner']
   assert not unit.get('invocation_id')or unit['invocation_id']==v.get('InvocationID')
   r=cmd(['systemctl','stop',unit['name']]);assert r.returncode==0,r.stderr
if a.action!='start':
 state=json.loads((run/'deployment.json').read_text());assert state['run_id']==a.run_id
 if a.action=='stop':stop(state);state['ready']=False;state['stopped_wall_ns']=time.time_ns();atomic(run/'deployment.json',state)
 else:state['observed_units']={u['name']:show(u['name'])for u in state['units']}
 print(json.dumps(state,indent=2));raise SystemExit
assert not run.exists(),'Choose a fresh HTTP run directory'
for port in[a.port,a.fixture_port]:
 with socket.socket()as s:s.bind(('127.0.0.1',port))
run.mkdir(parents=True);(run/'client-logs').mkdir();(run/'credentials').mkdir(mode=0o700);root_key=secrets.token_urlsafe(32);fd=os.open(run/'credentials/root.key',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,root_key.encode());os.close(fd);owner='ovyr-http:'+a.run_id+':'+uuid.uuid4().hex;namespace='ovyr_'+a.run_id.replace('-','_');fixture_url=f'http://127.0.0.1:{a.fixture_port}/v1'
config={'service_name':'ovyr_http_lab','server':{'host':'127.0.0.1','port':a.port,'workers':1,'executor_threads':8,'root_api_key':root_key,'observability':{'metrics':{'enabled':True,'exporters':{'prometheus':{'enabled':True},'otel':{'enabled':False}}},'traces':{'enabled':False},'logs':{'enabled':False}}},'storage':{'workspace':str(run/'data'),'vectordb':{'backend':'local'},'agfs':{'backend':'local','cachefs':{'backend':'cache'},'queuefs':{'backend':'sqlite','db_path':str(run/'queue.db')},'pathlock':{'provider':'filesystem'}}},'cache':{'provider':'dynamic','params':{'library':str(root/'plugin-build/libopenviking_yuanrong_cache.so'),'host':'127.0.0.1','port':32731,'namespace':namespace,'single_host_exclusive':True,'request_timeout_ms':5000,'connect_timeout_ms':10000,'trace_threshold_us':1,'client_log_dir':str(run/'client-logs'),'client_log_name':'ovyrhttp','audit_path':str(run/'provider-audit.jsonl'),'max_state_bytes':33554432}},'embedding':{'dense':{'provider':'openai','model':'text-embedding-3-small','api_key':'LAB_FIXTURE_NOT_REAL_KEY','api_base':fixture_url,'dimension':32,'input':'text','encoding_format':'float'},'text_source':'content_only'},'vlm':{'provider':'openai','model':'gpt-4o-mini','api_key':'LAB_FIXTURE_NOT_REAL_KEY','api_base':fixture_url,'temperature':0,'max_retries':0},'queue_workers':{'external_parse':{'max_concurrent':2},'add_resource':{'max_concurrent':2,'file_vectorization_concurrency':2},'session_commit':{'max_concurrent':2},'external_task':{'max_concurrent':2}}}
atomic(run/'ov.conf',config);os.chmod(run/'ov.conf',0o600)
state={'run_id':a.run_id,'owner':owner,'run_root':str(run),'base_url':f'http://127.0.0.1:{a.port}','model_fixture_url':fixture_url,'model_mode':'deterministic_fixture','source_sha':'b8e88959f3ab437b4d08514eceaa7221cca470dc','plugin_sha256':hashlib.sha256((root/'plugin-build/libopenviking_yuanrong_cache.so').read_bytes()).hexdigest(),'namespace':namespace,'units':[],'ready':False,'created_wall_ns':time.time_ns()};atomic(run/'deployment.json',state)
ld=':'.join([str(root/'datasystem/output/cpp/lib'),str(root/'datasystem/output/datasystem/service/lib'),'/opt/rh/gcc-toolset-15/root/usr/lib64']);env={'LD_LIBRARY_PATH':ld,'PYTHONUNBUFFERED':'1','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost','OMP_NUM_THREADS':'2','OPENBLAS_NUM_THREADS':'2','LITELLM_LOCAL_MODEL_COST_MAP':'True','DO_NOT_TRACK':'1','DATASYSTEM_LOG_V':'1','DATASYSTEM_LOG_MONITOR_ENABLE':'true','DATASYSTEM_PERF_TRACE_LOG':'true','DATASYSTEM_MAX_LOG_FILE_NUM':'0'}
try:
 for role,argv in [('fixture',[str(venv/'bin/python'),str(script),'--port',str(a.fixture_port),'--audit',str(run/'model-fixture-audit.jsonl')]),('server',[str(venv/'bin/openviking-server'),'--config',str(run/'ov.conf'),'--host','127.0.0.1','--port',str(a.port)])]:
  unit='ovyr-'+a.run_id+('-m'if role=='fixture'else'-s');assert show(unit).get('ActiveState')not in{'active','activating','deactivating'};u={'name':unit,'role':role,'argv':argv};state['units'].append(u);atomic(run/'deployment.json',state)
  launch=['systemd-run','--unit='+unit,'--service-type=exec','--description='+owner,'--property=CPUQuota='+('200%'if role=='fixture'else'800%'),'--property=MemoryMax='+('1G'if role=='fixture'else'8G'),'--property=TasksMax=4096','--property=TimeoutStopSec=30','--property=SuccessExitStatus=143','--property=WorkingDirectory='+str(run),'/usr/bin/bash','-c','exec "$@"','ovyr-http-exec','/usr/bin/env',*[k+'='+v for k,v in env.items()],*argv];u['launch_argv']=launch;r=cmd(launch);u['launch_stdout']=r.stdout;u['launch_stderr']=r.stderr;u['identity']=show(unit);u['invocation_id']=u['identity'].get('InvocationID');atomic(run/'deployment.json',state);assert r.returncode==0,r.stderr
  url=f'http://127.0.0.1:{a.fixture_port}'if role=='fixture'else state['base_url']+'/ready';deadline=time.monotonic()+240
  while time.monotonic()<deadline:
   status=show(unit)
   if status.get('ActiveState')not in{'active','activating'}:raise RuntimeError('HTTP component exited: '+role+': '+str(status))
   try:
    with urllib.request.urlopen(url,timeout=2)as response:ready=response.status==200;data=response.read().decode()
    if ready:u['ready_identity']=status;u['ready_response']=data;atomic(run/'deployment.json',state);break
   except Exception:pass
   time.sleep(.5)
  else:raise TimeoutError('HTTP readiness timeout: '+role)
 state['ready']=True;state['ready_wall_ns']=time.time_ns();atomic(run/'deployment.json',state);print(json.dumps({'ready':True,'run_root':str(run),'base_url':state['base_url'],'namespace':namespace}))
except BaseException as error:
 state['error']=str(error)
 for u in state['units']:(run/(u['role']+'-journal.txt')).write_text(cmd(['journalctl','-u',u['name'],'--no-pager','-n','500']).stdout)
 stop(state);atomic(run/'deployment.json',state);raise

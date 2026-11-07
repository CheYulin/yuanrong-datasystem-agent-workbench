#!/usr/bin/env python3
"""Own one isolated RESP benchmark service per fresh Run. No global process or database commands."""
from __future__ import annotations
import argparse,datetime,hashlib,json,os,re,secrets,socket,subprocess,time
from pathlib import Path

PORTS={'redis':33851,'valkey':33852,'dragonfly':33853}
BINARY_NAMES={'redis':'redis-server','valkey':'valkey-server','dragonfly':'dragonfly'}
CPU_LIST='0,2,4,6,8,10,12,14'
MEMORY_CAP=4294967296
RUNTIME_BASE=Path('/dev/shm/ovsf-20261107-runtime')
READINESS_SECONDS=40
class BackendMismatch(RuntimeError):pass
UNIT_PROPERTIES=['Id','LoadState','ActiveState','SubState','InvocationID','Description','MainPID','ControlGroup','AllowedCPUs','CPUQuotaPerSecUSec','MemoryMax','ExecMainCode','ExecMainStatus']

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(path):
 digest=hashlib.sha256()
 with path.open('rb')as stream:
  for block in iter(lambda:stream.read(1048576),b''):digest.update(block)
 return digest.hexdigest()
def atomic_json(path,value):
 import tempfile
 path.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(dir=path.parent,prefix='.'+path.name+'.');temporary=Path(name);owned=os.fstat(fd);installed=False
 try:
  with os.fdopen(fd,'w')as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno());os.fchmod(stream.fileno(),0o644)
  os.replace(temporary,path);installed=True
 finally:
  if not installed:
   try:current=temporary.lstat()
   except FileNotFoundError:pass
   else:
    if(current.st_dev,current.st_ino)==(owned.st_dev,owned.st_ino):temporary.unlink()
def command(argv,timeout=30):
 return subprocess.run(argv,capture_output=True,text=True,timeout=timeout)
def system_properties(unit):
 result=command(['systemctl','show',unit,'--no-pager',*[f'--property={key}'for key in UNIT_PROPERTIES]])
 values=dict(line.split('=',1)for line in result.stdout.splitlines()if'='in line)
 if result.returncode and values.get('LoadState')!='not-found':raise RuntimeError('systemctl show failed: '+result.stderr.strip())
 return values
def ensure_plain(path):
 path=path.absolute();current=Path(path.anchor)
 for part in path.parts[1:]:
  current/=part
  if current.is_symlink():raise RuntimeError('Symlink path component refused: '+str(current))
 return path
def process_start(pid):
 try:return(Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[19]
 except(FileNotFoundError,ProcessLookupError):return None

def owned_listener(pid,port):
 directory=Path('/proc')/str(pid);inodes=set()
 for fd in(directory/'fd').iterdir():
  try:target=os.readlink(fd)
  except FileNotFoundError:continue
  found=re.fullmatch(r'socket:\[(\d+)\]',target)
  if found:inodes.add(found[1])
 matches=[]
 for name in ['tcp','tcp6']:
  for line in(directory/'net'/name).read_text().splitlines()[1:]:
   fields=line.split();address,hex_port=fields[1].split(':')
   if fields[3]=='0A'and int(hex_port,16)==port and fields[9]in inodes:matches.append({'family':name,'address':address,'inode':fields[9]})
 return {'owned_loopback_only':bool(matches)and all(x['family']=='tcp'and x['address']=='0100007F'for x in matches),'listeners':matches}

class Resp:
 def __init__(self,port):
  self.socket=socket.create_connection(('127.0.0.1',port),timeout=2);self.socket.settimeout(2);self.file=self.socket.makefile('rb')
 def close(self):self.file.close();self.socket.close()
 def reply(self,depth=0):
  if depth>16:raise RuntimeError('RESP nesting exceeds diagnostic bound')
  line=self.file.readline(1048576)
  if not line.endswith(b'\r\n'):raise RuntimeError('Invalid RESP line')
  kind,payload=line[:1],line[1:-2]
  if kind==b'+':return payload.decode('utf-8',errors='replace')
  if kind==b'-':return {'resp_error':payload.decode('utf-8',errors='replace')}
  if kind==b':':return int(payload)
  if kind==b'$':
   length=int(payload)
   if length==-1:return None
   if length<0 or length>16*1024*1024:raise RuntimeError('RESP bulk exceeds diagnostic bound')
   data=self.file.read(length+2)
   if len(data)!=length+2 or not data.endswith(b'\r\n'):raise RuntimeError('Truncated RESP bulk')
   return data[:-2].decode('utf-8',errors='replace')
  if kind==b'*':
   length=int(payload)
   if length==-1:return None
   if length<0 or length>1024:raise RuntimeError('RESP array exceeds diagnostic bound')
   return[self.reply(depth+1)for _ in range(length)]
  raise RuntimeError('Unsupported RESP diagnostic reply')
 def execute(self,*args):
  allowed={'PING','INFO','CONFIG'}
  if not args or args[0]not in allowed or(args[0]=='CONFIG'and(len(args)!=3 or args[1]!='GET')):raise RuntimeError('Only diagnostic commands are allowed')
  values=[str(value).encode()for value in args];data=b'*'+str(len(values)).encode()+b'\r\n'+b''.join(b'$'+str(len(value)).encode()+b'\r\n'+value+b'\r\n'for value in values);self.socket.sendall(data);return self.reply()

def info_fields(text):
 if not isinstance(text,str):return text
 return dict(line.split(':',1)for line in text.splitlines()if line and not line.startswith('#')and':'in line)
def diagnostics(backend,port):
 client=Resp(port)
 try:
  result={'ping':client.execute('PING'),'info':{},'config_get':{}}
  for section in ['server','memory','persistence','stats','clients','keyspace']:result['info'][section]=info_fields(client.execute('INFO',section))
  keys=['bind','port','maxmemory','maxmemory-policy','io-threads','io-threads-do-reads','save','appendonly','dir','dbfilename','protected-mode']if backend!='dragonfly'else['bind','port','maxmemory','cache_mode','proactor_threads','num_shards','proactor_affinity_mode','force_epoll','epoll_file_threads','aof','dbfilename','snapshot_cron','dir']
  for key in keys:
   value=client.execute('CONFIG','GET',key);result['config_get'][key]={'reply':value,'observed':isinstance(value,list)and len(value)>0,'note':'Unsupported/empty remains unavailable, not a default assertion.'if not value or isinstance(value,dict)else None}
  return result
 finally:client.close()

def argv_for(backend,binary,runtime,io_backend='uring'):
 port=PORTS[backend]
 if backend in{'redis','valkey'}:
  return[str(binary),'--bind','127.0.0.1','--port',str(port),'--daemonize','no','--protected-mode','yes','--dir',str(runtime),'--save','','--appendonly','no','--maxmemory',str(MEMORY_CAP),'--maxmemory-policy','noeviction','--io-threads','8','--logfile','']
 return[str(binary),'--bind=127.0.0.1',f'--port={port}','--proactor_threads=8','--num_shards=8','--proactor_affinity_mode=off',f'--maxmemory={MEMORY_CAP}','--cache_mode=false','--aof=false','--dbfilename=','--snapshot_cron=',f'--dir={runtime}','--force_epoll='+('true'if io_backend=='epoll'else'false'),'--epoll_file_threads=1','--logtostderr=true']

def validate_owner(owner,properties):
 if properties.get('LoadState')=='not-found':return False
 for key,value in [('Id',owner['unit']),('Description',owner['description']),('InvocationID',owner['invocation_id']),('ControlGroup',owner['control_group'])]:
  if properties.get(key)!=value:raise RuntimeError('Ownership mismatch '+key+'; refusing service action')
 pid=int(properties.get('MainPID')or 0)
 if pid:
  if pid!=owner['main_pid']or process_start(pid)!=owner['process_start_ticks']:raise RuntimeError('MainPID/start-time mismatch; refusing service action')
 return True

def journal(unit,path):
 result=command(['journalctl','-u',unit,'--no-pager','-n','500','-o','short-iso']);path.write_text(result.stdout+result.stderr)

def stop_owned(owner,receipt_dir):
 properties=system_properties(owner['unit']);loaded=validate_owner(owner,properties)
 if not loaded:
  alive=process_start(owner['main_pid'])==owner['process_start_ticks'];result={'status':'owned_process_orphaned'if alive else'already_inactive','at':now(),'unit':owner['unit'],'process_still_present':alive,'stop_sent':False}
  atomic_json(receipt_dir/'stop.json',result)
  if alive:raise RuntimeError('Recorded process remains but unit is absent; no unguarded PID kill was sent')
  return result
 result=command(['systemctl','stop',owner['unit']],timeout=35)
 if result.returncode:raise RuntimeError('Owned unit stop failed: '+result.stderr.strip())
 after=system_properties(owner['unit'])
 if after.get('LoadState')!='not-found':
  validate_owner(owner,after)
  if after.get('ActiveState')not in{'inactive','failed'}or int(after.get('MainPID')or 0):raise RuntimeError('Owned unit not terminal after stop')
 if process_start(owner['main_pid'])==owner['process_start_ticks']:raise RuntimeError('Recorded process remains after unit stop')
 journal(owner['unit'],receipt_dir/'journal.stop.log');record={'status':'stopped','at':now(),'unit':owner['unit'],'invocation_id':owner['invocation_id'],'before':properties,'after':after,'stop_sent':True};atomic_json(receipt_dir/'stop.json',record);return record

def start(args,root,receipt_dir):
 backend=args.backend;io_backend=(args.io_backend or'uring')if backend=='dragonfly'else None;unit='ovsf-resp-'+args.run_id+'.service';runtime=ensure_plain(RUNTIME_BASE/args.run_id/'resp');binary=ensure_plain(root/'bin'/BINARY_NAMES[backend])
 if not binary.is_file()or not os.access(binary,os.X_OK):raise RuntimeError('Executable missing: '+str(binary))
 if receipt_dir.exists()or runtime.parent.exists():raise RuntimeError('Run receipts/runtime already exist; choose a fresh run id')
 if system_properties(unit).get('LoadState')!='not-found':raise RuntimeError('Refuse an existing systemd unit')
 with socket.socket()as probe:probe.bind(('127.0.0.1',PORTS[backend]))
 receipt_dir.mkdir(parents=True,exist_ok=False);runtime.mkdir(parents=True,exist_ok=False);description='ovsf-resp-owner='+secrets.token_hex(16)+' run='+args.run_id+' backend='+backend
 server_argv=argv_for(backend,binary,runtime,io_backend);version=command([str(binary),'--version'],timeout=10)
 initial={'schema_version':1,'at':now(),'run_id':args.run_id,'backend':backend,'unit':unit,'description':description,'port':PORTS[backend],'runtime':str(runtime),'binary':str(binary),'binary_sha256':sha(binary),'binary_version':{'exit_code':version.returncode,'stdout':version.stdout,'stderr':version.stderr},'argv':server_argv,'io_backend_requested':io_backend,'resource_request':{'AllowedCPUs':CPU_LIST,'CPUQuota':'800%','MemoryMax':'16G','database_maxmemory_bytes':MEMORY_CAP},'io_threads_note':'Redis8/Valkey9 read and write IO are enabled by io-threads=8; io-threads-do-reads is deprecated/ignored and is not presented as an effective switch.','scope':'One owned service only; no preload, benchmark, FLUSH, CONFIG SET, SHUTDOWN or global process signals.'};atomic_json(receipt_dir/'start.request.json',initial)
 launch=['systemd-run','--unit='+unit,'--description='+description,'--property=Type=exec','--property=AllowedCPUs='+CPU_LIST,'--property=CPUQuota=800%','--property=MemoryMax=16G','--property=KillMode=control-group','--property=TimeoutStopSec=20s','--','/usr/bin/bash','-c','ovsf_stdout=$1; ovsf_stderr=$2; shift 2; exec "$@" >>"$ovsf_stdout" 2>>"$ovsf_stderr"','ovsf-exec',str(receipt_dir/'server.stdout.log'),str(receipt_dir/'server.stderr.log'),*server_argv]
 result=command(launch);(receipt_dir/'systemd-run.stdout.log').write_text(result.stdout);(receipt_dir/'systemd-run.stderr.log').write_text(result.stderr)
 if result.returncode:raise RuntimeError('systemd-run failed; receipt preserved: '+result.stderr.strip())
 properties=system_properties(unit)
 if properties.get('Description')!=description or not re.fullmatch('[0-9a-fA-F]{32}',properties.get('InvocationID',''))or int(properties.get('MainPID')or 0)<=0:raise RuntimeError('Could not establish exact invocation ownership; no blind cleanup sent')
 start_ticks=process_start(int(properties['MainPID']));assert start_ticks is not None,'Process exited before ownership could be recorded'
 owner={'schema_version':1,'run_id':args.run_id,'backend':backend,'unit':unit,'description':description,'invocation_id':properties['InvocationID'],'control_group':properties['ControlGroup'],'main_pid':int(properties['MainPID']),'process_start_ticks':start_ticks,'port':PORTS[backend],'runtime':str(runtime),'binary_sha256':initial['binary_sha256'],'io_backend_requested':io_backend};atomic_json(receipt_dir/'owner.json',owner)
 deadline=time.monotonic()+READINESS_SECONDS;last_error=None
 try:
  while time.monotonic()<deadline:
   properties=system_properties(unit);validate_owner(owner,properties)
   if properties.get('ActiveState')in{'inactive','failed'}:raise RuntimeError('Owned server exited before readiness')
   try:
    listener=owned_listener(owner['main_pid'],owner['port'])
    if not listener['owned_loopback_only']:raise RuntimeError('Owned PID has no verified loopback-only listening socket')
    observed=diagnostics(backend,owner['port'])
    if observed['ping']!='PONG':raise RuntimeError('PING not PONG')
    if backend=='dragonfly':
     actual=observed['info']['server'].get('multiplexing_api');expected='iouring'if io_backend=='uring'else'epoll'
     if actual!=expected:
      atomic_json(receipt_dir/'io-backend-mismatch.json',{'at':now(),'requested':io_backend,'expected_info_value':expected,'actual_info_value':actual,'diagnostics':observed})
      raise BackendMismatch('Requested Dragonfly '+str(io_backend)+' but INFO multiplexing_api='+str(actual)+'; refusing silent fallback')
    ready={'status':'ready','at':now(),'owner':owner,'systemd':properties,'listener':listener,'diagnostics':observed};atomic_json(receipt_dir/'ready.json',ready);atomic_json(receipt_dir/'status.latest.json',ready);journal(unit,receipt_dir/'journal.start.log');return ready
   except BackendMismatch:raise
   except(OSError,RuntimeError,ValueError)as error:last_error=str(error);time.sleep(.2)
  raise RuntimeError('Readiness timed out: '+str(last_error))
 except BaseException as error:
  atomic_json(receipt_dir/'start.failure.json',{'at':now(),'error':str(error),'owner':owner})
  try:stop_owned(owner,receipt_dir)
  except Exception as cleanup:atomic_json(receipt_dir/'cleanup.failure.json',{'at':now(),'error':str(cleanup)})
  raise

def status(root,receipt_dir):
 owner=json.loads((receipt_dir/'owner.json').read_text());properties=system_properties(owner['unit']);loaded=validate_owner(owner,properties);result={'status':properties.get('ActiveState','not-found'),'at':now(),'owner':owner,'systemd':properties}
 if loaded and properties.get('ActiveState')=='active':
  result['listener']=owned_listener(owner['main_pid'],owner['port']);result['diagnostics']=diagnostics(owner['backend'],owner['port'])
  if not result['listener']['owned_loopback_only']:raise RuntimeError('Owned listener verification failed')
 atomic_json(receipt_dir/'status.latest.json',result);return result

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);sub=p.add_subparsers(dest='action',required=True)
 for action in ['start','status','stop']:
  s=sub.add_parser(action);s.add_argument('--run-id',required=True)
  if action=='start':
   s.add_argument('--backend',choices=PORTS,required=True);s.add_argument('--io-backend',choices=['uring','epoll'],default=None,help='Dragonfly only; defaults to uring and requires observed INFO multiplexing_api=iouring')
 args=p.parse_args()
 if args.action=='start'and args.backend!='dragonfly'and args.io_backend is not None:p.error('--io-backend applies only to Dragonfly')
 if not re.fullmatch('[a-z0-9][a-z0-9-]{0,54}',args.run_id):p.error('run-id must be short lowercase ASCII letters/digits/hyphens')
 root=ensure_plain(args.root.absolute());receipt_dir=ensure_plain(root/'runs'/args.run_id)
 if args.action=='start':result=start(args,root,receipt_dir)
 elif args.action=='status':result=status(root,receipt_dir)
 else:result=stop_owned(json.loads((receipt_dir/'owner.json').read_text()),receipt_dir)
 print(json.dumps({'status':result['status'],'action':args.action,'run_id':args.run_id,'unit':result.get('unit',result.get('owner',{}).get('unit')),'receipt_dir':str(receipt_dir)},ensure_ascii=False))
if __name__=='__main__':main()

#!/usr/bin/env python3
"""Two real historical bindings, one local backend/namespace; all content changes use RAGFS."""
from pathlib import Path
import argparse,datetime,hashlib,importlib,json,os,time,uuid
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--run-id',default='reference-f1-001');p.add_argument('--port',type=int,default=32733);a=p.parse_args();root=a.root.resolve();out=root/'runs'/a.run_id;out.mkdir(parents=True,exist_ok=False);data=out/'data';data.mkdir();(out/'client-logs').mkdir();os.environ['DATASYSTEM_CLIENT_LOG_DIR']=str(out/'client-logs');native=importlib.import_module('ragfs_python');module=Path(native.__file__).resolve();namespace='ovyr_f1_'+uuid.uuid4().hex;source=root/'openviking-reference/crates/ragfs/src/cache/wrapper.rs';result={'stage':'historical-cross-instance-generation','status':'running','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_sha':'ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292','wrapper_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'binding_sha256':hashlib.sha256(module.read_bytes()).hexdigest(),'namespace':namespace,'worker_port':a.port,'topology':'two bindings; same local_dir; same /lab mount; same explicit cache.namespace; one writer','external_content_mutation':False};(out/'status.json').write_text(json.dumps(result,indent=2))
config={'cache':{'enabled':True,'provider':'yuanrong','namespace':namespace,'max_file_size_bytes':1048576,'traversal_mode':'cached_traversal','yuanrong':{'host':'127.0.0.1','port':a.port,'connect_timeout_ms':10000,'request_timeout_ms':5000,'sdk_concurrency':2}}}
start=time.monotonic();writer=reader=None
try:
 writer=native.RAGFSBindingClient(config=config);reader=native.RAGFSBindingClient(config=config)
 for client in[writer,reader]:client.mount('localfs','/lab',{'local_dir':str(data)})
 writer.mkdir('/lab/tree');writer.write('/lab/tree/leaf.txt',b'old-v1')
 initial=bytes(reader.read('/lab/tree/leaf.txt'));assert initial==b'old-v1';result['initial_read_hex']=initial.hex();result['reader_stats_before']=reader.get_stats()
 writer.rm('/lab/tree',recursive=True);result['backend_file_absent']=not(data/'tree/leaf.txt').exists();result['backend_dir_absent']=not(data/'tree').exists();assert result['backend_file_absent']and result['backend_dir_absent']
 try:
  after=bytes(reader.read('/lab/tree/leaf.txt'));result['read_after_delete']={'returned_hex':after.hex(),'returned_length':len(after),'expected':'NotFound','strict_validation':'failed'};result['reproduction_status']='reproduced'if after==b'old-v1'else'unexpected_readable_value';result['status']='reproduced'if after==b'old-v1'else'failed';result['strict_validation_status']='failed'
 except Exception as error:
  desc=(type(error).__name__+' '+str(error)).lower();result['read_after_delete']={'error_type':type(error).__name__,'error':str(error),'expected':'NotFound','strict_validation':'passed'if any(s in desc for s in['notfound','not found','no such'])else'failed'};result['status']='not_reproduced'if result['read_after_delete']['strict_validation']=='passed'else'failed';result['reproduction_status']=result['status'];result['strict_validation_status']=result['read_after_delete']['strict_validation']
 result['reader_stats_after']=reader.get_stats();result['writer_stats_after']=writer.get_stats()
except BaseException as error:result.update(status='failed',error_type=type(error).__name__,error=str(error));raise
finally:
 result.update(elapsed_seconds=time.monotonic()-start,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());(out/'status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:result.get(k)for k in['status','strict_validation_status','reproduction_status','backend_file_absent','read_after_delete','elapsed_seconds']},ensure_ascii=False))

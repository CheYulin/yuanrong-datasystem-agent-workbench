#!/usr/bin/env python3
"""Run original public branch's real-worker native tests with explicit feature/env gates."""
from pathlib import Path
import argparse,datetime,hashlib,json,os,re,shutil,subprocess,time
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--sdk-root',type=Path,required=True);p.add_argument('--run-id',default='reference-contract-001');p.add_argument('--port',type=int,default=32733);p.add_argument('--jobs',type=int,default=6);a=p.parse_args();root=a.root.resolve();sdk=a.sdk_root.resolve();assert a.run_id.replace('-','').isalnum();assert 1<=a.jobs<=6;source=root/'openviking-reference';e=root/'runs'/a.run_id;e.mkdir(parents=True,exist_ok=False);expected=json.loads((root/'reference-tools/reference-source-sha256.json').read_text());sha=lambda x:hashlib.sha256(Path(x).read_bytes()).hexdigest()
def dump(n,d):(e/n).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
def verify():
 for n,h in expected.items():assert sha(source/n)==h,'source differs: '+n
 return {'files':len(expected),'match_pinned_ebd3e08':True}
result={'stage':'historical-native-contract','status':'running','start_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_sha':'ebd3e08d30dbfc41a3b4dc804ddcffa6df1ca292','worker_host':'127.0.0.1','worker_port':a.port,'integration_gate':'OPENVIKING_RUN_YUANRONG_INTEGRATION=true','jobs':a.jobs,'steps':[],'source_before':verify(),'binary_tests_are_release':True}
start=time.monotonic();env=dict(os.environ);env.update(RUSTUP_HOME=str(root/'tools/rustup'),CARGO_HOME=str(root/'tools/cargo'),CARGO_TARGET_DIR=str(root/'cargo-target/reference'),GIT_CONFIG_GLOBAL=str(root/'tools/gitconfig'),CARGO_NET_GIT_FETCH_WITH_CLI='true',CARGO_BUILD_JOBS=str(a.jobs),YUANRONG_SDK_INCLUDE=str(sdk/'include'),YUANRONG_SDK_LIB_DIR=str(sdk/'lib'),OPENVIKING_RUN_YUANRONG_INTEGRATION='true',YUANRONG_WORKER_HOST='127.0.0.1',YUANRONG_WORKER_PORT=str(a.port),DATASYSTEM_CLIENT_LOG_DIR=str(e/'client-logs'),DATASYSTEM_LOG_MONITOR_ENABLE='true',DATASYSTEM_MIN_LOG_LEVEL='0',DATASYSTEM_LOG_V='1',DATASYSTEM_PERF_TRACE_LOG='true',DATASYSTEM_MAX_LOG_FILE_NUM='0');env['PATH']=str(root/'tools/cargo/bin')+':/opt/rh/gcc-toolset-15/root/usr/bin:'+env['PATH'];env['LD_LIBRARY_PATH']=str(sdk/'lib')+':'+str(sdk.parent/'datasystem/service/lib')+':/opt/rh/gcc-toolset-15/root/usr/lib64:'+env.get('LD_LIBRARY_PATH','');(e/'client-logs').mkdir();dump('status.json',result)
def execute(name,argv):
 begin=time.monotonic()
 with(e/(name+'.log')).open('wb')as log:r=subprocess.run(argv,cwd=source,env=env,stdout=log,stderr=subprocess.STDOUT)
 record={'name':name,'argv':argv,'exit_code':r.returncode,'elapsed_seconds':time.monotonic()-begin,'log_sha256':sha(e/(name+'.log'))};result['steps'].append(record);dump('status.json',result);return r.returncode
try:
 lock=source/'crates/ragfs-cache-yuanrong/Cargo.lock';seed=source/'crates/ragfs-python-native/Cargo.lock';assert seed.is_file();assert not lock.exists(),'native crate lock already exists; preserve it and choose a separately reviewed retry'
 shutil.copy2(seed,e/'seed.Cargo.lock');shutil.copy2(seed,lock);result['lock_seed_sha256']=sha(seed)
 manifest='crates/ragfs-cache-yuanrong/Cargo.toml';cargo=str(root/'tools/cargo/bin/cargo')
 code=execute('resolve-offline',[cargo,'metadata','--offline','--format-version','1','--manifest-path',manifest])
 if code:raise RuntimeError('offline lock resolution failed')
 result['effective_lock_sha256']=sha(lock);shutil.copy2(lock,e/'effective.Cargo.lock')
 code=execute('native-tests',[cargo,'test','--offline','--locked','--release','--manifest-path',manifest,'--features','yuanrong-native','--jobs',str(a.jobs),'--','--nocapture','--test-threads=1'])
 result['exit_code']=code;text=(e/'native-tests.log').read_text(errors='replace');summaries=[]
 for m in re.finditer(r'test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored; (\d+) measured; (\d+) filtered out',text):summaries.append({'result':m[1],'passed':int(m[2]),'failed':int(m[3]),'ignored':int(m[4]),'measured':int(m[5]),'filtered_out':int(m[6])})
 required=['native_yuanrong_provider_round_trips_kv_and_batch_operations','native_yuanrong_cached_filesystem_hits_fills_writes_and_invalidates'];seen={name:bool(re.search(r'test '+name+r' .*?ok',text,re.S))for name in required};result.update(test_summaries=summaries,total_tests_passed=sum(x['passed']for x in summaries),required_native_tests=seen,known_skip_message_observed='skipping native Yuanrong' in text)
 if code or not summaries or not all(seen.values())or result['known_skip_message_observed']:raise RuntimeError('native test command or required real-worker evidence failed')
 result['source_after']=verify();result['client_log_files']=[{'name':x.name,'bytes':x.stat().st_size,'sha256':sha(x)}for x in sorted((e/'client-logs').rglob('*'))if x.is_file()];result['status']='passed'
except BaseException as error:result.update(status='failed',error_type=type(error).__name__,error=str(error));raise
finally:result.update(elapsed_seconds=time.monotonic()-start,finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat());dump('status.json',result);print(json.dumps(result,ensure_ascii=False))

#!/usr/bin/env python3
"""Pinned OpenViking/Yuanrong laboratory stages. Logs and build outputs stay outside git."""
import argparse,datetime,fcntl,hashlib,json,os,subprocess,time
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--stage',choices=['python-tools','build-main','build-reference','build-plugin','contract-main','contract-reference'],required=True);p.add_argument('--sdk-root',type=Path);p.add_argument('--jobs',type=int,default=8);a=p.parse_args();root=a.root.resolve();ev=root/'evidence';ev.mkdir(exist_ok=True);logs=root/'.run';logs.mkdir(exist_ok=True)
 if not 1<=a.jobs<=16:raise SystemExit('--jobs must be between 1 and 16')
 env=os.environ.copy();env.update(CC='/opt/rh/gcc-toolset-15/root/usr/bin/gcc',CXX='/opt/rh/gcc-toolset-15/root/usr/bin/g++',LD_LIBRARY_PATH='/opt/rh/gcc-toolset-15/root/usr/lib64:'+env.get('LD_LIBRARY_PATH',''));env.update(RUSTUP_HOME=str(root/'tools/rustup'),CARGO_HOME=str(root/'tools/cargo'),CARGO_BUILD_JOBS=str(a.jobs),CARGO_TARGET_DIR=str(root/'cargo-target'/('reference' if 'reference' in a.stage else 'main')),PYO3_PYTHON=str(root/'venv/bin/python'));env['PATH']=str(root/'tools/cargo/bin')+':'+str(root/'venv/bin')+':'+env['PATH'];py=str(root/'venv/bin/python');cwd=root;cmd=[]
 if a.stage=='python-tools':cmd=[py,'-m','pip','install','setuptools','setuptools-scm>=8','wheel','maturin','pybind11','cmake==3.31.6','pytest','pytest-asyncio']
 if a.stage=='build-main':
  env.update(CC='/opt/rh/gcc-toolset-15/root/usr/bin/gcc',CXX='/opt/rh/gcc-toolset-15/root/usr/bin/g++',LD_LIBRARY_PATH='/opt/rh/gcc-toolset-15/root/usr/lib64:'+env.get('LD_LIBRARY_PATH',''))
  cwd=root/'openviking-main';env['OV_SKIP_STUDIO_BUILD']='1';env['OPENVIKING_VERSION']='0.0.0+gb8e8895.lab';env['SETUPTOOLS_SCM_PRETEND_VERSION_FOR_OPENVIKING']=env['OPENVIKING_VERSION'];cmd=[py,'-c',f"import os,runpy,sys; os.cpu_count=lambda:{a.jobs}; sys.argv=['setup.py','bdist_wheel']; runpy.run_path('setup.py',run_name='__main__')"]
 if a.stage in ['build-reference','contract-reference']:
  if not a.sdk_root:raise SystemExit('--sdk-root (directory containing include/ and lib/) required')
  sdk=a.sdk_root.resolve();env.update(CARGO_NET_GIT_FETCH_WITH_CLI='true',GIT_CONFIG_GLOBAL=str(root/'tools/gitconfig'),CARGO_RESOLVER_INCOMPATIBLE_RUST_VERSIONS='fallback');env.update(YUANRONG_SDK_INCLUDE=str(sdk/'include'),YUANRONG_SDK_LIB_DIR=str(sdk/'lib'),LD_LIBRARY_PATH=str(sdk/'lib')+':'+env.get('LD_LIBRARY_PATH',''));cwd=root/'openviking-reference'
  cmd=['cargo','build','--locked','--manifest-path','crates/ragfs-python-native/Cargo.toml','--release','--features','yuanrong-native'] if a.stage=='build-reference' else ['cargo','test','--manifest-path','crates/ragfs-cache-yuanrong/Cargo.toml','--release','--features','yuanrong-native','--','--nocapture']
 if a.stage=='contract-reference':
  env.update(OPENVIKING_RUN_YUANRONG_INTEGRATION='true',YUANRONG_WORKER_HOST=env.get('YUANRONG_WORKER_HOST','127.0.0.1'),YUANRONG_WORKER_PORT=env.get('YUANRONG_WORKER_PORT','32733'),DATASYSTEM_CLIENT_LOG_DIR=str(root/'evidence/reference-native-client'),DATASYSTEM_LOG_MONITOR_ENABLE='true',DATASYSTEM_LOG_V='1',DATASYSTEM_PERF_TRACE_LOG='true',DATASYSTEM_MAX_LOG_FILE_NUM='0')
 if a.stage=='build-plugin':
  if not a.sdk_root:raise SystemExit('--sdk-root required')
  env['LD_LIBRARY_PATH']=str(a.sdk_root.resolve()/'lib')+':'+str(a.sdk_root.resolve().parent/'datasystem/service/lib')+':'+env.get('LD_LIBRARY_PATH','');cwd=root;script=root/'scripts/build-plugin.sh';cmd=['bash',str(script),str(root/'plugin'),str(root/'openviking-main'),str(a.sdk_root.resolve()),str(root/'plugin-build')]
 if a.stage=='contract-main':cwd=root/'openviking-main';cmd=['cargo','test','--locked','-p','ragfs','--features','cache','--test','dynamic_provider','--','--nocapture']
 stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');log=logs/(stamp+'-'+a.stage+'.log');record={'stage':a.stage,'start_utc':stamp,'cwd':str(cwd),'argv':cmd,'log':str(log),'jobs':a.jobs,'status':'running'};target=ev/(a.stage+'.json')
 with (root/('.'+a.stage+'.lock')).open('w')as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);target.write_text(json.dumps(record,indent=2));start=time.monotonic()
  with log.open('wb')as stream:r=subprocess.run(cmd,cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT)
  record.update(exit_code=r.returncode,status='passed'if r.returncode==0 else'failed',elapsed_seconds=round(time.monotonic()-start,3),log_sha256=hashlib.sha256(log.read_bytes()).hexdigest());target.write_text(json.dumps(record,indent=2));(ev/(stamp+'-'+a.stage+'.json')).write_text(json.dumps(record,indent=2));print(json.dumps(record));return r.returncode
if __name__=='__main__':raise SystemExit(main())

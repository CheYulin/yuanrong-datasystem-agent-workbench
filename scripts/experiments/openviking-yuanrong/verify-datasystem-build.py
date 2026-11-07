#!/usr/bin/env python3
"""Verify exact DataSystem build identity/artifacts; never starts a service."""
from pathlib import Path
import hashlib,json,os,subprocess,sys
root=Path(sys.argv[1] if len(sys.argv)>1 else '/home/worktrees/ov-yuanrong-20261106')
source=root/'datasystem';e=root/'evidence/datasystem-build/attempt-002-gcc15-headers';stock=root/'evidence/datasystem-build/attempt-001-stock-gcc15/build.log';raw=(root/'.run/datasystem-build.log').read_bytes();previous=stock.read_bytes();assert raw.startswith(previous);(e/'build.log').write_bytes(raw[len(previous):])
def run(*args,env=None):return subprocess.check_output(args,env=env,text=True).strip()
sha=run('git','-C',str(source),'rev-parse','HEAD');assert sha=='5693607ffadabd4a450e3bceca93ee7373d8defd';status=run('git','-C',str(source),'status','--porcelain','--untracked-files=no');assert not status;assert(e/'exit-code').read_text().strip()=='0'
paths={'sdk_include':source/'output/cpp/include','sdk_library':source/'output/cpp/lib/libdatasystem.so','worker':source/'output/datasystem/service/datasystem_worker','coordinator':source/'output/datasystem/service/datasystem_coordinator','wheel':source/'output/openyuanrong_datasystem-0.10.1-cp311-cp311-manylinux_2_34_x86_64.whl','tar':source/'output/yr-datasystem-v0.10.1.tar.gz'}
for p in paths.values():assert p.exists(),p
files={k:{'path':str(p),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}for k,p in paths.items()if p.is_file()}
env=dict(os.environ,LD_LIBRARY_PATH=':'.join([str(source/'output/cpp/lib'),str(source/'output/datasystem/service/lib'),'/opt/rh/gcc-toolset-15/root/usr/lib64']))
ldd={}
for k in ['sdk_library','worker','coordinator']:
 text=run('ldd',str(paths[k]),env=env);assert 'not found'not in text;(e/(k+'-ldd.txt')).write_text(text+'\n');ldd[k]='all DT_NEEDED resolved'
flags={}
for line in(source/'build/CMakeCache.txt').read_text(errors='replace').splitlines():
 if any(line.startswith(x+':')for x in ['CMAKE_CXX_FLAGS','CMAKE_C_FLAGS','CMAKE_CXX_COMPILER','CMAKE_C_COMPILER','BUILD_WITH_URMA','BUILD_WITH_RDMA','BUILD_HETERO','BUILD_PYTHON_API','ENABLE_STRIP','CMAKE_BUILD_TYPE']):flags[line.split(':',1)[0]]=line.split('=',1)[1]
result={'sha':sha,'version':(source/'VERSION').read_text().strip(),'tracked_source_clean':True,'attempt_exit':0,'systemd_unit':'ov-yr-ds-build-20261106-r3.service','artifacts':files,'sdk_include':str(paths['sdk_include']),'ldd':ldd,'flags':flags,'runtime_ld_library_path':env['LD_LIBRARY_PATH'],'stock_build_result':'failed due missing cstdint include in status.h on GCC15','compatibility':'explicit CMake CXX -include cstdint -include algorithm; C -std=gnu17; no product source edits','time_text':(e/'time.txt').read_text(),'log':str(e/'build.log'),'worker_started_by_verifier':False}
(e/'build-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({'sha':sha,'version':result['version'],'tracked_source_clean':True,'attempt_exit':0,'ldd':ldd,'receipt':str(e/'build-receipt.json')},ensure_ascii=False))

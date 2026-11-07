#!/usr/bin/env python3
"""Prove both successful historical native package graphs resolve offline with --locked."""
from pathlib import Path
import argparse,datetime,hashlib,json,os,subprocess,time,shutil
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();r=a.root.resolve();out=r/'runs/reference-locked-verify-001';out.mkdir(exist_ok=False);source=r/'openviking-reference';locks=r/'reference-tools/locks';locks.mkdir(exist_ok=False);sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();files={'root-workspace.Cargo.lock':source/'Cargo.lock','binding.Cargo.lock':source/'crates/ragfs-python-native/Cargo.lock','provider.Cargo.lock':source/'crates/ragfs-cache-yuanrong/Cargo.lock'}
for name,p in files.items():shutil.copy2(p,locks/name)
env=dict(os.environ,RUSTUP_HOME=str(r/'tools/rustup'),CARGO_HOME=str(r/'tools/cargo'),CARGO_TARGET_DIR=str(r/'cargo-target/reference'),GIT_CONFIG_GLOBAL=str(r/'tools/gitconfig'),CARGO_NET_GIT_FETCH_WITH_CLI='true');env['PATH']=str(r/'tools/cargo/bin')+':'+env['PATH'];result={'stage':'historical-locked-graphs','status':'running','started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'locks':{n:sha(p)for n,p in files.items()},'steps':[]};start=time.monotonic()
try:
 for name,manifest in [('binding','crates/ragfs-python-native/Cargo.toml'),('provider','crates/ragfs-cache-yuanrong/Cargo.toml')]:
  cmd=[str(r/'tools/cargo/bin/cargo'),'metadata','--offline','--locked','--format-version','1','--manifest-path',manifest,'--features','yuanrong-native'];begin=time.monotonic();done=subprocess.run(cmd,cwd=source,env=env,capture_output=True,text=True);(out/(name+'.stdout.json')).write_text(done.stdout);(out/(name+'.stderr.log')).write_text(done.stderr);step={'name':name,'argv':cmd,'exit_code':done.returncode,'elapsed_seconds':time.monotonic()-begin};result['steps'].append(step);assert done.returncode==0,done.stderr;step['resolved_packages']=len(json.loads(done.stdout)['packages'])
 for n,p in files.items():assert sha(p)==result['locks'][n],n+' changed under --locked'
 result['status']='passed';result['exit_code']=0
except BaseException as e:result.update(status='failed',error=str(e));raise
finally:result['elapsed_seconds']=time.monotonic()-start;(out/'status.json').write_text(json.dumps(result,indent=2)+'\n');(locks/'SHA256SUMS').write_text(''.join(h+'  '+n+'\n'for n,h in result['locks'].items()));print(json.dumps(result))

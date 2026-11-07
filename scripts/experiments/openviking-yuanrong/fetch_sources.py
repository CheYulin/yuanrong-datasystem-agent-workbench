#!/usr/bin/env python3
"""Materialize exact upstream inputs without resetting existing checkouts."""
import argparse,hashlib,json,subprocess
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);p.add_argument('--versions',required=True,type=Path);a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=True);v=json.loads(a.versions.read_text());evidence=root/'evidence';evidence.mkdir(exist_ok=True);receipts=[]
 for key,directory in [('openviking_main','openviking-main'),('openviking_reference','openviking-reference'),('datasystem_main','datasystem')]:
  spec=v[key];target=root/directory
  def git(*args):return subprocess.check_output(['git','-C',str(target),*args],stderr=subprocess.STDOUT).decode().strip()
  if not target.exists():
   target.mkdir();git('init');git('remote','add','source',spec['repository']);git('fetch','--depth=1','source',spec['sha']);git('checkout','-b','codex/ov-yuanrong-lab','FETCH_HEAD')
  if not (target/'.git').exists():raise SystemExit(f'{target} is not a Git checkout; refuse to overwrite')
  actual=git('rev-parse','HEAD');dirty=git('status','--porcelain','--untracked-files=no')
  if actual!=spec['sha']or dirty:raise SystemExit(f'{target}: wrong revision or modified tracked source')
  receipts.append({'key':key,'repository':spec['repository'],'sha':actual,'tracked_clean':True,'path':str(target)})
 (evidence/'sources.json').write_text(json.dumps(receipts,indent=2));print(json.dumps(receipts))
if __name__=='__main__':main()

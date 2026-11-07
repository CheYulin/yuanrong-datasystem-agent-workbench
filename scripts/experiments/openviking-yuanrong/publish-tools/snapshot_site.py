#!/usr/bin/env python3
"""Read canonical site files under its publication lock; write a baseline outside webroot."""
import argparse,datetime,hashlib,json,re,shlex,subprocess,tarfile
from pathlib import Path
REMOTE=r'''
import pathlib,sys,fcntl,tarfile,io,json,subprocess,hashlib,datetime
r=pathlib.Path(WEBROOT)
names=['CLAUDE.md','STYLE_GUIDE.md','assets/template.html','.gitignore','index.html','index.html.gz','assets/js/document-index-20261011.json','assets/js/document-index-20261011.json.gz','research/openviking-landscape-20261020.html','research/openviking-landscape-20261020/SHA256SUMS','research/openviking-yuanrong-provider-review-20261106.html','research/openviking-yuanrong-provider-review-20261106/SHA256SUMS']
with open('/tmp/yche-homepage-publication.lock','a+')as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 names += [x+'.gz' for x in ['research/openviking-landscape-20261020.html','research/openviking-yuanrong-provider-review-20261106.html']]
 state={'captured_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'webroot':str(r),'files':{},'new_page_exists':(r/'perf/openviking-yuanrong-e2e-20261106.html').exists(),'new_assets_exists':(r/'perf/openviking-yuanrong-e2e-20261106').exists()}
 for n in names:
  p=r/n
  if p.exists():assert p.is_file()and not p.is_symlink(),n;state['files'][n]=hashlib.sha256(p.read_bytes()).hexdigest()
  else:state['files'][n]=None
 for key,args in [('head',['rev-parse','HEAD']),('branch',['branch','--show-current']),('status',['status','--porcelain=v1']),('staged',['diff','--cached','--name-only']),('remotes',['remote','-v'])]:state[key]=subprocess.check_output(['git','-C',str(r),*args],text=True)
 with tarfile.open(fileobj=sys.stdout.buffer,mode='w|')as archive:
  for n in names:
   p=r/n
   if p.exists():archive.add(p,arcname=n,recursive=False)
  blob=json.dumps(state,ensure_ascii=False,indent=2).encode();i=tarfile.TarInfo('snapshot.json');i.size=len(blob);archive.addfile(i,io.BytesIO(blob))
'''
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--ssh-host',default='xqyun-32c32g');p.add_argument('--webroot',default='/var/www/html');p.add_argument('--output',type=Path,required=True);a=p.parse_args();assert re.fullmatch('[A-Za-z0-9_.-]+',a.ssh_host);a.output.mkdir(parents=True,exist_ok=False);program='WEBROOT='+repr(a.webroot)+'\n'+REMOTE
 with(a.output/'baseline.tar').open('wb')as out:subprocess.run(['ssh',a.ssh_host,'python3 -c '+shlex.quote(program)],stdout=out,check=True)
 with tarfile.open(a.output/'baseline.tar')as archive:
  for m in archive.getmembers():assert not m.name.startswith('/')and'..'not in Path(m.name).parts and m.isfile()
  archive.extractall(a.output/'files')
 state=json.loads((a.output/'files/snapshot.json').read_text());index=(a.output/'files/index.html').read_text();m=re.search(r'var SC\s*=\s*',index);assert m;groups,_=json.JSONDecoder().raw_decode(index[m.end():]);state['perf_groups']=groups['perf'];(a.output/'baseline.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'baseline':str(a.output),'head':state['head'].strip(),'perf_groups':state['perf_groups'],'new_page_exists':state['new_page_exists'],'new_assets_exists':state['new_assets_exists'],'webroot_changed':False},ensure_ascii=False))
if __name__=='__main__':main()

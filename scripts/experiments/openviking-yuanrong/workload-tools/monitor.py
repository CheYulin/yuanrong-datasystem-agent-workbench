#!/usr/bin/env python3
"""Read host/cgroup telemetry and supervise only this monitor's own child tools."""
import argparse
import datetime
import json
from pathlib import Path
import shutil
import subprocess
import time


def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--stop-file',type=Path,required=True);p.add_argument('--units',nargs='+',required=True);p.add_argument('--timeout',type=float,default=1800);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 records=[];children=[];streams=[]
 for name,argv in [('pidstat',['pidstat','-urd','-h','-p','ALL','1']),('iostat',['iostat','-xz','1']),('dstat',['dstat','--time','--cpu','--mem','--disk','--net','--output',str(a.output/'dstat.csv'),'1'])]:
  if not shutil.which(argv[0]):records.append({'tool':name,'status':'unavailable'});continue
  out=(a.output/(name+'.stdout.log')).open('w');err=(a.output/(name+'.stderr.log')).open('w');streams.extend([out,err]);proc=subprocess.Popen(argv,stdout=out,stderr=err,env={**__import__('os').environ,'PYTHONUNBUFFERED':'1'});children.append((name,proc));records.append({'tool':name,'argv':argv,'pid':proc.pid,'status':'started'})
 deadline=time.monotonic()+a.timeout;samples=0
 try:
  with(a.output/'cgroup-host.jsonl').open('w')as stream:
   while not a.stop_file.exists()and time.monotonic()<deadline:
    sample={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns(),'units':{}}
    for name in a.units:
     result=subprocess.run(['systemctl','show',name,'--property=ActiveState,MainPID,ControlGroup,CPUQuotaPerSecUSec,MemoryMax,CPUUsageNSec,MemoryCurrent,MemoryPeak,AllowedCPUs'],capture_output=True,text=True)
     fields=dict(x.split('=',1)for x in result.stdout.splitlines()if'='in x);cgroup=Path('/sys/fs/cgroup')/fields.get('ControlGroup','').lstrip('/')
     fields['cgroup_files']={}
     if fields.get('ControlGroup'):
      for file in ['cpu.stat','cpu.max','memory.current','memory.peak','memory.events','io.stat','cpuset.cpus.effective']:
       path=cgroup/file
       if path.is_file():fields['cgroup_files'][file]=path.read_text()
     sample['units'][name]=fields
    sample['loadavg']=Path('/proc/loadavg').read_text().strip();sample['meminfo']=Path('/proc/meminfo').read_text();sample['proc_stat']=Path('/proc/stat').read_text();stream.write(json.dumps(sample)+'\n');stream.flush();samples+=1;time.sleep(1)
 finally:
  for name,proc in children:
   already_exited=proc.poll()is not None
   next(x for x in records if x['tool']==name)['already_exited_before_stop']=already_exited
   if not already_exited:
    proc.terminate()
    try:proc.wait(timeout=5)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
   next(x for x in records if x['tool']==name)['exit_code']=proc.returncode
  for stream in streams:stream.close()
  (a.output/'monitor.receipt.json').write_text(json.dumps({'samples':samples,'stop_file_observed':a.stop_file.exists(),'timeout':time.monotonic()>=deadline,'tools':records},indent=2)+'\n')

if __name__=='__main__':main()

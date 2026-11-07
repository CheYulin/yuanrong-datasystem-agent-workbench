#!/usr/bin/env python3
"""Bounded task telemetry. A stop-file ends only this monitor's children."""
import argparse, datetime, json, pathlib, signal, subprocess, time

def read(path):
    try:
        return path.read_text()
    except OSError:
        return None

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=pathlib.Path,required=True);p.add_argument('--units',nargs='+',required=True);p.add_argument('--pids',required=True);p.add_argument('--max-seconds',type=int,default=1800);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    streams=[];children=[]
    commands={
        'iostat':['iostat','-xz','-y','1'],
        'pidstat':['pidstat','-u','-r','-d','-h','-p',a.pids,'1'],
        'dstat':['dstat','--nocolor','--noupdate','-t','-c','-d','-n','-m','-p','--output',str(a.output/'dstat.csv'),'1'],
    }
    metadata={'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'commands':commands,'units':a.units,'interval_seconds':.2,'max_seconds':a.max_seconds,'started':{}}
    for name,cmd in commands.items():
        stream=(a.output/(name+'.log')).open('x');streams.append(stream)
        try:
            proc=subprocess.Popen(cmd,stdout=stream,stderr=subprocess.STDOUT);children.append((name,proc));metadata['started'][name]={'pid':proc.pid}
        except OSError as e:
            metadata['started'][name]={'error':str(e)}
    (a.output/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    stopping=False
    def stop(_sig,_frame):
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    start=time.monotonic()
    try:
        with (a.output/'cgroups.ndjson').open('x') as out:
            while not stopping and not(a.output/'STOP').exists() and time.monotonic()-start<a.max_seconds:
                t=time.monotonic_ns();row={'monotonic_ns':t,'wall_ns':time.time_ns(),'units':{},'host':{}}
                for unit in a.units:
                    root=pathlib.Path('/sys/fs/cgroup/system.slice')/(unit if unit.endswith('.service')else unit+'.service')
                    if root.is_dir():row['units'][unit]={name:read(root/name)for name in ['cpu.stat','memory.current','memory.peak','memory.stat','io.stat','cgroup.procs']}
                for file in ['loadavg','meminfo','stat','diskstats']:row['host'][file]=read(pathlib.Path('/proc')/file)
                out.write(json.dumps(row,separators=(',',':'))+'\n');out.flush()
                time.sleep(max(0,.2-(time.monotonic_ns()-t)/1e9))
    finally:
        exits={}
        for name,proc in children:
            if proc.poll() is None:proc.terminate()
            try:exits[name]=proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();exits[name]=proc.wait(timeout=5)
        for stream in streams:stream.close()
        (a.output/'completed.json').write_text(json.dumps({'duration_seconds':time.monotonic()-start,'children':exits,'stopped_by_file':(a.output/'STOP').exists()},indent=2)+'\n')

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Run one immutable byte-cache case with explicit client CPU and memory boundaries."""
import argparse,datetime,gzip,hashlib,json,os,pathlib,re,secrets,subprocess,sys,time

CLIENT_CPUS='16,18,20,22,24,26,28,30'
REDIRECT='ovsf_stdout=$1; ovsf_stderr=$2; shift 2; exec "$@" >"$ovsf_stdout" 2>"$ovsf_stderr"'

def sha(path):
    with path.open('rb') as stream:
        h=hashlib.sha256()
        while data:=stream.read(1024*1024):h.update(data)
    return h.hexdigest()

def properties(unit):
    r=subprocess.run(['systemctl','show',unit,'--property=ActiveState,SubState,MainPID,InvocationID,Description,ControlGroup,ExecMainStatus,AllowedCPUs,CPUQuotaPerSecUSec,MemoryMax'],text=True,capture_output=True,check=False)
    return dict(line.split('=',1)for line in r.stdout.splitlines()if'='in line)

def stop_owned(unit, identity):
    observed = properties(unit)
    if observed.get('ActiveState') in {'inactive', 'failed', None}:
        return observed
    if not identity.get('InvocationID') or any(observed.get(key) != identity.get(key)
                                              for key in ('Description', 'InvocationID')):
        raise RuntimeError('Refuse to stop a reused or unverified unit: ' + unit)
    subprocess.run(['systemctl', 'stop', unit], check=True, timeout=30)
    return properties(unit)

def start_monitor(run, root, unit, service_units, pids):
    monitor_unit = unit.replace('ovsf-client-', 'ovsf-monitor-', 1)
    owner = 'ovsf-monitor-owner=' + secrets.token_hex(16)
    argv = ['systemd-run', '--unit=' + monitor_unit, '--description=' + owner,
            '--service-type=exec', '--property=AllowedCPUs=36', '--property=CPUQuota=100%',
            '--property=MemoryMax=1G', '--property=RuntimeMaxSec=240', '--property=TimeoutStopSec=12',
            '/usr/bin/bash', '-c', REDIRECT, 'ovsf-monitor-exec', str(run / 'monitor.stdout.log'),
            str(run / 'monitor.stderr.log'), sys.executable, str(root / 'tools/monitor.py'),
            '--output', str(run / 'monitor'), '--units', unit, *service_units, '--pids', pids,
            '--max-seconds', '230']
    launched = subprocess.run(argv, check=False, capture_output=True, text=True, timeout=15)
    identity = properties(monitor_unit)
    receipt = {'unit': monitor_unit, 'argv': argv, 'identity': identity, 'exit_code': launched.returncode,
               'stdout': launched.stdout, 'stderr': launched.stderr}
    (run / 'monitor-launch.json').write_text(json.dumps(receipt, indent=2) + '\n')
    if launched.returncode or identity.get('Description') != owner or not identity.get('InvocationID'):
        raise RuntimeError('Could not establish the owned monitoring unit')
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if (run / 'monitor/metadata.json').is_file():
            return receipt
        if properties(monitor_unit).get('ActiveState') not in {'active', 'activating'}:
            break
        time.sleep(.05)
    stop_owned(monitor_unit, identity)
    raise RuntimeError('Owned monitoring unit did not become ready')

def finish_monitor(run, monitor):
    (run / 'monitor/STOP').write_text('owned case complete\n')
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        current = properties(monitor['unit'])
        if current.get('ActiveState') in {'inactive', 'failed', None}:
            return current, True
        time.sleep(.1)
    return stop_owned(monitor['unit'], monitor['identity']), False

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=pathlib.Path, required=True)
    p.add_argument('--case-id', required=True)
    p.add_argument('--backend', choices=['yr', 'redis', 'valkey', 'dragonfly'], required=True)
    p.add_argument('--mode', choices=['local', 'meta'], default='local')
    p.add_argument('--port', type=int, required=True)
    p.add_argument('--alternate-port', type=int, default=0)
    p.add_argument('--threads', type=int, default=1)
    p.add_argument('--size', type=int, default=4096)
    p.add_argument('--keys', type=int, default=1024)
    p.add_argument('--op', choices=['get', 'set'], required=True)
    p.add_argument('--seconds', type=float, default=5)
    p.add_argument('--warmup', type=float, default=1)
    p.add_argument('--iterations', type=int, default=0)
    p.add_argument('--trace', action='store_true')
    p.add_argument('--server-unit', action='append', default=[])
    p.add_argument('--monitor', action='store_true')
    p.add_argument('--sdk-root', type=pathlib.Path,
                   default=pathlib.Path('/path/to/datasystem'))
    p.add_argument('--resp-stats', action='store_true')
    a=p.parse_args()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,52}',a.case_id):p.error('Use a fresh bounded ASCII case id')
    if not 1<=a.threads<=64 or not 1<=a.keys<=65536 or not 0<a.seconds<=60:p.error('Invalid bounds')
    if any(not re.fullmatch(r'ovsf-[a-z0-9-]+(?:\.service)?', unit) for unit in a.server_unit):
        p.error('Pass only lab-owned service unit names')
    if a.resp_stats and (a.trace or a.backend == 'yr'):
        p.error('RESP INFO snapshots are a separate RESP diagnostic')
    root=a.root.resolve();run=root/'cases'/a.case_id
    if run.exists()or run.is_symlink():raise RuntimeError('Existing case is immutable')
    run.mkdir(parents=True,exist_ok=False);logs=run/'client-logs';logs.mkdir();unit='ovsf-client-'+a.case_id+'.service';description='ovsf-client-owner='+secrets.token_hex(16)+' case='+a.case_id
    current=properties(unit)
    if current.get('ActiveState')not in {None,'inactive'}:raise RuntimeError('Existing unit refused')
    sdk=a.sdk_root.resolve();ld=':'.join([str(sdk/'output/cpp/lib'),str(sdk/'output/datasystem/service/lib'),'/opt/rh/gcc-toolset-15/root/usr/lib64'])
    env={**os.environ,'LD_LIBRARY_PATH':ld,'DATASYSTEM_PERF_TRACE_LOG':'true'if a.trace else'false','DATASYSTEM_CLIENT_LOG_DIR':str(logs),'DATASYSTEM_LOG_MONITOR_ENABLE':'true'if a.trace else'false','DATASYSTEM_LOG_V':'1'if a.trace else'0','OVSF_HOST_ID':'ovsf-same-physical-host-20261107'}
    args=[str(root/'bin/byte_bench'),'--backend',a.backend,'--mode',a.mode,'--port',str(a.port),'--alternate-port',str(a.alternate_port),'--threads',str(a.threads),'--size',str(a.size),'--keys',str(a.keys),'--op',a.op,'--seconds',str(a.seconds),'--warmup',str(a.warmup),'--iterations',str(a.iterations),'--prefix',a.case_id[:40],'--output',str(run/'summary.json'),'--logdir',str(logs)]
    if a.trace:args.append('--trace')
    if a.resp_stats:
        args.extend(['--stats-dir', str(run / 'server-stats')])
    argv=['systemd-run','--unit='+unit,'--service-type=exec','--description='+description,'--property=AllowedCPUs='+CLIENT_CPUS,'--property=CPUQuota=800%','--property=MemoryMax=16G','--property=TasksMax=4096','--property=RuntimeMaxSec=230','--property=TimeoutStopSec=20','--wait','/usr/bin/bash','-c',REDIRECT,'ovsf-client-exec',str(run/'client.stdout.log'),str(run/'client.stderr.log'),'/usr/bin/env',*[k+'='+env[k]for k in ['LD_LIBRARY_PATH','DATASYSTEM_PERF_TRACE_LOG','DATASYSTEM_CLIENT_LOG_DIR','DATASYSTEM_LOG_MONITOR_ENABLE','DATASYSTEM_LOG_V','OVSF_HOST_ID']],*args]
    receipt={'case_id':a.case_id,'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'binary_sha256':sha(root/'bin/byte_bench'),'source_sha256':sha(root/'tools/byte_bench.cpp'),'argv':argv,'unit':unit,'description':description,'parameters':vars(a)|{'root':str(root),'sdk_root':str(sdk)},'environment':{k:env[k]for k in ['LD_LIBRARY_PATH','DATASYSTEM_PERF_TRACE_LOG','DATASYSTEM_CLIENT_LOG_DIR','DATASYSTEM_LOG_MONITOR_ENABLE','DATASYSTEM_LOG_V','OVSF_HOST_ID']},'server_units_before':{u:properties(u)for u in a.server_unit}}
    (run/'request.json').write_text(json.dumps(receipt,indent=2,default=str)+'\n')
    if any(v.get('ActiveState') != 'active' or not v.get('InvocationID')
           for v in receipt['server_units_before'].values()):
        raise RuntimeError('A declared service unit is not active')
    monitor=None
    if a.monitor:
        pids=','.join(v['MainPID']for v in receipt['server_units_before'].values()if int(v.get('MainPID')or 0)>0)
        monitor=start_monitor(run, root, unit, a.server_unit, pids or 'ALL')
        receipt['monitor_start']=monitor
    start=time.monotonic()
    with(run/'systemd.stdout.log').open('x')as stdout,(run/'systemd.stderr.log').open('x')as stderr:
        proc=subprocess.Popen(argv,stdout=stdout,stderr=stderr,env=env)
        try:
            while proc.poll()is None:
                observed=properties(unit)
                if observed.get('Description')==description and observed.get('InvocationID'):
                    receipt['observed_identity']=observed;break
                if time.monotonic()-start>10:break
                time.sleep(.05)
            result=proc.wait(timeout=230)
        except subprocess.TimeoutExpired:
            receipt['timeout_stop']=stop_owned(unit, receipt.get('observed_identity', {}))
            result=proc.wait(timeout=30);receipt['timed_out']=True
        finally:
            if monitor:
                receipt['monitor_after'], receipt['monitor_normal_exit'] = finish_monitor(run, monitor)
    receipt.update(exit_code=result,wrapper_seconds=time.monotonic()-start,unit_after=properties(unit),server_units_after={u:properties(u)for u in a.server_unit})
    receipt['services_stable'] = all(
        receipt['server_units_after'][name].get('ActiveState') == 'active' and
        receipt['server_units_after'][name].get('InvocationID') == before['InvocationID']
        for name, before in receipt['server_units_before'].items())
    summary=json.loads((run/'summary.json').read_text())if(run/'summary.json').is_file()else None
    receipt['valid']=bool(result==0 and not receipt.get('timed_out')and summary and not summary['aborted']and summary['success']>0 and summary['errors']==0 and summary['mismatches']==0 and summary['postflight_verified_keys']==a.keys and len(summary['clients'])==a.threads and sum(x['count']for x in summary['histogram_us'])==summary['success'])
    receipt['valid'] = receipt['valid'] and receipt['services_stable'] and bool(receipt.get('observed_identity'))
    if monitor:
        complete=run/'monitor/completed.json'
        receipt['monitor_valid']=bool(complete.is_file() and receipt['monitor_normal_exit'] and
                                      all('error' not in x for x in json.loads((run/'monitor/metadata.json').read_text())['started'].values()) and
                                      all(code in (0, -15) for code in json.loads(complete.read_text())['children'].values()) and
                                      all((run/'monitor'/file).is_file() and (run/'monitor'/file).stat().st_size > 0
                                          for file in ['cgroups.ndjson','dstat.csv','iostat.log','pidstat.log']))
        receipt['valid']=receipt['valid']and receipt['monitor_valid']
        for file in(run/'monitor').glob('*.ndjson'):
            with file.open('rb')as inp,gzip.open(file.with_suffix(file.suffix+'.gz'),'xb',compresslevel=5)as out:
                while data:=inp.read(1024*1024):out.write(data)
            receipt.setdefault('compressed_telemetry',[]).append({'source':file.name,'source_sha256':sha(file),'compressed':file.name+'.gz','compressed_sha256':sha(file.with_suffix(file.suffix+'.gz'))})
            file.unlink()
    (run/'result.json').write_text(json.dumps(receipt,indent=2,default=str)+'\n')
    print(json.dumps({'case_id':a.case_id,'valid':receipt['valid'],'exit_code':result,'summary':str(run/'summary.json'),'ops_per_second':summary.get('success_ops_per_second')if summary else None}),flush=True)
    return 0 if receipt['valid']else 2

if __name__=='__main__':raise SystemExit(main())

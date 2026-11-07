#!/usr/bin/env python3
"""Own one bounded same-host two-Worker experiment; never alter existing runs."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

SOURCE_SHA = '5693607ffadabd4a450e3bceca93ee7373d8defd'
DEFAULT_ROOT = '/var/tmp/ovsf-manual'
DEFAULT_SOURCE = '/path/to/datasystem'
DEFAULT_RUNTIME = '/var/tmp/ovsf-runtime-20261107'
CPU_SETS = {'coordinator': '32,34', 'worker0': '0,2,4,6', 'worker1': '8,10,12,14'}
SUFFIXES = {'coordinator': 'c', 'worker0': 'w0', 'worker1': 'w1'}
LIVE_STATES = {'active', 'activating', 'deactivating'}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def atomic(path, value):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name + '.')
    temp = Path(name)
    owned = os.fstat(fd)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        d = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        try:
            current = temp.lstat()
        except FileNotFoundError:
            pass
        else:
            if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
                temp.unlink()


def command(argv, check=True, timeout=15, env=None):
    return subprocess.run(argv, capture_output=True, text=True, check=check, timeout=timeout, env=env)


def contained(root, path):
    root = Path(root).absolute()
    path = Path(path).absolute()
    if not path.is_relative_to(root) or path == root:
        raise RuntimeError('Path must be strictly below owned root: ' + str(path))
    for part in [root, *reversed(path.parents), path]:
        if part.is_relative_to(root) and part.is_symlink():
            raise RuntimeError('Symlink in owned path: ' + str(part))
    return path


def unit_identity(name):
    props = 'ActiveState,SubState,MainPID,InvocationID,ExecMainStatus,Description,ControlGroup,CPUQuotaPerSecUSec,MemoryMax,AllowedCPUs,EffectiveCPUs,TasksMax'
    result = command(['systemctl', 'show', name, '--property=' + props], check=False)
    out = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    pid = int(out.get('MainPID') or 0)
    try:
        out['start_ticks'] = Path('/proc/' + str(pid) + '/stat').read_text().split(') ', 1)[1].split()[19]
    except (OSError, IndexError):
        out['start_ticks'] = None
    out['observed_wall_ns'] = time.time_ns()
    return out


def validate_identity(state, record, current):
    if SUFFIXES.get(record['role']) != record['suffix']:
        raise RuntimeError('Unit role/suffix is outside the run contract')
    if record['name'] != 'ovsf-' + state['run_id'] + '-' + record['suffix']:
        raise RuntimeError('Unit name is outside the recorded run')
    if current.get('Description') != state['owner']:
        raise RuntimeError('Refuse unit with different owner: ' + record['name'])
    if not record.get('invocation_id') or current.get('InvocationID') != record['invocation_id']:
        raise RuntimeError('Refuse unit with missing/reused InvocationID: ' + record['name'])
    if (current.get('ActiveState') in LIVE_STATES and int(current.get('MainPID') or 0)
            and int(record['identity'].get('MainPID') or 0)):
        if current['MainPID'] != record['identity']['MainPID'] or current.get('start_ticks') != record['identity'].get('start_ticks'):
            raise RuntimeError('Refuse reused PID/starttime: ' + record['name'])


def stop_units(state):
    owned = [r for r in state['units'] if r.get('launch_returncode') == 0]
    snapshots = {r['name']: unit_identity(r['name']) for r in owned}
    for record in owned:
        validate_identity(state, record, snapshots[record['name']])
    results = []
    for record in reversed(owned):
        current = unit_identity(record['name'])
        validate_identity(state, record, current)
        if current.get('ActiveState') in LIVE_STATES:
            r = command(['systemctl', 'stop', record['name']], check=False, timeout=25)
            results.append({'unit': record['name'], 'exit_code': r.returncode, 'stderr': r.stderr})
            if r.returncode:
                raise RuntimeError('Owned service stop failed: ' + record['name'])
        else:
            results.append({'unit': record['name'], 'already_terminal': True})
    return results


def tcp(port):
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.2):
            return True
    except OSError:
        return False


def available(port):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', port))


def cpu_inventory():
    result = {}
    seen = set()
    for role, cpus in CPU_SETS.items():
        result[role] = []
        for item in cpus.split(','):
            p = Path('/sys/devices/system/cpu/cpu' + item)
            if not p.is_dir():
                raise RuntimeError('Requested CPU is unavailable: ' + item)
            core = (p / 'topology/core_id').read_text().strip()
            package = (p / 'topology/physical_package_id').read_text().strip()
            nodes = sorted(int(n.name[4:]) for n in p.glob('node[0-9]*'))
            if nodes != [0] or (package, core) in seen:
                raise RuntimeError('Expected distinct physical cores on NUMA0: ' + item)
            seen.add((package, core))
            result[role].append({'cpu': int(item), 'package': package, 'core': core, 'numa_nodes': nodes})
    return result


def flags_for(args, runtime, cluster):
    common = {'log_monitor': str(args.trace).lower(), 'v': '1' if args.trace else '0',
              'minloglevel': '0' if args.trace else '2', 'enable_perf_trace_log': str(args.trace).lower(),
              'request_sample_rate': '1' if args.trace else '0',
              'access_sample_rate': '1' if args.trace else '0',
              'diagnostic_sample_rate': '1' if args.trace else '0',
              'enable_urma': 'false', 'enable_rdma': 'false', 'enable_memory_rebalance': 'false',
              'brpc_server_num_threads': '4', 'brpc_max_concurrency': '1024', 'max_log_file_num': '0'}
    if args.trace:
        common.update({k: '1' for k in ('slow_log_process_slower_than', 'slow_log_rpc_slower_than',
                                      'client_slow_log_process_slower_than', 'client_slow_log_rpc_slower_than')})
    coordinator = '127.0.0.1:' + str(args.coordinator_port)
    flags = {'coordinator': {**common, 'coordinator_address': coordinator,
                            'coordinator_raft_initial_peers': '',
                            'coordinator_raft_data_dir': str(runtime / 'coordinator/state'),
                            'log_dir': str(runtime / 'coordinator/logs')}}
    for index, port in enumerate(args.worker_ports):
        role = 'worker' + str(index)
        flags[role] = {**common, 'worker_address': '127.0.0.1:' + str(port),
                       'coordinator_address': coordinator, 'etcd_address': '', 'cluster_name': cluster,
                       'host_id_env_name': 'OVSF_HOST_ID', 'shared_memory_size_mb': '2048',
                       'rocksdb_store_dir': str(runtime / role / 'state'), 'rocksdb_write_mode': 'none',
                       'l2_cache_type': 'none', 'spill_directory': '', 'spill_size_limit': '0',
                       'log_dir': str(runtime / role / 'logs'),
                       'health_check_path': str(runtime / role / 'healthy'),
                       'unix_domain_socket_dir': str(runtime / role / 'uds'),
                       'ipc_through_shared_memory': 'true'}
    return flags


def membership(state):
    probe = state['membership_probe']
    if digest(probe['path']) != probe['sha256']:
        raise RuntimeError('Membership probe changed after deployment')
    env = {**os.environ, **state['probe_environment']}
    r = command([probe['path'], state['coordinator_address'], state['cluster_name'], 'OVSF_HOST_ID',
                 *state['worker_addresses']], check=False, timeout=6, env=env)
    try:
        value = json.loads(r.stdout)
    except json.JSONDecodeError:
        value = {'ready': False, 'parse_error': True, 'stdout_tail': r.stdout[-2000:]}
    value.update(exit_code=r.returncode, observed_wall_ns=time.time_ns(), stderr_tail=r.stderr[-2000:])
    expected = sorted(state['worker_addresses'])
    value['ready'] = (r.returncode == 0 and value.get('ready') is True and value.get('same_host') == expected
                      and value.get('expected') == expected and value.get('other') == []
                      and value.get('sdk_host_id') == state['host_id'])
    return value


def start(args, root, run):
    if run.exists() or run.is_symlink():
        raise RuntimeError('Preserve existing run; choose a new run-id')
    runtime_root = Path(args.runtime_root).absolute()
    runtime = contained(runtime_root, runtime_root / args.run_id)
    if runtime.exists() or runtime.is_symlink():
        raise RuntimeError('Runtime run directory already exists')
    source = Path(args.source_root).resolve()
    if command(['git', '-C', str(source), 'rev-parse', 'HEAD']).stdout.strip() != SOURCE_SHA:
        raise RuntimeError('Source must be the exact pinned SDK build')
    command(['git', '-C', str(source), 'diff', '--quiet', 'HEAD', '--'])
    service, sdk = source / 'output/datasystem/service', source / 'output/cpp/lib'
    bins = {'coordinator': service / 'datasystem_coordinator', 'worker0': service / 'datasystem_worker',
            'worker1': service / 'datasystem_worker'}
    for binary in [*bins.values(), sdk / 'libdatasystem.so']:
        if not binary.is_file():
            raise RuntimeError('Missing exact build artifact: ' + str(binary))
    probe = Path(args.membership_probe or root / 'bin/cluster_membership_probe').resolve()
    if not probe.is_file() or not os.access(probe, os.X_OK):
        raise RuntimeError('Build public membership probe before start: ' + str(probe))
    cores = cpu_inventory()
    ports = [args.coordinator_port, *args.worker_ports]
    for port in ports:
        available(port)
    suffixes = SUFFIXES
    for suffix in suffixes.values():
        if unit_identity('ovsf-' + args.run_id + '-' + suffix).get('ActiveState') in LIVE_STATES:
            raise RuntimeError('Run unit already live')
    run.mkdir(parents=True, exist_ok=False)
    runtime.mkdir(parents=True, exist_ok=False)
    for role in bins:
        for part in ('logs', 'state', 'uds'):
            contained(runtime_root, runtime / role / part).mkdir(parents=True, exist_ok=False)
    (runtime / 'probe-logs').mkdir()
    state_path = run / 'deployment.json'
    cluster = 'ovsf_' + args.run_id.replace('-', '_')
    ld = ':'.join(str(p) for p in [service / 'lib', sdk, Path('/opt/rh/gcc-toolset-15/root/usr/lib64')] if p.is_dir())
    host_id = 'ovsf-same-physical-host-20261107'
    flags = flags_for(args, runtime, cluster)
    state = {'schema_version': 1, 'run_id': args.run_id, 'run_root': str(run), 'task_root': str(root),
             'runtime_root': str(runtime_root), 'runtime_run': str(runtime),
             'owner': 'ovsf-lab:' + args.run_id + ':' + uuid.uuid4().hex,
             'created_wall_ns': time.time_ns(), 'trace': args.trace, 'ready': False,
             'source_root': str(source), 'source_sha': SOURCE_SHA,
             'sdk_library': str((sdk / 'libdatasystem.so').resolve()), 'sdk_sha256': digest(sdk / 'libdatasystem.so'),
             'cluster_name': cluster, 'coordinator_address': '127.0.0.1:' + str(args.coordinator_port),
             'worker_addresses': ['127.0.0.1:' + str(p) for p in args.worker_ports], 'host_id': host_id,
             'membership_probe': {'path': str(probe), 'sha256': digest(probe)}, 'cpu_topology': cores,
             'probe_environment': {'LD_LIBRARY_PATH': ld, 'OVSF_HOST_ID': host_id,
                                    'DATASYSTEM_CLIENT_LOG_DIR': str(runtime / 'probe-logs'),
                                    'DATASYSTEM_LOG_V': '0', 'DATASYSTEM_MIN_LOG_LEVEL': '2',
                                    'DATASYSTEM_LOG_MONITOR_ENABLE': 'false', 'DATASYSTEM_PERF_TRACE_LOG': 'false'},
             'units': [], 'membership_observations': [], 'logs_archived': False}
    atomic(state_path, state)
    try:
        for role, binary in bins.items():
            name = 'ovsf-' + args.run_id + '-' + suffixes[role]
            quota, memory = ('200%', '4G') if role == 'coordinator' else ('400%', '8G')
            argv = ['systemd-run', '--unit=' + name, '--service-type=exec', '--description=' + state['owner'],
                    '--property=CPUQuota=' + quota, '--property=MemoryMax=' + memory,
                    '--property=AllowedCPUs=' + CPU_SETS[role], '--property=TasksMax=4096',
                    '--property=TimeoutStopSec=15', '--property=WorkingDirectory=' + str(runtime),
                    '/usr/bin/env', 'LD_LIBRARY_PATH=' + ld, 'OVSF_HOST_ID=' + host_id,
                    str(binary), *['--' + k + '=' + v for k, v in flags[role].items()]]
            record = {'name': name, 'role': role, 'suffix': suffixes[role], 'binary': str(binary),
                      'binary_sha256': digest(binary), 'flags': flags[role], 'argv': argv,
                      'cpu_quota': quota, 'memory_max': memory, 'allowed_cpus': CPU_SETS[role]}
            state['units'].append(record)
            atomic(state_path, state)
            launch = command(argv, check=False)
            record.update(launch_returncode=launch.returncode, launch_stdout=launch.stdout, launch_stderr=launch.stderr)
            record['identity'] = unit_identity(name)
            record['invocation_id'] = record['identity'].get('InvocationID')
            atomic(state_path, state)
            if launch.returncode:
                raise RuntimeError('Owned unit launch failed: ' + name + ': ' + launch.stderr)
            validate_identity(state, record, record['identity'])
            port = args.coordinator_port if role == 'coordinator' else args.worker_ports[int(role[-1])]
            until = time.monotonic() + args.ready_timeout
            while time.monotonic() < until:
                live = unit_identity(name)
                if live.get('ActiveState') not in {'active', 'activating'}:
                    raise RuntimeError('Owned unit exited before healthy: ' + name)
                validate_identity(state, record, live)
                if not int(record['identity'].get('MainPID') or 0) and int(live.get('MainPID') or 0):
                    record['identity'] = live
                if tcp(port) and (role == 'coordinator' or (runtime / role / 'healthy').is_file()):
                    record['healthy_identity'] = live
                    break
                time.sleep(0.1)
            else:
                raise TimeoutError('TCP/health readiness timed out: ' + name)
            atomic(state_path, state)
        until, consecutive = time.monotonic() + args.ready_timeout, 0
        while time.monotonic() < until:
            observation = membership(state)
            state['membership_observations'] = (state['membership_observations'] + [observation])[-20:]
            atomic(state_path, state)
            consecutive = consecutive + 1 if observation['ready'] else 0
            if consecutive >= 2:
                state['ready'] = True
                state['ready_wall_ns'] = time.time_ns()
                state['readiness_contract'] = 'three owned live units + TCP/Worker health + exact two same-host Coordinator READY members twice; not an ACTIVE hash-ring or placement proof'
                atomic(state_path, state)
                return state
            time.sleep(0.2)
        raise TimeoutError('Exact two-Worker same-host Coordinator membership did not become ready')
    except BaseException as error:
        state['startup_error'] = str(error)
        for record in state['units']:
            if record.get('launch_returncode') == 0:
                (run / (record['role'] + '-failure-journal.txt')).write_text(
                    command(['journalctl', '-u', record['name'], '--no-pager', '-n', '150'], check=False).stdout)
        try:
            state['startup_cleanup'] = stop_units(state)
        except BaseException as cleanup_error:
            state['startup_cleanup_refused_or_failed'] = str(cleanup_error)
        atomic(state_path, state)
        raise


def archive(state, run):
    for record in state['units']:
        current = unit_identity(record['name'])
        if current.get('ActiveState') in LIVE_STATES:
            raise RuntimeError('Stop owned services before archiving runtime files')
    source = contained(Path(state['runtime_root']), Path(state['runtime_run']))
    destination = run / ('runtime-archive-' + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()))
    destination.mkdir(exist_ok=False)
    files, skipped = {}, []
    for path in sorted(source.rglob('*')):
        rel = path.relative_to(source)
        target = destination / rel
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise RuntimeError('Refuse runtime symlink during archive: ' + str(rel))
        if stat.S_ISDIR(mode):
            target.mkdir(exist_ok=False)
        elif stat.S_ISREG(mode):
            before = digest(path)
            shutil.copy2(path, target)
            if digest(path) != before or digest(target) != before:
                raise RuntimeError('Runtime changed during archive: ' + str(rel))
            files[str(rel)] = {'sha256': before, 'bytes': path.stat().st_size}
        else:
            skipped.append({'path': str(rel), 'mode': stat.S_IFMT(mode), 'reason': 'non-regular runtime endpoint preserved, not copied'})
    receipt = {'source': str(source), 'destination': str(destination), 'files': files, 'skipped': skipped,
               'source_preserved': True, 'wall_ns': time.time_ns()}
    atomic(destination / 'archive-manifest.json', receipt)
    state.setdefault('archives', []).append(receipt)
    state['logs_archived'] = True
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('start', 'status', 'stop', 'archive'))
    p.add_argument('--run-id', required=True)
    p.add_argument('--task-root', default=DEFAULT_ROOT)
    p.add_argument('--source-root', default=DEFAULT_SOURCE)
    p.add_argument('--runtime-root', default=DEFAULT_RUNTIME)
    p.add_argument('--membership-probe')
    p.add_argument('--coordinator-port', type=int, default=33811)
    p.add_argument('--worker-ports', type=int, nargs=2, default=[33831, 33832])
    p.add_argument('--ready-timeout', type=float, default=60)
    p.add_argument('--trace', action='store_true')
    args = p.parse_args()
    if not re.fullmatch('[a-z0-9][a-z0-9-]{0,35}', args.run_id):
        p.error('Run ID must be a bounded lowercase identifier')
    ports = [args.coordinator_port, *args.worker_ports]
    if len(set(ports)) != 3 or any(not 1024 < n < 65536 for n in ports):
        p.error('Three distinct non-privileged ports required')
    root = Path(args.task_root).absolute()
    run = contained(root, root / 'runs' / args.run_id)
    root.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(root / 'lifecycle.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, 'a+') as lock:
        if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
            raise RuntimeError('Lifecycle lock must be a regular owned-root file')
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == 'start':
            result = start(args, root, run)
        else:
            if not run.is_dir():
                raise RuntimeError('Recorded run does not exist')
            state = json.loads((run / 'deployment.json').read_text())
            if state['run_id'] != args.run_id or state['run_root'] != str(run) or state['task_root'] != str(root):
                raise RuntimeError('Deployment receipt ownership/path mismatch')
            if args.action == 'status':
                result = {**state, 'observed_units': {r['name']: unit_identity(r['name']) for r in state['units']},
                          'observed_membership': membership(state)}
            elif args.action == 'stop':
                state['stop_results'] = stop_units(state)
                state.update(ready=False, stopped_wall_ns=time.time_ns())
                atomic(run / 'deployment.json', state)
                result = state
            else:
                result = archive(state, run)
                atomic(run / 'deployment.json', state)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

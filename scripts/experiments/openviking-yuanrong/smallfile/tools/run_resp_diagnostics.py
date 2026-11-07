#!/usr/bin/env python3
"""Bracket RESP server command statistics around a separate byte-cache diagnostic."""
import argparse
import json
from pathlib import Path
import re
import sys

from run_matrix import RESP_PORT, execute, write


def fields(path):
    if not path.is_file():
        return {}
    return dict(line.split(':', 1) for line in path.read_text(errors='replace').splitlines() if ':' in line)


def command_counts(path, command):
    data = fields(path).get('cmdstat_' + command, '')
    parsed = {}
    for field in data.split(','):
        key, _, value = field.partition('=')
        if key in {'calls', 'usec', 'rejected_calls', 'failed_calls'} and re.fullmatch(r'\d+', value):
            parsed[key] = int(value)
    return parsed


def normalize(path, backend):
    case = json.loads((path / 'summary.json').read_text())
    statdir = path / 'server-stats'
    op = case['operation']
    before, after = (command_counts(statdir / (when + '-commandstats.txt'), op) for when in ('pre', 'post'))
    call_delta = None
    usec_delta = None
    if 'calls' in before and 'calls' in after and after['calls'] >= before['calls']:
        call_delta = after['calls'] - before['calls']
    if 'usec' in before and 'usec' in after and after['usec'] >= before['usec']:
        usec_delta = after['usec'] - before['usec']
    exact = call_delta == case['success'] and call_delta and usec_delta is not None
    pre_cpu, post_cpu = (fields(statdir / (when + '-cpu.txt')) for when in ('pre', 'post'))
    cpu = {}
    for key in ('used_cpu_sys', 'used_cpu_user'):
        if key in pre_cpu and key in post_cpu:
            delta = float(post_cpu[key]) - float(pre_cpu[key])
            cpu[key] = delta if delta >= 0 else None
    return {'id': path.name, 'backend': backend, 'op': op, 'threads': case['threads'], 'calls': case['success'],
            'matched_command_count': bool(exact), 'reported_command_calls': call_delta,
            'command_mean_us': usec_delta / call_delta if exact else None, 'command_total_us': usec_delta,
            'client_mean_us': case['latency_us']['mean'], 'client_p99_us': case['latency_us']['p99'],
            'server_cpu_delta_seconds': cpu, 'command_counters_pre': before, 'command_counters_post': after,
            'state': 'same_command_population_observed' if exact else 'counter_missing_or_population_mismatch'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--sdk-root', required=True, type=Path)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--dragonfly-io', choices=['uring', 'epoll'], required=True)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9]{2,8}', args.tag):
        parser.error('Use a bounded lowercase ASCII tag')
    root = args.root.resolve()
    out = root / 'diagnostics' / args.tag
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for backend in ('redis', 'valkey', 'dragonfly'):
        run_id = f'{args.tag}-{backend}'
        work = out / run_id
        work.mkdir()
        ctl = [sys.executable, str(root / 'competitor-tools/lifecycle.py'), '--root', str(root)]
        start = ctl + ['start', '--backend', backend, '--run-id', run_id]
        if backend == 'dragonfly':
            start += ['--io-backend', args.dragonfly_io]
        execute(start, work, 'start')
        try:
            for threads in (1, 32):
                for operation in ('get', 'set'):
                    case_id = f'{run_id}-c{threads}-{operation}'
                    argv = [sys.executable, str(root / 'tools/run_case.py'), '--root', str(root),
                            '--sdk-root', str(args.sdk_root), '--case-id', case_id, '--backend', backend,
                            '--port', str(RESP_PORT[backend]), '--threads', str(threads), '--op', operation,
                            '--size', '4096', '--keys', '1024', '--seconds', '3', '--warmup', '1',
                            '--resp-stats', '--monitor', '--server-unit', f'ovsf-resp-{run_id}.service']
                    execute(argv, work, case_id)
                    result = normalize(root / 'cases' / case_id, backend)
                    rows.append(result)
                    print(case_id, result['calls'], result['state'], flush=True)
        finally:
            execute(ctl + ['stop', '--run-id', run_id], work, 'stop')
    write(out / 'resp-breakdown.json', {'schema': 1, 'size_bytes': 4096, 'rows': rows,
                                       'method': 'INFO snapshots after warmup and before postflight. '
                                                 'Cumulative percentiles do not describe this measured window.'})


if __name__ == '__main__':
    main()

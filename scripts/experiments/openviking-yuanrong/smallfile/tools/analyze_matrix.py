#!/usr/bin/env python3
"""Validate the completed matrix and aggregate only observed timing and resource evidence."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import median


def load(path):
    return json.loads(path.read_text())


def counters(raw):
    return {fields[0]: int(fields[1]) for line in raw.splitlines() if len(fields := line.split()) == 2}


def io_bytes(raw):
    if raw is None:
        return None
    totals = {'rbytes': 0, 'wbytes': 0}
    for line in raw.splitlines():
        for value in line.split()[1:]:
            name, _, amount = value.partition('=')
            if name in totals:
                totals[name] += int(amount)
    return totals


def quantile(values, q):
    return sorted(values)[max(0, math.ceil(len(values) * q) - 1)] if values else None


def inside_window(path, summary, result):
    monitor = path / 'monitor'
    start = summary['measure_start_monotonic_ns']
    end = max(c['last_ns'] for c in summary['clients'])
    file = monitor / 'cgroups.ndjson.gz'
    rows = []
    digest = hashlib.sha256()
    with gzip.open(file, 'rb') as stream:
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            if start <= row['monotonic_ns'] <= end:
                rows.append(row)
    expected = next(item for item in result['compressed_telemetry'] if item['compressed'] == file.name)
    if digest.hexdigest() != expected['source_sha256']:
        raise ValueError(f'{path.name}: telemetry content changed')
    units = [*result['server_units_before'], result['unit']]
    observed = [row for row in rows if all(row['units'].get(unit, {}).get('cpu.stat') for unit in units)]
    outcome = {'sample_count': len(rows), 'complete_sample_count': len(observed), 'coverage_seconds': None,
               'roles': {}, 'tool_exit_status': load(monitor / 'completed.json')['children']}
    if len(observed) < 2:
        return outcome
    first, last = observed[0], observed[-1]
    seconds = (last['monotonic_ns'] - first['monotonic_ns']) / 1e9
    if seconds <= 0:
        raise ValueError(f'{path.name}: nonmonotonic cgroup samples')
    outcome.update(coverage_seconds=seconds, first_monotonic_ns=first['monotonic_ns'],
                   last_monotonic_ns=last['monotonic_ns'], coverage_fraction=seconds / summary['elapsed_seconds'])
    by_role = defaultdict(list)
    for unit in units:
        role = 'client' if unit == result['unit'] else 'coordinator' if unit.removesuffix('.service').endswith('-c') else 'data_service'
        by_role[role].append(unit)
    for role, group in by_role.items():
        delta = defaultdict(int)
        io = {'rbytes': 0, 'wbytes': 0}
        for unit in group:
            initial, final = first['units'][unit], last['units'][unit]
            a, b = counters(initial['cpu.stat']), counters(final['cpu.stat'])
            for key in b.keys() & a.keys():
                if b[key] < a[key]:
                    raise ValueError(f'{path.name}: cgroup counter reset for {unit}: {key}')
                delta[key] += b[key] - a[key]
            old_io, new_io = io_bytes(initial['io.stat']), io_bytes(final['io.stat'])
            if old_io is None or new_io is None:
                io = None
            elif io is not None:
                for name in io:
                    io[name] += new_io[name] - old_io[name]
        memory = [sum(int(row['units'][unit]['memory.current']) for unit in group)
                  for row in observed if all(row['units'][unit]['memory.current'] is not None for unit in group)]
        outcome['roles'][role] = {'mean_cpu_cores': delta['usage_usec'] / seconds / 1e6,
                                  'user_cpu_cores': delta['user_usec'] / seconds / 1e6,
                                  'system_cpu_cores': delta['system_usec'] / seconds / 1e6,
                                  'throttled_periods': delta['nr_throttled'], 'total_periods': delta['nr_periods'],
                                  'throttled_usec': delta['throttled_usec'], 'sampled_max_memory_bytes': max(memory) if memory else None,
                                  'io_bytes': io, 'unit_count': len(group)}
    return outcome


def collect(root, tag):
    matrix = root / 'matrix' / tag
    plan = load(matrix / 'plan.json')
    final = load(matrix / 'completed.json')
    intended = [case['id'] for block in plan['blocks'] for case in block['cases']]
    if final['status'] != 'passed' or final['cases'] != intended or len(set(intended)) != plan['expected_cases']:
        raise ValueError('Matrix completion receipt does not match the full declared cohort')
    results = []
    for block in plan['blocks']:
        for case in block['cases']:
            path = root / 'cases' / case['id']
            summary, result = load(path / 'summary.json'), load(path / 'result.json')
            if not result['valid'] or not result['monitor_valid'] or summary['trace_enabled'] or summary['aborted']:
                raise ValueError(f'{path.name}: run status or tracing is invalid for the primary matrix')
            if (summary['size_bytes'], summary['threads'], summary['operation']) != (case['size'], case['threads'], case['op']):
                raise ValueError(f'{path.name}: recorded axes differ from the plan')
            backend = 'yr' if block['variant'].startswith('yr-') else block['variant']
            if summary['backend'] != backend or (backend == 'yr' and summary['mode'] != block['variant'][3:]):
                raise ValueError(f'{path.name}: recorded implementation differs from the plan')
            for name in ['errors', 'mismatches']:
                if summary[name] != 0:
                    raise ValueError(f'{path.name}: nonzero {name}')
            if summary['success'] != summary['latency_us']['count'] or summary['postflight_verified_keys'] != summary['keys']:
                raise ValueError(f'{path.name}: count/payload evidence inconsistent')
            goodput = summary['success'] / summary['elapsed_seconds']
            if not math.isclose(goodput, summary['success_ops_per_second'], rel_tol=1e-9):
                raise ValueError(f'{path.name}: goodput does not match completed objects over wall time')
            monitor = inside_window(path, summary, result)
            results.append({'id': case['id'], 'variant': block['variant'], 'repeat': block['repeat'], 'size': case['size'],
                            'threads': case['threads'], 'op': case['op'], 'success': summary['success'], 'keys': summary['keys'],
                            'elapsed_seconds': summary['elapsed_seconds'], 'ops_per_second': goodput,
                            'mib_per_second': goodput * case['size'] / (1024 ** 2), 'latency_us': summary['latency_us'],
                            'monitor': monitor, 'sampled_latency_count': len(summary['latency_sample']),
                            'first_start_wall_ns': summary['measure_start_wall_ns'], 'binary_sha256': result['binary_sha256'],
                            'p99_low_sample': summary['success'] < 1000})
    if len({row['binary_sha256'] for row in results}) != 1:
        raise ValueError('Primary matrix mixed benchmark binaries')
    by_group = defaultdict(list)
    for row in results:
        by_group[(row['variant'], row['size'], row['threads'], row['op'])].append(row)
    groups = []
    for (variant, size, threads, op), rows in sorted(by_group.items()):
        if len(rows) != plan['arguments']['repeats']:
            raise ValueError('Missing repeat in an intended group')
        metrics = {'ops_per_second': [row['ops_per_second'] for row in rows], 'mib_per_second': [row['mib_per_second'] for row in rows]}
        for field in ['mean', 'p50', 'p95', 'p99', 'max']:
            metrics[field + '_us'] = [row['latency_us'][field] for row in rows]
        for role in ['client', 'coordinator', 'data_service']:
            for field in ['mean_cpu_cores', 'sampled_max_memory_bytes']:
                metrics[role + '_' + field] = [row['monitor']['roles'][role][field] for row in rows
                                                 if role in row['monitor']['roles'] and row['monitor']['roles'][role][field] is not None]
        groups.append({'variant': variant, 'size': size, 'threads': threads, 'op': op, 'repeats': len(rows),
                       'success': sum(row['success'] for row in rows), 'run_ids': [row['id'] for row in rows],
                       'metrics': {name: {'median': median(values), 'min': min(values), 'max': max(values), 'n': len(values)}
                                   if values else {'median': None, 'min': None, 'max': None, 'n': 0} for name, values in metrics.items()},
                       'low_p99_sample_runs': sum(row['p99_low_sample'] for row in rows)})
    return {'schema': 1, 'tag': tag, 'status': 'matrix_verified', 'plan': plan['arguments'], 'total_cases': len(results),
            'successful_objects': sum(row['success'] for row in results), 'grouped_metrics': groups, 'runs': results,
            'wall_seconds': final['seconds'], 'end_utc': final['end_utc'],
            'stats_contract': 'Median/min/max across independent Runs. P99 is per-Run nearest rank, then median across Runs. '
                              'Cgroup CPU/IO deltas use only complete same-host samples inside the measured interval.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    data = collect(args.root, args.tag)
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / 'matrix.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    with (args.output / 'runs.csv').open('x', newline='') as stream:
        names = ['id', 'variant', 'repeat', 'size', 'threads', 'op', 'success', 'keys', 'elapsed_seconds',
                 'ops_per_second', 'mib_per_second', 'mean', 'p50', 'p95', 'p99', 'max', 'p99_low_sample']
        writer = csv.DictWriter(stream, fieldnames=names)
        writer.writeheader()
        for row in data['runs']:
            fields = row | row['latency_us']
            writer.writerow({name: fields[name] for name in names})
    print(data['total_cases'], 'cases;', data['successful_objects'], 'successful objects')


if __name__ == '__main__':
    main()

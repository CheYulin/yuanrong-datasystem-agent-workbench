#!/usr/bin/env python3
"""Pair measured API calls with access roots and verify placement on the same trace."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import sys

TRACE = re.compile(r'\|\s*(sf\d+i\d+;[0-9a-f]{12})\s*\|')
SET_TARGET = re.compile(r'\[Set\] attempt: (\d+), objectKey: ([^,]+), clientId: [^,]+, worker: (127\.0\.0\.1:\d+)')
QUERY_OWNER = re.compile(r'\[TransportGet\]\[Metadata\] Query, meta owner: (127\.0\.0\.1:\d+), key count: (\d+), attempt: (\d+)')
LOCAL_GET = re.compile(r'\[Get\] Local processing done, clientId: [^,]+, objects: (\d+), remoteObjects: (\d+), costUs: (\d+), rc: (.*)')
QUERY_GET = re.compile(r'QueryAndGet done, keyCnt: (\d+), inlineHit: (\d+), miss: (\d+), transport: ([^,]+),.*status: (.*)')
UPDATE_META = re.compile(r'\[Set\] UpdateMeta RPC done, objectKey: ([^,]+), costUs: (\d+), rc: code: \[OK\].*src=(127\.0\.0\.1:\d+), dst=(127\.0\.0\.1:\d+)')
UPDATE_REPLY = re.compile(r'Master (127\.0\.0\.1:\d+) UpdateMeta rsp:')
TRANSPORT = re.compile(r'transportType:([^,}]+)')
PHASES = re.compile(r'latencySummary:\{([^}]*)\}')
ACCESS_KEYS = {'DS_KV_CLIENT_GET', 'DS_KV_CLIENT_SET', 'DS_POSIX_CREATE', 'DS_POSIX_PUBLISH', 'DS_POSIX_GET'}


def describe(values):
    if not values:
        return {'n': 0, 'mean': None, 'p50': None, 'p95': None, 'p99': None, 'min': None, 'max': None}
    ordered = sorted(values)
    pick = lambda q: ordered[math.ceil(q * len(ordered)) - 1]
    return {'n': len(ordered), 'mean': sum(ordered) / len(ordered), 'p50': pick(.5), 'p95': pick(.95),
            'p99': pick(.99), 'min': ordered[0], 'max': ordered[-1]}


def read(path):
    return json.loads(Path(path).read_text())


def official_access_re(analyzer):
    sys.path.insert(0, str(analyzer / 'scripts'))
    try:
        from trace_analysis.ingest.triage import ACCESS_RE
        return ACCESS_RE
    finally:
        sys.path.pop(0)


def log_events(directory, role, access_re):
    events = defaultdict(list)
    for path in sorted(directory.rglob('*.log')):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open(errors='replace') as stream:
            for line_number, line in enumerate(stream, 1):
                trace = TRACE.search(line)
                if trace is None:
                    continue
                location = {'role': role, 'file': str(path.relative_to(directory)), 'line': line_number}
                access = access_re.search(line)
                if access is not None and access[2] in ACCESS_KEYS:
                    phases = PHASES.search(line)
                    phase_map = dict((key, int(value)) for key, value in re.findall(r'([\w.]+):(\d+)', phases[1])) if phases else {}
                    transport = TRANSPORT.search(line)
                    key = re.search(r'Object_key:([^,}]+)', line)
                    event = {'type': 'access', 'api': access[2], 'status': int(access[1]),
                             'duration_us': int(access[3]), 'size': int(access[4]), 'key': key[1] if key else None,
                             'transport': transport[1] if transport else None, 'phases': phase_map}
                elif match := SET_TARGET.search(line):
                    event = {'type': 'set_target', 'attempt': int(match[1]), 'key': match[2], 'worker': match[3]}
                elif match := QUERY_OWNER.search(line):
                    event = {'type': 'metadata_query', 'worker': match[1], 'keys': int(match[2]), 'attempt': int(match[3])}
                elif match := LOCAL_GET.search(line):
                    event = {'type': 'local_get', 'objects': int(match[1]), 'remote_objects': int(match[2]),
                             'duration_us': int(match[3]), 'ok': 'code: [OK]' in match[4]}
                elif match := QUERY_GET.search(line):
                    event = {'type': 'query_and_get', 'keys': int(match[1]), 'inline_hits': int(match[2]),
                             'misses': int(match[3]), 'transport': match[4], 'ok': 'code: [OK]' in match[5]}
                elif match := UPDATE_META.search(line):
                    event = {'type': 'update_meta', 'key': match[1], 'duration_us': int(match[2]),
                             'source_worker': match[3], 'metadata_worker': match[4]}
                elif match := UPDATE_REPLY.search(line):
                    event = {'type': 'update_reply', 'worker': match[1]}
                else:
                    continue
                events[trace[1]].append({**location, **event})
    return events


def unique(events, kind, **conditions):
    matches = [item for item in events if item['type'] == kind and all(item.get(key) == val for key, val in conditions.items())]
    return matches[0] if len(matches) == 1 else None


def analyze(row, access_re):
    summary, state = read(row['summary']), read(row['deployment'])
    role_endpoint = dict(zip(('worker0', 'worker1'), state['worker_addresses'], strict=True))
    endpoint_label = {value: key for key, value in role_endpoint.items()}
    if state['ready'] or not state['stop_results'] or len(state['membership_observations']) < 2:
        raise ValueError('Need stopped diagnostic with observed membership: ' + row['id'])
    scopes = defaultdict(list)
    for role, directory in row['log_roots'].items():
        for trace_id, events in log_events(Path(directory), role, access_re).items():
            scopes[trace_id].extend(events)
    by_prefix = defaultdict(list)
    for trace_id in scopes:
        by_prefix[trace_id.split(';', 1)[0]].append(trace_id)
    calls = []
    for line in Path(row['operations']).read_text().splitlines():
        call = json.loads(line)
        full_ids = by_prefix[call['trace_prefix']]
        report = {'prefix': call['trace_prefix'], 'thread': call['thread'], 'index': call['index'],
                  'app_us': call['latency_us'], 'app_status': call['status'], 'api_ok': call['api_ok'],
                  'payload_ok': call['payload_ok'], 'trace_id': None, 'sdk_us': None, 'delta_us': None,
                  'transport': None, 'root': None, 'bound_worker': 'worker' + str(call['thread'] % 2),
                  'data_worker': None, 'metadata_worker': None, 'phase_us': {}, 'placement_validated': False}
        if len(full_ids) != 1:
            report['state'] = 'no_trace' if not full_ids else 'ambiguous_trace'
            calls.append(report)
            continue
        trace_id = full_ids[0]
        events = scopes[trace_id]
        operation = summary['operation']
        root = unique(events, 'access', role='client', api='DS_KV_CLIENT_' + operation.upper(), key=call['key'])
        if root is None:
            report['state'] = 'missing_or_multiple_access_roots'
            calls.append(report)
            continue
        report.update(state='matched', trace_id=trace_id, sdk_us=root['duration_us'],
                      delta_us=report['app_us'] - root['duration_us'], transport=root['transport'],
                      root={key: root[key] for key in ('role', 'file', 'line', 'api', 'size', 'status')},
                      phase_us=root['phases'])
        app_ok = call['api_ok'] and call['payload_ok'] and root['status'] == 0 and root['size'] == summary['size_bytes']
        if operation == 'set':
            selected = unique(events, 'set_target', key=call['key'])
            publish = unique(events, 'access', api='DS_POSIX_PUBLISH', key=call['key'], status=0)
            update = unique(events, 'update_meta', key=call['key'])
            if publish is not None:
                report['data_worker'] = publish['role']
                report['publish'] = {key: publish[key] for key in ('role', 'file', 'line', 'duration_us')}
            if update is not None and unique(events, 'update_reply', worker=update['metadata_worker']) is not None:
                report['metadata_worker'] = endpoint_label.get(update['metadata_worker'])
                report['metadata_update'] = {key: update[key] for key in ('role', 'file', 'line', 'duration_us')}
            correct_worker = report['metadata_worker'] if summary['mode'] == 'meta' else report['bound_worker']
            report['placement_validated'] = bool(app_ok and selected and correct_worker and publish and
                                                  endpoint_label.get(selected['worker']) == correct_worker == publish['role'])
        elif summary['mode'] == 'local':
            found = unique(events, 'local_get', objects=1, remote_objects=0, ok=True)
            if found is not None:
                report['data_worker'] = found['role']
                report['local_get'] = {key: found[key] for key in ('role', 'file', 'line', 'duration_us')}
                report['placement_validated'] = bool(app_ok and found['role'] == report['bound_worker'])
        else:
            ingress = unique(events, 'metadata_query', keys=1)
            data = unique(events, 'query_and_get', keys=1, inline_hits=1, misses=0, ok=True)
            if ingress is not None:
                report['metadata_worker'] = endpoint_label.get(ingress['worker'])
            if data is not None:
                report['data_worker'] = data['role']
                report['query_and_get'] = {key: data[key] for key in ('role', 'file', 'line', 'transport')}
            report['placement_validated'] = bool(app_ok and data and report['metadata_worker'] == data['role'])
        calls.append(report)
    if len({x['prefix'] for x in calls}) != len(calls) or len(calls) != summary['success']:
        raise ValueError('Measured call manifest mismatch: ' + row['id'])
    matched = [call for call in calls if call['state'] == 'matched']
    phase_values = defaultdict(list)
    for call in matched:
        for phase, duration in call['phase_us'].items():
            phase_values[phase].append(duration)
    witnessed = [call for call in matched if call['placement_validated']]
    remote_meta = sum(call['metadata_worker'] is not None and call['metadata_worker'] != call['data_worker'] for call in witnessed)
    placement = {'validated': len(witnessed), 'unverified': len(calls) - len(witnessed),
                 'data_workers': dict(Counter(call['data_worker'] for call in witnessed)),
                 'metadata_workers': dict(Counter(call['metadata_worker'] for call in witnessed if call['metadata_worker'])),
                 'cross_bound_data_workers': sum(call['data_worker'] != call['bound_worker'] for call in witnessed),
                 'remote_metadata_worker': remote_meta}
    return {'id': row['id'], 'mode': summary['mode'], 'operation': summary['operation'], 'size_bytes': summary['size_bytes'],
            'clients': summary['threads'], 'total_calls': len(calls), 'matched_calls': len(matched),
            'root_state_counts': dict(Counter(call['state'] for call in calls)), 'placement': placement,
            'app_us': describe([call['app_us'] for call in matched]), 'sdk_us': describe([call['sdk_us'] for call in matched]),
            'delta_us': describe([call['delta_us'] for call in matched]),
            'outside_parent_beyond_1us': sum(call['delta_us'] < -1 for call in matched),
            'sdk_share_of_app': describe([call['sdk_us'] / call['app_us'] for call in matched if call['app_us'] > 0]),
            'root_transport': dict(Counter(call['transport'] or 'unobserved' for call in matched)),
            'phase_us': {key: describe(values) for key, values in sorted(phase_values.items())},
            'calls': calls}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--spec', required=True, type=Path)
    parser.add_argument('--analyzer-source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    spec = read(args.spec)
    matcher = official_access_re(args.analyzer_source)
    runs = [analyze(row, matcher) for row in spec['runs'] if row['profile'] == 'diagnostic']
    result = {'schema': 1, 'runtime_head': spec['runtime_head'], 'runs': runs,
              'method': 'Same Run, exact benchmark prefix, complete Trace ID, unique SDK access, exact operation and key. '
                        'Phase distributions overlap and are not summed. Remote metadata means peer Worker on the same host.'}
    with args.output.open('x') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    for run in runs:
        print(run['id'], run['matched_calls'], '/', run['total_calls'], 'paired,', run['placement'], 'observed')


if __name__ == '__main__':
    main()

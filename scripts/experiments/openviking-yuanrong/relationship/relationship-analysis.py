#!/usr/bin/env python3
"""Reproduce the binding-to-Provider performance comparison from the frozen perf02 logs."""
import argparse
from collections import Counter
import hashlib
import json
from math import ceil, fsum
from pathlib import Path
from statistics import correlation, median

QUERY_OPS = ('ls', 'tree', 'glob', 'grep')
OPS = ('read', *QUERY_OPS)
CONCURRENCY = (1, 4, 16)
STATE_BYTES = 398272


def nearest_rank(values, probability):
    return sorted(values)[ceil(len(values) * probability) - 1]


def binding_window(row):
    return row['start_monotonic_ns'], row['start_monotonic_ns'] + row['duration_ns']


def containing_windows(windows, callbacks):
    windows = sorted(windows)
    current = []
    offset = 0
    for callback in sorted(callbacks, key=lambda row: row['start_monotonic_ns']):
        start, end = (callback[key] for key in ('start_monotonic_ns', 'end_monotonic_ns'))
        while offset < len(windows) and windows[offset][0] <= start:
            current.append(windows[offset])
            offset += 1
        current = [window for window in current if window[1] >= start]
        yield callback, [index for _, stop, index in current if stop >= end]


def build(results):
    manifest = json.loads((results / 'EXPORT-MANIFEST.json').read_text())
    expected = {row['path']: row['sha256'] for row in manifest['files']}
    input_hashes = {}

    def rows(run, filename):
        name = f'runs/{run}/{filename}'
        data = (results / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == expected[name], name
        input_hashes[name] = digest
        return [json.loads(line) for line in data.splitlines()]

    measurements = []
    paired = {op: [] for op in QUERY_OPS}
    pair_summary = []
    cohorts = []
    bypass_reads = 0
    for mode in ('off', 'dynamic'):
        for repeat in (1, 2, 3):
            run = f'perf02-{mode}-r{repeat:02}'
            operations = rows(run, 'operations.jsonl')
            callbacks = rows(run, 'provider-callbacks.jsonl') if mode == 'dynamic' else []
            assert len(operations) == 10510 and all(row['status'] == 'ok' for row in operations)
            assert len(callbacks) == (8960 if mode == 'dynamic' else 0)
            assert len({row['sequence'] for row in callbacks}) == len(callbacks)
            used = set()
            for concurrency in CONCURRENCY:
                warm = [row for row in operations if row['phase'] == 'warm' and row['concurrency'] == concurrency]
                count = 100 * concurrency
                assert Counter(row['operation'] for row in warm) == dict.fromkeys(OPS, count)
                for op in OPS:
                    latencies = [row['duration_ns'] / 1e6 for row in warm if row['operation'] == op]
                    measurements.append({'run':run, 'mode':mode, 'repeat':repeat, 'concurrency':concurrency,
                                         'op':op, 'count':count, 'p50_ms':nearest_rank(latencies,.5),
                                         'p99_ms':nearest_rank(latencies,.99)})
                if mode == 'off':
                    continue
                windows = [(*binding_window(row), index) for index, row in enumerate(warm)]
                begin = min(start for start, _, _ in windows)
                end = max(stop for _, stop, _ in windows)
                observed = [row for row in callbacks if begin <= row['start_monotonic_ns'] and row['end_monotonic_ns'] <= end]
                assert len(observed) == 4 * count
                assert not used.intersection(row['sequence'] for row in observed)
                used.update(row['sequence'] for row in observed)
                assert all(row['operation']=='hget' and row['status']==0 and row['state_read_bytes']==STATE_BYTES
                           and row['output_bytes']>0 and row['audit_emit_in_duration'] is False for row in observed)
                assert len({row['pid'] for row in observed}) == 1
                assert all(abs(row['duration_us'] - (row['end_monotonic_ns']-row['start_monotonic_ns'])/1000)<.001
                           for row in observed)
                matched = list(containing_windows(windows, observed))
                choices = Counter(sum(warm[i]['operation'] in QUERY_OPS for i in indices) for _, indices in matched)
                assert not choices[0], (run, concurrency, choices)
                sums = {
                    'lock': fsum(row['lock_wait_us'] for row in observed),
                    'sdk': fsum(row['owner_get_us']+row['state_get_us'] for row in observed),
                    'decode': fsum(row['decode_us'] for row in observed),
                }
                callback_total = fsum(row['duration_us'] for row in observed)
                binding_total = fsum(row['duration_ns']/1000 for row in warm if row['operation'] in QUERY_OPS)
                sums['callback_other'] = callback_total - fsum(sums.values())
                sums['binding_other'] = binding_total - callback_total
                assert all(value >= 0 for value in sums.values())
                cohorts.append({'run':run, 'repeat':repeat, 'concurrency':concurrency,
                                'query_count':4*count,'callback_count':len(observed),
                                'contained_by_query_counts':dict(sorted(choices.items())),
                                'mean_ms':{phase:value/(4*count*1000) for phase,value in sums.items()},
                                'sdk_share':sums['sdk']/binding_total, 'lock_share':sums['lock']/binding_total})
                if concurrency != 1:
                    continue
                assert all(len(indices) == 1 for _, indices in matched)
                found = {indices[0]: callback for callback, indices in matched}
                assert len(found) == len(matched)
                assert all((i in found)==(row['operation'] in QUERY_OPS) for i,row in enumerate(warm))
                bypass_reads += sum(row['operation']=='read' for row in warm)
                for op in QUERY_OPS:
                    points = []
                    for i, row in enumerate(warm):
                        if row['operation'] != op:
                            continue
                        callback = found[i]
                        app = row['duration_ns']/1e6
                        cb = callback['duration_us']/1000
                        sdk = (callback['owner_get_us']+callback['state_get_us'])/1000
                        assert 0 < sdk <= cb <= app
                        points.append([cb, app, sdk, callback['decode_us']/1000, repeat, row['iteration']])
                    assert len(points)==count
                    paired[op].extend(points)
                    pair_summary.append({
                        'op':op, 'repeat':repeat, 'count':count,
                        'binding_p50_ms':nearest_rank([row[1] for row in points],.5),
                        'provider_p50_ms':nearest_rank([row[0] for row in points],.5),
                        'sdk_p50_ms':nearest_rank([row[2] for row in points],.5),
                        'median_provider_share':median(row[0]/row[1] for row in points),
                        'median_sdk_share':median(row[2]/row[1] for row in points),
                        'pearson':correlation([row[0] for row in points],[row[1] for row in points]),
                    })
    assert bypass_reads == 300 and sum(map(len, paired.values())) == 1200 and len(cohorts) == 9
    return {'schema':1, 'run_scope':'perf02, stable warm RAGFS Python binding calls, same Linux host',
            'state_read_bytes':STATE_BYTES,'bypass_reads_c1':bypass_reads,
            'pair_columns':['provider_ms','binding_ms','owner_plus_state_get_ms','decode_ms','repeat','iteration'],
            'pairing_basis':'Strict same-process monotonic time containment, unique single-inflight at c1 only; no propagated request ID.',
            'cohort_basis':'Same warm run window, sums per query count. Higher concurrency window overlap prevents per-call assignment.',
            'paired':paired,'pair_summary':pair_summary,'cohorts':cohorts,'measurements':measurements,'input_sha256':input_hashes}


def jsonl(path):
    payload = path.read_bytes()
    return [json.loads(line) for line in payload.splitlines() if line.strip()], hashlib.sha256(payload).hexdigest()


def interval_union(intervals):
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return sum(end - start for start, end in merged)


def observe_http(label, route_path, audit_path):
    requests, routes_sha256 = jsonl(Path(route_path))
    callbacks, audit_sha256 = jsonl(Path(audit_path))
    audited = []
    for callback in callbacks:
        start, end = callback['start_monotonic_ns'], callback['end_monotonic_ns']
        assert start < end and abs((end - start) / 1000 - callback['duration_us']) < 1e-6
        audited.append((start, end, callback['operation']))
    result = []
    for request in requests:
        if request['path'] != '/api/v1/content/read' and request['step'] not in {'tree-warm', 'glob-warm', 'grep-warm'}:
            continue
        start = request['start_monotonic_ns']
        end = start + request['duration_ns']
        assert start < end <= request['end_monotonic_ns']
        contained = [(lo, hi, op) for lo, hi, op in audited if start <= lo < hi <= end]
        crossing = sum(lo < end and start < hi and not (start <= lo < hi <= end)
                       for lo, hi, _ in audited)
        union_ns = interval_union((lo, hi) for lo, hi, _ in contained)
        assert 0 <= union_ns <= request['duration_ns']
        result.append({
            'step': request['step'],
            'method': request['method'],
            'endpoint': request['path'],
            'http_status': request['http_status'],
            'http_client_ns': request['duration_ns'],
            'provider_fully_contained_count': len(contained),
            'provider_fully_contained_operations': dict(Counter(op for _, _, op in contained)),
            'provider_boundary_crossing_count': crossing,
            'provider_audited_union_ns': union_ns,
            'provider_audited_union_share': union_ns / request['duration_ns'],
        })
    assert len(result) == 8
    return {
        'label': label,
        'route_log_sha256': routes_sha256,
        'provider_audit_sha256': audit_sha256,
        'steps': result,
    }


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    http = parser.add_mutually_exclusive_group()
    http.add_argument('--http-overlap', type=Path, help='Existing sanitized HTTP overlap receipt')
    http.add_argument('--http-run', nargs=3, action='append', metavar=('LABEL','ROUTE_JSONL','PROVIDER_JSONL'))
    args=parser.parse_args()
    data=build(args.results)
    if args.http_overlap:
        receipt = args.http_overlap.read_bytes()
        data['http_overlap'] = json.loads(receipt)
        assert data['http_overlap']['evidence_kind'] == 'same-host temporal co-occurrence, no request attribution'
        data['http_overlap_receipt_sha256'] = hashlib.sha256(receipt).hexdigest()
    if args.http_run:
        data['http_overlap'] = {'evidence_kind':'same-host temporal co-occurrence, no request attribution',
                                'runs':[observe_http(*run) for run in args.http_run]}
    with args.output.open('x',encoding='utf-8') as output:
        json.dump(data,output,ensure_ascii=False,separators=(',',':'))
        output.write('\n')

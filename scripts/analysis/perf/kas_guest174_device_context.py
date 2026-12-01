"""Join owned Checkpoint spans to the one-second device samples from the same run."""
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from statistics import median
import argparse
import json
import re

from log_phases import owns, rpc_blocks, time_ns


SECOND = 10**9
PHASES = {
    'checkpoint': 'sandbox-checkpoint',
    'preparation': 'sandbox-snapshot',
    'local_metadata': 'checkpoint-control-local-metadata',
    'resume': 'checkpoint-control-resume',
    'upload': 'checkpoint-sync-upload',
}
PREPARATION_SPANS = {
    'create_fc': 'create-snapshot-fc',
    'memory': 'process-memory',
    'export_rootfs': 'cow-export',
}
FC_DIRTY_MEMORY = re.compile(r"'get dirty memory' VMM action took (\d+) us\.")


def read_device(raw):
    samples = {}
    duplicates = set()
    timestamp = None
    columns = None
    for line in raw.decode().splitlines():
        if re.match(r'^\d{4}-\d\d-\d\dT', line):
            timestamp = int(datetime.strptime(line, '%Y-%m-%dT%H:%M:%S%z').timestamp())
            columns = None
        elif line.startswith('Device'):
            columns = line.split()[1:]
        elif line.startswith('sda '):
            assert timestamp is not None and columns
            values = dict(zip(columns, map(float, line.split()[1:])))
            assert len(values)==len(columns)
            if timestamp in samples:
                duplicates.add(timestamp)
                del samples[timestamp]
            elif timestamp not in duplicates:
                samples[timestamp] = values
    return samples, sorted(duplicates)


def device_context(span, samples):
    start, end = span['start_ns'], span['end_ns']
    assert end > start and span['status'] != 2
    samples_used = []
    for timestamp in range(start // SECOND + 1, (end - 1) // SECOND + 2):
        overlap = min(end, timestamp * SECOND) - max(start, (timestamp - 1) * SECOND)
        if timestamp in samples:
            samples_used.append((overlap, samples[timestamp]))
    weight = sum(overlap for overlap, _ in samples_used)
    if weight != end - start:
        return dict(samples=len(samples_used), coverage=weight / (end - start))
    return {
        'samples': len(samples_used),
        'coverage': 1.0,
        **{name: sum(overlap * sample[field] for overlap, sample in samples_used) / weight
           for name, field in (('util_pct', '%util'), ('write_await_ms', 'w_await'), ('write_mib_s', 'wMB/s'))},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('logs', type=Path)
    parser.add_argument('--prefix', action='store_true')
    parser.add_argument('--profile-prefix', default='gion174')
    parser.add_argument('--firecracker-dirty', action='store_true', help='match VMM dirty-memory logs to the snapshot preparation interval')
    parser.add_argument('--expected-pairs', type=int, default=40)
    args = parser.parse_args()
    summary_raw = (args.run / 'summary.json').read_bytes()
    summary = json.loads(summary_raw)
    count = summary['pairs_complete']
    if not args.prefix:
        assert summary['status'] == 'PASS' and count == summary['pairs_planned'] == args.expected_pairs
    assert count > 0
    selected = [r for r in summary['snapshot_write'] if r['pair'] <= count]
    assert len(selected) == count * 2 and all(r['byte_correct'] and r['snapshot_cleanup'] for r in selected)
    trace = (args.run / 'spans.jsonl').read_bytes()
    if args.prefix and not trace.endswith(b'\n'):
        trace = trace.rsplit(b'\n', 1)[0] + b'\n'
    by_trace = defaultdict(list)
    for line in trace.splitlines():
        span = json.loads(line)
        by_trace[span['trace']].append(span)
    roots = [span for spans in by_trace.values() for span in spans if span['name'] == PHASES['checkpoint']]
    device = (args.run / 'device-iostat.log').read_bytes()
    device_source=device
    if args.prefix and not device_source.endswith(b'\n'):
        device_source=device_source.rsplit(b'\n',1)[0]+b'\n'
    device_samples, ambiguous_timestamps = read_device(device_source)
    used = set()
    rows = []
    for write in selected:
        suffix = {'yuanrong': 'yr', 'mooncake': 'mc'}[write['provider']]
        profile = f"{args.profile_prefix}-{write['pair']:02d}-{suffix}"
        source = json.loads((args.run / f'{profile}-written.json').read_bytes())
        block, = rpc_blocks((args.logs / profile / 'logs' / 'orchestrator.log').read_text().splitlines(), 'Checkpoint')
        assert owns(block, source['source_id'])
        lo, hi = time_ns(block[0]) - 5_000_000, time_ns(block[-1]) + 5_000_000
        root, = (r for r in roots if lo <= r['start_ns'] < r['end_ns'] <= hi)
        assert root['trace'] not in used
        used.add(root['trace'])
        spans = by_trace[root['trace']]
        row = {key: write[key] for key in ('provider', 'pair', 'variant', 'order_position', 'snapshot_ns')}
        for phase, name in PHASES.items():
            matched = [s for s in spans if s['name'] == name]
            if not matched and phase == 'local_metadata':
                continue
            span, = matched
            assert root['start_ns'] <= span['start_ns'] < span['end_ns'] <= root['end_ns']
            row[phase] = dict(start_ns=span['start_ns'], end_ns=span['end_ns'],
                              duration_ns=span['end_ns'] - span['start_ns'], **device_context(span, device_samples))
        preparation = row['preparation']
        previous = preparation['start_ns']
        stages = {}
        for phase, name in PREPARATION_SPANS.items():
            span, = (s for s in spans if s['name'] == name)
            start, end = span['start_ns'], span['end_ns']
            assert previous <= start < end <= preparation['end_ns'] and span['status'] != 2
            stages[phase] = dict(start_ns=start, end_ns=end, duration_ns=end-start,
                                 prior_gap_ns=start-previous)
            previous = end
        post_export = preparation['end_ns']-previous
        assert sum(s['duration_ns']+s['prior_gap_ns'] for s in stages.values())+post_export==preparation['duration_ns']
        row['preparation_timeline'] = dict(stages=stages, after_rootfs_export_ns=post_export)
        if args.firecracker_dirty:
            start, end = stages['create_fc']['end_ns'], stages['memory']['start_ns']
            calls = [int(match[1]) * 1000 for line in block if (match := FC_DIRTY_MEMORY.search(line))
                     and start <= time_ns(line) <= end]
            assert len(calls) <= 1 and all(0 < elapsed <= end - start for elapsed in calls)
            row['preparation_timeline']['firecracker_dirty_memory_ns'] = calls[0] if calls else None
        rows.append(row)
    paired = defaultdict(dict)
    for row in rows:
        paired[row['pair']][row['provider']] = row
    for pair in paired.values():
        assert set(pair) == {'yuanrong', 'mooncake'}
        assert pair['yuanrong']['variant'] == pair['mooncake']['variant']
    groups = []
    for variant in ('baseline', 'borrowed'):
        for phase in PHASES:
            members = [pair for pair in paired.values() if pair['yuanrong']['variant'] == variant
                       and all(phase in row and row[phase]['coverage'] == 1 for row in pair.values())]
            if not members:
                continue
            groups.append(dict(variant=variant, phase=phase, pairs=len(members),
                               medians={side: {field: median(pair[side][phase][field] for pair in members)
                                               for field in ('util_pct', 'write_await_ms')}
                                        for side in ('yuanrong', 'mooncake')}))
    print(json.dumps(dict(pairs=count, sampling='sda / 1s', summary_sha256=sha256(summary_raw).hexdigest(),
                          device_sha256=sha256(device).hexdigest(), trace_sha256=sha256(trace).hexdigest(),
                          excluded_duplicate_second_timestamps=ambiguous_timestamps, groups=groups, rows=rows), indent=2))


if __name__ == '__main__':
    main()

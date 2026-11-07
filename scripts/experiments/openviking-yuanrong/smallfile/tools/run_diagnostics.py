#!/usr/bin/env python3
"""Collect separate, complete logical Runs for SDK access and placement analysis."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RUNTIME_HEAD = '5693607ffadabd4a450e3bceca93ee7373d8defd'
SOURCE_BASE = 'e01cbd102eed17ea5488dca21f3234d2e29884b7'


def invoke(argv, directory, stage):
    with (directory / (stage + '.stdout')).open('x') as out, (directory / (stage + '.stderr')).open('x') as err:
        result = subprocess.run(argv, stdout=out, stderr=err, check=False)
    if result.returncode:
        reason = (directory / (stage + '.stderr')).read_text(errors='replace')[-1800:]
        raise RuntimeError(f'{stage} failed with {result.returncode}: {reason}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--sdk-root', type=Path, required=True)
    parser.add_argument('--shape', action='append', required=True, metavar='BYTES:CLIENTS:CALLS_PER_CLIENT')
    parser.add_argument('--keys', type=int, default=32)
    parser.add_argument('--modes', nargs='+', choices=['local', 'meta'], default=['local', 'meta'])
    parser.add_argument('--operations', nargs='+', choices=['get', 'set'], default=['get', 'set'])
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9]{2,7}', args.tag):
        parser.error('Use 2–7 lowercase ASCII characters for the run tag')
    try:
        shapes = [tuple(int(x) for x in shape.split(':')) for shape in args.shape]
        for size, clients, calls in shapes:
            if not 32 <= size <= 1048576 or not 1 <= clients <= min(32, args.keys) or not 1 <= calls <= 1000:
                raise ValueError('Diagnostic shape exceeds bounds')
    except ValueError as error:
        parser.error(str(error))
    root = args.root.resolve()
    suite = root / 'diagnostics' / args.tag
    suite.mkdir(parents=True, exist_ok=False)
    spec = {'schema_version': 1, 'runtime_head': RUNTIME_HEAD, 'source_base': SOURCE_BASE, 'runs': []}
    for mode in args.modes:
        for size, clients, calls in shapes:
            for operation in args.operations:
                run_id = f'{args.tag}-{mode}-s{size}-c{clients}-{operation}'
                attempt = suite / run_id
                attempt.mkdir()
                lifecycle = [sys.executable, str(root / 'deployment-tools/lifecycle.py')]
                deployment_args = ['--task-root', str(root), '--source-root', str(args.sdk_root), '--run-id', run_id]
                invoke(lifecycle + ['start', *deployment_args, '--trace'], attempt, 'start')
                try:
                    command = [sys.executable, str(root / 'tools/run_case.py'), '--root', str(root),
                               '--sdk-root', str(args.sdk_root), '--case-id', run_id, '--backend', 'yr', '--mode', mode,
                               '--port', '33831', '--alternate-port', '33832', '--op', operation, '--size', str(size),
                               '--threads', str(clients), '--keys', str(args.keys), '--warmup', '0', '--seconds', '1',
                               '--iterations', str(calls), '--trace']
                    for role in ('w0', 'w1', 'c'):
                        command.extend(['--server-unit', f'ovsf-{run_id}-{role}.service'])
                    invoke(command, attempt, 'case')
                finally:
                    invoke(lifecycle + ['stop', *deployment_args], attempt, 'stop')
                deployment_path = root / 'runs' / run_id / 'deployment.json'
                deployment = json.loads(deployment_path.read_text())
                case = root / 'cases' / run_id
                result = json.loads((case / 'result.json').read_text())
                summary = json.loads((case / 'summary.json').read_text())
                if not result['valid'] or summary['success'] != clients * calls:
                    raise RuntimeError('Diagnostic work did not meet its declared sample count')
                runtime = Path(deployment['runtime_run'])
                spec['runs'].append({'id': run_id, 'profile': 'diagnostic', 'writers_stopped': True,
                                     'process_exit_code': result['exit_code'], 'summary': str(case / 'summary.json'),
                                     'operations': str(case / 'operations.ndjson'), 'deployment': str(deployment_path),
                                     'log_roots': {'client': str(case / 'client-logs'),
                                                   'worker0': str(runtime / 'worker0/logs'),
                                                   'worker1': str(runtime / 'worker1/logs'),
                                                   'coordinator': str(runtime / 'coordinator/logs')},
                                     'metadata': {'implementation': 'KVClient raw byte object',
                                                  'local_cache': mode == 'local',
                                                  'placement': 'bound-worker' if mode == 'local' else 'meta-owner',
                                                  'size': f'{size} bytes', 'load': operation.upper(),
                                                  'client_shape': f'1 process, {clients} independent clients, batch1'}})
                (suite / 'run-spec.json').write_text(json.dumps(spec, indent=2) + '\n')
                print(run_id, summary['success'], 'calls, all values checked, services stopped', flush=True)


if __name__ == '__main__':
    main()

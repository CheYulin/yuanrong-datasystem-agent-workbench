#!/usr/bin/env python3
"""Export a private, portable copy of stopped synthetic diagnostic Runs."""
import argparse
import hashlib
import json
import re
import tarfile
from pathlib import Path


def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            hasher.update(block)
    return hasher.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--spec', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root, spec_path = args.root.resolve(strict=True), args.spec.resolve(strict=True)
    spec = json.loads(spec_path.read_text())
    seen = set()
    members = []
    for row in spec['runs']:
        run_id = row['id']
        if not re.fullmatch('[a-z0-9][a-z0-9-]{0,35}', run_id) or run_id in seen:
            raise ValueError(f'Invalid/duplicate Run ID: {run_id}')
        seen.add(run_id)
        if row['writers_stopped'] is not True or row['process_exit_code'] != 0:
            raise ValueError(f'Run is not a completed diagnostic: {run_id}')
        state_path = Path(row['deployment']).resolve(strict=True)
        if state_path != root / 'runs' / run_id / 'deployment.json':
            raise ValueError(f'Deployment path mismatch for {run_id}')
        state = json.loads(state_path.read_text())
        if state.get('ready') or not state.get('stop_results') or state['run_id'] != run_id:
            raise ValueError(f'Deployment has no stopped receipt: {run_id}')
        case = root / 'cases' / run_id
        runtime = Path(state['runtime_run']).resolve(strict=True)
        expected = {'client': case / 'client-logs', 'worker0': runtime / 'worker0/logs',
                    'worker1': runtime / 'worker1/logs', 'coordinator': runtime / 'coordinator/logs'}
        if {k: Path(v).resolve(strict=True) for k, v in row['log_roots'].items()} != expected:
            raise ValueError(f'Log locations differ from the owned deployment: {run_id}')
        for role, directory in expected.items():
            for file in sorted(directory.rglob('*')):
                if file.is_symlink():
                    target = file.resolve(strict=True)
                    if not target.is_relative_to(directory) or not target.is_file():
                        raise ValueError(f'Log symlink escapes the Run: {file}')
                    continue
                if file.is_file():
                    members.append((file, f'runs/{run_id}/logs/{role}/{file.relative_to(directory)}'))
        for name in ['summary.json', 'operations.ndjson', 'result.json']:
            members.append((case / name, f'runs/{run_id}/{name}'))
        members.append((state_path, f'runs/{run_id}/deployment.json'))
    members.append((spec_path, 'run-spec.remote.json'))
    if not seen:
        raise ValueError('No diagnostic Runs')
    inventory = {name: {'sha256': digest(path), 'bytes': path.stat().st_size} for path, name in members}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(args.output, 'x:gz', compresslevel=4) as archive:
        for path, name in members:
            archive.add(path, arcname=name, recursive=False)
            if digest(path) != inventory[name]['sha256']:
                raise RuntimeError(f'Log changed after its stop receipt: {name}')
    receipt = {'archive_sha256': digest(args.output), 'archive_bytes': args.output.stat().st_size,
               'runs': sorted(seen), 'members': inventory, 'scope': 'private synthetic workload log copy; no runtime state'}
    args.output.with_suffix('.receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(len(seen), 'Runs;', len(members), 'files;', receipt['archive_bytes'], 'compressed bytes')


if __name__ == '__main__':
    main()

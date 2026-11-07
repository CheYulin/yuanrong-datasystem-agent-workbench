#!/usr/bin/env python3
"""Disposable independent checks for the owned final-delivery addendum."""
import copy
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'publish-tools'
sys.path.insert(0, str(TOOLS))
from common import NEW_ASSETS, NEW_PAGE, RELATED, META, MARKER


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(root, name, data):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data.encode() if isinstance(data, str) else data)
    return p


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def inventory(root):
    return {str(p.relative_to(root)): digest(p) for p in root.rglob('*') if p.is_file()}


def execute(args, okay=True):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)
    assert (r.returncode == 0) == okay, (args, r.returncode, r.stdout[-2000:], r.stderr[-3000:])
    return r


def main():
    started = time.monotonic()
    root = Path(tempfile.mkdtemp(prefix='ovyr-addendum-independent-', dir='/tmp'))
    base = root / 'base'
    incoming = base / 'incoming'
    incoming.mkdir(parents=True)
    backlink = '../' + NEW_PAGE + '?v=original-fixture'
    sections = ''.join('<section id="s%d"><h2>%d. Chapter</h2></section>' % (i, i) for i in range(1, 7))
    put(incoming, NEW_PAGE, '<html><main>' + sections + '</main></html>\n')
    put(incoming, NEW_ASSETS + '/data.json', '{"immutable":"actual-model-fixture"}\n')
    put(incoming, NEW_ASSETS + '/data.js', 'window.DATA={immutable:true};\n')
    put(incoming, NEW_ASSETS + '/trace-report/retained.html', '<html>unchanged Trace fixture</html>\n')
    put(incoming, NEW_ASSETS + '/reproducible-scripts-006.tar.gz', gzip.compress(b'immutable original006', mtime=0))
    related_paths = {p: str(Path(p).with_suffix('')) + '/SHA256SUMS' for p in RELATED}
    for page, manifest in related_paths.items():
        put(incoming, page, '<html><div id="' + MARKER + '"><a href="' + backlink + '">linked</a></div></html>\n')
        put(incoming, manifest, digest(incoming / page) + '  ' + Path(page).name + '\n')
    new_paths = [NEW_PAGE] + sorted(str(p.relative_to(incoming)) for p in (incoming / NEW_ASSETS).rglob('*') if p.is_file())
    manifest_name = NEW_ASSETS + '/SHA256SUMS'
    put(incoming, manifest_name, ''.join(digest(incoming / n) + '  ' + str(Path(n).relative_to('perf')) + '\n' for n in new_paths))
    new_paths.append(manifest_name)
    put(incoming, '.gitignore', '*.private\n')
    baseline = inventory(incoming)
    old = {'schema_version': 1, 'page': NEW_PAGE, 'assets': NEW_ASSETS,
           'related_paths': related_paths, 'backlink_href': backlink,
           'new_paths': new_paths, 'incoming_hashes': baseline,
           'expected_baselines': {p + '.gz': 'preinitial-source-hash' for p in RELATED},
           'published_manifest_sha256': digest(incoming / manifest_name),
           'source_manifest_sha256': '6' * 64, 'entry': {'p': NEW_PAGE}, 'metadata': {'c': 'perf'},
           'baseline_head': 'f' * 40, 'baseline_branch': 'fixture', 'snapshots': None,
           'pipeline_paths': [NEW_ASSETS + '/trace-report/retained.html'],
           'external_artifacts': {NEW_ASSETS + '/reproducible-scripts-006.tar.gz': baseline[NEW_ASSETS + '/reproducible-scripts-006.tar.gz']}}
    save(base / 'plan.json', old)
    site = root / 'site-original'
    shutil.copytree(incoming, site)
    for name in ('index.html', 'index.html.gz', META, META + '.gz'):
        put(site, name, b'unknown shared content must remain unchanged\n')
    put(site, 'unrelated/keep.txt', 'unrelated file\n')
    shared = {}
    for page in RELATED:
        p = put(site, page + '.gz', gzip.compress((site / page).read_bytes(), mtime=0))
        shared[page + '.gz'] = digest(p)
    initial = {'applied': True, 'page': NEW_PAGE,
               'published_manifest_sha256': old['published_manifest_sha256'],
               'deploy_hashes': baseline, 'shared_hashes': shared,
               'written_paths': sorted(baseline), 'backup': '/fixture/initial-backup'}
    initial_path = root / 'initial-publication.json'
    save(initial_path, initial)
    original_initial_bytes = initial_path.read_bytes()
    inputs = root / 'inputs'
    inputs.mkdir()
    validator = put(inputs, 'validate_public_homepage.cjs', 'console.log("fixture validator");\n')
    verification = inputs / 'verification.json'
    save(verification, {'status': 'passed', 'validator_sha256': digest(validator)})
    readme = put(inputs, 'README.md', 'Final delivery fixture only.\n')
    archive = inputs / 'source-final.tar.gz'
    with tarfile.open(archive, 'w:gz') as t:
        t.add(validator, arcname='publish-tools/validate_public_homepage.cjs')
    package = root / 'prepared'
    prepare = execute([TOOLS / 'prepare_delivery_addendum.py', '--base-package', base,
                       '--initial-publication', initial_path, '--source-bundle', archive,
                       '--readme', readme, '--verification', verification, '--validator', validator,
                       '--output', package])
    assert inventory(incoming) == baseline
    delta = json.loads((package / 'delta.json').read_text())
    plan = json.loads((package / 'plan.json').read_text())
    assert delta['new_plan_sha256'] == digest(package / 'plan.json')
    assert plan['incoming_hashes'] == inventory(package / 'incoming')
    assert plan['published_manifest_sha256'] == plan['incoming_hashes'][manifest_name]
    immutable = [n for n in baseline if n not in plan['validation_addendum']['changed_existing_paths']]
    assert all((incoming / n).stat().st_ino == (package / 'incoming' / n).stat().st_ino for n in immutable)
    assert all((incoming / n).stat().st_ino != (package / 'incoming' / n).stat().st_ino for n in plan['validation_addendum']['changed_existing_paths'])
    allowed = {NEW_PAGE, manifest_name, *RELATED, *related_paths.values(), *[p + '.gz' for p in RELATED]}
    validation = NEW_ASSETS + '/validation/'
    assert all(n in allowed or n.startswith(validation) for n in delta['updated_hashes'])
    checks = [{'name': 'prepare_hardlink_baseline_and_exact_plan_hashes', 'status': 'passed'}]

    def case(name, mutator=None, apply=False, fail=True):
        d = root / name
        d.mkdir()
        s, p = d / 'site', d / 'package'
        shutil.copytree(site, s)
        shutil.copytree(package, p)
        if mutator:
            mutator(s, p)
        before_s, before_p = inventory(s), inventory(p)
        args = [TOOLS / 'apply_delivery_delta.py', '--webroot', s, '--package', p]
        if apply:
            args.append('--apply')
        r = execute(args, okay=not fail)
        if fail or not apply:
            assert inventory(s) == before_s, name + ': site changed during refusal/check'
            assert inventory(p) == before_p, name + ': package changed during refusal/check'
        checks.append({'name': name, 'status': 'passed', 'rejected': fail})
        return s, p, r

    case('read_only_check_has_no_writes', fail=False)
    case('cas_existing_page', lambda s, p: put(s, NEW_PAGE, 'unknown concurrent page\n'), apply=True)
    case('cas_immutable_model', lambda s, p: put(s, NEW_ASSETS + '/data.json', 'unknown concurrent model\n'), apply=True)
    case('new_validation_directory_must_be_absent', lambda s, p: put(s, validation + 'unknown.txt', 'keep me\n'), apply=True)
    case('new_unexpected_gzip_must_be_absent', lambda s, p: (s / (RELATED[0] + '.gz')).unlink(), apply=True)
    case('payload_byte_tamper', lambda s, p: put(p / 'delta-payload', validation + 'README.md', 'modified\n'), apply=True)
    case('payload_unmanifested_file', lambda s, p: put(p / 'delta-payload', 'unknown.txt', 'modified\n'), apply=True)

    def tamper_plan(s, p):
        obj = json.loads((p / 'plan.json').read_text())
        obj['related_paths'][RELATED[0]] = '.gitignore'
        save(p / 'plan.json', obj)
        obj = json.loads((p / 'delta.json').read_text())
        obj['new_plan_sha256'] = digest(p / 'plan.json')
        save(p / 'delta.json', obj)

    case('plan_related_path_tamper_even_with_rehashed_plan', tamper_plan, apply=True)

    def symlink_case(s, p):
        target = s / NEW_ASSETS / 'trace-report'
        shutil.rmtree(target)
        outside = s.parent / 'outside'
        outside.mkdir()
        put(outside, 'retained.html', 'unknown external target\n')
        target.symlink_to(outside, target_is_directory=True)

    case('symlink_ancestor_refused', symlink_case, apply=True)

    s, p, r = case('successful_owned_apply', apply=True, fail=False)
    assert all(digest(s / n) == h for n, h in plan['incoming_hashes'].items())
    assert inventory(incoming) == baseline and initial_path.read_bytes() == original_initial_bytes
    receipt = json.loads((p / 'delta-application.json').read_text())
    assert receipt['applied'] and receipt['complete_new_plan_incoming_verified']
    assert set(receipt['written_paths']) == set(delta['updated_hashes'])
    assert set(receipt['written_paths'][:4]) == {n for n in delta['updated_hashes'] if n.startswith(validation)}
    expected_backup = {n: h for n, h in delta['expected_current'].items() if h is not None}
    assert inventory(p / 'backup-delta') == expected_backup == receipt['backup_hashes']
    assert json.loads((p / 'publication.json').read_text())['deploy_hashes'] == plan['incoming_hashes']
    for name in ('index.html', 'index.html.gz', META, META + '.gz', '.gitignore', 'unrelated/keep.txt'):
        assert digest(s / name) == digest(site / name), name
    assert not list(s.rglob('*.ovyr-*'))
    checks.append({'name': 'successful_apply_exact_backup_full_plan_globals_and_new_files_first', 'status': 'passed'})

    d = root / 'injected-failure'
    d.mkdir()
    s, p = d / 'site', d / 'package'
    shutil.copytree(site, s)
    shutil.copytree(package, p)
    runner = d / 'runner.py'
    runner.write_text('import sys,runpy\nfrom pathlib import Path\nsys.path.insert(0,' + repr(str(TOOLS)) + ')\nimport apply_publication\noriginal=apply_publication.atomic_install\ncount=0\ndef fail(target,source=None,data=None):\n global count\n count+=1\n if count==3: raise OSError("owned injected failure")\n return original(target,source=source,data=data)\napply_publication.atomic_install=fail\nsys.argv=[' + repr(str(TOOLS / 'apply_delivery_delta.py')) + ',"--webroot",' + repr(str(s)) + ',"--package",' + repr(str(p)) + ',"--apply"]\nrunpy.run_path(sys.argv[0],run_name="__main__")\n')
    execute([runner], okay=False)
    failure = json.loads((p / 'delta-failure.json').read_text())
    assert len(failure['written_paths']) == 2 and all(n.startswith(validation) for n in failure['written_paths'])
    assert failure['automatic_rollback'] is False
    assert inventory(p / 'backup-delta') == expected_backup
    assert not (p / 'publication.json').exists()
    assert all(digest(s / n) == h for n, h in baseline.items())
    checks.append({'name': 'injected_failure_retains_precise_receipt_and_backups_without_unknown_rollback', 'status': 'passed'})
    result = {'status': 'passed', 'scope': 'independent disposable fixture only; no remote action',
              'elapsed_seconds': round(time.monotonic() - started, 3),
              'source_sha256': {n: digest(TOOLS / n) for n in ('prepare_delivery_addendum.py', 'apply_delivery_delta.py', 'apply_publication.py', 'restore_snapshots.py')},
              'fixture_existing_files': len(baseline), 'delta_files': len(delta['updated_hashes']),
              'checks': checks, 'prepare_stdout': json.loads(prepare.stdout),
              'successful_apply_stdout': json.loads(r.stdout), 'temporary_fixture_deleted': True}
    out = Path(os.environ.get('OVYR_DELIVERY_TEST_RECEIPT', str(Path(tempfile.gettempdir()) / ('ovyr-delivery-independent-' + str(os.getpid()) + '.json'))))
    out.parent.mkdir(parents=True, exist_ok=True)
    save(out, result)
    shutil.rmtree(root)
    print(json.dumps({'status': 'passed', 'checks': len(checks), 'receipt': str(out), 'sha256': digest(out), 'elapsed_seconds': result['elapsed_seconds']}))


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Build only the public membership probe into a fresh task-owned filename."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source-root', type=Path, default=Path('/path/to/datasystem'))
    p.add_argument('--task-root', type=Path, default=Path('/var/tmp/ovsf-manual'))
    gcc15 = '/opt/rh/gcc-toolset-15/root/usr/bin/g++'
    p.add_argument('--compiler', default=os.environ.get('CXX') or (gcc15 if Path(gcc15).is_file() else 'g++'))
    a = p.parse_args()
    sdk = a.source_root.resolve() / 'output/cpp'
    root = a.task_root.absolute()
    source = Path(__file__).resolve().with_name('cluster_membership_probe.cpp')
    out = root / 'bin/cluster_membership_probe'
    receipt = root / 'evidence/membership-probe-build.json'
    for directory in [root, root / 'bin', root / 'evidence']:
        if directory.is_symlink():
            raise RuntimeError('Build directory symlink forbidden')
        directory.mkdir(parents=True, exist_ok=True)
    for path in [out, receipt]:
        if path.exists() or path.is_symlink():
            raise RuntimeError('Preserve existing probe/build receipt: ' + str(path))
    fd, name = tempfile.mkstemp(dir=out.parent, prefix='.cluster_membership_probe.')
    os.close(fd)
    temp = Path(name)
    owned = temp.lstat()
    argv = [a.compiler, '-std=c++17', '-O2', '-I' + str(sdk / 'include'), str(source),
            '-L' + str(sdk / 'lib'), '-Wl,-rpath,' + str(sdk / 'lib'), '-ldatasystem', '-pthread', '-o', str(temp)]
    try:
        subprocess.run(argv, check=True)
        owned = temp.lstat()
        if not stat.S_ISREG(owned.st_mode):
            raise RuntimeError('Compiler output must be regular')
        os.link(temp, out)
        version = subprocess.check_output([a.compiler, '--version'], text=True)
        data = {'source': str(source), 'source_sha256': digest(source), 'binary': str(out),
                'binary_sha256': digest(out), 'sdk_library_sha256': digest(sdk / 'lib/libdatasystem.so'),
                'command': argv, 'compiler_version': version, 'runtime_validated': False}
        with receipt.open('x') as stream:
            json.dump(data, stream, indent=2)
            stream.write('\n')
        print(json.dumps(data))
    finally:
        try:
            current = temp.lstat()
        except FileNotFoundError:
            pass
        else:
            if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
                temp.unlink()


if __name__ == '__main__':
    main()

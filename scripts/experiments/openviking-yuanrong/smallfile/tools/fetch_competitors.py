#!/usr/bin/env python3
import argparse, hashlib, json, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
SPECS = {
    'redis': {'version': '8.10.3', 'commit': '1a2574ce1551d3de6e0b4a56756c0fdbc6659e4f', 'url': 'https://codeload.github.com/redis/redis/tar.gz/1a2574ce1551d3de6e0b4a56756c0fdbc6659e4f', 'expected_sha256': 'cf308dd2f387daa8e0a5dae3c53421dbc8b975d75c3a3a58bfa835643e5f3b6f'},
    'valkey': {'version': '9.1.3', 'commit': '29173b67508b2de4c0f0ed551f3b47cf19fc3ca8', 'url': 'https://codeload.github.com/valkey-io/valkey/tar.gz/29173b67508b2de4c0f0ed551f3b47cf19fc3ca8', 'expected_sha256': '5843fed6935cdba01776a99b3925a3b1a202cd1f17dbcef9ab5c6a5852dbc9cc'},
    'dragonfly': {'version': 'v2.1', 'commit': '1bfc6b18e0e48a9a98c730c25c6c8e788eaf2d85', 'url': 'https://github.com/dragonflydb/dragonfly/releases/download/v2.1/dragonfly-x86_64.tar.gz', 'expected_sha256': '99c4abdfb0f08de9b228e6bea943ba549e7432ac58386279d6ae08b845f31ae5'},
}

def main():
    parser = argparse.ArgumentParser(description='Fetch the verified competitor releases into the lab root.')
    parser.add_argument('--root', type=pathlib.Path, default=ROOT)
    args = parser.parse_args()
    out = args.root.resolve() / 'software'
    out.mkdir(parents=True, exist_ok=True)
    for name, spec in SPECS.items():
        path = out / (name + '.tar.gz')
        if not path.exists():
            with urllib.request.urlopen(spec['url'], timeout=60) as source, path.with_suffix('.part').open('xb') as target:
                while data := source.read(1024 * 1024):
                    target.write(data)
            path.with_suffix('.part').rename(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if spec.get('expected_sha256') and digest != spec['expected_sha256']:
            raise RuntimeError('Release digest mismatch: ' + name)
        spec.update(sha256=digest, bytes=path.stat().st_size, archive=path.name)
        print(name, spec['version'], spec['bytes'], digest, flush=True)
    (out / 'manifest.json').write_text(json.dumps(SPECS, indent=2) + '\n')

if __name__ == '__main__':
    main()

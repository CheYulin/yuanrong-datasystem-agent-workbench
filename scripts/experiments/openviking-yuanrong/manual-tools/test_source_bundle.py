import importlib.util,json,tarfile,tempfile,unittest
from pathlib import Path
s=importlib.util.spec_from_file_location('bundle',Path(__file__).with_name('build_source_bundle.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class BundleSafetyTests(unittest.TestCase):
 def fixture(self,source):
  for name in m.REQUIRED_FILES:
   path=source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('{}' if name.endswith('.json')else 'safe source fixture')

 def test_allowlist_excludes_runtime_credentials_and_bytecode(self):
  with tempfile.TemporaryDirectory()as tmp:
   base=Path(tmp);source=base/'source';source.mkdir();self.fixture(source);(source/'README.md').write_text('safe documentation');(source/'http-tools/credentials').mkdir(parents=True);(source/'http-tools/credentials/user.key').write_text('PRIVATE_SENTINEL');(source/'http-tools/__pycache__').mkdir();(source/'http-tools/__pycache__/cache.pyc').write_bytes(b'PRIVATE_SENTINEL');(source/'http-tools/ov.conf').write_text('PRIVATE_SENTINEL');(source/'http-tools/model_fixture.py').write_text('print("model fixture")\n');r=m.build(source,base/'bundle.tgz')
   with tarfile.open(r['output'])as t:
    names=t.getnames();self.assertIn('source/http-tools/model_fixture.py',names);self.assertFalse(any('credentials'in n or'__pycache__'in n or'ov.conf'in n for n in names));self.assertTrue(all(b'PRIVATE_SENTINEL'not in t.extractfile(n).read()for n in names))
 def test_unknown_nested_preview_sources_never_enter_bundle(self):
  with tempfile.TemporaryDirectory()as tmp:
   base=Path(tmp);source=base/'source';source.mkdir();self.fixture(source)
   for name in ['report-tools/actual-historical-preview/report.js','publish-tools/baseline-future/README.md','analysis-tools/unlisted-output/fixture.py','plugin/vendor/unlisted/hidden.h']:
    path=source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('PRIVATE_PREVIEW_SENTINEL')
   out=m.build(source,base/'bundle.tgz')
   with tarfile.open(out['output'])as t:self.assertTrue(all(b'PRIVATE_PREVIEW_SENTINEL'not in t.extractfile(n).read()for n in t.getnames()))
 def test_source_symlink_escape_is_rejected(self):
  with tempfile.TemporaryDirectory()as tmp:
   base=Path(tmp);source=base/'source';source.mkdir();self.fixture(source);secret=base/'secret';secret.write_text('private');(source/'README.md').symlink_to(secret)
   with self.assertRaises(AssertionError):m.build(source,base/'bundle.tgz')
 def test_repeated_bundle_has_identical_hash(self):
  with tempfile.TemporaryDirectory()as tmp:
   base=Path(tmp);source=base/'source';source.mkdir();self.fixture(source);(source/'README.md').write_text('safe');a=m.build(source,base/'first.tgz');b=m.build(source,base/'second.tgz');self.assertEqual(a['sha256'],b['sha256'])
if __name__=='__main__':unittest.main()

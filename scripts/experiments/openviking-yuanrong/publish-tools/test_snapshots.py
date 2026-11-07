#!/usr/bin/env python3
"""Local-only synthetic snapshot/restore checks; does not touch formal report inputs."""
import json,shutil,subprocess,sys,tempfile
from pathlib import Path
import large_snapshots as ls
from restore_snapshots import verify,digest,contained
with tempfile.TemporaryDirectory(prefix='ovyr-snapshot-test-')as temporary:
 root=Path(temporary);assets='perf/example';a=root/assets;a.mkdir(parents=True)
 html=a/'report.html';original=b'<html><body><h1>Exact body</h1><script>const data='+json.dumps(list(range(10000))).encode()+b';</script><p>Tail</p></body></html>';html.write_bytes(original)
 data=a/'summary.json';data.write_text(json.dumps({'data':list(range(10000))}));jh=digest(data);other=a/'unrelated.html';other.write_text('<html><body>Keep this</body></html>')
 ls.PART_LIMIT=500;result=ls.create(root,assets,1000);assert result['verification']['checked']==2
 manifest=root/result['manifest_path'];m=json.loads(manifest.read_text());assert any(len(x['gzip_parts'])>1 for x in m['files']);assert {x['original_path']for x in m['files']}=={assets+'/report.html',assets+'/summary.json'}
 body=[x for x in m['files']if x.get('body_text')][0]['body_text'];assert 'Exact body'in(root/body['path']).read_text()and'const data'not in(root/body['path']).read_text()
 body_value=(root/body['path']).read_text();assert body_value.endswith('\n')and not body_value.endswith('\n\n')and body_value==body_value.rstrip()+'\n'
 # Clean Git checkout model: only compressed representations and unrelated files remain.
 html.unlink();data.unlink();v=verify(root,manifest,restore=True);assert v['restored']==2 and html.read_bytes()==original and digest(data)==jh;assert other.read_text()=='<html><body>Keep this</body></html>'
 html.write_text('unrelated concurrent bytes');data.unlink()
 try:verify(root,manifest,restore=True)
 except AssertionError as e:assert'Refuse differing existing file'in str(e)
 else:raise AssertionError('Differing target was overwritten')
 assert html.read_text()=='unrelated concurrent bytes'and not data.exists(),'Preflight must refuse before restoring any missing target'
 # Even an ancestor symlink that resolves inside the allowed root is rejected.
 inside=root/'actual-inside';inside.mkdir();(inside/'value.json').write_text('{}');link=root/'inside-alias';link.symlink_to(inside,target_is_directory=True)
 try:contained(root,'inside-alias/value.json')
 except AssertionError as e:assert'Symlink ancestor forbidden'in str(e)
 else:raise AssertionError('In-root symlink ancestor accepted')
 # The restore path must reject that ancestor before reading a snapshot or writing a target.
 altered=json.loads(manifest.read_text());altered['files'][0]['original_path']='inside-alias/new.html';bad=root/'bad-manifest.json';bad.write_text(json.dumps(altered))
 try:verify(root,bad,restore=True)
 except AssertionError as e:assert'Symlink ancestor forbidden'in str(e)
 else:raise AssertionError('Restore accepted in-root symlink ancestor')
 assert not(inside/'new.html').exists()
 patch=ls.ignore_patch('# baseline\n',['perf/a[1].html','perf/data.json']);assert '/perf/a\\[1\\].html'in patch and '*.html'not in patch
 print(json.dumps({'status':'passed','lossless_html_and_json':True,'split_gzip_stream':True,'full_body_text_excludes_scripts':True,'clean_restore':True,'differing_existing_refused_before_any_write':True,'unrelated_html_preserved':True,'exact_ignore':True,'in_root_symlink_ancestor_refused':True}))

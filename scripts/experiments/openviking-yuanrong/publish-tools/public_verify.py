#!/usr/bin/env python3
"""Compare every prepared public artifact and semantic index entry; no site mutations."""
import argparse,concurrent.futures,difflib,json,re,subprocess,tempfile
from pathlib import Path
from common import *
def core_html(text):
 # Only the known shared reader/navigation injection is removed, including its adjacent whitespace.
 text=re.sub(r'\s*<link\b[^>]*\bhref="/assets/css/(?:document-reader-20261011|compact-navigation)\.css[^\"]*"[^>]*>\s*','',text)
 text=re.sub(r'\s*<script\b[^>]*\bsrc="/assets/js/(?:document-reader-20261011|document-layout-20261011|compact-navigation)\.js[^\"]*"[^>]*>\s*</script>\s*','',text)
 return text.rstrip('\r\n')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',type=Path,required=True);p.add_argument('--base-url',default='https://yche.me');p.add_argument('--receipt',type=Path);p.add_argument('--jobs',type=int,default=1);p.add_argument('--output',type=Path,required=True);a=p.parse_args();plan=json.loads((a.package/'plan.json').read_text());incoming=a.package/'incoming';receipt=json.loads(a.receipt.read_text())if a.receipt else None
 def fetch(name,version):return subprocess.check_output(['curl','--noproxy','*','--compressed','-fsSL','--max-time','45',a.base_url.rstrip('/')+'/'+name+'?v='+version])
 def check(n):
  local=incoming/n
  with tempfile.TemporaryDirectory(prefix='ovyr-public-hash-')as tmp:
   remote=Path(tmp)/'download';subprocess.run(['curl','--noproxy','*','--compressed','-fsSL','--max-time','300','-o',str(remote),a.base_url.rstrip('/')+'/'+n+'?v='+plan['incoming_hashes'][n][:16]],check=True)
   exact=file_sha(remote)==plan['incoming_hashes'][n]
   if not exact and n.endswith('.html'):
    l=core_html(local.read_text());r=core_html(remote.read_text())
    assert l==r,'Public core HTML differs '+n
   else:assert exact,'Public asset differs '+n
   return{'path':n,'bytes':remote.stat().st_size,'matches':True,'byte_exact':exact}
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs)as pool:rows=list(pool.map(check,[n for n in plan['incoming_hashes']if n!='.gitignore']))
 home=fetch('','ovyr-public-index-final').decode();entries=page_entries(home);own=[x for x in entries if x.get('p')==plan['page']];assert len(own)==1 and own[0]==(receipt['entry']if receipt else plan['entry']);metadata=json.loads(fetch(META,'ovyr-public-meta-final'));assert metadata[plan['page']]==(receipt['metadata']if receipt else plan['metadata'])
 for page in RELATED:
  assert sum(x.get('p')==page for x in entries)==1
  assert metadata[page]['u']==own[0]['u']
 out={'status':'passed','files':rows,'homepage_unique_entry':True,'metadata':metadata[plan['page']],'known_reader_injection_only':True,'browser_validation':'separate required gate'};a.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':'passed','content_files':len(rows),'homepage':'passed','metadata':'passed'}))
if __name__=='__main__':main()

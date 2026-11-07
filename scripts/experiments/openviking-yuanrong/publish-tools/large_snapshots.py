"""Prepare exact per-file compressed Git representations; original deployed files stay unchanged."""
import codecs,gzip,hashlib,json,os,shutil,tempfile
from html.parser import HTMLParser
from pathlib import Path
from restore_snapshots import digest,verify
TEXT_SUFFIXES={'.html','.json','.js','.css','.csv','.txt','.md','.svg','.map'}
PART_LIMIT=95000000
class BodyText(HTMLParser):
 def __init__(self,out):super().__init__(convert_charrefs=True);self.out=out;self.body=False;self.skip=0
 def handle_starttag(self,tag,attrs):
  if tag=='body':self.body=True
  if self.body and tag in{'script','style','template'}:self.skip+=1
 def handle_endtag(self,tag):
  if self.body and tag in{'script','style','template'}:self.skip=max(0,self.skip-1)
  if tag=='body':self.body=False
  if self.body and not self.skip and tag in{'p','div','section','h1','h2','h3','h4','li','tr','figcaption'}:self.out.write('\n')
 def handle_data(self,data):
  if self.body and not self.skip:
   text=' '.join(data.split())
   if text:self.out.write(text+'\n')
def ignore_patch(text,paths):
 lines=[]
 for path in sorted(paths):
  assert '\n'not in path and'\r'not in path
  rule='/'+''.join('\\'+c if c in'\\*?[]#! 'else c for c in path)
  assert rule not in text.splitlines(),'Snapshot ignore already exists; refresh baseline'
  lines.append(rule)
 return text.rstrip('\n')+'\n\n# Lossless OpenViking Trace snapshots; restore via the scoped manifest.\n'+'\n'.join(lines)+'\n'
def create(incoming,asset_dir,threshold):
 if not threshold:return None
 assert threshold>0;incoming=Path(incoming);directory=incoming/asset_dir/'git-snapshots';assert not directory.exists()
 originals=[p for p in sorted((incoming/asset_dir).rglob('*'))if p.is_file()and p.suffix.lower()in TEXT_SUFFIXES and p.stat().st_size>=threshold]
 if not originals:return None
 directory.mkdir();records=[]
 for original in originals:
  rel=original.relative_to(incoming).as_posix();h=digest(original);name=h[:20]+'-'+original.name+'.gz.snapshot';tmp=directory/(name+'.tmp')
  with original.open('rb')as src,tmp.open('wb')as out,gzip.GzipFile(fileobj=out,mode='wb',filename='',mtime=0,compresslevel=6)as compressed:shutil.copyfileobj(src,compressed,1024*1024)
  size=tmp.stat().st_size;parts=[]
  if size<PART_LIMIT:
   dest=directory/name;tmp.rename(dest);parts=[dest]
  else:
   with tmp.open('rb')as src:
    for number in range((size+PART_LIMIT-1)//PART_LIMIT):
     dest=directory/(name+'.part'+str(number).zfill(4))
     remaining=PART_LIMIT
     with dest.open('wb')as out:
      while remaining:
       b=src.read(min(1024*1024,remaining))
       if not b:break
       out.write(b);remaining-=len(b)
     parts.append(dest)
   tmp.unlink()
  row={'original_path':rel,'original_sha256':h,'original_bytes':original.stat().st_size,'representation':'gzip byte stream; ordered pieces; lossless original bytes','gzip_parts':[{'path':p.relative_to(incoming).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size}for p in parts]}
  if original.suffix.lower()=='.html':
   body=directory/(h[:20]+'-'+original.name+'.content.txt')
   with body.open('w',encoding='utf-8')as out:
    parser=BodyText(out)
    with original.open('r',encoding='utf-8')as src:
     for text in iter(lambda:src.read(65536),''):parser.feed(text)
    parser.close()
   body.write_text(body.read_text(encoding='utf-8').rstrip()+'\n',encoding='utf-8')
   row['body_text']={'path':body.relative_to(incoming).as_posix(),'sha256':digest(body),'bytes':body.stat().st_size,'scope':'Whitespace-normalized HTML body text for review; excludes script/style/template; original is fully restorable'}
  records.append(row)
 manifest=directory/'snapshot-manifest.json';manifest.write_text(json.dumps({'schema_version':1,'threshold_bytes':threshold,'git_blob_limit_bytes':100000000,'split_part_limit_bytes':PART_LIMIT,'policy':'Original complete HTML/JSON/JS/etc bytes deployed unchanged; Git uses lossless individually verified gzip snapshots. This is not an external-artifact exclusion.','files':records},ensure_ascii=False,indent=2)+'\n')
 shutil.copy2(Path(__file__).with_name('restore_snapshots.py'),directory/'restore_snapshots.py');verified=verify(incoming,manifest,require_html=True)
 return {'manifest_path':manifest.relative_to(incoming).as_posix(),'original_paths':[x['original_path']for x in records],'original_sha256':{x['original_path']:x['original_sha256']for x in records},'verification':verified,'representation_paths':[p.relative_to(incoming).as_posix()for p in sorted(directory.rglob('*'))if p.is_file()],'max_blob_bytes':max(p.stat().st_size for p in directory.rglob('*')if p.is_file())}

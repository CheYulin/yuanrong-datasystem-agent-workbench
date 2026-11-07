"""Narrow static-site patches shared by prepare/apply/scoped-commit; no service calls."""
import hashlib,json,re
from restore_snapshots import digest as file_sha
from pathlib import PurePosixPath
NEW_PAGE='perf/openviking-yuanrong-e2e-20261106.html'
NEW_ASSETS='perf/openviking-yuanrong-e2e-20261106'
RELATED=['research/openviking-landscape-20261020.html','research/openviking-yuanrong-provider-review-20261106.html']
META='assets/js/document-index-20261011.json'
OLD_SENTENCE='当前 CacheFS 主要缓存 tree/glob/grep 查询结果。'
NEW_SENTENCE='当前 CacheFS 缓存 read_dir（ls）、stat、tree/glob/grep 查询结果；read 字节直接回源。'
MARKER='ovyr-e2e-experiment-20261106'
def sha(data):return hashlib.sha256(data).hexdigest()
def safe_path(name):
 p=PurePosixPath(name);assert not p.is_absolute()and'..'not in p.parts and'\n'not in name and'\r'not in name and name not in{'','.'}and str(p)==name and'\\'not in name and not any(ord(c)<32 for c in name);return name
def related_patch(text,href):
 assert MARKER not in text,'Related link already exists; refresh plan/expected baseline'
 if OLD_SENTENCE in text:
  assert text.count(OLD_SENTENCE)==1;text=text.replace(OLD_SENTENCE,NEW_SENTENCE,1)
 assert '</header>'in text
 panel='<div class="detail" id="'+MARKER+'"><h3>关联实验：Yuanrong × OpenViking 构建、端到端与 Trace</h3><p><a href="'+href+'">查看固定版本构建、真实 SDK 合约、历史参考复现、当前动态插件、冷热并发与 PR2485 Trace 分析 ↗</a></p><p>当前 DataSystem 5693607 已移除 DsClient 入口，实验适配使用 KVClient；历史实现与当前端口分开记录，保留严格一致性失败与模型 fixture 边界。</p></div>'
 return text.replace('</header>','</header>'+panel,1)
def manifest_patch(text,html_name,html_sha):
 pattern=r'^([0-9a-f]{64})(  '+re.escape(html_name)+r')$';out,n=re.subn(pattern,lambda m:html_sha+m[2],text,flags=re.M);assert n==1,'Expected one existing HTML manifest row';return out
def sc_groups(text):
 m=re.search(r'var SC\s*=\s*',text);assert m;return json.JSONDecoder().raw_decode(text[m.end():])[0]
def page_entries(text):
 m=re.search(r'var P\s*=\s*\[',text);assert m;entries=json.JSONDecoder().raw_decode(text[m.end()-1:])[0];assert isinstance(entries,list);return entries
def home_patch(text,entry,updated):
 original=page_entries(text);assert not any(x.get('p')==entry['p']for x in original),'New page is already indexed'
 lines=text.splitlines(keepends=True)
 for page in RELATED:
  ids=[i for i,line in enumerate(lines)if'"p":"'+page+'"'in line];assert len(ids)==1
  row=json.loads(lines[ids[0]].strip().rstrip(','));row['u']=updated;lines[ids[0]]=json.dumps(row,ensure_ascii=False,separators=(',',':'))+',\n'
 result=''.join(lines);m=re.search(r'var P\s*=\s*\[',result);assert m
 result=result[:m.end()]+'\n'+json.dumps(entry,ensure_ascii=False,separators=(',',':'))+','+result[m.end():]
 after=page_entries(result);assert len(after)==len(original)+1
 before_other={x['p']:x for x in original if x['p']not in RELATED};after_other={x['p']:x for x in after if x['p']not in RELATED and x['p']!=entry['p']};assert before_other==after_other
 return result
def object_value_patch(text,key,value):
 m=re.search(r'"'+re.escape(key)+r'"\s*:\s*',text);assert m;_,end=json.JSONDecoder().raw_decode(text[m.end():]);return text[:m.end()]+json.dumps(value,ensure_ascii=False,separators=(',',':'))+text[m.end()+end:]
def meta_patch(text,page,value,updated):
 before=json.loads(text);assert page not in before
 for related in RELATED:
  v=dict(before[related]);v['u']=updated;text=object_value_patch(text,related,v)
 pos=text.index('{')+1;text=text[:pos]+'\n'+json.dumps(page)+':'+json.dumps(value,ensure_ascii=False,separators=(',',':'))+','+text[pos:]
 after=json.loads(text);assert{ k:v for k,v in before.items()if k not in RELATED}=={k:v for k,v in after.items()if k not in RELATED and k!=page};return text

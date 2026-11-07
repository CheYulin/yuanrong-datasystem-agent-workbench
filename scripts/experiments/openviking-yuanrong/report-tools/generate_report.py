#!/usr/bin/env python3
"""Generate an evidence-bounded, six-chapter static report; never deploy or register it.
All input paths are explicit. Missing measurements remain missing, never zero/pass.
"""
from __future__ import annotations
import argparse,collections,datetime,hashlib,html,json,math,re,shutil,statistics
from zoneinfo import ZoneInfo
from pathlib import Path
TOOLS=Path(__file__).resolve().parent
PHASES=['lock_wait_us','owner_get_us','state_get_us','decode_us','encode_us','state_set_us','host_copy_us','provider_other_us']
LABELS={'lock_wait_us':'入口/锁等待','owner_get_us':'Owner GET','state_get_us':'State GET','decode_us':'状态解码/过期扫描','encode_us':'JSON 编码','state_set_us':'State SET','host_copy_us':'Host 复制','provider_other_us':'其余 Provider 逻辑'}
E=lambda x:html.escape(str(x),quote=True)
def scalar(x,digits=3):
 if x is None:return '未取得'
 if isinstance(x,bool):return '是'if x else'否'
 if isinstance(x,(int,float)):
  if not math.isfinite(x):return '非有限值'
  return f'{x:,}'if isinstance(x,int)else f'{x:,.{digits}f}'
 return E(x)
def quantile(xs,q):
 if not xs:return None
 a=sorted(xs);return a[max(0,math.ceil(q*len(a))-1)]
def status(v):
 if v is True:return '通过'
 if v is False:return '失败'
 return {'passed':'通过','failed':'失败','running':'运行中','analysis_generated_browser_pending':'分析完成（浏览器状态见独立验收）','generated_browser_pending':'分析完成（浏览器状态见独立验收）','initializing':'初始化','closed':'已关闭','missing':'未取得','not_run':'未运行','not_applicable':'不适用','reproduced':'已复现（严格校验失败）','not_reproduced':'未复现'}.get(str(v),E(v)if v is not None else'未取得')
def table(head,rows):
 if not rows:return '<div class="detail missing">未取得这一项的运行证据；未按零值或通过处理。</div>'
 return '<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+E(x)+'</th>'for x in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td data-label="{E(h)}">{v}</td>'for h,v in zip(head,row))+'</tr>'for row in rows)+'</tbody></table></div>'
def folded(label,content):return '<details><summary>'+E(label)+'</summary>'+content+'</details>'
def figure(id,title,caption,height=420):return f'<figure><div class="fighead">{E(title)}<button data-export="{E(id)}">下载 PNG</button></div><div id="{E(id)}" class="chart" style="height:{height}px"></div><figcaption>{E(caption)}</figcaption></figure>'
def chapter(n,title,body):return f'<section id="s{n}"><div class="chapter-kicker">CHAPTER {n:02}</div><h2><span>{n:02}</span>{E(title)}</h2>{body}</section>'
def safe_link(url,label):
 if not(str(url).startswith(('https://','http://'))or re.fullmatch(r'[A-Za-z0-9_./?=#&-]+',str(url))):return E(label)
 return f'<a href="{E(url)}" target="_blank" rel="noopener">{E(label)} ↗</a>'
class Inputs:
 def __init__(self):self.files=[];self.missing=[]
 def note(self,path,role):
  if not path.is_file():self.missing.append({'role':role,'file':path.name});return False
  with path.open('rb')as source:hash_value=hashlib.file_digest(source,'sha256').hexdigest()
  self.files.append({'role':role,'file':path.name,'sha256':hash_value,'bytes':path.stat().st_size});return True
 def json(self,path,role,default=None):return json.loads(path.read_text())if self.note(path,role)else default
 def jsonl(self,path,role):
  if not self.note(path,role):return []
  return [json.loads(x)for x in path.read_text().splitlines()if x.strip()]
def pair(s):
 label,sep,path=s.partition('=')
 if not sep or not label or not path:raise argparse.ArgumentTypeError('expected LABEL=PATH')
 return label,Path(path)
def receipt_rows(inputs,items):
 rows=[]
 for label,path in items:
  files=sorted(path.rglob('*.json'))if path.is_dir()else[path]
  for p in files:
   d=inputs.json(p,'receipt:'+label)
   if not isinstance(d,dict)or not any(k in d for k in ['stage','exit_code','attempt_exit','status','tracked_source_clean']):continue
   st=d.get('status')
   if st is None and 'attempt_exit'in d:st='passed'if d['attempt_exit']==0 else'failed'
   elapsed=d.get('elapsed_seconds',d.get('wall_seconds'));time_boundary='脚本入口到退出（elapsed_seconds）'if'elapsed_seconds'in d else('wrapper 命令墙钟（wall_seconds）'if'wall_seconds'in d else'未取得计时边界')
   if elapsed is None and isinstance(d.get('time_text'),str):
    m=re.search(r'Elapsed \(wall clock\) time.*?:\s*([0-9:.]+)',d['time_text'])
    if m:
     numbers=[float(x)for x in m[1].split(':')];elapsed=sum(x*60**i for i,x in enumerate(reversed(numbers)));time_boundary='GNU time 进程墙钟'
   rows.append({'label':label,'file':p.name,'stage':d.get('stage',p.stem),'status':st,'exit_code':d.get('exit_code',d.get('attempt_exit')),'elapsed_seconds':elapsed,'time_boundary':time_boundary,'start_utc':d.get('start_utc',d.get('started_at_utc')),'tracked_source_clean':d.get('tracked_source_clean'),'sha':d.get('sha'),'total_tests_passed':d.get('total_tests_passed'),'required_native_tests':d.get('required_native_tests'),'source_before':d.get('source_before'),'source_after':d.get('source_after'),'assertions':d.get('assertions'),'host_allocations_remaining':d.get('host_allocations_remaining'),'strict_validation_status':d.get('strict_validation_status'),'reproduction_status':d.get('reproduction_status'),'backend_file_absent':d.get('backend_file_absent'),'read_after_delete':d.get('read_after_delete'),'source_sha':d.get('source_sha'),'binding_sha256':d.get('binding_sha256'),'compatibility':d.get('compatibility'),'kind':'fixture'if'fixture'in label.lower()else'actual_or_build','log_sha256':d.get('log_sha256')})
 return rows
def audit_rows(inputs,label,path):
 rows=inputs.jsonl(path,'provider-audit:'+label);groups=[]
 for op in sorted({x.get('operation','unknown')for x in rows}):
  a=[x for x in rows if x.get('operation','unknown')==op];good=[x for x in a if x.get('status')==0];complete=[x for x in good if all(isinstance(x.get(p),(int,float))for p in PHASES)];dur=[float(x['duration_us'])for x in good if isinstance(x.get('duration_us'),(int,float))]
  groups.append({'run':label,'operation':op,'callbacks':len(a),'successes':len(good),'errors':len(a)-len(good),'p50_us':quantile(dur,.5),'p99_us':quantile(dur,.99),'mean_us':statistics.fmean(dur)if dur else None,'partition_callbacks':len(complete),'phase_coverage':{p:sum(isinstance(x.get(p),(int,float))for x in good)for p in PHASES},'means':{p:statistics.fmean([float(x[p])for x in complete])if complete else None for p in PHASES},'state_read_bytes':sum(x['state_read_bytes']for x in good if isinstance(x.get('state_read_bytes'),(int,float)))if any(isinstance(x.get('state_read_bytes'),(int,float))for x in good)else None,'state_write_bytes':sum(x['state_write_bytes']for x in good if isinstance(x.get('state_write_bytes'),(int,float)))if any(isinstance(x.get('state_write_bytes'),(int,float))for x in good)else None,'output_bytes':sum(x['output_bytes']for x in good if isinstance(x.get('output_bytes'),(int,float)))if any(isinstance(x.get('output_bytes'),(int,float))for x in good)else None,'p99_sample_warning':len(dur)<100})
 samples=[{'run':label,**{k:x.get(k)for k in ['sequence','operation','status','pid','tid','start_monotonic_ns','end_monotonic_ns','duration_us','state_read_bytes','state_write_bytes','output_bytes']}}for x in rows]
 return groups,samples

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--versions',type=Path,required=True);p.add_argument('--receipt',type=pair,action='append',default=[]);p.add_argument('--run',type=pair,action='append',default=[]);p.add_argument('--http',type=pair,action='append',default=[]);p.add_argument('--provider-audit',type=pair,action='append',default=[]);p.add_argument('--trace-dir',type=Path);p.add_argument('--trace-summary',type=Path);p.add_argument('--trace-public-url');p.add_argument('--trace-browser-qa',type=Path);p.add_argument('--findings',type=Path);p.add_argument('--scope',type=Path);p.add_argument('--manual',type=Path);p.add_argument('--bundle',type=Path);p.add_argument('--trace-bundle',type=Path,help='Sanitized complete offline Trace report archive; copied byte-for-byte, separately from source bundle');p.add_argument('--script',type=pair,action='append',default=[]);p.add_argument('--category',default='perf',choices=['perf','research','ops']);p.add_argument('--slug',default='openviking-yuanrong-e2e-20261106');p.add_argument('--date');p.add_argument('--asset-source',type=Path,default=TOOLS/'reference');args=p.parse_args()
 if not re.fullmatch('[a-z0-9-]+',args.slug):p.error('unsafe slug')
 inputs=Inputs();versions=inputs.json(args.versions,'versions');
 for role,value in [('build/contract receipts',args.receipt),('workload Runs',args.run),('HTTP Runs',args.http),('Trace pipeline',args.trace_dir),('resource scope',args.scope),('final findings',args.findings)]:
  if not value:inputs.missing.append({'role':role,'file':'not provided'})
 if versions is None:p.error('versions must exist')
 receipts=receipt_rows(inputs,args.receipt);runs=[];checks=[];perf=[];audits=[];samples=[];mismatches=[];audit_paths=dict(args.provider_audit)
 for label,root in args.run:
  st=inputs.json(root/'run.status.json','run:'+label,{})or{};su=inputs.json(root/'summary.json','summary:'+label,{})or{};mu=inputs.json(root/'mutation-checks.json','mutation:'+label,[])or[];ac=inputs.json(root/'cache-acceptance.json','cache-acceptance:'+label,{})or{};ve=inputs.json(root/'verification.json','verification:'+label,{})or{}
  runs.append({'id':label,'status':st.get('status','missing'),'api':st.get('api'),'mode':st.get('mode'),'source_head':st.get('source_head'),'runtime_binary_revision':st.get('runtime_binary_revision'),'corpus_manifest_sha256':st.get('corpus_manifest_sha256'),'concurrencies':st.get('concurrencies'),'iterations':st.get('iterations_per_operation_per_thread'),'limitations':st.get('limitations',[]),'summary':{k:v for k,v in su.items()if k not in ['rows','windows']},'cache_acceptance':ac,'verification':ve,'close':st.get('close',[])})
  for row in su.get('rows',[]):perf.append({'run':label,'api':st.get('api'),'mode':st.get('mode'),**row})
  for row in mu:checks.append({'run':label,'kind':'mutation',**{k:row.get(k)for k in ['check','status','error_type','duration_ns']}})
  for diagnostic in sorted((root/'mutation-mismatches').glob('*.json')):
   observed=inputs.json(diagnostic,'mutation-mismatch:'+label,{})or{}
   mismatches.append({'run':label,'file':diagnostic.name,'operation':observed.get('operation'),'strict_immediate_check':observed.get('strict_immediate_check'),'polls':observed.get('polls'),'converged_after_ns':observed.get('converged_after_ns'),'actual_digest':hashlib.sha256(json.dumps(observed.get('actual'),sort_keys=True).encode()).hexdigest(),'expected_digest':hashlib.sha256(json.dumps(observed.get('cache_off_expected'),sort_keys=True).encode()).hexdigest()})
  checks.append({'run':label,'kind':'cache-proof','check':'cache-acceptance','status':'not_applicable'if ac.get('status')=='not_applicable'else('passed'if ac.get('valid')is True else('failed'if ac.get('valid')is False else'missing')),'note':ac.get('status')})
  if label not in audit_paths and(root/'provider-callbacks.jsonl').exists():audit_paths[label]=root/'provider-callbacks.jsonl'
 http=[]
 for label,root in args.http:
  st=inputs.json(root/'status.json','http:'+label,{})or{};rows=(inputs.jsonl(root/'http-operations.jsonl','http-requests:'+label)if(root/'http-operations.jsonl').exists()or not(root/'operations.json').exists()else inputs.json(root/'operations.json','semantic-http-requests:'+label,[]))or[]
  http.append({'id':label,'status':st.get('status','missing'),'model_mode':st.get('model_mode'),'requests':st.get('requests'),'failed_requests':st.get('failed_requests'),'model_limit':st.get('model_limit'),'cache_limit':st.get('cache_limit'),'scope':st.get('scope'),'quality_claim':st.get('quality_claim'),'retrieved_resources':st.get('retrieved_resources')})
  for row in rows:checks.append({'run':label,'kind':'HTTP','check':row.get('step'),'status':row.get('status'),'http_status':row.get('http_status'),'duration_ns':row.get('duration_ns')})
 for label,path in audit_paths.items():a,s=audit_rows(inputs,label,path);audits+=a;samples+=s
 trace={}
 if args.trace_dir:
  trace['wrapper']=inputs.json(args.trace_dir/'wrapper.latest.json','trace-wrapper',{})or{};trace['audit']=inputs.json(args.trace_dir/'trace-audit.json','trace-audit',{})or{};trace['validation']=inputs.json(args.trace_dir/'report/pipeline.validation.json','trace-validation',{})or{}
 trace_summary=inputs.json(args.trace_summary,'trace-summary',{})if args.trace_summary else{}
 findings=inputs.json(args.findings,'findings',[])if args.findings else[];scope=inputs.json(args.scope,'scope',{})if args.scope else{}
 date=args.date or datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat();updated=datetime.datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat();experiment_start=versions.get('date','未记录');base=args.output/args.category;base.mkdir(parents=True,exist_ok=True);assets=base/args.slug;
 if (base/(args.slug+'.html')).exists()or assets.exists():p.error('output page/assets already exist; use a fresh output root to preserve the previous snapshot')
 assets.mkdir()
 downloads=[]
 for label,path in args.script:
  if not inputs.note(path,'download:'+label):continue
  clean=re.sub('[^A-Za-z0-9_.-]','_',label);target=assets/'scripts'/clean;target.parent.mkdir(exist_ok=True);shutil.copy2(path,target);downloads.append({'label':label,'href':args.slug+'/scripts/'+clean,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
 if args.bundle and inputs.note(args.bundle,'source-bundle'):
  target=assets/args.bundle.name;shutil.copy2(args.bundle,target);downloads.append({'label':'可复现脚本包','href':args.slug+'/'+target.name,'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
 if args.trace_bundle and inputs.note(args.trace_bundle,'complete-offline-trace-bundle'):
  target=assets/'trace-report-offline.tar.gz';shutil.copy2(args.trace_bundle,target)
  with target.open('rb')as source:trace_digest=hashlib.file_digest(source,'sha256').hexdigest()
  downloads.append({'label':'完整 Trace 离线报告','href':args.slug+'/'+target.name,'sha256':trace_digest})
 manual=args.manual.read_text()if args.manual and inputs.note(args.manual,'manual-guide')else DEFAULT_MANUAL
 (assets/'manual-repro.md').write_text(manual)
 # Never publish raw argv, SDK tokens, HTTP bodies, absolute input paths or entire raw receipts.
 public_trace={'public_url':args.trace_public_url,'wrapper':{k:trace.get('wrapper',{}).get(k)for k in ['status','complete','analyzer_revision','source_head','source_base','pr','pr_url','issue_urls','analyzer_patch_sha256']},'structurally_valid':trace.get('audit',{}).get('structurally_valid'),'browser_validated':trace.get('audit',{}).get('browser_validated'),'runs':trace.get('audit',{}).get('runs',[]),'summary':trace_summary or{}}
 # Trace model snippets may contain paths; retain counts/coverage/limitations only and sanitize paths.
 def sanitize(v):
  if isinstance(v,str):return re.sub(r'/(?:home|root|tmp|mnt|var)/[^\s"<>]+','<artifact-path>',v)
  if isinstance(v,list):return[sanitize(x)for x in v]
  if isinstance(v,dict):return{k:sanitize(x)for k,x in v.items()if not any(t in k.lower()for t in ['password','secret','token','credential','api_key'])}
  return v
 if args.trace_browser_qa:
  browser_qa=inputs.json(args.trace_browser_qa,'trace-browser-qa',{})or{}
  public_trace['browser_qa']={k:browser_qa.get(k)for k in ['status','valid','errors','url','checked_urls','widths']}
  public_trace['browser_validated']=browser_qa.get('status')=='passed'or browser_qa.get('valid')is True
 public_trace=sanitize(public_trace);scope=sanitize(scope);findings=sanitize(findings)
 public_trace['compatibility_patch_applied']=bool(public_trace.get('wrapper',{}).get('analyzer_patch_sha256'))
 public_trace['original_pipeline_status']=(findings.get('sdk_phase_pipeline_status')if isinstance(findings,dict)else None)
 public_trace['execution_label']=('分析兼容补丁 + 运行通过'if public_trace['compatibility_patch_applied']and public_trace.get('structurally_valid')is True else'分析兼容补丁；运行/验收见回执'if public_trace['compatibility_patch_applied']else'固定主干原始分析器')
 data={'date':date,'updated':updated,'experiment_start':experiment_start,'versions':versions,'receipts':receipts,'runs':runs,'http':http,'checks':checks,'mutation_mismatches':mismatches,'performance':perf,'audits':audits,'audit_samples':samples,'phase_fields':PHASES,'phase_labels':LABELS,'trace':public_trace,'scope':scope,'findings':findings,'downloads':downloads,'missing_inputs':inputs.missing,'inputs':inputs.files,'readme':'Missing is not zero or pass; metrics are scoped to their own version/run.','status':'evidence_report_generated_not_completion_certified'}
 sections=[];titles=['结果边界、版本与证据','开发模块与构建脚本','端到端流程与一致性验证','冷热、并发与请求性能','Provider 分解与 Trace 归因','手动复现与结论边界']
 versions_rows=[]
 for key,value in versions.items():
  if isinstance(value,dict)and('sha'in value or'repository'in value):versions_rows.append([E(key),'<code>'+E(value.get('sha','未取得'))+'</code>',safe_link(value.get('repository',''),value.get('repository','未取得'))])
 body='<p class="lead">历史内置 Provider 与当前主干动态库分开验证。构建、真实 SDK 合约、HTTP 路由、缓存命中证据和性能各自需要运行回执，任一缺失都不会自动显示为通过。</p>'+figure('gates','实验链路的证据状态','图 1-1 色块依据输入回执显示状态；结构通过不代表全量运行或性能达标。',300)+table(['版本对象','精确提交','源码'],versions_rows)
 body+='<details><summary>资源与隔离边界（来自本次采集）</summary><pre>'+E(json.dumps(scope,ensure_ascii=False,indent=2)if scope else'未取得资源、后台干扰和监控回执；不能假定独占或资源相同。')+'</pre></details>'
 sections.append(chapter(1,titles[0],body))
 body=figure('modules','两条构建路线与当前动态插件','图 2-1 结构示意；颜色表示模块职责，实际构建状态见下表。',490)+table(['阶段 / 回执','状态','退出码','耗时秒','断言 / Host 留存','范围 / 兼容信息'],[[E(x['label']+' / '+str(x['stage'])),status(x['status']),scalar(x['exit_code']),scalar(x['elapsed_seconds']),scalar(x['assertions'])+' / '+scalar(x['host_allocations_remaining']),E(('仅官方 fixture；非真实 SDK 合约。 'if x['kind']=='fixture'else'')+str(x.get('compatibility')or'')+(' · Rust tests '+str(x['total_tests_passed'])+'；实际 Worker 集成 '+str(sum(v is True for v in(x.get('required_native_tests')or{}).values()))if x.get('total_tests_passed')is not None else'')+' · '+str(x.get('time_boundary')or'未取得计时边界'))]for x in receipts])+figure('build-times','逐次构建和验证耗时','图 2-2 只绘制回执中有实际耗时的尝试；失败尝试保留，不将缺失耗时补零。',360)
 body+=table(['脚本','执行逻辑','可复现保证'],[
 ['fetch_sources.py','固定 SHA 下载，已有目录必须同版且 tracked clean','拒绝隐式 reset 和跨版本复用'],['lab.py / build-datasystem.sh','官方构建入口、独立 target、jobs/配额、逐次日志和退出码','保留失败尝试、编译参数和产物哈希'],['build-plugin.sh / plugin CMake','当前 OV ABI + 公开 KVClient SDK 编译独立 so','区别原私仓产物与本次自建实验端口'],['workload.py / http_e2e.py','真实 LocalFS、cache-off oracle、读取/查询/变更、HTTP 路由','结果 digest 与缓存证据分别验收，避免 fallback-only 假阳性'],['run_trace_pipeline.py','完整 Run 快照→固定主干 pipeline→六阶段结构审计','不把单个 Trace 拆成 Run；保留覆盖缺失与失败']])
 sections.append(chapter(2,titles[1],body))
 body=figure('e2e-flow','请求、缓存与正式内容的验证流程','图 3-1 当前主干缓存 read_dir(ls)、stat、tree、glob、grep 的查询结果；read 字节直接委托 backend。模型/索引证据另行验证。',440)+table(['逻辑 Run','API / Provider','状态','缓存命中验收','运行版本'],[[E(x['id']),E(str(x['api'])+' / '+str(x['mode'])),status(x['status']),('不适用'if x['cache_acceptance'].get('status')=='not_applicable'else status(x['cache_acceptance'].get('valid'))),E(str(x['runtime_binary_revision']or'未取得'))]for x in runs])+table(['HTTP Run','状态','请求数','校验失败数','模型模式','范围 / 返回资源数'],[[E(x['id']),status(x['status']),scalar(x['requests']),scalar(x['failed_requests']),E(str(x['model_mode']or'未取得')),E(str(x['scope']or'文件路由'))+' / '+scalar(x['retrieved_resources'])]for x in http])+table(['Run','验证项','类型','状态','HTTP / 耗时 ms'],[[E(x['run']),E(str(x.get('check'))),E(x['kind']),status(x.get('status')),scalar(x.get('http_status'))+' / '+scalar(x.get('duration_ns')/1e6 if isinstance(x.get('duration_ns'),(int,float))else None)]for x in checks])
 body+='<h3>历史分支：单 writer / 多 reader 的共享 namespace 复现</h3>'+table(['场景','严格校验','正式文件已删除','预期','实际返回'],[[E(x['label']),status(x['strict_validation_status']),status(x['backend_file_absent']),E(str((x['read_after_delete']or{}).get('expected','未取得'))),E(str((x['read_after_delete']or{}).get('returned_hex','未取得')))+' (hex)']for x in receipts if x.get('reproduction_status')])+'<p>这一结果只适用于记录的历史参考分支和绑定/SDK；它与当前主干异步查询失效窗口是不同问题，不跨版本归因。</p>'
 body+='<h3>变更后立即校验失败与后续观测</h3>'+table(['Run / 操作','立即校验','首次匹配观测上界 ms','轮询次数','诊断指纹'],[[E(x['run']+' / '+str(x['operation'])),status(x['strict_immediate_check']),scalar(x['converged_after_ns']/1e6 if isinstance(x['converged_after_ns'],(int,float))else None),scalar(x['polls']),'<code>'+E(x['actual_digest'][:12])+' → '+E(x['expected_digest'][:12])+'</code>']for x in mismatches])+'<p>后续轮询匹配不改变立即校验的失败状态。上界从首次发现不一致开始计时，包含等待和查询执行，不能当作精确失效时延。没有 Redis 等控制组时，不把该现象单独归为上游或 Provider 的缺陷。</p>'
 body+='<p>HTTP 文件路由跑通不能证明语义检索质量、真实模型服务或生产 HA。若 model_mode 是 deterministic_fixture，页面仍会明确标记；真实存储与 SDK 证据不能被模型替身替代。</p>'
 sections.append(chapter(3,titles[2],body))
 body='<p>选择独立 Run 与操作，查看其 cold/warm、并发 cohort。cold 是新缓存 namespace 的首轮序列，OS 页缓存已可能被 oracle 预热；并发是同一 binding 的线程，不是独立多客户端。</p><div class="controls"><label>Run <select id="run-select"></select></label><label>操作 <select id="op-select"></select></label></div>'+figure('latency','成功请求的 P50 / P99','图 4-1 只统计结果正确的成功请求。小于 100 个样本的 P99 在表格标记，不把不同版本直接算提升。',390)+figure('goodput','成功请求与 cohort wall time','图 4-2 goodput 为本操作成功次数除以整个 cohort 墙钟时间，包含同 cohort 其他操作与校验开销，不等同纯 API QPS。',320)+folded('展开完整冷热/并发性能表（'+str(len(perf))+' 行）',table(['Run / 操作','phase / 并发','成功 / 尝试','P50 ms','P99 ms','goodput / s','P99 样本'],[[E(x['run']+' / '+str(x.get('operation'))),E(str(x.get('phase'))+' / '+str(x.get('concurrency'))),scalar(x.get('successes'))+' / '+scalar(x.get('attempts')),scalar(x.get('p50_ms')),scalar(x.get('p99_ms')),scalar(x.get('operation_successes_per_cohort_second')),'少于100，谨慎解释'if x.get('p99_sample_warning')else'见逐次记录']for x in perf]))
 sections.append(chapter(4,titles[3],body))
 body='<p>lock_wait_us 包含 callback 入口的墙钟/PID/TID 等记账与锁等待，标为“入口/锁等待”；decode_us 包含状态校验和 TTL 过期扫描。Plugin audit 是当前实验适配器的实测分解；SDK pipeline 解析的是真实 SDK/Worker Trace。两者覆盖范围不同，audit sequence 不是 SDK Trace ID，不能直接拿不同线程或跨主机单调时钟相减。</p>'+figure('provider-phases','Provider callback 平均耗时分解','图 5-1 仅对全部分解字段具备的同一组 callback 计算算术均值，比例属于 Provider callback 内部，不是应用时延份额；不能相加各阶段 P99。Audit 输出/flush 未计入 duration_us，但影响调用者端到端时延。',450)+figure('amplification','整状态记录大小与 callback 耗时','图 5-2 每点是一条实际 callback；如超过 5,000 行则均匀抽样展示，统计表仍使用全部输入行。',390)+table(['Run / callback','成功 / 全部','完整分解样本','P50 us','P99 us','State 读 / 写 MiB'],[[E(x['run']+' / '+x['operation']),scalar(x['successes'])+' / '+scalar(x['callbacks']),scalar(x['partition_callbacks']),scalar(x['p50_us']),scalar(x['p99_us']),scalar(x['state_read_bytes']/1048576 if x['state_read_bytes']is not None else None)+' / '+scalar(x['state_write_bytes']/1048576 if x['state_write_bytes']is not None else None)]for x in audits])
 wrapper=public_trace.get('wrapper',{});body+=table(['Trace pipeline 项','结果'],[['分析源码',E(str(wrapper.get('analyzer_revision')or'未取得'))],['源码 head / base',E(str(wrapper.get('source_head')or'未取得'))+' / '+E(str(wrapper.get('source_base')or'未取得'))],['分析器变更状态',E(public_trace['execution_label'])],['兼容补丁 SHA256',E(str(wrapper.get('analyzer_patch_sha256')or'无补丁回执'))],['原始主干 pipeline 结果',E(str(public_trace.get('original_pipeline_status')or'未取得，不能由补丁运行反推原始通过'))],['补丁运行状态',status(wrapper.get('status'))],['六阶段结构有效',status(public_trace.get('structurally_valid'))],['发布前浏览器验收',('通过'if public_trace.get('browser_validated')is True else'未完成浏览器验收')]])
 trace_rows=(trace_summary or{}).get('rows',[]);body+=folded('展开完整 SDK phase 表（'+str(len(trace_rows))+' 行）',table(['Run / 操作','Trace phase','样本','P50 us','P99 us','覆盖边界'],[[E(str(x.get('run'))+' / '+str(x.get('operation'))),E(str(x.get('phase'))),scalar(x.get('samples')),scalar(x.get('p50_us')),scalar(x.get('p99_us')),E(str(x.get('coverage','未取得')))]for x in trace_rows]))
 if public_trace.get('public_url'):body+='<div class="refs">'+safe_link(public_trace['public_url'],'打开完整 Trace 报告（修正范围见回执）')+'</div>'+'<p>完整明细保留全部 Trace；读取详情页约221MB，本轮桌面 Chromium 初始化约54–56秒。浏览器加载开销单列，不纳入SDK性能统计；本页汇总图可先浏览。</p>'
 if public_trace.get('runs'):body+='<details><summary>Pipeline 逐 Run 覆盖与缺失审计</summary><pre>'+E(json.dumps(public_trace['runs'],ensure_ascii=False,indent=2))+'</pre></details>'
 if not trace_rows:body+='<p class="missing">未提供可核对的 Trace phase 统计，未从 Provider 平均耗时反推 SDK 内部瓶颈或网络 RTT。</p>'
 sections.append(chapter(5,titles[4],body))
 body='<p class="lead">当前自建 so 是单宿主机排他 namespace + 整状态单 KV 提交的实验端口。它的串行锁、JSON/hex、全记录读写和拷贝是明确的设计成本，不能当作优化后的 Yuanrong 产品性能。</p>'
 if findings:
  for f in findings if isinstance(findings,list)else findings.get('top_findings',findings.get('findings',[])):body+='<article class="detail"><h3>'+E(f.get('title',f.get('id','分析结论')))+'</h3><p>'+E(f.get('summary',f.get('conclusion',f.get('text',''))))+'</p><p><b>证据：</b>'+E(str(f.get('evidence',f.get('state','未提供'))))+'</p><p><b>适用范围：</b>'+E(str(f.get('scope',f.get('limit','未提供'))))+'</p></article>'
 else:body+='<div class="detail missing">尚未提供最终瓶颈结论。图表用于观察已有证据，不代替因果审查。</div>'
 body+='<details><summary>手动复现指导（展开步骤或下载）</summary><pre>'+E(manual)+'</pre></details><div class="download-row">'+safe_link(args.slug+'/manual-repro.md','下载手动复现指南')+''.join(safe_link(x['href'],x['label'])for x in downloads)+'</div><p>每个 Run 使用新目录与新 namespace，保存输入/产物哈希、原始日志、回执和资源边界；正式采样前确认后台构建已结束。异常或不确定写入后使用新 namespace，不抢占旧 owner。</p><div class="refs">'+safe_link('../research/openviking-yuanrong-provider-review-20261106.html','参考实现源码审查')+' · '+safe_link('../research/openviking-landscape-20261020.html','OpenViking 定位总览')+' · '+safe_link(versions.get('analysis',{}).get('pr',''),'PR2485')+'</div>'
 if inputs.missing:body+='<details><summary>未取得的输入证据</summary><pre>'+E(json.dumps(inputs.missing,ensure_ascii=False,indent=2))+'</pre></details>'
 body+='<div class="refs">'+safe_link(args.slug+'/data.json','图表与归一化证据')+' · '+safe_link(args.slug+'/SHA256SUMS','发布文件校验清单')+'</div>'
 sections.append(chapter(6,titles[5],body))
 template=(TOOLS/'reference/assets/template.html').read_text().split('</head>')[0].replace('PAGE_TITLE','OpenViking × Yuanrong：构建、端到端与 Trace 复现实验')
 nav=''.join(f'<a href="#s{i}"><span>{i:02}</span>{E(t)}</a>'for i,t in enumerate(titles,1))
 page=template+f'<link rel="stylesheet" href="{args.slug}/report.css?v=1"></head><body><aside class="ov-nav" data-yche-native-toc="pure"><a class="brand" href="/">YCHE.ME / EXPERIMENT</a><strong>OpenViking × Yuanrong</strong><small>真实构建 · 端到端 · Trace<br>实验开始 {E(experiment_start)}<br>报告发布 {E(date)}</small><nav>{nav}</nav></aside><main class="content-area ov-main"><header class="hero"><div class="eyebrow">REPRODUCIBLE EXPERIMENT · {E(date)}</div><h1>OpenViking × Yuanrong<br>构建、端到端与 Trace 复现</h1><p>版本、回执、缓存命中、请求延迟与 SDK 归因分层展示。历史参考实现和当前主干自建动态库不混用结论。实验从 {E(experiment_start)} 晚间延续至 {E(date)} 凌晨，版本日期和网页发布日期分别记录。</p><div class="stats"><div><strong>{len(receipts)}</strong><span>纳入的构建/验证回执</span></div><div><strong>{len(runs)}</strong><span>独立 workload Run</span></div><div><strong>{len(http)}</strong><span>HTTP 验证 Run</span></div><div><strong>{len(samples)}</strong><span>Provider audit 行</span></div></div></header>'+''.join(sections)+'<footer>本报告依据固定版本与实际输入回执生成；未取得的运行证据保持空缺，原始日志由实验记录保留。</footer></main><script src="/assets/js/site.js"></script>'+f'<script src="{args.slug}/echarts.min.js"></script><script src="{args.slug}/data.js?v=1"></script><script src="{args.slug}/report.js?v=1"></script></body></html>'
 (base/(args.slug+'.html')).write_text(page)
 (assets/'data.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');display=dict(data);step=max(1,math.ceil(len(samples)/5000));display['audit_samples']=samples[::step];display['audit_samples_total']=len(samples);display['audit_plot_sampling']='uniform subset; aggregates use all rows';(assets/'data.js').write_text('window.LAB_DATA='+json.dumps(display,ensure_ascii=False,separators=(',',':'))+';\n')
 shutil.copy2(args.asset_source/'echarts.min.js',assets/'echarts.min.js');shutil.copy2(TOOLS/'report.js',assets/'report.js');(assets/'report.css').write_text((args.asset_source/'report.css').read_text()+'\n.ov-main .missing{color:#8b6525;background:#fff8e8;padding:12px;border-radius:8px}.ov-main pre{white-space:pre-wrap;overflow-wrap:anywhere}.ov-main td{overflow-wrap:anywhere}.ov-main select{max-width:100%}.ov-main .stats span{display:block}.ov-main .detail{margin:14px 0}\n')
 manifest=[base/(args.slug+'.html')]+sorted(x for x in assets.rglob('*')if x.is_file()and x.name!='SHA256SUMS');(assets/'SHA256SUMS').write_text(''.join(hashlib.sha256(x.read_bytes()).hexdigest()+'  '+str(x.relative_to(base))+'\n'for x in manifest))
 proposal={'page':args.category+'/'+args.slug+'.html','entry':{'t':'OpenViking × Yuanrong：构建、端到端与 Trace 复现实验','p':args.category+'/'+args.slug+'.html','d':date,'u':updated,'c':args.category,'g':'REQUIRES_CANONICAL_GROUP_SELECTION','e':'固定版本构建、真实Provider合约、HTTP与缓存验收、冷热并发性能、SDK Trace及手动复现。','tg':['OpenViking','Yuanrong','Provider','构建','Trace','PR2485','端到端','可复现']},'not_registered_or_deployed':True,'completion_not_certified':True}
 (args.output/'publication-proposal.json').write_text(json.dumps(proposal,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'page':str(base/(args.slug+'.html')),'receipts':len(receipts),'runs':len(runs),'audit_rows':len(samples),'missing':len(inputs.missing),'published':False},ensure_ascii=False))
DEFAULT_MANUAL='''以下为通用顺序；最终命令须合并本次脚本包和实际运行回执。
1. 在 tiantiyun-80c128g 准备隔离 LAB_ROOT，读取 versions.json，按精确 SHA 获取源码。
2. 记录 CPU/内存/cgroup、已有进程和磁盘空间；只管理本任务的 unit/PID。
3. 构建固定工具链与 SDK；保留失败尝试和兼容参数；核对 SDK/Worker/so 的哈希与 ldd。
4. 历史分支与当前主干分别构建、分别设置 Python binding/SDK 路径，禁止覆盖共用 target。
5. 当前主干：构建实验 Provider so，使用全新 namespace、single_host_exclusive=true，保留 SQLite QueueFS 与 filesystem PathLock。
6. 启动独立 Worker；先执行实际 SDK 合约，再执行真实 HTTP 文件路由和缓存命中验收。
7. corpus prepare 一次，每个逻辑 Run 使用新输出目录；off/dynamic/redis、版本、cold/warm和并发范围记录清楚。
8. 正式采样前确认所有构建终止；收集 CPU/IO/进程/cgroup 与干扰情况。
9. 诊断 Run 启用 trace_threshold_us=1、DATASYSTEM_* 日志环境；不要与低日志性能 Run混算。
10. 停止日志写入后，将完整每 Run 日志快照交给最新主干 scripts/ds_trace_analysis.py pipeline，执行 preflight、六阶段分析和覆盖审计。
11. 使用本生成器读取实际回执与统计，完成真实浏览器、图例、移动端、下载和手动复现检查后再发布。
异常写入或非正常关闭后换新 namespace，不自动删除/抢占旧 owner。'''
if __name__=='__main__':main()

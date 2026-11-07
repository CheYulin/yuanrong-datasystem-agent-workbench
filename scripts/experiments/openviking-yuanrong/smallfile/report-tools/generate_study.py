#!/usr/bin/env python3
"""Render a static, source-backed yche.me small-file cache study."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import shutil
from statistics import median

HERE = Path(__file__).resolve().parent
SLUG = 'openviking-smallfile-cache-20261107'
MANUAL = '../ops/openviking-yuanrong-manual-20261107.html'
E2E = './openviking-yuanrong-e2e-20261106.html'
OV = 'https://github.com/volcengine/OpenViking/blob/b8e88959f3ab437b4d08514eceaa7221cca470dc/crates/ragfs/src/cache/wrapper.rs#L653'
DS = 'https://gitcode.com/openeuler/yuanrong-datasystem/blob/5693607ffadabd4a450e3bceca93ee7373d8defd'
LABELS = {'redis': 'Redis', 'valkey': 'Valkey', 'dragonfly': 'Dragonfly', 'yr-local': 'YR 本地亲和', 'yr-meta': 'YR 元数据亲和'}
TITLES = ['实验范围与结论', '成功吞吐、尾延迟与资源', '两种亲和路径的实际落点',
          '接口日志耗时核查', '竞品与 OpenViking 接入', '复现与证据下载']


def read(path):
    return json.loads(Path(path).read_text())


def h(value):
    return html.escape(str(value), quote=True)


def f(value, digits=1):
    return '未观测' if value is None else f'{value:,.{digits}f}'


def table(headers, rows):
    head = ''.join(f'<th scope="col">{h(value)}</th>' for value in headers)
    body = ''.join('<tr>' + ''.join(f'<td data-label="{h(key)}">{value}</td>' for key, value in zip(headers, row)) + '</tr>' for row in rows)
    return f'<table class="sf-table"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def figure(key, title, caption, tall=False):
    cls = 'sf-chart tall' if tall else 'sf-chart'
    return (f'<figure><div class="sf-fighead"><span>{h(title)}</span><button type="button" data-chart-download="{h(key)}">下载 PNG</button></div>'
            f'<div id="{h(key)}" class="{cls}" role="img" aria-label="{h(title)}"></div><figcaption>{h(caption)}</figcaption></figure>')


def link(url, label):
    return f'<a href="{h(url)}">{h(label)}</a>'


def section(n, body):
    return f'<section id="s{n}"><h2><span>{n:02}</span> {h(TITLES[n-1])}</h2>{body}</section>'


def headline(matrix, preview):
    if preview:
        return '本地预验收预览使用 4 KiB、32 客户端单次样本。正式矩阵和接口日志归因完成后使用独立的公开页面。'
    selected = [group for group in matrix['grouped_metrics'] if group['size'] == 4096 and group['threads'] == 32]
    statements = []
    for op in ('get', 'set'):
        rows = [row for row in selected if row['op'] == op]
        winner = max(rows, key=lambda row: row['metrics']['ops_per_second']['median'])
        yr = next(row for row in rows if row['variant'] == 'yr-local')
        base = next(row for row in rows if row['variant'] == 'redis')
        ratio = yr['metrics']['ops_per_second']['median'] / base['metrics']['ops_per_second']['median']
        statements.append(f'{op.upper()} 由 {LABELS[winner["variant"]]} 取得最高成功吞吐 {f(winner["metrics"]["ops_per_second"]["median"],0)} 对象/秒，'
                          f'YR 本地亲和为 Redis 的 {ratio:.2f} 倍')
    return '4 KiB、32 客户端下，' + '。'.join(statements) + '。各尺寸和并发的排名可切换查看。'


def overview(matrices, interfaces, builds, preview):
    total_cases = sum(matrix['total_cases'] for matrix in matrices)
    total_objects = sum(matrix['successful_objects'] for matrix in matrices)
    paired = sum(run['matched_calls'] for run in interfaces['runs'])
    cards = [(f(total_cases, 0), '独立性能 Run'), (f(total_objects, 0), '成功的对象操作'),
             (f(paired, 0), '同 Trace SDK 接口日志配对')]
    body = '<div class="sf-kpis">' + ''.join(f'<div class="sf-kpi"><strong>{h(value)}</strong><small>{h(label)}</small></div>' for value, label in cards) + '</div>'
    body += f'<div class="sf-note">{h(headline(matrices[0], preview))}</div>'
    rows = [[h(name), h(builds[name]['version']), f'<code>{h(builds[name]["commit"])}</code>', link(builds[name]['url'], '固定构建来源')]
            for name in ('redis','valkey','dragonfly')]
    rows.append(['Yuanrong', '0.10.1', f'<code>{h(interfaces["runtime_head"])}</code>', link(DS, '固定 DataSystem 源码')])
    body += table(['实现','版本','固定提交','来源'], rows)
    body += '<p>同一台 x86_64 主机的同一 NUMA 节点。每种数据服务可用 8 个物理核与 16 GiB cgroup 内存。YR 由两个 Worker 分用，另有 2 核 / 4 GiB Coordinator。客户端独立 8 核 / 16 GiB，监控 1 核 / 1 GiB。宿主机仍有其他工作负载。</p>'
    body += '<p>每线程持有独立客户端，逐请求同步调用，关闭 pipeline、持久化和 TTL。64 字节合成键映射到二进制对象。GET 返回拥有自身内存的字符串，逐次校验字节并计入吞吐墙钟。SET 覆写已预填的键，逐次检查返回码，计时后读取并校验全部键。RESP 走 loopback TCP，YR 根据路径走 SHM 或 TCP。</p>'
    if not preview:
        body += '<p>每轮使用 1,024 个键。对象尺寸从 1 KiB 到 1 MiB 时，工作集随之从 1 MiB 增至 1 GiB，大小曲线同时体现单对象传输与工作集局部性。</p>'
    return body


def leaders(matrices):
    comparisons = []
    groups = [group for matrix in matrices for group in matrix['grouped_metrics'] if group['threads'] == 32]
    sizes = sorted({row['size'] for row in groups})
    for size in sizes:
        for operation in ('get','set'):
            rows = [row for row in groups if row['size'] == size and row['op'] == operation]
            if not rows:
                continue
            throughput = max(rows,key=lambda row:row['metrics']['ops_per_second']['median'])
            latency = min(rows,key=lambda row:row['metrics']['p99_us']['median'])
            by_variant = {row['variant']:row['metrics']['ops_per_second']['median'] for row in rows}
            ratio = by_variant['yr-local']/by_variant['redis']
            comparisons.append([h(f'{size//1024} KiB · {operation.upper()}'),
                                h(f'{LABELS[throughput["variant"]]} · {f(throughput["metrics"]["ops_per_second"]["median"],0)}'),
                                h(f'{LABELS[latency["variant"]]} · {f(latency["metrics"]["p99_us"]["median"])}'),
                                f'{ratio:.2f}×'])
    return table(['32 客户端','最高成功吞吐（对象/秒）','最低 P99（µs）','YR 本地 / Redis 吞吐'],comparisons)


def benchmark(matrices):
    body = ('<div class="sf-toolbar"><label>操作 <select id="sf-op"><option value="get">GET</option><option value="set">SET</option></select></label>'
            '<label>对象尺寸 <select id="sf-size"></select></label><label>并发 <select id="sf-threads"></select></label>'
            '<span id="sf-cohort" aria-live="polite"></span></div>')
    body += figure('sf-scale-chart','并发与成功吞吐','图 2-1 线上的点取各独立 Run 成功吞吐的中位数，GET 与 SET 分开统计。')
    body += figure('sf-frontier-chart','每次重复的 P99 与成功吞吐','图 2-2 每个点来自一个实际 Run。横纵轴使用对数刻度，便于观察相差较大的部署。')
    body += '<div id="sf-cohort-table"></div>'
    body += figure('sf-resource-chart','计时窗口内的 cgroup CPU 占用','图 2-3 使用窗口内完整采样点的 CPU 时间增量。Coordinator 单独计入，RESP 无对应组件。')
    samples = [row['monitor'] for matrix in matrices for row in matrix['runs']]
    coverage = [row['coverage_fraction'] for row in samples if row.get('coverage_fraction') is not None]
    body += (f'<p>{len(coverage)}/{len(samples)} 个 Run 具有完整 cgroup 采样区间，区间覆盖率中位数为 '
             f'{f(100*median(coverage) if coverage else None)}%。内存使用 cgroup 计费，避免重复计算共享内存映射。'
             'pidstat、iostat 和 dstat 与每轮原始回执一同保存。</p>')
    body += '<h3>2.1 各尺寸下的领先实现</h3>' + leaders(matrices)
    body += ('<p>P99 先在单个 Run 的成功样本上取最近秩，再对独立重复取中位数。表格同时显示重复范围。闭环负载表示这些客户端能持续发出的请求速率。逐 Run CSV、内存与 I/O 观察见第 6 章。</p>')
    return body


def affinity(interfaces):
    rows = []
    for run in interfaces['runs']:
        observed = run['placement']
        routes = ', '.join(f'W{key[-1]} {value}' for key, value in sorted(observed['data_workers'].items()))
        rows.append([h('本地' if run['mode'] == 'local' else '元数据'), run['operation'].upper(),
                     h(f'{run["size_bytes"]//1024} KiB / {run["clients"]}'),
                     h(f'{observed["validated"]}/{run["total_calls"]}'), h(routes or '未观测'),
                     h(observed['cross_bound_data_workers']), h(observed['remote_metadata_worker'] if run['operation']=='set' else '不适用')])
    return ('<p>每个客户端固定绑定 W0 或 W1。两个 Worker 各自有独立进程与共享内存，位于同一物理机。元数据亲和组启用 <code>PREFERRED_META_OWNER</code>，本地组启用 <code>enableLocalCache</code>。</p>' +
            figure('sf-placement-chart','4 KiB 单客户端写入的实际 Worker','图 3-1 数据列依据成功 Publish，元数据列依据同 Trace 的 UpdateMeta 执行响应。颜色标记 W0 或 W1。') +
            table(['模式','操作','尺寸 / 并发','已验证','数据所在 Worker','跨绑定 Worker 取数/发布','写入更新对端元数据'], rows) +
            '<p>本地 GET 需要看到绑定 Worker 本地命中且 <code>remoteObjects=0</code>。元数据亲和 GET 需要看到客户端选择元数据入口并收到同 Worker 的 <code>QueryAndGet inlineHit=1</code>。写入用同 Trace 的选路、Publish 和元数据响应核对落点。对端 Worker 仍在本机。</p>')


def trace_analysis(interfaces, pipeline):
    total = sum(run['total_calls'] for run in interfaces['runs'])
    matched = sum(run['matched_calls'] for run in interfaces['runs'])
    anomalous = sum(run['outside_parent_beyond_1us'] for run in interfaces['runs'])
    def diagnostic(mode, op, clients=1):
        return next(run for run in interfaces['runs'] if run['mode'] == mode and run['operation'] == op
                    and run['size_bytes'] == 4096 and run['clients'] == clients)
    local_get, local_set, meta_set = diagnostic('local','get'), diagnostic('local','set'), diagnostic('meta','set')
    local_get_8, meta_get_8 = diagnostic('local','get',8), diagnostic('meta','get',8)
    phases = meta_set['phase_us']
    stage_shares = [(row['phase_us']['client.rpc.create_total'] + row['phase_us']['client.rpc.publish_total']) / row['sdk_us']
                    for row in meta_set['calls'] if row['sdk_us'] and
                    {'client.rpc.create_total','client.rpc.publish_total'} <= row['phase_us'].keys()]
    local_cohorts = []
    for cross in (False, True):
        rows = [row for row in local_set['calls'] if row.get('metadata_update') and
                (row['metadata_worker'] != row['data_worker']) is cross]
        local_cohorts.append(['同 Worker' if not cross else '同机对端 Worker', f(len(rows),0),
                              f(median(row['sdk_us'] for row in rows)),
                              f(median(row['metadata_update']['duration_us'] for row in rows))])
    body = (f'<div class="sf-note"><strong>{matched:,}/{total:,} 个调用唯一配对</strong>。外层调用比 access 记录多出的时间按每条调用计算。'
            f'允许 1 µs 整数计时精度，超出父窗的记录为 {anomalous} 条。4 KiB 单客户端本地 GET 的日志 P50 为 {f(local_get["sdk_us"]["p50"],0)} µs，'
            f'本地 SET 为 {f(local_set["sdk_us"]["p50"],0)} µs。接口记录口径可用于定位这组差异。</div>')
    body += ('<div class="sf-toolbar"><label>独立 Trace Run <select id="sf-trace-run"></select></label>'
             '<span id="sf-log-summary" aria-live="polite"></span></div>')
    body += figure('sf-log-match-chart','外层 API 和 SDK 根访问记录','图 4-1 每点是一条真实 Trace。参考线表示两侧耗时相等。浮点外层耗时与整数微秒日志逐条比较。')
    body += figure('sf-phase-chart','SDK access 内的阶段分布','图 4-2 阶段取自客户端根 access 行，P50 与 P99 按本阶段有观测的调用计算。窗口可能嵌套。', True)
    body += '<div id="sf-phase-table"></div>'
    body += (f'<p>4 KiB 单客户端元数据亲和 SET 的 Create 总窗口 P50 为 {f(phases["client.rpc.create_total"]["p50"],0)} µs，'
             f'Publish 总窗口为 {f(phases["client.rpc.publish_total"]["p50"],0)} µs，复制为 {f(phases["client.process.memory_copy"]["p50"],0)} µs。'
             f'Create 和 Publish 在源码中串行执行。{len(stage_shares)} 个同 Trace 调用中，逐条相加后占 SDK 根耗时的比例中位数为 {f(100*median(stage_shares))}%。'
             f'{link(DS+"/src/datasystem/client/object_cache/routed_mode.cpp#L421","Create、复制和 Publish 源码")}。</p>')
    body += '<h3>4.1 本地亲和 SET 的元数据更新</h3>' + table(['4 KiB 单客户端','调用数','SDK 中位数 µs','元数据更新窗口中位数 µs'],local_cohorts)
    body += ('<p>SDK 根在生成 access 日志之前取时。外层还覆盖调用上下文、日志写入和收尾操作。两侧差值是这段边界的合计，细分需要额外打点。'
             'Trace 诊断开启了逐请求日志，绝对时延与第 2 章低扰动性能组分别使用。应用实际返回码与完整字节校验独立记录，避免 GET 未命中的日志状态归一影响成功判断。</p>')
    body += (f'<p>4 KiB、8 客户端 GET 的逐条外层减 SDK 耗时差，P99 在本地亲和为 {f(local_get_8["delta_us"]["p99"],0)} µs，'
             f'在元数据亲和为 {f(meta_get_8["delta_us"]["p99"],0)} µs。接口日志可用于拆解 SDK 耗时。评估应用尾延迟时，应保留外层计时。</p>')
    state = '已验证' if pipeline.get('valid') is True else '本地预览尚未绑定通过回执'
    body += (f'<p>PR 2485 流程状态 {state}。每个完整 Run 独立进入 Triage、读、写和 NUMA 分析，保留原始 RPC 和阶段分母。'
             f'原始日志和缺 Worker 身份使用独立分析补丁。第一次分析保留 6 个元数据组的排序失败。'
             f'{link("https://gitcode.com/openeuler/yuanrong-datasystem/pull/2485", "DataSystem PR 2485")}。'
             f'{link(DS + "/src/datasystem/client/kv_cache/kv_client.cpp#L302", "SDK Get 记录边界")}。</p>')
    return body


def competitors(resp):
    rows = [
        ['Redis 8.10.3','成熟 RESP 生态与 I/O 线程','同一 hiredis 客户端、8 I/O 线程、关闭 RDB / AOF。',link('https://github.com/redis/redis/releases/tag/8.10.3','版本记录')],
        ['Valkey 9.1.3','并行 I/O 与对象布局优化','相同 RESP 负载和 CPU 预算，实测覆盖 1 KiB 至 1 MiB。',link('https://github.com/valkey-io/valkey/releases/tag/9.1.3','版本记录')],
        ['Dragonfly v2.1','单实例内多核分片执行','8 proactor / 8 shard。io_uring 试启动观测到 epoll，正式显式使用 epoll。',link('https://github.com/dragonflydb/dragonfly/releases/tag/v2.1','版本记录')],
        ['Yuanrong','数据落点、元数据管理与同机 SHM','按对象存储原始内容，可分别选择元数据亲和与绑定本地读写。',link(DS + '/include/datasystem/utils/connection.h','公开 SDK 配置')],
        ['JuiceFS / Mooncake','文件系统底座与推理 KV 路线','前者对照正式文件系统与多级缓存，后者对照跨机对象传输和推理 KV。本表性能矩阵使用上面四个产品。',link('https://juicefs.com/docs/community/guide/cache/','JuiceFS 缓存') + ' · ' + link('https://github.com/kvcache-ai/Mooncake','Mooncake')],
    ]
    body = table(['产品','技术路线','本次用途','官方来源'], rows)
    if resp.get('rows'):
        body += '<h3>5.1 RESP 命令阶段</h3>'
        body += table(['服务','操作 / 并发','调用数','服务器命令均值 µs','客户端均值 µs'], [
            [h(LABELS[row['backend']]),h(f'{row["op"].upper()} / {row["threads"]}'),f(row['calls'],0),
             f(row['command_mean_us'],2),f(row['client_mean_us'],2)] for row in resp['rows']
        ])
        body += '<p>命令累计时间取测量窗前后计数器增量，仅在命令次数和本轮调用数一致时展示。服务端时间和客户端往返均值使用各自的计时边界。</p>'
    body += '<h3>5.2 对接决策</h3>'
    body += (f'<p>当前 OpenViking 的字节 <code>read</code> 直接委托 backend。动态 Provider 承载 <code>read_dir/ls</code>、<code>stat</code>、<code>tree</code>、<code>glob</code> 和 <code>grep</code> 查询结果。'
             f'本轮 GET/SET 衡量每文件独立对象的缓存成本，接入前仍需单测版本失效、空文件、范围读取和失败回源。{link(OV,"当前 RAGFS read 源码")}。</p>')
    body += ('<p>选择竞品时先固定小文件大小、并发、命中率和 CPU 预算，再比较成功吞吐与 P99。若业务已命中本地页缓存，应将一次完整读文件的墙钟纳入对照。'
             '若正式内容来自远端文件系统，应测多 Agent 共享热集带来的回源节省与变更可见性。</p>')
    body += ('<p>字节缓存可用租户、规范 URI 和内容版本生成键，每个文件保存独立值。正式内容继续由存储后端负责。'
             '优先验证范围读取、空文件、重命名/删除后的失效、失败回源，以及缓存命中节省的回源时间能否覆盖查询和填充成本。</p>')
    return body


def write_page(output, template, content, *, title='OpenViking 小文件缓存性能对比',
               slug=SLUG, scripts=('echarts.min.js', 'data.js', 'study.js')):
    doc = template.read_text()
    start, end = '<!-- PAGE_CONTENT_START -->', '<!-- PAGE_CONTENT_END -->'
    before = doc[:doc.index(start) + len(start)]
    after = doc[doc.index(end):]
    doc = before + '\n' + content + '\n' + after
    doc = doc.replace('PAGE_TITLE', h(title))
    doc = doc.replace('<div class="content-area">', '<main class="content-area sf-main">', 1)
    doc = doc.replace('</div>\n\n    <script src="/assets/js/site.js">', '</main>\n\n    <script src="/assets/js/site.js">', 1)
    if '</main>' not in doc:
        raise ValueError('Site template main boundary changed')
    assets = f'<link rel="stylesheet" href="{slug}/study.css">' + ''.join(f'<script defer src="{slug}/{name}"></script>' for name in scripts)
    doc = doc.replace('</head>', assets + '\n</head>', 1)
    output.write_text(doc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--matrix', type=Path, action='append', required=True)
    parser.add_argument('--interfaces', type=Path, required=True)
    parser.add_argument('--pipeline-validation', type=Path, required=True)
    parser.add_argument('--trace-crosscheck', type=Path)
    parser.add_argument('--versions', type=Path, required=True)
    parser.add_argument('--resp', type=Path)
    parser.add_argument('--template', type=Path, required=True)
    parser.add_argument('--echarts', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    matrices = [read(path) for path in args.matrix]
    interfaces, pipeline, versions = read(args.interfaces), read(args.pipeline_validation), read(args.versions)
    resp = read(args.resp) if args.resp else {}
    checked = read(args.trace_crosscheck) if args.trace_crosscheck else {}
    if not args.preview:
        if [m['total_cases'] for m in matrices] != [360,60] or any(m['status'] != 'matrix_verified' for m in matrices):
            raise ValueError('Full primary and 1 MiB matrices are required')
        if pipeline.get('valid') is not True or pipeline.get('suite', {}).get('valid') is not True:
            raise ValueError('The pinned Trace pipeline must be sealed valid')
        if len(interfaces['runs']) != 12 or any(run['placement']['validated'] != run['total_calls'] or
                                              run['matched_calls'] != run['total_calls'] for run in interfaces['runs']):
            raise ValueError('Full paired and observed placement coverage is required')
        if checked.get('valid') is not True or checked.get('compared_traces') != 4160:
            raise ValueError('Require the sealed pipeline to match all logged API observations')
        if (checked.get('inputs', {}).get(args.interfaces.name) != hashlib.sha256(args.interfaces.read_bytes()).hexdigest()
                or checked.get('pipeline_validation_sha256') != hashlib.sha256(args.pipeline_validation.read_bytes()).hexdigest()):
            raise ValueError('Trace cross-check belongs to different inputs')
        if len(resp.get('rows', [])) != 12:
            raise ValueError('Require the independent RESP command statistics diagnostics')
    perf = args.output / 'perf'
    assets = perf / SLUG
    assets.mkdir(parents=True, exist_ok=False)
    for name in ('study.css','study.js'):
        shutil.copyfile(HERE / name, assets / name)
    shutil.copyfile(args.echarts, assets / 'echarts.min.js')
    for matrix in matrices:
        matrix['plan'] = {key:value for key,value in matrix['plan'].items() if key not in {'root','sdk_root'}}
    plot_interfaces = {**interfaces, 'runs': [
        {**run, 'calls': [{key:row[key] for key in ('sdk_us','app_us','trace_id')} for row in run['calls']]}
        for run in interfaces['runs']
    ]}
    plot_matrices = [{**matrix, 'runs': [{key:row[key] for key in ('id','size','threads','op','variant','repeat','ops_per_second','latency_us')}
                                         for row in matrix['runs']]} for matrix in matrices]
    data = {'matrices': plot_matrices, 'interfaces': plot_interfaces, 'versions': versions, 'resp': resp, 'preview': args.preview}
    (assets / 'data.js').write_text('window.OVSF_DATA = ' + json.dumps(data, ensure_ascii=False, separators=(',',':')).replace('</','<\\/') + ';\n')
    for i, path in enumerate(args.matrix):
        csv_text = (path.parent / 'runs.csv').read_text()
        (assets / ('primary-runs.csv' if i == 0 else 'boundary-runs.csv')).write_text(csv_text)
        (assets / ('primary-matrix.json' if i == 0 else 'boundary-matrix.json')).write_text(json.dumps(matrices[i],ensure_ascii=False,indent=2)+'\n')
    shutil.copyfile(args.interfaces, assets / 'interface-evidence.json')
    if args.trace_crosscheck:
        shutil.copyfile(args.trace_crosscheck, assets / 'interface-crosscheck.json')
    trace_gates = {name:sum(row.get(name,{}).get('valid') is True for row in pipeline.get('runs',{}).values())
                   for name in ('triage','evidence','bottleneck','write','numa','issues')}
    trace_receipt = {'valid': pipeline.get('valid') is True and pipeline.get('suite',{}).get('valid') is True,
                     'runtime_head': interfaces['runtime_head'], 'run_count':len(pipeline.get('runs',{})),
                     'valid_stages_by_kind':trace_gates, 'paired_access_observations':checked.get('compared_traces'),
                     'analysis_patch_sha256':'e41541c7a9c1afc98680d794bd646eb75ea8688ee2583cda1b2deaaf3d0fce7e',
                     'initial_attempt':{'read_failures':6,'cause':'unknown worker and timestamp values in correlation sorting'}}
    (assets/'trace-validation.json').write_text(json.dumps(trace_receipt,indent=2)+'\n')
    if args.resp:
        shutil.copyfile(args.resp, assets / 'resp-breakdown.json')
    hero = ('<div class="sf-hero"><span class="sf-kicker">PERFORMANCE LAB · 2026-11-07</span>'
            '<h1>OpenViking 小文件缓存性能对比</h1><p>使用 hiredis 与 DataSystem KVClient 直接测量原始文件字节对象的 GET / SET。'
            '覆盖 Redis、Valkey、Dragonfly 和 Yuanrong 两种亲和模式，并用 SDK 接口日志拆解耗时。</p>'
            f'<p>{link(MANUAL,"逐步运行指南")} · {link(E2E,"OpenViking 端到端验证")}</p></div>')
    evidence = table(['材料','用途'], [
        [link(f'{SLUG}/primary-runs.csv','正式性能逐 Run CSV'),'成功吞吐、P50、P95、P99 与样本数'],
        [link(f'{SLUG}/primary-matrix.json','性能数据 JSON'),'三次重复、分组统计和采样窗口内 cgroup 指标'],
        [link(f'{SLUG}/interface-evidence.json','接口日志及亲和证据 JSON'),'全量测量调用的配对、日志锚点、阶段覆盖与落点'],
        [link(f'{SLUG}/smallfile-repro.tar.gz','可复现脚本包'),'固定依赖、部署、基准、Trace 分析、源码清单'],
        [link(MANUAL,'单独的 HTML 手动指南'),'环境、构建产物与模块关系，逐步验证命令'],
    ])
    if len(matrices) > 1:
        evidence += f'<p>{link(f"{SLUG}/boundary-runs.csv","1 MiB 边界逐 Run CSV")} · {link(f"{SLUG}/boundary-matrix.json","1 MiB 分组与资源数据")}</p>'
    evidence += '<p>实验使用合成文件和 loopback 地址。公开数据保留计数、观察位置和哈希，实际运行日志与服务状态目录保留在实验环境。</p>'
    if args.trace_crosscheck:
        evidence += f'<p>{link(f"{SLUG}/interface-crosscheck.json","逐 Trace 与 PR 2485 sealed evidence 交叉校验")}</p>'
    evidence += f'<p>{link(f"{SLUG}/trace-validation.json","PR 2485 分阶段验收回执")}</p>'
    content = hero + section(1, overview(matrices,interfaces,versions,args.preview)) + section(2,benchmark(matrices)) + section(3,affinity(interfaces))
    content += section(4,trace_analysis(interfaces,pipeline)) + section(5,competitors(resp)) + section(6,evidence)
    write_page(perf / (SLUG + '.html'), args.template, content)
    print(perf / (SLUG + '.html'))


if __name__ == '__main__':
    main()

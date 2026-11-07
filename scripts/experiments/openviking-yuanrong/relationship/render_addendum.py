#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import shutil
from statistics import mean, median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'smallfile' / 'report-tools'))
from generate_study import SLUG, figure, h, link, table

HERE = Path(__file__).resolve().parent


def nearest_p50(values):
    ordered = sorted(values)
    return ordered[(len(ordered)-1)//2]


def fmt(value, digits=2):
    return f'{value:.{digits}f}'


def chapter(model):
    body = ('<section id="api-e2e-relation"><h2><span>07</span> 接口耗时如何传导到端到端</h2>'
            '<div class="sf-note">DataSystem SDK GET → 实验 Provider hget → RAGFS Python 绑定 → HTTP。'
            '下图把热目录和检索调用按层拆开。当前 OpenViking 的字节 read 直接走内容后端。</div>')
    body += ('<h3>7.1 同一个热查询的接口与外层耗时</h3>'
             '<p>三次单并发重复共 1,200 次热查询，按同进程的单调时钟窗口各唯一包含一次成功的 hget。'
             '同组 300 次字节 read 均无 Provider 回调。每次 hget 同步读取 Owner 和 398,272 字节整状态，'
             '图中的 SDK 时间是 Provider 对这两次 KVClient::Get 的直接计时。第 2 章的 4 KiB 单对象 GET 属于独立基准。</p>'
             '<p id="relationship-status" role="status">正在载入配对样本与耗时分布。</p>')
    body += figure('relationship-scatter','同一次查询中的 Provider 与绑定 API',
                   '图 7-1 每点是一个单并发热查询。虚线表示 Provider 耗时与绑定 API 耗时相等。')
    rows = []
    for op, points in model['paired'].items():
        sdk_share = median(point[2]/point[1] for point in points)
        rows.append([h(op),fmt(nearest_p50([point[1] for point in points])),
                     fmt(nearest_p50([point[0] for point in points])),
                     fmt(nearest_p50([point[2] for point in points])),fmt(100*sdk_share,1)+'%'])
    body += table(['操作','绑定 P50（ms）','hget P50（ms）','两次 GET P50（ms）','GET 占比中位数'],rows)
    body += ('<p>每个操作 300 条。占比先对每条请求计算再取中位数。'
             '绑定耗时含 Python/Rust 交界，结果校验在计时之后。此处依赖单并发唯一包含关系，日志中没有贯穿绑定和 SDK 的请求 ID。</p>')
    body += '<h3>7.2 并发升高后，时间花在哪里</h3>'
    body += figure('relationship-budget','热查询平均耗时分解',
                   '图 7-2 先在各 Run 按热查询累计耗时与回调累计耗时分摊，再取三次独立重复的平均。4 与 16 并发使用分组口径。')
    c16 = [row for row in model['cohorts'] if row['concurrency']==16]
    get_ms = mean(row['mean_ms']['sdk'] for row in c16)
    lock_ms = mean(row['mean_ms']['lock'] for row in c16)
    sdk_share = mean(row['sdk_share'] for row in c16)
    outside = mean(row['mean_ms']['binding_other'] for row in c16)
    def representative(op, mode):
        return median(row['p50_ms'] for row in model['measurements']
                      if row['op']==op and row['mode']==mode and row['concurrency']==1)
    body += (f'<p>16 并发下，两次 GET 平均 <strong>{fmt(get_ms,1)} ms</strong>，占绑定耗时约 {fmt(100*sdk_share,1)}%。'
             f'Provider 等锁平均 <strong>{fmt(lock_ms,1)} ms</strong>。回调外合计约 {fmt(outside,1)} ms，'
             '包含绑定、调度及回调审计等时间，现有日志只观测到合计。整状态解码和串行化是当前实验适配器的优先优化项。'
             'SDK GET 在持锁段内，缩短它也可能减少其他请求的排队。实际收益需要在相同并发下做替换对照。</p>'
             f'<p>单并发下，从关闭 CacheFS 到开启实验 Provider，绑定 P50 的三次重复中位数变化因查询而异。'
             f'ls 从 {fmt(representative("ls","off"))} 到 {fmt(representative("ls","dynamic"))} ms，'
             f'grep 从 {fmt(representative("grep","off"))} 到 {fmt(representative("grep","dynamic"))} ms。</p>')
    body += ('<h3>7.3 HTTP 需要独立的请求级证据</h3>'
             '<p>两轮真实 HTTP 回放各选一次 <code>GET /api/v1/content/read</code>。'
             '下面是与该请求同时发生的完整 Provider 回调时间并集。字节读取自身直达 backend，'
             'HTTP 外层仍可能包含路由与元数据处理，并与后台工作重叠。</p>')
    rows=[]
    for run in model['http_overlap']['runs']:
        sample=next(row for row in run['steps'] if row['step']=='read')
        rows.append([h(run['label']),fmt(sample['http_client_ns']/1e6,1),
                     h(sample['provider_fully_contained_count']),fmt(100*sample['provider_audited_union_share'],2)+'%'])
    body += table(['HTTP 回放','请求耗时（ms）','完整同窗回调','同窗时间覆盖'],rows)
    body += ('<p>每轮只有一个此步骤的样本。HTTP 日志与 Provider 审计没有共同请求 ID，'
             '这些同窗比例仅用于核查时间重叠。要判断 HTTP 收益，需要把路由、回调和 SDK Trace 用同一请求标识串起来，'
             '再按命中、回源和读字节路径分别比较。</p>')
    body += (f'<p>{link(SLUG+"/relationship-data.json","归一化配对数据、分组与 HTTP 证据")} · '
             f'{link(SLUG+"/relationship-analysis.py","复算脚本")} · '
             f'{link("./openviking-yuanrong-e2e-20261106.html","原始 OpenViking 端到端实验")}</p></section>')
    return body


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-html',type=Path,required=True)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--model',type=Path,required=True)
    args=parser.parse_args()
    html=args.baseline_html.read_text()
    if html.count('</main>')!=1 or html.count('</head>')!=1 or 'api-e2e-relation' in html:
        raise ValueError('Unexpected report structure or addendum already present')
    model=args.model
    content=chapter(json.loads(model.read_text()))
    html=html.replace('</main>',content+'\n</main>',1)
    html=html.replace('</head>',f'<script defer src="{SLUG}/relationship.js?v=20261107-2"></script>\n</head>',1)
    perf=args.source/'perf'
    assets=perf/SLUG
    assets.mkdir(parents=True,exist_ok=False)
    (perf/(SLUG+'.html')).write_text(html)
    for source,dest in [(model,'relationship-data.json'),(HERE/'relationship.js','relationship.js'),
                        (HERE/'relationship-analysis.py','relationship-analysis.py')]:
        shutil.copyfile(source,assets/dest)


if __name__=='__main__':
    main()

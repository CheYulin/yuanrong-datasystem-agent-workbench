#!/usr/bin/env python3
"""Render the copyable manual and dependency graph into a standalone HTML page."""
import argparse
import json
from pathlib import Path
import shutil
from textwrap import dedent

from generate_study import h, link, table, write_page

HERE = Path(__file__).resolve().parent
SLUG = 'openviking-yuanrong-manual-20261107'
TITLE = 'OpenViking × Yuanrong 手动验证指南'
TITLES = ['三条验证链与交付件', '环境与版本', '准备源码和编译', 'OpenViking Provider 回放',
          '两种亲和与竞品基准', '接口日志、Trace 与验收']
STUDY = '../perf/openviking-smallfile-cache-20261107.html'
NEW = '../perf/openviking-smallfile-cache-20261107/'
OLD = '../perf/openviking-yuanrong-e2e-20261106/'
PATCH = 'e41541c7a9c1afc98680d794bd646eb75ea8688ee2583cda1b2deaaf3d0fce7e'


def chapter(i, body):
    return f'<section id="s{i}"><h2><span>{i:02}</span> {h(TITLES[i-1])}</h2>{body}</section>'


def command(ident, title, code, opened=False):
    return (f'<details{" open" if opened else ""}><summary>{h(title)}</summary><p><button type="button" '
            f'data-copy-command="{h(ident)}">复制命令</button></p><pre><code id="{h(ident)}">{h(dedent(code).strip())}</code></pre></details>')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--template', required=True, type=Path)
    p.add_argument('--echarts', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--build-receipt', type=Path)
    args = p.parse_args()
    ops = args.output / 'ops'
    assets = ops / SLUG
    assets.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(args.echarts, assets / 'echarts.min.js')
    for name in ('guide.js','study.css'):
        shutil.copyfile(HERE / name, assets / name)
    hero = ('<div class="sf-hero"><span class="sf-kicker">MANUAL RUNBOOK · 2026-11-07</span>'
            f'<h1>{TITLE}</h1><p>从固定源码和环境开始，分别复现 OV 动态 Provider、小文件字节基准以及接口日志分析。每步给出命令与通过条件。</p>'
            f'<p>{link(NEW+"smallfile-repro.tar.gz","下载小文件基准源码包")} · {link(STUDY,"性能与日志报告")} · '
            f'{link(OLD+"validation/reproducible-scripts-final.tar.gz","下载 OV 端到端源码包")}</p></div>')

    first = ('<figure><div class="sf-fighead"><span>模块、运行入口与证据</span><button type="button" data-guide-image>下载 PNG</button></div>'
             '<div class="sf-chart" id="sf-artifacts" role="img" aria-label="三条验证链及模块关系"></div>'
             '<div style="display:flex;justify-content:center;flex-wrap:wrap;gap:12px;font-size:12px">'
             '<span style="background:#e7f3ff;padding:2px 8px">入口与构建</span><span style="background:#e2f4ea;padding:2px 8px">运行模块</span>'
             '<span style="background:#fff2d9;padding:2px 8px">证据产物</span></div>'
             '<figcaption>图 1-1 三条独立验证链。箭头按调用或产物依赖方向排列。</figcaption></figure>')
    first += table(['交付件','产生方式','消费端'], [
        ['OpenViking wheel','固定 OV 主干，Rust / Python / C++ 构建','OV 服务、RAGFS、解析与索引'],
        ['libopenviking_yuanrong_cache.so','公开 ABI + 当前 C++ KVClient 构建实验插件','RAGFS 通过 openviking_cache_provider_v1 加载'],
        ['libdatasystem.so 与头文件','固定 DataSystem Release 输出','实验 Provider、byte_bench、集群成员探针'],
        ['datasystem_worker / coordinator','同一固定 DataSystem 服务产物','Worker 数据面和元数据服务；Coordinator 成员与拓扑'],
        ['byte_bench / Redis / Valkey / Dragonfly','C++20 基准、hiredis 与固定竞品版本','原始小文件字节 GET / SET；单连接同步调用'],
        ['summary / operations / access log','每轮校验、测量与独立诊断采集','矩阵汇总、接口日志核对、PR 2485 流程与 HTML'],
    ])
    first += ('<p>当前动态插件是基于公开源码构建的实验件。历史参考使用内置 Yuanrong Provider。'
              '当前 OV 的文件字节读取直接调用内容后端，动态接口主要供查询缓存使用。'
              f'{link("https://github.com/tuofang/OpenViking/tree/ragfs-add-cache","历史 ragfs-add-cache 分支")}。</p>')

    second = table(['依赖','建议','核对方式'], [
        ['系统','x86_64 Linux，systemd 和 cgroup v2；实验机使用 CentOS 系 EL9','uname -r；test -e /sys/fs/cgroup/cgroup.controllers'],
        ['工具链','CPython 3.12、GCC/G++ 15、Make、CMake、Git、tar、sha256sum','python3.12 --version；g++ --version'],
        ['OV 构建','Rust 1.91.1、独立 build/runtime venv，固定 Python 依赖','旧源码包的 lab.py 和 runtime-requirements.txt'],
        ['性能监控','pidstat、iostat、dstat；需能创建并限制专用 systemd unit','command -v pidstat iostat dstat systemd-run'],
        ['CPU 和内存','参考同 NUMA 节点的物理核分配；Worker 合计 8 核、Client 8 核，另有 Coordinator、监控与编排','lscpu -e=CPU,CORE,SOCKET,NODE；实际 AllowedCPUs 和 CPUQuota'],
        ['运行目录','DS 使用 /var/tmp 的专属目录；RESP 与构建可用专属 tmpfs','df -h /var/tmp /dev/shm；端口空闲检查'],
    ])
    second += '<p>测试端口仅使用 loopback。DataSystem 为 33811 与 33831/33832，Redis、Valkey、Dragonfly 为 33851/33852/33853。OV 独立回放按已发布手册使用另一组端口。</p>'
    if args.build_receipt:
        receipt = json.loads(args.build_receipt.read_text())
        second += '<details><summary>已测二进制的 SHA256</summary>' + table(['二进制','字节数','SHA256'], [
            [h(name), h(row['bytes']), f'<code>{h(row["sha256"])}</code>'] for name,row in sorted(receipt['binaries'].items())
        ]) + '</details>'

    third = command('prepare-source','3.1 下载、解包和校验',r'''
        set -euo pipefail
        export OVSF_LAB=/var/tmp/ovsf-manual-01
        export OVSF_DS=/path/to/pinned/datasystem
        export OVSF_PY=/usr/bin/python3.12
        mkdir "$OVSF_LAB"
        curl -fL https://yche.me/perf/openviking-smallfile-cache-20261107/smallfile-repro.tar.gz \
          -o "$OVSF_LAB/smallfile-repro.tar.gz"
        tar -xzf "$OVSF_LAB/smallfile-repro.tar.gz" -C "$OVSF_LAB" --strip-components=1 --keep-old-files
        (cd "$OVSF_LAB" && sha256sum -c SOURCE_SHA256SUMS)
        "$OVSF_PY" --version
        test "$(git -C "$OVSF_DS" rev-parse HEAD)" = 5693607ffadabd4a450e3bceca93ee7373d8defd
        git -C "$OVSF_DS" diff --quiet HEAD --
        test -f "$OVSF_DS/output/cpp/lib/libdatasystem.so"
        test -x "$OVSF_DS/output/datasystem/service/datasystem_worker"
        test -x "$OVSF_DS/output/datasystem/service/datasystem_coordinator"
    ''', True)
    third += (f'<p>没有 SDK 时，先从固定源码构建 Release 并校验服务产物。'
              f'{link(OLD+"manual-repro.md","完整的 SDK、OV 与历史分支构建步骤")} · '
              f'{link(OLD+"validation/reproducible-scripts-final.tar.gz","已验证的构建脚本与依赖锁")}。</p>')
    third += command('build-competitors','3.2 编译竞品和统一基准',r'''
        "$OVSF_PY" "$OVSF_LAB/tools/fetch_competitors.py" --root "$OVSF_LAB"
        mkdir "$OVSF_LAB/build" "$OVSF_LAB/evidence"
        bash "$OVSF_LAB/tools/build_competitors.sh" "$OVSF_LAB" "$OVSF_LAB/build" "$OVSF_DS/output/cpp"
        "$OVSF_PY" "$OVSF_LAB/deployment-tools/build_membership_probe.py" \
          --source-root "$OVSF_DS" --task-root "$OVSF_LAB"
        (cd "$OVSF_LAB" && sha256sum -c evidence/binary-sha256.txt)
    ''')
    third += '<p>Redis 与 Valkey 使用 jemalloc 和无 TLS 构建。Valkey 在 EL9 上增加 Linux 条件宏 <code>-DBSD=0</code>。Dragonfly 验证官方 x86_64 归档摘要。编译日志、二进制哈希与 SDK 依赖应同时留存。</p>'

    fourth = ('<p>先按上一节链接准备 OV 任务根、固定 DataSystem Release、独立构建 venv 与 wheel。'
              '将已校验的端到端源码包解包到单独目录。以下两步各自启动一个 Worker，HTTP 启动器固定连接 32731，按顺序运行。</p>')
    fourth += command('ov-contract','4.1 动态 ABI 与真实 Worker',r'''
        export OV_APP_ROOT=/var/tmp/ovyr-manual-01
        export OV_SCRIPTS=/path/to/verified-old-bundle/source
        export OV_SDK="$OV_APP_ROOT/datasystem/output/cpp"
        export CC=/opt/rh/gcc-toolset-15/root/usr/bin/gcc
        export CXX=/opt/rh/gcc-toolset-15/root/usr/bin/g++
        (
        set -euo pipefail
        (cd "$OV_SCRIPTS" && sha256sum -c SOURCE_SHA256SUMS)
        export LD_LIBRARY_PATH="$OV_SDK/lib:$OV_APP_ROOT/datasystem/output/datasystem/service/lib:/opt/rh/gcc-toolset-15/root/usr/lib64"
        bash "$OV_SCRIPTS/build-plugin.sh" "$OV_SCRIPTS/plugin" \
          "$OV_APP_ROOT/openviking-main" "$OV_SDK" "$OV_APP_ROOT/plugin-build"
        "$OVSF_PY" "$OV_SCRIPTS/lifecycle.py" start --task-root "$OV_APP_ROOT" \
          --run-id contract-manual-001 --coordinator-port 32711 --worker-port 32731
        trap '"$OVSF_PY" "$OV_SCRIPTS/lifecycle.py" stop --task-root "$OV_APP_ROOT" --run-id contract-manual-001' EXIT
        "$OVSF_PY" - "$OV_APP_ROOT" <<'PY'
        import json, sys
        from pathlib import Path
        root = Path(sys.argv[1])
        run = root / 'runs/contract-manual-001'
        (root / 'contract-manual.params.json').write_text(json.dumps({
            'host':'127.0.0.1','port':32731,'namespace':'ovyr_contract_manual_001',
            'single_host_exclusive':True,'connect_timeout_ms':10000,'request_timeout_ms':5000,
            'trace_threshold_us':1,'client_log_dir':str(run/'client'),'audit_path':str(run/'provider-audit.jsonl')
        }))
        PY
        "$OV_APP_ROOT/plugin-build/provider_contract_test" \
          "$OV_APP_ROOT/plugin-build/libopenviking_yuanrong_cache.so" "$OV_APP_ROOT/contract-manual.params.json"
        )
    ''')
    fourth += command('ov-http','4.2 真实 HTTP、解析和检索',r'''
        (
        set -euo pipefail
        install -d "$OV_APP_ROOT/http-tools"
        install -m 0644 "$OV_SCRIPTS/http-tools/model_fixture.py" "$OV_APP_ROOT/http-tools/"
        "$OVSF_PY" -m venv --copies "$OV_APP_ROOT/ov-runtime-venv"
        OV_PY="$OV_APP_ROOT/ov-runtime-venv/bin/python"
        "$OV_PY" -m pip install "$OV_APP_ROOT"/openviking-main/dist/*.whl
        "$OV_PY" -m pip install -r "$OV_SCRIPTS/manual-tools/runtime-requirements.txt"
        "$OV_PY" -m pip check
        "$OVSF_PY" "$OV_SCRIPTS/lifecycle.py" start --task-root "$OV_APP_ROOT" \
          --run-id http-worker-manual-001 --coordinator-port 32711 --worker-port 32731
        trap '"$OVSF_PY" "$OV_SCRIPTS/lifecycle.py" stop --task-root "$OV_APP_ROOT" --run-id http-worker-manual-001' EXIT
        (
        "$OVSF_PY" "$OV_SCRIPTS/http-tools/start_http.py" start --task-root "$OV_APP_ROOT" --run-id http-manual-001
        trap '"$OVSF_PY" "$OV_SCRIPTS/http-tools/start_http.py" stop --task-root "$OV_APP_ROOT" --run-id http-manual-001' EXIT
        OV_RUN="$OV_APP_ROOT/http-e2e/http-manual-001"
        "$OV_PY" "$OV_SCRIPTS/http-tools/bootstrap_account.py" \
          --base-url http://127.0.0.1:32841 --account ovyr_http_lab \
          --root-key-file "$OV_RUN/credentials/root.key" --output "$OV_RUN/credentials"
        "$OV_PY" "$OV_SCRIPTS/http-tools/run_filesystem.py" --run-root "$OV_RUN" --output "$OV_RUN/filesystem-routes-001"
        "$OV_PY" "$OV_SCRIPTS/http-tools/semantic_e2e.py" --base-url http://127.0.0.1:32841 \
          --key-file "$OV_RUN/credentials/user.key" --output "$OV_RUN/semantic-ingest-001"
        "$OV_PY" - "$OV_RUN/provider-audit.jsonl" <<'PY'
        from collections import Counter
        import json, sys
        with open(sys.argv[1], encoding='utf-8') as stream:
            counts = Counter((row['operation'], row['status']) for row in map(json.loads, stream))
        assert counts['execute_script', 0] > 0, counts
        print('Provider execute_script successes:', counts['execute_script', 0])
        PY
        )
        )
    ''')
    fourth += ('<p>合约回放应得到 80 项通过、Host 分配余额 0。HTTP 验证使用真实存储、解析和索引，外部模型接口使用确定性 fixture。'
               'Provider 审计需要看到成功的 <code>execute_script</code>，用于确认查询缓存调用已进入动态库。'
               '租户数据调用使用本轮生成的租户 key。历史内置 Provider 需要固定旧分支与 native feature，按旧手册单独回放。</p>')

    fifth = command('affinity-demo','5.1 两个 Worker 和四种 API 验证',r'''
        (
        set -euo pipefail
        "$OVSF_PY" "$OVSF_LAB/deployment-tools/lifecycle.py" start \
          --task-root "$OVSF_LAB" --source-root "$OVSF_DS" --run-id manual-yr-01
        trap '"$OVSF_PY" "$OVSF_LAB/deployment-tools/lifecycle.py" stop --task-root "$OVSF_LAB" --run-id manual-yr-01' EXIT
        for mode in local meta; do
          for op in get set; do
            "$OVSF_PY" "$OVSF_LAB/tools/run_case.py" --root "$OVSF_LAB" --sdk-root "$OVSF_DS" \
              --case-id "manual-yr-$mode-$op-01" --backend yr --mode "$mode" --op "$op" \
              --port 33831 --alternate-port 33832 --threads 8 --size 4096 --keys 64 --seconds 5 --monitor \
              --server-unit ovsf-manual-yr-01-w0.service --server-unit ovsf-manual-yr-01-w1.service \
              --server-unit ovsf-manual-yr-01-c.service
          done
        done
        )
    ''', True)
    fifth += ('<p>启动时应连续两次见到同机两 Worker READY。每轮检查 <code>result.json</code> 的 <code>valid</code>、'
              '<code>services_stable</code> 与 <code>monitor_valid</code>，以及 <code>summary.json</code> 的零 API 错误和零内容不一致。真实亲和落点按第 6 章检查。</p>')
    fifth += command('matrix','5.2 三个 RESP 服务与两种 YR 模式',r'''
        "$OVSF_PY" "$OVSF_LAB/tools/run_matrix.py" --root "$OVSF_LAB" --sdk-root "$OVSF_DS" \
          --tag replay01 --dragonfly-io epoll
        "$OVSF_PY" "$OVSF_LAB/tools/analyze_matrix.py" --root "$OVSF_LAB" --tag replay01 \
          --output "$OVSF_LAB/evidence/replay01-model"
        "$OVSF_PY" "$OVSF_LAB/tools/run_matrix.py" --root "$OVSF_LAB" --sdk-root "$OVSF_DS" \
          --tag edge01 --dragonfly-io epoll --sizes 1048576 --threads 1 32
        "$OVSF_PY" "$OVSF_LAB/tools/analyze_matrix.py" --root "$OVSF_LAB" --tag edge01 \
          --output "$OVSF_LAB/evidence/edge01-model"
        "$OVSF_PY" "$OVSF_LAB/tools/run_resp_diagnostics.py" --root "$OVSF_LAB" --sdk-root "$OVSF_DS" \
          --tag resp01 --dragonfly-io epoll
    ''')
    fifth += '<p>每种部署串行启动。主矩阵是 5 种部署 × 4 个尺寸 × 3 个并发档 × 2 种操作 × 3 次重复。独立的 1 MiB 对照使用 1 和 32 客户端。整个矩阵耗时包含启动、预填、预热、测量、校验和清理。</p>'

    sixth = command('diag','6.1 隔离诊断与采集',r'''
        "$OVSF_PY" "$OVSF_LAB/tools/run_diagnostics.py" --root "$OVSF_LAB" --sdk-root "$OVSF_DS" \
          --tag logs01 --shape 4096:1:200 --shape 262144:1:200 --shape 4096:8:80
        "$OVSF_PY" "$OVSF_LAB/tools/interface_evidence.py" \
          --spec "$OVSF_LAB/diagnostics/logs01/run-spec.json" --analyzer-source "$OVSF_DS" \
          --output "$OVSF_LAB/evidence/logs01-interface.json"
    ''', True)
    sixth += command('analyzer','6.2 用 PR 2485 流程分析完整日志',f'''
        export OVSF_ANALYZER=/var/tmp/ovsf-analyzer/datasystem
        mkdir -p "$(dirname "$OVSF_ANALYZER")"
        git clone --no-hardlinks "$OVSF_DS" "$OVSF_ANALYZER"
        git -C "$OVSF_ANALYZER" checkout --detach 5693607ffadabd4a450e3bceca93ee7373d8defd
        git -C "$OVSF_ANALYZER" apply "$OVSF_LAB/trace-tools/raw-logs-and-unobserved-owner.patch"
        "$OVSF_PY" "$OVSF_LAB/trace-tools/smallfile_trace.py" prepare \\
          --spec "$OVSF_LAB/diagnostics/logs01/run-spec.json" --output "$OVSF_LAB/trace-inputs" \\
          --work-dir "$OVSF_LAB/trace-work" --analyzer-source "$OVSF_ANALYZER" \\
          --analyzer-patch-sha256 {PATCH}
        "$OVSF_PY" "$OVSF_LAB/trace-tools/smallfile_trace.py" execute --plan "$OVSF_LAB/trace-inputs/plan.json" --stage preflight
        "$OVSF_PY" "$OVSF_LAB/trace-tools/smallfile_trace.py" execute --plan "$OVSF_LAB/trace-inputs/plan.json" --stage pipeline --resume
    ''')
    sixth += table(['核查点','通过条件 / 处理'], [
        ['接口计时','同 Run 的前缀须唯一对应完整 Trace ID，SDK GET/SET 根记录同操作同键；逐条检查外层窗口。'],
        ['元数据亲和','同 Trace 的数据发布和元数据更新指向同一 Worker；单入口也要观测到对端发布。'],
        ['本地亲和','成功发布与本地读命中均在绑定 Worker；读日志 remoteObjects=0，写仍可到对端更新元数据。'],
        ['分析流程','Triage、读、写、NUMA 及 suite 通过。日志中缺 Worker 或时间的事件保留为未观测。'],
        ['端口 / 目录','已有 Run 或监听者时使用新 Run，核对端口所有权。DS 用户路径使用 /var/tmp 下的独立目录。'],
        ['Dragonfly','按 INFO 的 multiplexing_api 确认。实际回落时用新的 Run 显式选择 epoll。'],
        ['清理','以每轮 stop 回执确认专属服务终止。保留日志、输入哈希、命令与失败回执。'],
    ])
    sixth += f'<p>{link(STUDY,"查看正式性能、同 Trace 配对和实际亲和结果")} · {link(NEW+"smallfile-repro.tar.gz","重新下载源码包")}。</p>'
    content = hero + ''.join(chapter(i, body) for i,body in enumerate([first,second,third,fourth,fifth,sixth],1))
    write_page(ops / (SLUG + '.html'), args.template, content, title=TITLE,
               slug=SLUG, scripts=('echarts.min.js','guide.js'))
    print(ops / (SLUG + '.html'))


if __name__ == '__main__':
    main()

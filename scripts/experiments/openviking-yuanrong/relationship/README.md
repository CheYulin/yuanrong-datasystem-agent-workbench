# SDK、Provider 和 OpenViking 绑定耗时关联

分析输入是端到端实验的 perf02 冻结结果目录。目录包含 `EXPORT-MANIFEST.json` 与六个 Run 的日志，脚本先验证输入摘要。HTTP 时间窗可以传入两轮脱敏回执，或用 `--http-run LABEL ROUTE_JSONL PROVIDER_JSONL` 分别重算。原始日志在实验环境中保存。

```bash
python3 relationship-analysis.py --results /path/to/frozen-results \
  --http-overlap /path/to/http-overlap.json --output relationship-data.json
python3 render_addendum.py --baseline-html /path/to/baseline-report.html \
  --model relationship-data.json --source /path/to/new-report-root
```

绑定层单并发按唯一时间窗配对。高并发使用每 Run 的分组累计耗时。HTTP 回执只记录同窗关系，跨层请求级归因需要统一请求标识。

[在线图表和数据](https://yche.me/perf/openviking-smallfile-cache-20261107.html#api-e2e-relation) · [原始端到端实验](https://yche.me/perf/openviking-yuanrong-e2e-20261106.html)

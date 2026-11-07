# OpenViking 小文件缓存复现实验

先在空目录解包并运行 `sha256sum -c SOURCE_SHA256SUMS`。按网页给出的顺序配置固定 DataSystem SDK、下载竞品、编译、部署并执行。

- 手动验证指南 https://yche.me/ops/openviking-yuanrong-manual-20261107.html
- 小文件性能和接口耗时 https://yche.me/perf/openviking-smallfile-cache-20261107.html
- 既有 OV wheel、动态 Provider 及 HTTP 回放 https://yche.me/perf/openviking-yuanrong-e2e-20261106.html

`tools/` 是 C++20 基准、构建、单例与矩阵驱动。`deployment-tools/` 启动双 Worker 和 Coordinator，`competitor-tools/` 启动独立 RESP 服务。`trace-tools/` 是独立分析快照、校验和兼容补丁。`report-tools/` 需要提供站点模板及 ECharts 文件生成 HTML。

旧端到端源码包提供 DataSystem Release / OpenViking wheel / Provider ABI 的固定构建与锁文件。竞品由 `tools/fetch_competitors.py` 下载并核验。压缩包内只有工具源码和说明。

基准使用实际源码快照的二进制。`source-variants.json` 记录便携路径默认值和文档中发生替换的文件。正式回放显式传入自己的任务目录及 SDK 路径。

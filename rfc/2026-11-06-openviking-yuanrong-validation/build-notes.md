# 构建结果与复现边界

| 路线 | 实际结果 | 计时边界 |
|---|---|---|
| DataSystem5693607 /0.10.1 | 官方build成功，SDK/Worker/Coordinator ldd完整 | 官方总450s，编译安装418s；GNU wrapper460.79s |
| OpenViking b8e8895 | RustCLI、RAGFS PyO3、C++vectorengine wheel构建成功，Studio前端跳过 | 构建阶段709.086s |
| 参考分支 ebd3e08 | 原Provider/sys16文件不变，使用公开历史rc44 SDK编译native binding | 增量/已有cache阶段141.546s |
| 当前实验动态so | 基于公开KVClient、当前C ABI，真实Worker合约80断言、Host遗留0 | 构建阶段2.204s，合约另列 |

GCC15首轮原样失败保留；最终只增加`-include cstdint -include algorithm`与GNU17兼容参数，不改产品源码。Python venv使用真实3.12.12可执行路径；Rust1.91.1使用独立工具链/缓存。参考native workspace初始无锁解析失败，最终三份有效Cargo.lock固化；后续`--offline --locked`图检查通过，不能把锁解析/网络与增量构建混成全新完整构建成本。

没有原私仓so/SDK。本轮历史公开参考复现与当前自建so分别记录，不能宣称等同原私仓二进制。SDK没有重新实现，使用产品官方构建；分析兼容补丁仅在独立分析副本。

全部命令、兼容参数、源码/库哈希和已执行/未执行项见[完整复现指南](../../scripts/experiments/openviking-yuanrong/manual-tools/manual-repro.md)及正式报告。原始日志/回执保留`tiantiyun-80c128g:/home/worktrees/ov-yuanrong-20261106`。生产HA、跨机/RDMA/URMA与真实模型质量未验证。

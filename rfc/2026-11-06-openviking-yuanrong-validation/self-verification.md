# 自检与验收记录

任务匹配：复现公开参考内置Provider，同时构建当前OV+公开KVClient的实验so，真实端到端、性能分解、PR2485主干Trace、手动复现、网页及关联发布。

- 最新SDK/OV/历史native构建真实完成，私仓二进制未提供，实验so与原私仓产物分别记录。
- 真实SDK合约80断言、Host遗留0；历史13项测试其中2项真实Worker；22个HTTP请求，模型为fixture。
- 正式6Run共63060次非变更调用校验；3dynamic立即tree/ls一致性失败保留；历史F1另复现。
- 原主干suite失败保留；隔离分析补丁后的36模型门禁+suite有效，14,447,040个数值叶节点无差异。
- 公网主报告8图/6章/三宽度、完整Trace25页75宽度零复用、首页6项与最终包下载通过；139公开文件覆盖SHA校验。

实测辅助检查命令（任务根为 `/tmp/ov-yr-lab-20261106`）：

```bash
python3 -m unittest discover -s /tmp/ov-yr-lab-20261106/runtime-tools -p 'test_*.py'  # 5 passed，真实loopback需允许socket
python3 -m unittest discover -s /tmp/ov-yr-lab-20261106/analysis-tools -p 'test_*.py' # 6 passed；新增独立脚本另跑
python3 -m unittest discover -s /tmp/ov-yr-lab-20261106/manual-tools -p 'test_*.py'  # 4 passed
OVYR_DELIVERY_TEST_RECEIPT=/tmp/ov-yr-lab-20261106/analysis-output/delivery-addendum-independent-portable.json python3 /tmp/ov-yr-lab-20261106/analysis-tools/test_delivery_addendum_independent.py # 13 passed
```

Source7全量干净解压与递归清单/61个Python文件及Shell/Node语法通过；原始兼容补丁的空白context由具名.gitattributes保留，不改4bbb字节。最后 `git diff --check` / `git diff --cached --check` 仅检查本专题和脚本路径。操作记录、原始日志与失败回执保留实验机；凭据、运行配置、原始HTTP响应与二进制不进入源码仓/下载包。

性能/热路径：整状态JSON与入口/互斥成本是原型设计风险；不宣称DS峰值或商业优势。并发/所有权：单宿主机排他namespace、Host生命周期、终止close与写入不确定poison限制已记录。持久化/恢复：正式内容为backend权威，生产多主、跨机所有权/恢复、故障注入和HA没有验证。

产品仓源码未更改；开始时的.repo_context五项修改与未跟踪技能目录保留，故不重生产品索引或覆盖其他任务。所有提交只包含本任务；未推送openeuler源仓。

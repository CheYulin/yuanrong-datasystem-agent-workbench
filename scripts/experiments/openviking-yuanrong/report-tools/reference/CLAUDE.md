# CLAUDE.md — yche.me DataSystem 文档站点

## 目录结构

```
/var/www/html/
├── index.html     ← 统一入口：侧边栏分类 + 关键词搜索
├── CLAUDE.md      ← 本文件（Agent 约束，最高优先级）
├── agent.md       ← 站点维护规则（引用本文件 + 补充 gitignore/验证命令）
├── STYLE_GUIDE.md ← 站点风格指南
├── README.md      ← 仓库说明
├── design/        ← 设计文档 (FDS, RFC, DFX, 需求分析, 架构)
├── design-docs/   ← Markdown 设计稿源码（REQ-*.md 等，非 HTML）
├── perf/          ← 性能分析 (压测, POSIX, ZMQ, Trace, Lock, 基线)
├── reliability/   ← 可靠性分析 (FMEA, 故障, Error, 瓶颈)
├── research/      ← 调研 & 参考 (LMCache, API, CodeGraph, Metrics)
├── ops/           ← 运维 & 部署 (部署报告, 日志分析, 安全审计)
│   ├── deploy/    ← 部署报告
│   ├── network-audit/ ← 网络安全审计
│   └── benchmarks/← 基准测试
├── assets/        ← 静态资源
│   ├── css/       ← 统一样式 (site.css)
│   ├── js/        ← 共享脚本 (site.js)
│   ├── template.html ← 页面模板（AI 生成必须遵循）
│   └── diagrams/  ← 架构图/流程图 SVG
├── about/        ← 个人简介（独立入口，不属于文档分类）
├── admin/         ← 后台管理界面（需登录）
├── server/        ← Flask API 后端（auth, comments, admin）
├── codegraph/     ← CodeGraph 知识图谱可视化
├── _archive/      ← 待确认删除的废弃文件（不进 repo）
├── hermes/        → design (symlink, 兼容旧链接)
├── perf-reports/  → perf (symlink, 兼容旧链接)
├── deployments/   → ops/deploy (symlink, 兼容旧链接)
├── metrics/       → ops/metrics (symlink, 兼容旧链接)
└── benchmarks/    → ops/benchmarks (symlink, 兼容旧链接)
```

## 根目录文件限制

仅允许以下文件存在于 `/var/www/html/` 根目录：

`index.html`, `CLAUDE.md`, `README.md`, `agent.md`, `STYLE_GUIDE.md`

`.gitignore` 例外（git 必需）。`favicon.ico` / `favicon.svg` 例外（浏览器约定）。其他所有文件必须放入对应分类子目录。

个人简介使用 `about/index.html`，首页「个人简介」按钮直接链接 `/about/`，不登记到文档 `P` 分类数组；旧地址仅保留跳转。

## 文件命名规范

格式: `[topic]-[description]-YYYYMMDD.html`（kebab-case）

- 正例: `zmq-rpc-analysis-20260529.html`, `error-timeline.html`, `perf-report-20260525-v2.html`
- 反例: `ds_zmq_rpc_analysis.html`, `Worker_Metrics_v10.html`, `report (1).html`

不含日期的固定主题名也允许（如 `error-timeline.html`）。

## 添加新页面 Checklist

1. **确定分类** → 放入对应子目录（design / perf / reliability / research / ops / codegraph）
2. **文件名** → kebab-case + 日期后缀
3. **检查重复** → `md5sum` 对比，避免同内容多份
4. **注册到首页** → 在 `index.html` 的 `P` 数组中添加条目
5. **日期** → 取报告内容实际日期，未记录则标为未记录，不用文件 mtime 代替

## 首页条目格式（P）

```js
{ t:"页面标题", p:"dir/file.html", d:"YYYY-MM-DD", c:"category", g:"分组名", e:"描述摘要", tg:["标签1","标签2"], dl:"可选下载路径" }
```

### 元数据字段说明

| 字段 | 必填 | 说明 | 约束 |
|------|------|------|------|
| `t` | 是 | 页面标题（显示在卡片和搜索结果） | 自由文本 |
| `p` | 是 | 相对路径（从 `/var/www/html/` 起） | 必须指向实际存在的文件 |
| `d` | 是 | 原发布时间 | 格式 `YYYY-MM-DD`，用于排序和日期筛选，未记录则留空并显示“发布时间未记录” |
| `c` | 是 | 分类 | 仅允许：`design` `perf` `reliability` `research` `ops` `codegraph`（其他值不会出现在侧边栏） |
| `g` | 是 | 分组（同一分类下的子分组） | 必须使用当前 `SC[c]` 中定义的稳定 key；展示名称由 `SC` 提供 |
| `e` | 是 | 描述摘要 | 自由文本，显示在卡片上，也参与搜索匹配 |
| `tg` | 是 | 标签数组 | `["tag1","tag2"]`，参与搜索匹配，建议选有区分度的关键词 |
| `dl` | 否 | 下载链接 | 指向 `.docx` / `.tar.gz` 等二进制文件的路径（不进 git repo） |

| `u` | 是 | 修订时间 | 与发布时间独立；实际修改时更新，不覆盖 `d` |

### 排序与筛选规则（由 index.html 的 `render()` 实现）

- **排序**：日期降序 → 标题升序（`d` 字段 localeCompare 倒序，`t` 字段正序）
- **搜索**：匹配 `t`（标题）、`e`（描述）、`tg`（标签），大小写不敏感
- **分类筛选**：侧边栏点击 `c` 值过滤
- **日期筛选**：`date-from` / `date-to` 输入框，比较 `d` 字段
- **时效筛选**：下拉框（1/3/7/14/30天/全部），基于 `d` 字段计算

### 注意事项

- 所有元数据是手写的静态数据，无后端校验 — 格式错误在运行时才能发现
- `c` 字段写错会导该项不出现在任何分类下
- `d` 字段格式错误会导致排序/筛选异常
- 新增条目后建议用浏览器验证：确认出现在正确的分类/分组下，搜索能找到

## 页面模板（AI 生成必须遵循）

所有 AI 生成的 HTML 页面必须使用统一模板。模板文件位于 `/var/www/html/assets/template.html`。

### 必须遵守的规则

1. **复制模板骨架**：从 `assets/template.html` 复制 `<head>` 和 `<body>` 结构
2. **必须引入共享 CSS**：`<link rel="stylesheet" href="/assets/css/site.css">`
3. **必须引入共享 JS**：`<script src="/assets/js/site.js"></script>`（放在 `</body>` 前）
4. **内容放入 content-area**：页面正文用 `<div class="content-area">` 包裹
5. **不要重复定义样式**：site.css 已提供统一的排版、代码块、表格、导航栏和评论区样式，不需要在页面内重新定义全局样式
6. **字体统一微软雅黑**：全站主字体为 Microsoft YaHei，site.css 已全局设置，页面内不要覆盖 `body` 的 `font-family`

### 模板结构

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>PAGE_TITLE</title>
    <link rel="stylesheet" href="/assets/css/site.css">
</head>
<body>
    <div class="content-area">
        <!-- 页面正文在此 -->
    </div>
    <script src="/assets/js/site.js"></script>
</body>
</html>
```

### site.js 自动注入的功能

site.js 加载后会自动添加：
- **顶部导航栏**：返回首页链接、登录状态、管理入口
- **评论区**：在页面底部插入评论表单和评论列表
- **受限内容保护**：标记为需登录的页面会自动显示登录门禁

### 站点功能说明

| 功能 | 说明 |
|------|------|
| 用户认证 | API 端点 `/site-api/auth/*`，JWT Cookie 认证 |
| 评论系统 | `/site-api/comments`，游客可添加，管理员可隐藏 |
| 后台管理 | `/admin/`，仅管理员 `cyl191836400` 可访问 |
| 页面隐藏 | 管理员可在后台隐藏页面，游客不可见 |
| 内容限制 | 管理员可标记页面为"需登录查看" |

## 禁止事项

- 往 `/var/www/html/` 根目录放 HTML（必须放到对应分类子目录）
- 同一文件复制到多个目录
- 不注册到首页就认为工作完成
- 中文文件名
- 创建空文件
- 新页面不使用统一模板（缺少 site.css / site.js 引用）

## 文档展示统一规范（2026-10-11 修订）

- 分类与主题以 `index.html` 的 `CM` / `SC` / `P` 为准，禁止任意拼写新的 `g` 字符串。分类页先显示主题入口；主题列表每页 24 篇。
- 每篇正式文档都应有明确分类；Run、Trace 和证据详情由专题总览导航，不逐个堆到首页。
- `d` 保留原发布时间，`u` 单独记录修订时间。新收录历史文档无法确认发布时间时留空；报告日期可用 `report_date` 单独记录。
- 所有文档有首页/分类导航与章节目录，正文与图表文字统一微软雅黑优先；代码采用等宽字体。
- 图表使用 `<figure>` / `<figcaption>`，caption 在图下居中，格式为 `图 3-2 图表标题`，对应第三章第二幅图。标题说明图中对象，不用泛化的“图表”替代已有标题。
- 共享展示资源为 `/assets/css/document-reader-20261011.css`、`/assets/js/document-reader-20261011.js`、`/assets/js/document-index-20261011.json`。新页面模板显式引入，历史页面由 Nginx HTML 过滤补齐。
- 发布文档时同步更新共享索引中的分类、发布时间和修订时间。网页图表数据与旧 URL 保持兼容。
- 修改共享展示层需检查桌面、390px 手机、主题分页、搜索、异步图表、既有章节 ID 和登录入口；部署方法见 `ops/document-presentation-20261011.md`。

## 大型报告与 Git 记录

- 正式文章和共享资源继续直接提交；大型离线报告允许使用 `ops/report-snapshots/` 的无损压缩快照，完整图表及 Trace 数据必须可校验还原。
- 配套 `manifest.json` 记录原路径、原始与压缩文件 SHA-256 和体积；`*.content.txt` 仅用于正文审阅，不替代完整报告。
- 部署时执行 `python3 ops/restore-report-snapshots.py`；校验使用 `--check`。脚本拒绝覆盖内容不同的已有页面。
- 禁止用全局 HTML / JS 忽略规则隐藏未归档内容；未纳入 Git 的报告依赖仍需单独清点。
- 存储审计与优化边界见 `ops/html-storage-20261011.md`。


## 紧凑目录与遮挡检查（2026-10-12）

桌面文档统一使用 236px 固定左侧章节目录和 12px 导航文字；顶部按钮展开/收起同一目录，手机折叠。普通文档保留原 body padding 并为左栏留位，正文内评论不能二次缩进；flex/grid 和无 main 页面同样检查。仅有效章节锚点可识别为原生目录，筛选面板保留操作功能。旧目录按钮保留 DOM，避免旧事件访问空节点。图表需在宽度变化后实际 resize。默认 6 个 h2 主章节，通常 6–8 个，短文不凑数；图注居中。公共适配源为 assets/css/compact-navigation.css 与 assets/js/compact-navigation.js，模板和 Nginx 注入使用同一版本。

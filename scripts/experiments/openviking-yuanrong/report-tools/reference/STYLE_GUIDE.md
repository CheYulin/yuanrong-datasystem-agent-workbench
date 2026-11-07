# yche.me 前端样式与组件参考指南

## 1. 项目概览

~185 个 HTML 文件，5 大分类目录，纯静态站点（vanilla JS，无框架，无 jQuery）。

---

## 2. CSS 规范

### 2.1 全局设计令牌（CSS Variables）

新页面统一使用以下变量体系（来自 index.html）：

```css
:root {
  --bg: #f0f2f5;        /* 页面背景 */
  --card: #fff;         /* 卡片背景 */
  --text: #1a1a2e;      /* 主文字色 */
  --text2: #57606a;     /* 次级文字色 */
  --border: #e0e4e8;    /* 边框色 */
  --accent: #4a90d9;    /* 强调色（链接/hover） */

  /* 5 分类色系 — 各含主色、浅底、标签三档 */
  --d: #b45309; --d-bg: #fffbeb; --d-tag: #fef3c7;  /* design 琥珀 */
  --p: #1d4ed8; --p-bg: #eff6ff; --p-tag: #dbeafe;  /* perf 蓝 */
  --r: #be185d; --r-bg: #fdf2f8; --r-tag: #fce7f3;  /* reliability 粉 */
  --s: #15803d; --s-bg: #f0fdf4; --s-tag: #dcfce7;  /* research 绿 */
  --o: #7e22ce; --o-bg: #faf5ff; --o-tag: #f3e8ff;  /* ops 紫 */
}
```

### 2.2 字体规范

**全站强制：所有页面（中英文）统一使用微软雅黑作为主字体。**

```css
/* 全站统一 — 微软雅黑优先 */
body {
  font-family: 'Microsoft YaHei', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* 代码 / 参数名 — 等宽字体 */
code, pre {
  font-family: 'Cascadia Code', 'Fira Code', 'JetBrains Mono', Consolas, monospace;
}
```

> 不允许中英文页面使用不同的字体栈。所有正文、标题、UI 文字统一用微软雅黑。

### 2.3 布局模式

| 模式 | CSS | 适用场景 |
|------|-----|---------|
| **顶部导航** | `.topbar { display:flex; height:50-56px; }` | 所有页面标配 |
| **侧栏+主区** | `.layout { display:flex; }` + `.sidebar { width:240px; }` + `.main { flex:1; }` | 首页、FMEA、FDS |
| **居中容器** | `.container { max-width:1100px; margin:0 auto; }` | 分类索引页、报告页 |
| **固定侧栏** | `.sidebar { position:fixed; top:48px; left:0; width:260px; }` + `.main { margin-left:260px; }` | FDS 设计文档、API 参考 |

### 2.4 卡片网格

```css
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
}
```
其他列数：`.grid-2`(1fr 1fr)、`.grid-3`(1fr 1fr 1fr)、`.grid-4`(repeat(4,1fr))

### 2.5 响应式断点

唯二使用的断点：
```css
@media(max-width: 800px) { .layout { flex-direction:column; } .cards { grid-template-columns:1fr; } }
@media(max-width: 768px) { /* 图表 grid 塌缩为单列 */ }
```

### 2.6 交互动效

```css
/* 卡片悬浮 */
.card { transition: all .2s; }
.card:hover { transform: translateY(-2px); box-shadow: 0 4px 16px rgba(74,144,217,.1); }

/* 箭头渐现 */
.card .arrow { opacity: 0; transition: opacity .2s; }
.card:hover .arrow { opacity: 1; }

/* 侧栏项 */
.sidebar .sb-cat { transition: all .12s; }

/* sticky 元素 */
.topbar { position: sticky; top: 0; z-index: 100; }
```

### 2.7 其他常用样式

```css
/* 表格 */
table { width:100%; border-collapse:collapse; font-size:13px; }
th { background:#f8f9fa; text-align:left; padding:8px 12px; }
tr:nth-child(even) td { background:#f8fafc; }

/* 代码块（深色） */
pre { background:#0f172e; color:#e5e7eb; padding:16px; border-radius:8px; }

/* 代码块（浅色） */
code { background:#f6f8fa; padding:2px 6px; border-radius:4px; }

/* 引用块 */
blockquote { border-left:4px solid #2563eb; background:#eff6ff; padding:12px 16px; }

/* 分区锚点偏移 */
section { scroll-margin-top: 80px; }
```

---

## 3. 颜色体系

### 3.1 5 分类色

| 分类 | Emoji | 主色 | 标签背景 | 标签文字 |
|------|-------|------|---------|---------|
| 设计 design | 📐 | `#b45309` | `#fffbeb` | `#b45309` |
| 性能 perf | 📊 | `#1d4ed8` | `#eff6ff` | `#1d4ed8` |
| 可靠性 reliability | 🛡️ | `#be185d` | `#fdf2f8` | `#be185d` |
| 调研 research | 🔬 | `#15803d` | `#f0fdf4` | `#15803d` |
| 运维 ops | 🚀 | `#7e22ce` | `#faf5ff` | `#7e22ce` |

### 3.2 关键词标签色（卡片底部 tag，5 色循环）

```css
.t-red   { background:#fee2e2; color:#991b1b; }
.t-amber { background:#ffedd5; color:#9a3412; }
.t-blue  { background:#dbeafe; color:#1e40af; }
.t-green { background:#dcfce7; color:#166534; }
.t-purple{ background:#ede9fe; color:#6d28d9; }
```

### 3.3 严重程度色

```css
/* 红-橙-绿-蓝 */
.red    { color:#dc2626; }  /* P0 / 严重 / 错误 */
.orange { color:#d97706; }  /* P1 / 警告 / 风险 */
.green  { color:#16a34a; }  /* 正常 / 通过 / 安全 */
.blue   { color:#2563eb; }  /* 信息 / 提示 */
```

---

## 4. 常用 HTML 组件

### 4.1 顶栏导航

```html
<div class="topbar">
  <div class="logo"><a href="/">yche.me</a> · 二级标题</div>
  <nav>
    <a href="/design/">📐 设计</a>
    <a href="/perf/" class="active">📊 性能</a>
    <a href="/reliability/">🛡️ 可靠性</a>
    <a href="/research/">🔬 调研</a>
    <a href="/ops/">🚀 运维</a>
  </nav>
  <div class="right"><a href="/">← 首页</a></div>
</div>
```
激活态用分类对应背景色：`.topbar nav a.active { background:分类色; color:白色/深色; }`

### 4.2 内容卡片（首页用）

```html
<a class="card" href="/path/to/page">
  <div class="ctop">
    <span class="ctag ct-p">📊 性能分析</span>    <!-- 分类标签，ct-d/ct-p/ct-r/ct-s/ct-o -->
    <span class="cdate">2026-05-29</span>
  </div>
  <div class="ctitle">标题<span class="new-dot"></span></div>
  <div class="cdesc">描述文字，12px 灰色</div>
  <div class="ctags">
    <span class="t t-red">标签1</span>
    <span class="t t-blue">标签2</span>           <!-- t-red/t-amber/t-blue/t-green/t-purple -->
  </div>
  <div class="arrow">→</div>
</a>
```

### 4.3 链接行（分类索引页用）

```html
<div class="section">
  <h2>📈 分组标题</h2>
  <div class="link-row">
    <a href="page.html">页面标题</a>
    <a href="file.docx" class="dl">📥 docx</a>    <!-- 下载链接可选 -->
    <span class="date">2026-05-29</span>
  </div>
</div>
```

### 4.4 Badge 徽章

```html
<!-- 分类计徽章（section header 用） -->
<span class="badge badge-p">16 页</span>    <!-- badge-d/p/r/s/o -->

<!-- 严重程度 -->
<span class="badge red">P0</span>
<span class="badge orange">P1</span>

<!-- 故障模式 FM tag -->
<span class="fm-tag fm-os">OS</span>
<span class="fm-tag fm-zmq">ZMQ</span>

<!-- 通用 tag -->
<span class="tag tag-p0">P0</span>
<span class="tag tag-ok">OK</span>
```

### 4.5 统计卡片（报告页用）

```html
<div class="stat-card">
  <div class="label">P99 Latency</div>
  <div class="value">27.6ms</div>
  <div class="sub">Max observed</div>
</div>
```

### 4.6 侧栏目录（类 FDS 文档页）

```html
<div class="sidebar">
  <div class="sidebar-section">
    <div class="sidebar-title">目录</div>
    <a href="#section1" class="sidebar-link active">1. 章节名</a>
    <a href="#section2" class="sidebar-link">2. 章节名</a>
  </div>
</div>
```

### 4.7 流程图步骤

```html
<div class="flow-step safe">          <!-- safe / risk / critical -->
  <div class="fs-num">1</div>
  <div class="fs-content">
    <div class="fs-title">步骤名</div>
    <div class="fs-detail">描述</div>
  </div>
</div>
```

### 4.8 提示框

```html
<div class="insight-box">            <!-- 关键发现 -->
  <h4>🔍 Key Finding</h4>
  <ul><li>...</li></ul>
</div>

<div class="bottleneck">             <!-- 瓶颈标注 -->
  <div class="bottleneck-title">⚠ Bottleneck</div>
  <p>...</p>
</div>

<div class="warning">...</div>       <!-- 警告 -->
<div class="note">...</div>          <!-- 备注 -->
```

---

## 5. JavaScript 模式

### 5.1 Tab 切换

```javascript
function switchTab(btn, tabName) {
  document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach(el => el.classList.remove('active'));
  btn.classList.add('active');
  document.getElementById('tab-' + tabName).classList.add('active');
}
```
CSS 配合：`.tab-content { display:none; }` `.tab-content.active { display:block; }`

### 5.2 前端筛选/搜索

```javascript
document.getElementById('search').addEventListener('input', render);
document.getElementById('date-from').addEventListener('change', onDateChange);
document.getElementById('date-to').addEventListener('change', onDateChange);
document.getElementById('recent').addEventListener('change', function(){
  // 清空日期输入框
  document.getElementById('date-from').value = '';
  render();
});
```

### 5.3 数据驱动渲染

```javascript
var P = [
  { t:"标题", p:"path/to/file.html", d:"2026-05-29", c:"perf", g:"zmq", e:"描述", tg:["tag1","tag2"] },
  // ...更多条目
];

var filtered = P.filter(function(p){ /* 条件 */ });
filtered.sort(function(a,b){ return b.d.localeCompare(a.d); });

// 遍历渲染 HTML
filtered.forEach(function(p){
  html += '<a class="card" href="/' + p.p + '">...';
});
container.innerHTML = html;
```

### 5.4 ECharts 图表

CDN：`<script src="https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"></script>`
本地：`/var/www/html/design/echarts.min.js` 或 `/var/www/html/perf/echarts.min.js`

```javascript
var chart = echarts.init(document.getElementById('chart-id'));
chart.setOption({
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: [...] },
  yAxis: { type: 'value' },
  series: [{ type: 'bar', data: [...] }]
});
window.addEventListener('resize', function(){ chart.resize(); });
```

常用图表类型：`bar`（柱状）、`line`（折线）、`pie`（饼图）、`scatter`（散点）、`heatmap`（热力图）

### 5.5 Mermaid 图表

CDN：`<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>`
本地：`/var/www/html/design/mermaid.min.js`

```javascript
mermaid.initialize({ startOnLoad: true, theme: 'default', securityLevel: 'loose' });
// 动态渲染
mermaid.run({ querySelector: '.mermaid' });
```

### 5.6 Markdown 渲染

仅在 `/var/www/html/design/docs.html` 中使用（marked.js + highlight.js），其他页面不使用。

### 5.7 HTML 转义（防 XSS）

```javascript
function escH(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
```

### 5.8 ES 版本

- **首页 index.html**：ES5（`var`, `function`）
- **其他页面**：ES6+（`let`, `const`, `=>`, `async/await`, 模板字符串）

---

## 6. 页面模板速查

### 新建分类索引页（如 design/index.html 风格）

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>分类名 · DataSystem</title>
<style>
* { margin:0; padding:0; box-sizing:border-box; }
body { font-family:'Microsoft YaHei',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif; background:#f0f2f5; color:#333; }
.topbar { background:#fff; border-bottom:1px solid #e1e4e8; padding:0 28px; height:52px; display:flex; align-items:center; gap:20px; }
.topbar .logo { font-size:15px; font-weight:600; }
.topbar .logo a { color:#1a1a1a; text-decoration:none; }
.topbar nav { display:flex; gap:4px; }
.topbar nav a { color:#57606a; text-decoration:none; font-size:13px; padding:6px 12px; border-radius:6px; }
.topbar nav a:hover { background:#f1f3f4; }
.topbar nav a.active { /* 对应分类色背景 */ font-weight:600; }
.container { max-width:860px; margin:0 auto; padding:28px 20px; }
h1 { font-size:22px; margin-bottom:4px; }
.sub { color:#888; font-size:13px; margin-bottom:24px; }
.section { background:#fff; border-radius:8px; padding:20px 24px; margin-bottom:16px; box-shadow:0 1px 3px rgba(0,0,0,.06); }
.section h2 { font-size:14px; margin-bottom:12px; }
.link-row { display:flex; align-items:center; padding:6px 0; border-bottom:1px solid #f0f0f0; }
.link-row:last-child { border-bottom:none; }
.link-row a { color:#2563eb; text-decoration:none; font-size:13px; flex:1; }
.link-row a:hover { text-decoration:underline; }
.link-row .date { font-size:12px; color:#aaa; white-space:nowrap; min-width:80px; text-align:right; }
.footer { text-align:center; margin-top:32px; font-size:12px; color:#bbb; }
</style>
</head>
<body>
<div class="topbar">
  <div class="logo"><a href="/">yche.me</a> · 分类名</div>
  <nav>
    <a href="/design/">📐 设计</a>
    <a href="/perf/" class="active">📊 性能</a>
    <a href="/reliability/">🛡️ 可靠性</a>
    <a href="/research/">🔬 调研</a>
    <a href="/ops/">🚀 运维</a>
  </nav>
  <div class="right"><a href="/">← 首页</a></div>
</div>
...
</body>
</html>
```

### 新建报告页面

直接复用已有报告的结构（perf/ 下任选一个作为模板），关键要素：
- `.topbar` + sticky
- ECharts CDN 引用
- `.container` 居中
- `.section` / `.card` 白色圆角卡片
- `@media(max-width:768px)` 响应式

---

## 7. 可用工具清单

| 工具 | 获取方式 | 用途 |
|------|---------|------|
| **ECharts 5.4.3** | CDN 或 `/design/echarts.min.js` | 图表可视化 |
| **Mermaid 10** | CDN 或 `/design/mermaid.min.js` | 流程图/时序图 |
| **marked.js** | `/design/marked.min.js` | Markdown→HTML |
| **highlight.js** | `/design/highlight.min.js` + `github.min.css` | 代码语法高亮 |
| **Excalidraw** | SVG 导出嵌入 | 架构图/部署图 |

---

## 8. 项目特有规则

1. **所有 HTML 必须放入分类子目录**（design/perf/reliability/research/ops），根目录只放 `index.html`、`CLAUDE.md`、`README.md`、`agent.md`、`STYLE_GUIDE.md`（及 `.gitignore`、`favicon.*`）
2. **文件命名**：`[topic]-[description]-YYYYMMDD.html`（kebab-case）
3. **跨目录引用用绝对路径**：`/perf/xxx.js` 而非 `../perf/xxx.js`
4. **新页面必须在 index.html 的 `P` 数组中注册**：`{ t:"标题", p:"dir/file.html", d:"YYYY-MM-DD", c:"category", g:"sub-group", e:"描述", tg:["tag1","tag2"] }`
5. **字体统一**：中英文页面均用 Microsoft YaHei 优先
6. **浅色主题**：`#f0f2f5` 背景 + `#fff` 卡片 + `#1a1a2e` 文字

## 文档统一阅读规范（2026-10-11）

1. 每页提供返回首页、分类面包屑、章节目录，保留原有章节 ID 与专题导航；手机端目录可折叠。
2. 正文、标题、UI、SVG 与 ECharts 文字使用同一微软雅黑优先字体栈；代码与参数区保留等宽字体。
3. 主章节使用编号，图表以章节为边界编号，统一为 `图 3-2 标题`。caption 位于图下方居中；优先使用原有图题、图表标题、轴名或 series 名，不改动数据与技术结论。
4. 新图表采用 `<figure><div class="chart">…</div><figcaption>图 3-2 标题</figcaption></figure>`。动态/懒加载图表也须有 caption。
5. 原发布时间与修订时间分别展示，修订不更改原发布时间。没有原发布时间的历史页面明确显示未记录。
6. 首页主分类及主题 key 使用 `CM` / `SC`，主分类页显示主题卡片，主题内每页 24 篇，详情页经专题总览进入。

共享资源和历史页面覆盖策略见 `ops/document-presentation-20261011.md`。

### 顶栏和评论位置

全站使用一个固定顶栏；首页、分类、章节目录、日期和账号控件不要分成重复的上下两栏。品牌、蓝色强调色、圆角按钮和小图标与首页保持一致。正文、侧栏与章节锚点应使用实际顶栏高度避让。评论置于正文末尾的普通文档流；不要悬浮覆盖正文或在桌面 flex / grid 页面形成额外侧栏。

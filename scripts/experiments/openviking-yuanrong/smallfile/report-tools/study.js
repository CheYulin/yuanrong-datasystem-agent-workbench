(() => {
  'use strict';
  const data = window.OVSF_DATA;
  if (!data || !window.echarts) return;
  const variants = ['redis', 'valkey', 'dragonfly', 'yr-local', 'yr-meta'];
  const labels = {'redis':'Redis','valkey':'Valkey','dragonfly':'Dragonfly','yr-local':'YR 本地亲和','yr-meta':'YR 元数据亲和'};
  const colors = {'redis':'#d44c52','valkey':'#6550a5','dragonfly':'#c78524','yr-local':'#1d8b68','yr-meta':'#3374c0'};
  const roleLabels = {client:'客户端',data_service:'数据服务',coordinator:'Coordinator'};
  const roleColors = {client:'#7162a8',data_service:'#219778',coordinator:'#d39a3d'};
  const font = 'Microsoft YaHei, sans-serif';
  const $ = id => document.getElementById(id);
  const num = (value, digits = 1) => value == null ? '未观测' : Number(value).toLocaleString('zh-CN', {maximumFractionDigits:digits});
  const unit = size => size >= 1048576 ? `${size / 1048576} MiB` : `${size / 1024} KiB`;
  const charts = new Map();
  const style = {textStyle:{fontFamily:font}, animation:false, tooltip:{confine:true}, aria:{enabled:true}};
  const legend = {bottom:1, type:'scroll', textStyle:{fontSize:11}};
  function draw(id, option) {
    const node = $(id);
    if (!node) return;
    if (!charts.has(id)) {
      const chart = echarts.init(node);
      charts.set(id, chart);
      new ResizeObserver(() => chart.resize()).observe(node);
    }
    charts.get(id).setOption({...style, ...option}, true);
  }
  function table(id, headers, rows) {
    const target = $(id);
    const el = document.createElement('table');
    el.className = 'sf-table';
    const thead = el.createTHead().insertRow();
    for (const header of headers) {
      const th = document.createElement('th');
      th.scope = 'col'; th.textContent = header; thead.append(th);
    }
    const body = el.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      row.forEach((cell, index) => {
        const td = tr.insertCell(); td.dataset.label = headers[index]; td.textContent = cell;
      });
    }
    target.replaceChildren(el);
  }
  function options(select, values, getValue, getLabel) {
    select.replaceChildren(...values.map(value => new Option(getLabel(value), getValue(value))));
  }
  const groups = data.matrices.flatMap(matrix => matrix.grouped_metrics);
  const runs = data.matrices.flatMap(matrix => matrix.runs);
  const groupMetric = (group, name) => group?.metrics?.[name]?.median ?? null;
  function updateBenchmark() {
    const size = Number($('sf-size').value);
    const operation = $('sf-op').value;
    const curve = groups.filter(group => group.size === size && group.op === operation);
    const concurrency = [...new Set(curve.map(group => group.threads))].sort((a,b) => a-b);
    const oldThreads = Number($('sf-threads').value);
    options($('sf-threads'), concurrency, String, n => `${n} 客户端`);
    $('sf-threads').value = String(concurrency.includes(oldThreads) ? oldThreads : concurrency.at(-1));
    const threads = Number($('sf-threads').value);
    const cohorts = curve.filter(group => group.threads === threads);
    const ordered = variants.map(name => cohorts.find(group => group.variant === name)).filter(Boolean);
    $('sf-cohort').textContent = `${operation.toUpperCase()} · ${unit(size)} · ${threads} 客户端 · ${ordered.length} 种部署`;
    draw('sf-scale-chart', {
      legend, color:variants.map(name => colors[name]),
      tooltip:{trigger:'axis',confine:true}, grid:{left:66,right:25,top:31,bottom:61},
      xAxis:{type:'category',name:'并发客户端',nameLocation:'middle',nameGap:23,data:concurrency.map(String)},
      yAxis:{type:'value',name:'成功对象 / 秒',axisLabel:{formatter:n => n >= 1000 ? `${n/1000}k` : n}},
      series:variants.map(name => ({name:labels[name],type:'line',symbolSize:8,data:concurrency.map(count =>
        groupMetric(curve.find(g => g.variant === name && g.threads === count), 'ops_per_second'))}))
    });
    const selectedRuns = runs.filter(run => run.size === size && run.op === operation && run.threads === threads);
    draw('sf-frontier-chart', {
      legend, grid:{left:62,right:26,top:34,bottom:72},
      tooltip:{confine:true,formatter:item => `${item.seriesName} · R${item.data[2]}<br>P99 ${num(item.data[0])} µs<br>${num(item.data[1],0)} 对象/秒`},
      xAxis:{type:'log',name:'P99 µs',nameLocation:'middle',nameGap:28},
      yAxis:{type:'log',name:'成功对象 / 秒'},
      series:variants.map(name => ({name:labels[name],type:'scatter',symbolSize:10,itemStyle:{color:colors[name]},
        data:selectedRuns.filter(run => run.variant === name).map(run => [run.latency_us.p99,run.ops_per_second,run.repeat])}))
    });
    draw('sf-resource-chart', {
      legend, tooltip:{trigger:'axis',confine:true}, grid:{left:58,right:20,top:30,bottom:70},
      xAxis:{type:'category',data:ordered.map(g=>labels[g.variant]),axisLabel:{interval:0,rotate:20,fontSize:10}},
      yAxis:{type:'value',name:'平均占用 CPU 核'},
      series:Object.entries(roleLabels).map(([role,label])=>({name:label,type:'bar',stack:'cpu',itemStyle:{color:roleColors[role]},
        data:ordered.map(group=>groupMetric(group,`${role}_mean_cpu_cores`))}))
    });
    table('sf-cohort-table', ['部署','成功对象 / 秒','P50 µs','P99 µs','P99 重复范围 µs','成功样本数'], ordered.map(group => [
      labels[group.variant], num(groupMetric(group,'ops_per_second'),0),num(groupMetric(group,'p50_us')),
      num(groupMetric(group,'p99_us')),`${num(group.metrics.p99_us.min)}–${num(group.metrics.p99_us.max)}`,num(group.success,0)
    ]));
  }
  function updateTrace() {
    const run = data.interfaces.runs.find(row => row.id === $('sf-trace-run').value);
    if (!run) return;
    const compared = run.calls.filter(row => row.sdk_us != null);
    const max = Math.ceil(Math.max(...compared.map(row=>Math.max(row.app_us,row.sdk_us))) / 200) * 200;
    draw('sf-log-match-chart', {
      legend, grid:{left:58,right:27,top:35,bottom:65},
      xAxis:{type:'value',name:'SDK access 耗时 µs',nameLocation:'middle',nameGap:25,max},
      yAxis:{type:'value',name:'外层调用 µs',max},
      tooltip:{confine:true,formatter:item => item.seriesIndex === 1 ? '相等参考线' : `${item.data[2]}<br>SDK ${num(item.data[0])} µs · 外层 ${num(item.data[1])} µs<br>同请求差值 ${num(item.data[1]-item.data[0])} µs`},
      series:[{name:'实际配对',type:'scatter',symbolSize:5,itemStyle:{color:'#288565',opacity:.62},
        data:compared.map(row=>[row.sdk_us,row.app_us,row.trace_id])},
        {name:'相等参考线',type:'line',symbol:'none',lineStyle:{color:'#8e9a99',type:'dashed'},data:[[0,0],[max,max]]}]
    });
    const phases = Object.entries(run.phase_us).sort((a,b)=>a[1].p50-b[1].p50);
    const short = key => key.replace('client.process.','C 处理 / ').replace('client.rpc.','C RPC / ')
      .replace('worker.process.','W 处理 / ').replace('worker.rpc.','W RPC / ').replace('master.process.','元数据 / ');
    const compact = $('sf-phase-chart').clientWidth < 600;
    draw('sf-phase-chart', {
      legend, tooltip:{trigger:'axis',confine:true}, grid:{left:compact ? 145 : 224,right:20,top:28,bottom:50},
      xAxis:{type:'value',name:'µs'},
      yAxis:{type:'category',data:phases.map(([key])=>short(key)),axisLabel:{width:compact?130:205,overflow:'truncate',fontSize:compact?9:11}},
      series:[{name:'P50',type:'bar',itemStyle:{color:'#248a6a'},data:phases.map(([,value])=>value.p50)},
              {name:'P99',type:'bar',itemStyle:{color:'#5989bd'},data:phases.map(([,value])=>value.p99)}]
    });
    table('sf-phase-table',['阶段字段','观测 / 配对','P50 µs','P99 µs'],phases.map(([key,value])=>[
      key,`${value.n} / ${run.matched_calls}`,num(value.p50),num(value.p99)
    ]));
    $('sf-log-summary').textContent = `${run.matched_calls}/${run.total_calls} 条配对，SDK P50 ${num(run.sdk_us.p50)} µs，外层 P50 ${num(run.app_us.p50)} µs。逐条差值 P50 ${num(run.delta_us.p50)} µs，超出父窗 1 µs 的记录 ${run.outside_parent_beyond_1us} 条。`;
  }
  function drawPlacement() {
    const entries = data.interfaces.runs.filter(run => run.clients === 1 && run.size_bytes === 4096 && run.operation === 'set');
    draw('sf-placement-chart', {
      legend, tooltip:{trigger:'axis',confine:true}, grid:{left:57,right:18,top:30,bottom:65},
      xAxis:{type:'category',data:entries.flatMap(row=>[row.mode==='local'?'本地 · 数据':'元数据 · 数据',row.mode==='local'?'本地 · 元数据':'元数据 · 元数据'])},
      yAxis:{type:'value',name:'验证调用数'},
      series:['worker0','worker1'].map((worker,index)=>({name:`W${index}`,type:'bar',stack:'worker',itemStyle:{color:index?'#d79e40':'#4187c6'},
        data:entries.flatMap(row=>[row.placement.data_workers[worker] ?? 0,row.placement.metadata_workers[worker] ?? 0])}))
    });
  }
  const sizes = [...new Set(groups.map(g=>g.size))].sort((a,b)=>a-b);
  options($('sf-size'),sizes,String,unit);
  $('sf-size').value = String(sizes.includes(4096)?4096:sizes[0]);
  options($('sf-threads'),[1,8,32],String,String); $('sf-threads').value='32';
  for (const id of ['sf-op','sf-size','sf-threads']) $(id).addEventListener('change',updateBenchmark);
  options($('sf-trace-run'),data.interfaces.runs,run=>run.id,run=>`${run.mode==='local'?'本地亲和':'元数据亲和'} · ${run.operation.toUpperCase()} · ${unit(run.size_bytes)} · ${run.clients} 客户端`);
  $('sf-trace-run').addEventListener('change',updateTrace);
  for (const button of document.querySelectorAll('[data-chart-download]')) button.addEventListener('click',()=>{
    const id=button.dataset.chartDownload, chart=charts.get(id);
    if(!chart) return;
    const a=document.createElement('a');a.href=chart.getDataURL({type:'png',pixelRatio:2,backgroundColor:'#fff'});a.download=`${id}.png`;a.click();
  });
  updateBenchmark();updateTrace();drawPlacement();
})();

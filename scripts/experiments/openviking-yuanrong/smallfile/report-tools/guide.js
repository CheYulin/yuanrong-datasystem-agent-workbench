(() => {
  const node = document.getElementById('sf-artifacts');
  if (!node || !window.echarts) return;
  const chart = echarts.init(node);
  const kinds = [
    {name:'入口与构建',fill:'#e7f3ff',ink:'#2a5e8c'},
    {name:'运行模块',fill:'#e2f4ea',ink:'#24694d'},
    {name:'证据产物',fill:'#fff2d9',ink:'#855b1d'}
  ];
  const paths = [
    [['OV wheel','Python / Rust / C++',0],['RAGFS Query Cache','加载 Provider .so',1],['SDK / Worker','KVClient + Coordinator',1]],
    [['byte_bench','C++20 与 hiredis',0],['原生 GET / SET','RESP 或 Yuanrong SDK',1],['性能回执','吞吐 · P99 · cgroup',2]],
    [['SDK / Worker 日志','同一 Run 全量封存',0],['PR 2485 分析器','Triage / 读 / 写 / NUMA',1],['接口证据与页面','Trace 配对 · 亲和落点',2]],
  ];
  function render() {
    const width = node.clientWidth;
    const narrow = width < 660;
    const height = narrow ? 628 : 296;
    if (node.clientHeight !== height) node.style.height = `${height}px`;
    chart.resize();
    const margin = 12, gap = narrow ? 18 : 32;
    const boxWidth = narrow ? width - margin*2 : (width - margin*2 - gap*2)/3;
    const boxHeight = narrow ? 48 : 62;
    const graphic = [];
    for (const [lane, path] of paths.entries()) {
      for (const [step, [label,subtitle,kind]] of path.entries()) {
        const x = narrow ? margin : margin + step*(boxWidth+gap);
        const y = narrow ? 8 + lane*207 + step*64 : 14 + lane*90;
        const {fill,ink} = kinds[kind];
        graphic.push({type:'rect',shape:{x,y,width:boxWidth,height:boxHeight,r:8},style:{fill,stroke:ink,lineWidth:1}});
        graphic.push({type:'text',style:{x:x+boxWidth/2,y:y+(narrow?15:20),text:label,fill:ink,font:'600 13px Microsoft YaHei',align:'center',verticalAlign:'middle'}});
        graphic.push({type:'text',style:{x:x+boxWidth/2,y:y+(narrow?33:43),text:subtitle,fill:ink,font:'11px Microsoft YaHei',align:'center',verticalAlign:'middle'}});
        if (step === path.length-1) continue;
        const center = x+boxWidth/2, mid = y+boxHeight/2;
        const tip = narrow ? [center,y+64] : [x+boxWidth+gap,mid];
        const stem = narrow ? [center,y+boxHeight] : [x+boxWidth,mid];
        const arrow = narrow ? [[tip[0]-4,tip[1]-6],[tip[0]+4,tip[1]-6]] : [[tip[0]-6,tip[1]-4],[tip[0]-6,tip[1]+4]];
        graphic.push({type:'line',shape:{x1:stem[0],y1:stem[1],x2:tip[0],y2:tip[1]},style:{stroke:'#738a80',lineWidth:1.5}});
        graphic.push({type:'polygon',shape:{points:[tip,...arrow]},style:{fill:'#738a80'}});
      }
    }
    chart.setOption({animation:false,aria:{enabled:true},graphic},true);
  }
  new ResizeObserver(render).observe(node);
  render();
  for (const button of document.querySelectorAll('[data-copy-command]')) {
    button.addEventListener('click',async()=>{
      const code = document.getElementById(button.dataset.copyCommand);
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = '已复制';
      } catch {
        const selection = window.getSelection();
        const range = document.createRange();range.selectNodeContents(code);
        selection.removeAllRanges();selection.addRange(range);
        button.textContent = '已选中';
      }
      setTimeout(()=>button.textContent='复制命令',1500);
    });
  }
  document.querySelector('[data-guide-image]')?.addEventListener('click',()=>{
    const a=document.createElement('a');a.href=chart.getDataURL({type:'png',pixelRatio:2,backgroundColor:'#fff'});
    a.download='openviking-artifacts.png';a.click();
  });
})();

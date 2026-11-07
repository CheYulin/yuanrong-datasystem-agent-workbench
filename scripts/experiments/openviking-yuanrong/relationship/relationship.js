(() => {
  const script = document.currentScript;
  const status = document.getElementById('relationship-status');
  const legend = {type:'scroll', bottom:4, textStyle:{fontSize:11}};
  const chartStyle = {legend, animation:false, aria:{enabled:true},
    textStyle:{fontFamily:'Microsoft YaHei, sans-serif'}};
  const fixed = value => Number(value).toFixed(2);

  function draw(id, options) {
    const node = document.getElementById(id);
    const chart = echarts.init(node);
    chart.setOption({...chartStyle, ...options});
    new ResizeObserver(() => chart.resize()).observe(node);
    node.closest('figure').querySelector('[data-chart-download]').addEventListener('click', () => {
      const link = document.createElement('a');
      link.href = chart.getDataURL({type:'png', pixelRatio:2, backgroundColor:'#fff'});
      link.download = id + '.png';
      link.click();
    });
  }

  async function render() {
    const response = await fetch(new URL('relationship-data.json', script.src));
    if (!response.ok) throw new Error('Relationship data HTTP ' + response.status);
    const data = await response.json();
    const series = Object.entries(data.paired).map(([op, points], index) => ({
      name:op, type:'scatter', symbolSize:6, data:points,
      itemStyle:{color:['#176aa6','#277c53','#a66517','#78559f'][index], opacity:.72},
      encode:{x:0,y:1}, dimensions:data.pair_columns
    }));
    const maxMs = Math.ceil(Math.max(...series.flatMap(item => item.data.map(row => row[1]))));
    series[0].markLine = {silent:true, symbol:'none', label:{show:false},
      lineStyle:{type:'dashed', color:'#5f6e80'}, data:[[{coord:[0,0]},{coord:[maxMs,maxMs]}]]};
    draw('relationship-scatter', {
      grid:{left:65,right:24,top:32,bottom:76},
      xAxis:{type:'value',name:'Provider hget（ms）',nameLocation:'middle',nameGap:25,max:maxMs},
      yAxis:{type:'value',name:'绑定 API（ms）',nameTextStyle:{align:'left'},max:maxMs},
      tooltip:{confine:true, formatter:item => {
        const [provider,binding,sdk,decode,repeat] = item.data;
        return item.seriesName + ' · R' + repeat
          + '<br>绑定 ' + fixed(binding) + ' ms · Provider ' + fixed(provider) + ' ms'
          + '<br>两次 SDK Get ' + fixed(sdk) + ' ms · 解码 ' + fixed(decode) + ' ms';
      }}, series
    });
    const phases = [
      ['sdk','两次 SDK Get','#286ba6'],
      ['decode','整状态解码','#277c53'],
      ['lock','Provider 等锁','#a66517'],
      ['callback_other','Provider 其他','#78559f'],
      ['binding_other','回调外耗时','#758398']
    ];
    const concurrency = [1,4,16];
    draw('relationship-budget', {
      grid:{left:61,right:20,top:35,bottom:67},
      xAxis:{type:'category',data:concurrency.map(c => c + ' 并发')},
      yAxis:{type:'value',name:'平均耗时（ms）',nameTextStyle:{align:'left'}},
      tooltip:{trigger:'axis',axisPointer:{type:'shadow'},confine:true,valueFormatter:value => fixed(value) + ' ms'},
      series:phases.map(([phase,name,color]) => ({type:'bar',stack:'budget',name,itemStyle:{color},
        data:concurrency.map(c => {
          const rows = data.cohorts.filter(row => row.concurrency === c);
          return rows.reduce((sum,row) => sum + row.mean_ms[phase], 0) / rows.length;
        })}))
    });
    status.textContent = '';
  }

  render().catch(error => {
    status.textContent = '暂未载入交互图。下方表格与可下载数据仍可查看。';
    console.error(error);
  });
})();

export function draw(target, data, {node, mark, choose}) {
  const records = data.decisions.filter(row=>row.raw.rh!==null && row.raw.wall!==null)
    .sort((left,right)=>left.day-right.day || left.arrival-right.arrival).slice(-17);
  const chart = node('canvas');
  chart.width=740; chart.height=238;
  chart.setAttribute('role','img');
  chart.setAttribute('aria-label','当班柜组湿度百分比与柜壁温度的观察序列');
  target.replaceChildren(chart);
  const ctx=chart.getContext('2d');
  const left=48, bottom=202, right=714, top=22;
  const y=v=>bottom-(bottom-top)*v/100;
  const x=i=>left+(right-left)*i/Math.max(1,records.length-1);
  ctx.fillStyle='#e3efe7';
  ctx.fillRect(left,y(65),right-left,y(42)-y(65));
  ctx.font='13px sans-serif';
  for (const value of [0,20,40,60,80,100]) {
    ctx.strokeStyle='#afc1bc'; ctx.beginPath(); ctx.moveTo(left,y(value)); ctx.lineTo(right,y(value)); ctx.stroke();
    ctx.fillStyle='#35525c'; ctx.fillText(String(value),17,y(value)+3);
  }
  for (const [measure,color] of [['rh','#25627b'],['wall','#a96549']]) {
    ctx.strokeStyle=color; ctx.lineWidth=2.6;
    ctx.beginPath();
    records.forEach((row,i)=> i ? ctx.lineTo(x(i),y(row.raw[measure])) : ctx.moveTo(x(i),y(row.raw[measure])));
    ctx.stroke();
    records.forEach((row,i)=>{
      ctx.fillStyle=color; ctx.beginPath(); ctx.arc(x(i),y(row.raw[measure]),3.1,0,2*Math.PI); ctx.fill();
    });
  }
  const legend = node('p','蓝线为相对湿度 %，棕线为柜壁温度 ℃，色带为湿度观察区间。','chart-caption');
  const points = node('div','','chart-notes');
  for (const row of records.slice(-5)) {
    const item=node('button',`${row.key.split('-').slice(-2).join('-')} · ${mark(row.raw.rh)}%`,'viz-button');
    item.type='button'; item.dataset.key=row.key; item.onclick=()=>choose(row.key);
    points.append(item);
  }
  target.append(legend,points);
}

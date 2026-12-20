const $=id=>document.getElementById(id);
const board=$('board'), mode=$('mode'), first=$('first'), second=$('second'), slider=$('scan');
const selected=()=>fixtures[board.value];
let result;
function configure(){
  const pins=selected().spec.pins;
  const nets=[...new Set(Object.values(pins))].sort();
  const open=mode.value==='open';
  first.replaceChildren(...(open?Object.keys(pins).sort():nets).map(p=>new Option(open?p+' · '+pins[p]:p,p)));
  first.disabled=!mode.value;
  second.disabled=mode.value!=='bridge';
  updatePair();
}
function updatePair(){
  const nets=[...new Set(Object.values(selected().spec.pins))].sort();
  second.replaceChildren(...nets.filter(n=>n!==first.value).map(n=>new Option(n,n)));
  render();
}
function inspect(){
  const i=Number(slider.value)-1,s=result.scans[i];
  if(!s)return;
  $('position').textContent=(i+1)+' / '+result.scans.length;
  $('detail').textContent=[s.reg+' · '+s.action+' · '+s.width+' bits','TDI       '+s.tdi,'TDO       '+s.tdo,
    ...(s.want?['Expected  '+s.want,'Mask      '+s.mask,s.mismatch?'Mismatch':'Match']:['No comparison'])].join('\n');
}
function plot(r){
  const el=$('plot');
  el.replaceChildren();
  if(!r.trace.length)return;
  let svg='<svg viewBox="0 0 760 190" role="img" aria-label="MOSI, peripheral output and host input on each rising clock edge" font-family="monospace" font-size="15" fill="#c6dae9">';
  for(let i=0;i<4;i++) svg+='<rect x="'+(110+i*160)+'" y="28" width="158" height="150" fill="'+(i===3?'#1c453f':'#203648')+'"/><text x="'+(116+i*160)+'" y="20">'+['Address H','Address L','Control','Reply'][i]+'</text>';
  for(let j=1;j<=3;j++){
    const y=68+(j-1)*49;
    let path='M110 '+y;
    for(const row of r.trace.slice(0,32))path+=' V'+(y-26*row[j])+' h20';
    svg+='<text x="2" y="'+(y-7)+'">'+['','MOSI','MISO out','MISO in'][j]+'</text><path d="'+path+'" fill="none" stroke="'+['','#92caff','#70edbd','#ffcf88'][j]+'" stroke-width="3"/>';
  }
  el.innerHTML=svg+'</svg>';
}
function render(){
  const fixture=selected(), atlas=board.value==='atlas';
  const fault=mode.value?mode.value+':'+first.value+(mode.value==='bridge'?':'+second.value:''):'';
  const r=result=simulate(fixture,fault);
  $('title').textContent=fixture.spec.name;
  $('status').textContent=r.blocked?'BLOCKED':r.errors.length?'FAULT DETECTED':fault?'FAULT MISSED':'PASS';
  $('status').className=fault||r.errors.length?'bad':'';
  $('metrics').replaceChildren();
  const metrics={'TCK cycles':r.clocks,Scans:r.scans.length,TAPs:fixture.spec.chain.length,
    [atlas?'VERSIONR':'Failed paths']:atlas?r.version??'—':r.failed.length};
  for(const [label,value] of Object.entries(metrics)){
    const item=document.createElement('div'),k=document.createElement('small'),v=document.createElement('strong');
    k.textContent=label;v.textContent=value;item.append(k,v);$('metrics').append(item);
  }
  $('info').textContent=r.errors.join(' · ')||(fault?'The fault escaped this test. A single read cannot expose every wiring error.':
    atlas?'W5500 returned 0x04. Compare the device output and host input below.':'All paths matched across 16 complementary drive patterns.');
  plot(r);
  $('demo').textContent=atlas?'Try an open MISO':'Open header J1.1';
  $('inspector').hidden=!r.scans.length;
  slider.max=r.scans.length;
  const bad=r.scans.findIndex(s=>s.mismatch);
  slider.value=bad<0?1:bad+1;
  inspect();
}
board.onchange=$('reset').onclick=()=>{mode.value='';configure();};
mode.onchange=configure;first.onchange=updatePair;second.onchange=render;slider.oninput=inspect;
$('demo').onclick=()=>{mode.value='open';configure();first.value=board.value==='atlas'?'U1.27':'J1.1';render();};
$('save').onclick=()=>{
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({board:board.value,...result},null,2)],{type:'application/json'}));
  a.download=board.value+'-scan.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
configure();

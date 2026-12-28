function display(){
  resetTip();
  const actionable=!!net;
  $('#file').innerHTML=H(D.name)+`<small>Ред. ${D.revision} · ${D.draft?'До расчёта':D.partial?'В работе':'Сборка '+D.build} · MY E3 ${H(D.version)}</small>`;
  $('#head').innerHTML=`<span>Модель 24 В DC</span>`+(C.length?choice('variant',C.map(k=>[k.id,short(k.id)+' · '+textMethod(k)+(k.id===S.leader?' ✓':'')]),v,'Вариант'):'');
  const byText=new Map();
  for(const item of D.stale){
    const a=byText.get(item.text)||[];
    if(item.area&&!a.includes(item.area))a.push(item.area);
    byText.set(item.text,a)
  }
  const alerts=[...byText].map(([text,parts])=>H((parts.length?parts.slice(0,4).join(' · ')+(parts.length>4?' …':'')+' — ':'')+text));
  $('#notice').innerHTML=!D.current?alerts.slice(0,2).join(' · ')+(alerts.length>2?' · ещё '+(alerts.length-2):''):'';
  const avail=Object.keys(areaNames).filter(k=>!(k==='sensor'&&!D.sensors.length)&&(!D.draft||['overview','ledger','logic','library','trace','comparison'].includes(k)));
  if(!actionable&&!['overview','review','logic','ledger','library','trace','search','sensor','comparison'].includes(tab))tab=C.length?'search':'overview';
  if(!avail.includes(tab))tab='overview';
  $('#nav').innerHTML=avail.map(k=>button('go',k,areaNames[k],tab===k?'active':'')).join('');
  $('#bar').innerHTML='';
  const route={overview,review:progressView,reserve:reserveView,logic:logicMap,circuit,search,comparison:compare,time:()=>timing(),transfer:()=>transition(),power:()=>showSupply(),faults:()=>faults(),sensor:()=>sensor(),ledger:()=>registry(),library:()=>catalog(),trace:()=>trace()};
  $('#content').innerHTML=route[tab]();
  canvasReady();
  if(typeof paintCharts==='function')paintCharts();
  const current=(tab==='ledger'?$('#requirements .chosen'):null);
  if(current&&current.parentNode.closest('.scroll')){
    const root=current.parentNode.closest('.scroll');
    if(current.offsetTop>root.clientHeight-90)root.scrollTop=current.offsetTop-125;
  }
}
function runUI(a,x){
  if(a==='zoom'){adjust?.(x);return}
  if(!['el','moment','step','stamp','backTime','zoom','view'].includes(a))motion=null;
  if(a==='go')tab=x;
  else if(a==='checkPage'){checkPage=x;tab='review'}
  else if(a==='pickFunction'){focusFn=x;checkPage='functions';tab='review'}
  else if(a==='profile'){reserveKey=x;edgeNo=-1;tab='reserve'}
  else if(a==='edge'){edgeNo=+x;tab='reserve'}
  else if(a==='experimentTime'){freezeProbe(x)}
  else if(a==='moment')openTime(x);
  else if(a==='step'&&motion){const idx=motion.times.indexOf(motion.frame.ms)+Number(x);if(motion.times[idx]!=null)freezeAt(motion.times[idx])}
  else if(a==='stamp'&&motion)freezeAt(+x);
  else if(a==='powerMode'){powerMode=x;tab='power'}
  else if(a==='powerTime')contactAt(+x);
  else if(a==='boundTime')showBound(+x);
  else if(a==='peakPower'){powerCell=null}
  else if(a==='failedPower'){powerCell={...d.transfers.switching.issues[0],variant:v}}
  else if(a==='powerCorner'){powerCell={...powerData.cur,variant:v,corner:+x}}
  else if(a==='backTime'&&motion){if(motion.origin==='reserve')tab='reserve';else if(motion.origin==='power')tab='power';else{shot=motion.origin==='transfer'?null:+motion.origin;tab='transfer'}motion=null}
  else if(a==='steady'){element='';tab='circuit'}
  else if(a==='func'){logicOut=x;tab='logic'}
  else if(a==='compView')compView=x;
  else if(a==='histL')histL=+x;
  else if(a==='histR')histR=+x;
  else if(a==='variant'){useVariant(x);delete zoomState.tree}
  else if(a==='jump'){useVariant(x);tab='search'}
  else if(a==='diagram'){useVariant(x);tab='circuit'}
  else if(a==='view')view=x;
  else if(a==='row'){row=+x;pos=+x}
  else if(a==='rowDiagram'){row=+x;view='line';tab='circuit';element=''}
  else if(a==='el'){element=x;if(tab!=='circuit'){tab='circuit';view='line'}}
  else if(a==='filter')filter=x;
  else if(a==='left')left=x;
  else if(a==='right')right=x;
  else if(a==='req'){req=x;tab='ledger'}
  else if(a==='detail'){const rule=D.history[req]?.check||{};if(x==='time'&&rule.kind==='pulse'){tableMode='timer';timerOut=rule.output;param=''}
    if(x==='reserve'){reserveKey=rule.skew_us+':'+rule.tolerance_us;edgeNo=-1}
    if(x==='sensor')band=rule.signal;if(x==='faults'){faultMode='all';fault=0}tab=x}
  else if(a==='book'){book=x;tab='library'}
  else if(a==='show'){show=x;heat=[0,0]}
  else if(a==='mode')mode=x;
  else if(a==='transView')shot=x==='start'?(d.waves.issues.find(i=>i.case!=null)?.case??d.waves.warnings[0]?.case??row):null;
  else if(a==='startPoint')heat=[+x,heat[1]];
  else if(a==='endPoint')heat=[heat[0],+x];
  else if(a==='pairA'){pair=[+x,pair[1]];if(pair[0]===pair[1])pair[1]=(pair[1]+1)%F.rows.length}
  else if(a==='pairB'){pair=[pair[0],+x];if(pair[0]===pair[1])pair[0]=(pair[0]+1)%F.rows.length}
  else if(a==='timer'){timerOut=x;param=''}
  else if(a==='timerPick')param=x;
  else if(a==='band'){band=x;focus=''}
  else if(a==='senseView')senseView=x;
  else if(a==='senseStart')senseStart=x;
  else if(a==='fault')fault=+x;
  else if(a==='faultMode'){faultMode=x;fault=-1}
  else if(a==='pair'){pair=x.split(',').map(Number);shot=null;tab='transfer'}
  else if(a==='corner'){corner=+x;pair=null}
  else if(a==='shot'){shot=+x;tab='transfer'}
  else if(a==='tableMode')tableMode=x;
  else if(a==='dcKey')dcKey=x;
  else if(a==='focus')focus=x;
  else if(a==='caseRow'){row=+x;tab='power'}
  else return;
  display()
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-do]');if(el)runUI(el.dataset.do,el.dataset.key)
});
document.addEventListener('change',e=>{const el=e.target.closest('[data-set]');if(el)runUI(el.dataset.set,el.value)});
document.addEventListener('keydown',e=>{
  if(['Enter',' '].includes(e.key)&&e.target.matches('tr[data-do],g[data-do]')){
    e.preventDefault();runUI(e.target.dataset.do,e.target.dataset.key)
  }
});
let resized;
window.addEventListener('resize',()=>{clearTimeout(resized);resized=setTimeout(()=>{zoomState={};display()},120)});
useVariant(v);
tab=D.draft||!D.current||!D.selected?'overview':'circuit';
if(location.hash&&Object.hasOwn(areaNames,location.hash.slice(1)))tab=location.hash.slice(1);
display();

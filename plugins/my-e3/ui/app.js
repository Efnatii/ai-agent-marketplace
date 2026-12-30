function display(){
  resetTip();
  const actionable=!!net;
  const byText=new Map();
  for(const item of D.stale){
    const a=byText.get(item.text)||[];
    if(item.area&&!a.includes(item.area))a.push(item.area);
    byText.set(item.text,a)
  }
  const alerts=[...byText].map(([text,parts])=>(parts.length?parts.slice(0,4).join(' · ')+(parts.length>4?' …':'')+' — ':'')+text);
  const notice=D.current?'':alerts.join(' · ');
  const avail=Object.keys(areaNames).filter(k=>!(k==='sensor'&&!D.sensors.length)&&(!D.draft||Atlas.has(k)||['apparatus','symbols','overview','ledger','logic','library','trace','comparison','coverage'].includes(k)));
  if(net && F.rows.length)avail.splice(avail.indexOf('circuit')+1,0,'states');
  if(!actionable&&!Atlas.has(tab)&&!['apparatus','symbols','overview','review','logic','ledger','library','trace','search','sensor','comparison','outcomes','trade','replacement','reasons','coverage','impact'].includes(tab))tab=C.length?'search':'overview';
  if(!avail.includes(tab))tab='overview';
  Studio.paint(avail,notice);
}
function runUI(a,x){
  if(playing&&a!=='zoom'){pauseReplay();const ctl=$('[data-cmd="play"]');if(ctl)ctl.textContent='▶ По событиям'}
  if(Studio.before(a,x))return;
  if(!['el','moment','step','stamp','backTime','zoom','view'].includes(a))motion=null;
  if(['variant','el','rowDiagram','moment','caseRow','powerTime','diagram','experimentTime','boundTime'].includes(a)&&tab!=='circuit')restSigns=false;
  if(!['el','operate','zoom'].includes(a))Devices.stopTest();
  if(a.startsWith('at'))Atlas.action(a,x);
  else if(a==='go')tab=x;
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
  else if(a==='backTime'&&motion){Engineering.resumeAt(motion.origin,motion.frame.ms);if(motion.origin==='scope'||motion.origin==='pulse')tab=motion.origin;else if(motion.origin==='reserve')tab='reserve';else if(motion.origin==='power')tab='power';else{shot=motion.origin==='transfer'?null:+motion.origin;tab='transfer'}motion=null}
  else if(a==='steady'){element='';tab='circuit'}
  else if(a==='func'){logicOut=x;tab='logic'}
  else if(a==='compView')compView=x;
  else if(a==='histL')histL=+x;
  else if(a==='histR')histR=+x;
  else if(a==='variant')useVariant(x);
  else if(a==='jump'){useVariant(x);tab='search'}
  else if(a==='diagram'){useVariant(x);tab='circuit'}
  else if(a==='view')view=x;
  else if(a==='row'){row=+x;pos=+x}
  else if(a==='outputGroup')CanvasViews.selectOutput(x);
  else if(a==='rowDiagram'){row=+x;view='line';tab='circuit';element=''}
  else if(a==='el'){element=x;if(tab!=='circuit'){tab='circuit';view='line'}}
  else if(a==='filter')filter=x;
  else if(a==='left')left=x;
  else if(a==='right')right=x;
  else if(a==='req'){req=x;tab='ledger'}
  else if(a==='detail'){const rule=D.history[req]?.check||{};if(x==='time'&&rule.kind==='pulse'){tableMode='timer';timerOut=rule.output;param=''}
    if(x==='reserve'){reserveKey=rule.skew_us+':'+rule.tolerance_us;edgeNo=-1}
    if(x==='sensor')band=rule.signal;if(x==='faults'){faultMode='all';fault=0}tab=x}
  else if(['symMode','symFamily','instrument','symbol'].includes(a))Devices.choose(a,x);
  else if(a==='operate'){if(!Devices.operate(x))return}
  else if(a==='deviceUnit')Engineering.focusUnit(x);
  else if(a==='book'){book=x;tab='library'}
  else if(a==='show'){show=x;heat=[0,-1]}
  else if(a==='mode')mode=x;
  else if(a==='transView')shot=x==='start'?(d.waves.issues.find(i=>i.case!=null)?.case??d.waves.warnings[0]?.case??row):null;
  else if(a==='startPoint')heat=[+x,heat[1]];
  else if(a==='endPoint')heat=[heat[0],+x];
  else if(a==='pairA'){powerCell=null;pair=[+x,pair[1]];if(pair[0]===pair[1])pair[1]=(pair[1]+1)%F.rows.length}
  else if(a==='pairB'){powerCell=null;pair=[pair[0],+x];if(pair[0]===pair[1])pair[0]=(pair[0]+1)%F.rows.length}
  else if(a==='timer'){timerOut=x;param=''}
  else if(a==='timerPick')param=x;
  else if(a==='band'){band=x;focus=''}
  else if(a==='senseView')senseView=x;
  else if(a==='senseStart')senseStart=x;
  else if(a==='fault')fault=+x;
  else if(a==='faultMode'){faultMode=x;fault=-1}
  else if(a==='pair'){powerCell=null;corner=0;pair=x.split(',').map(Number);shot=null;tab='transfer'}
  else if(a==='corner'){powerCell=null;corner=+x;pair=null}
  else if(a==='shot'){shot=+x;tab='transfer'}
  else if(a==='tableMode')tableMode=x;
  else if(a==='dcKey')dcKey=x;
  else if(a==='focus')focus=x;
  else if(a==='caseRow'){row=+x;powerMode='steady';tab='power'}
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
window.addEventListener('resize',()=>{clearTimeout(resized);resized=setTimeout(Studio.resize,75)});
useVariant(v);
tab=D.draft||!D.current||!D.selected?'overview':'circuit';
if(location.hash&&Studio.hasTab(location.hash.slice(1)))tab=location.hash.slice(1);
display();

/* Only presentation state lives here. The immutable build supplies all values. */
const draftIcon={
 placement:'M3 3h18v18H3zM6 7h12M6 12h12M6 17h12M7 5v4m5-4v4m3 1v4m-5 1v4m6-4v4',
 prevEvent:'M6 5v14m12-13-9 6 9 6z',
 nextEvent:'M18 5v14M6 6l9 6-9 6z',
 terminal:'M4 5h16v14H4zM4 12h16M12 5v14M7 8h2m6 0h2M7 16h2m6 0h2',
 position:'M3 16h4l9-7m1 7h4M7 4h10M12 4v4',
 grid:'M3 4h18v16H3zM9 4v16m6 0V4M3 12h18',
 theme:'M12 3a9 9 0 1 1-.001 0M12 3v18M15 5v14M18 7v10',
 fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6m5-7h8v8H8z',
 help:'M12 3a9 9 0 1 1-.01 0M9 9a3 3 0 1 1 4 3c-1 .5-1 1.5-1 2M12 17h.01',
 dock:'M3 5h18v14H3zM15 5v14',
 control:'M2 15h5l8-7m1 7h6M4 15v5h14v-5M10 18h4v4h-4z',
 flow:'M2 5h7v5H2zM2 14h7v5H2zM15 9h7v6h-7zM9 7.5h3v9H9m3-4.5h3',
 branch:'M3 9h5v6H3zM16 3h5v5h-5zM16 16h5v5h-5zM8 12h4V5.5h4m-4 6.5v6.5h4',
 state:'M3 4h18v16H3zM3 9h18m0 5H3M9 4v16m6-16v16',
 study:'M4 3v18M4 7h6l3-3h7M4 12h16M4 17h6l3 3h7',
 schedule:'M3 5v14m18 0V5M4 12h16m-12-4-4 4 4 4m8 0 4-4-4-4',
 memory:'M3 17h3V7h3v10h4V7h7M17 4l3 3-3 3',
 catalogue:'M6 4h12v17H3V4h3m2-2h6v4H8zM6 11l1 1 2-3m2 2h4m-9 5 1 1 2-3m2 2h4',
 progress:'M3 4h18v16H3zM3 10h18M10 4v16M14 15l1.5 1.5 3-4',
 findings:'M5 3h12v7M5 3v18h7M8 8h6m-6 4h3m2 3.5a3.5 3.5 0 1 0 7 0 3.5 3.5 0 1 0-7 0M19 18l3 3',
 availability:'M12 2v10M7 5a9 9 0 1 0 10 0',
 joins:'M2 7h18l-4-4m6 14H4l4 4M6 11v2m6-2v2m6-2v2'
};
function toolIcon(key){
 return '<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linejoin="round" stroke-linecap="round"><path d="'+draftIcon[key]+'"/></svg>'
}
function viewIcon(key){
 return Object.hasOwn(draftIcon,key)?toolIcon(key):nativeTabs.has(key)?ic(nativeTabs.get(key)):key in titles?ic(titles[key]):edgeIcon
}
function buildInfo(){
 const rules=M.view_rules||{}, chosen=$('pickTrial')?.selectedOptions[0]?.textContent||M.variant||'Основной';
 const h=format({'Проект':M.name,'Редакция':M.revision,'Сборка':M.build??'Черновик','Вариант':chosen,'Дата':M.at,
    'Состояние':M.draft?'Черновик':M.current?'Текущая редакция':'Архив','Плагин MY E3':M.viewer_version,'Отпечаток результата':M.identity,'Вычислитель':M.engine});
 const brief=M.summary?.release?.scope?note(M.summary.release.scope,true):'';
 const details=(value,title)=>value&&Object.keys(value).length?raw(value,title):'';
 side('Сведения о сборке',h+brief+details(rules,'Правила просмотра')+details(M.processing?.[M.variant],'Пересчёт')+
   details(M.summary,'Результаты расчёта')+details(M.drift,'Изменения зависимостей'))
}
function viewLegend(items=[]){
 const leg=$('legend');
 leg.hidden=!items.length;
 leg.innerHTML=items.map(([cls,label])=>'<span><i class="'+cls+'"></i>'+esc(label)+'</span>').join('');
 leg.title=$('status').textContent;
}
function scrollTools(node){
 node.addEventListener('wheel',e=>{
   if(e.ctrlKey||e.metaKey||Math.abs(e.deltaX)>=Math.abs(e.deltaY)||node.scrollWidth<=node.clientWidth)return;
   e.preventDefault();node.scrollLeft+=e.deltaY*(e.deltaMode===1?16:1)
 },{passive:false});
 node.addEventListener('keydown',e=>{
  if(!['ArrowRight','ArrowLeft','Home','End'].includes(e.key)||!e.target.matches('button'))return;
  const controls=$s('button:not([disabled])',node).filter(el=>!el.hidden);
  const i=controls.indexOf(e.target);
  const next=e.key==='Home'?0:e.key==='End'?controls.length-1:i+(e.key==='ArrowRight'?1:-1);
  if(controls[next]){e.preventDefault();controls[next].focus({preventScroll:true});controls[next].scrollIntoView({block:'nearest',inline:'nearest'})}
 });
}
function toolbarPosition(){
 const b=$('bar');
 const focus=b.querySelector('button.on');
 if(focus&&(focus.offsetLeft<b.scrollLeft||focus.offsetLeft+focus.offsetWidth>b.scrollLeft+b.clientWidth))
   focus.scrollIntoView({inline:'nearest',block:'nearest'});
}
function draftingSetup(){
 for(const k of ['grid','theme','help','dock'])$(k).innerHTML=toolIcon(k);
 for(const k of ['theme','grid']){
   const cl=k==='theme'?'dark':'gridOff';
   // Keep preferences in this browser tab even when the active variant changes.
   try{if(sessionStorage.getItem('my-e3.'+cl)==='yes')document.documentElement.classList.add(cl)}catch{}
   const sync=()=>$(k).setAttribute('aria-pressed',String(document.documentElement.classList.contains(cl)===(k==='theme')));
   sync();
   $(k).onclick=()=>{
     const on=document.documentElement.classList.toggle(cl);
     try{sessionStorage.setItem('my-e3.'+cl,on?'yes':'no')}catch{}
     sync()
   }
 }
 $('proj').onclick=buildInfo;
 $('dock').onclick=()=>{
  if(!$('detail').hidden)return hide();
  if(tab==='control'&&D.logic?.[opts.signal])return showFunction(opts.signal);
  if(tab==='flow'&&D.logic?.[chosen])return showFunction(chosen);
  return buildInfo()
 };
 const observeDock=()=>{
  const open=!$('detail').hidden,button=$('dock');
  button.setAttribute('aria-expanded',String(open));
  button.title=open?'Закрыть свойства':'Свойства'
 };
 new MutationObserver(observeDock).observe($('detail'),{attributes:true,attributeFilter:['hidden']});
 const s=$('status');
 new MutationObserver(()=>{s.title=s.textContent;$('legend').title=s.textContent}).observe(s,{childList:true});
 scrollTools($('nav'));scrollTools($('bar'));
 const menu=$('pickTrial');
 if(menu){menu.classList.toggle('base',menu.value==='BASE');menu.title=menu.selectedOptions[0]?.textContent+' · '+menu.title}
 new ResizeObserver(()=>{
   if(!cam||!$('canvas'))return;
   const {width,height}=$('canvas').getBoundingClientRect();
   if(!cam.adjusted||!cam.viewW||!cam.viewH)return fit();
   cam.x+=(width-cam.viewW)*.5;cam.y+=(height-cam.viewH)*.5;
   updateCam()
 }).observe($('work'));
 new ResizeObserver(()=>{revealView();toolbarPosition()}).observe($('nav'));
}
function revealView(){
 const n=$('nav'),on=n.querySelector('button.on');
 if(!on)return;
 const delta=on.offsetLeft-n.scrollLeft;
 if(delta<0)n.scrollLeft=on.offsetLeft;
 else if(delta+on.offsetWidth>n.clientWidth)n.scrollLeft=on.offsetLeft+on.offsetWidth-n.clientWidth
}

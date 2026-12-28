'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const D=JSON.parse($('#evidence').textContent), S=D.summary,R=D.results, C=S.candidates, F=R.formal||{rows:[],checks:[]};
const H=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const fmt=(x,p=3)=>x==null?'—':(typeof x==='number'?x.toLocaleString('ru-RU',{maximumFractionDigits:p}):H(x));
const span=v=>v==null?'—':v[0]===v[1]?fmt(v[0]):fmt(v[0])+'…'+fmt(v[1]);
const short=id=>{const i=C.findIndex(q=>q.id===id);return !id?'—':i<0?id:('В'+String(i+1).padStart(2,'0'))};
const names={skipped:'Пропущен',passed:'Условия выполнены',open:'Нужна проверка',rejected:'Отклонён',failed:'Нарушение',unknown:'Не завершено',no_solution_in_search:'Вариант не найден',inconsistent:'Противоречие',running:'В работе',queued:'В очереди'};
const tint=s=>s==='passed'?'good':['failed','inconsistent','rejected'].includes(s)?'danger':'warn';
const badge=(x,k='')=>`<span class="badge ${k}">${H(x)}</span>`;
const verdict=x=>badge(names[x]||x,tint(x));
const label=x=>`<div class="label">${H(x)}</div>`;
const button=(a,id,caption,cl='',tip='')=>`<button type="button" class="${cl}" data-do="${a}" data-key="${H(id)}" title="${H(tip)}">${H(caption)}</button>`;
const tabs=(a,choices,selected)=>`<div class="switch">${Object.entries(choices).map(([k,v])=>button(a,k,v,k===selected?'active':'')).join('')}</div>`;
const choice=(a,options,selected,aria)=>`<select class="compact-select" aria-label="${H(aria)}" data-set="${a}">${options.map(([k,v])=>`<option value="${H(k)}" ${k==selected?'selected':''}>${H(v)}</option>`).join('')}</select>`;
const kv=(a,b)=>`<div class="keyline"><span>${H(a)}</span><b>${H(b??'—')}</b></div>`;
const stat=(k,n,cl='')=>`<div class="stat"><small>${H(k)}</small><b class="${cl}">${H(n)}</b></div>`;
const grid=(...xs)=>`<div class="grid">${xs.join('')}</div>`;
const pad=(x,attr='')=>`<section class="pad ${attr}">${x}</section>`;
const strip=x=>`<div class="between strip">${x}</div>`;
const card=x=>`<section class="card">${x}</section>`;
const cols=(...xs)=>`<div class="col">${xs.join('')}</div>`;
const split=(left,right,wide=false)=>`<div class="split ${wide?'wide':''}">${left}${cols(right)}</div>`;
const flag=(x,cls='warn')=>`<div class="flag ${cls}">${H(x)}</div>`;
const klegend=(...pairs)=>`<div class="legend">${pairs.map(([c,t])=>`<span><i style="background:${c}"></i>${H(t)}</span>`).join('')}</div>`;
const table=(heads,body,cls='')=>`<div class="scroll"><table class="${cls}"><thead><tr>${heads.map(k=>`<th>${H(k)}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`;
const tr=(cells,act='',id='',chosen=false)=>`<tr ${act?`tabindex="0" data-do="${act}" data-key="${H(id)}"`:''} class="${chosen?'chosen':''}">${cells.map(x=>`<td>${x??'—'}</td>`).join('')}</tr>`;
const title=(h,sub,other='')=>{$('#bar').innerHTML=`<div><h1>${H(h)}</h1>${sub?`<p>${H(sub)}</p>`:''}</div><div class="items">${other}</div>`};
const modeNames={normal:'Пуск',gap:'Пауза',stop:'STOP',tie:'Совпадение',transfer:'Переключение'};
const objective={housings:'Реле',width:'Ширина',coil_ma:'Катушки',price:'Стоимость',warnings:'Предупреждения',contacts:'Группы'};
const why={supply_overlap:'Нарушение питания при смещении входов',switch_overload:'Ток при переключении',switch_skew:'Питание при разбросе времени',unit_guard:'Проверка защиты на стенде',unit_terminal:'Вывод локального модуля',separation:'Недостаточно времени между контактами',separation_drift:'Расхождение расчёта и опыта',invalid_tolerance:'Разброс допускает нулевую задержку',same_cause:'Причина осталась',two_failures:'Две попытки без улучшения',transient:'Ложный импульс',overlap:'Совпадение выходов',no_power:'Потеря питания',timing_drift:'Время вне расчёта',not_equivalent:'Схема изменила логику',missing_trigger:'Нет команды на привод',sag:'Просадка',overload:'Ток выше предела',coil_voltage:'Напряжение катушки',deadline:'Позднее включение',no_equipment:'Нет подходящего исполнения',infeasible:'Не хватает ресурсов',criterion:'Не выполнено требование',weld:'Ложное включение при залипании',no_pole:'Нет доступной группы',separation_limit:'Не хватает независимых механизмов',transition_budget:'Исчерпан бюджет переходов',delay_corners_limited:'Проверена часть разбросов',indication:'Импульс индикации',extra_pass:'Дополнительный поиск',contact_current:'Ток контакта вне диапазона',not_exercised:'Нет включений',wave_drift:'Расхождение моментов событий'};
const methods={direct:'Исходная логика',priority:'Основные цели',factor:'Общее условие',guard:'Защитная группа',duplicate:'Две группы',expand:'Раскрытие скобок',separate:'Раздельные реле',feedback:'Повторное условие',balance:'Подбор задержек',cascade:'Общее питание',substitute:'Повтор логики',synchronize:'Фронты',quiet:'Индикация',opposite:'Второе положение',...objective};
const textMethod=q=>q.branches.map(k=>methods[k]||k).join(' · ');
const cause=q=>[why[q.reason]||q.reason,q.output||q.ref||q.key||q.drive||'',q.case!=null?'№'+q.case:''].filter(Boolean).join(' · ');
const role={alarm:'Индикация',control:'Управление',interlock:'Блокировка'};
const symbol=x=>String(x).replace(/^K\./,'').replace(/^Y\./,'').replace(/\.(position|current|resume|end|grant)$/,(a,b)=>'.'+({position:'поз.',current:'ток',resume:'повт.',end:'конец',grant:'допуск'})[b]);
const areaNames={overview:'Обзор',review:'Проверки',ledger:'Требования',logic:'Логика',circuit:'Схема',search:'Дерево',comparison:'Сравнение',time:'Время',reserve:'Запас',transfer:'Переходы',power:'Электрика',faults:'Отказы',sensor:'Пороги',library:'Оборудование',trace:'Сборка'};
let v=D.selected||C[0]?.id,q=null,pack=null,d={},net=null,proof={},tab='circuit',view='line',row=0,element='',zoomState={},filter='all',lastV='',show='normal',mode='normal',timerOut=D.timers[0],param='',req='',book='',left='',right='',band=D.sensors[0],shot=null,heat=[0,0],pos=0,focus='',fault=0,faultMode='all',pair=null,corner=0,tableMode='matrix',dcKey='feed';
function useVariant(id){
  motion=null;
  q=C.find(t=>t.id===id)||null;v=q?.id||'';pack=R[q?.pack];net=q?.stages?pack?.net||null:null;proof=R[q?.proof]||(!q?D.proof:{});
  d=Object.fromEntries(Object.entries(q?.stages||{}).map(([k,x])=>[k,R[x]]));
  if(lastV!==v){
    const primary=D.order.find(k=>k==='RUN')||D.order.find(k=>D.functions[k].role==='control')||D.order[0];
    const score=z=>Number(z.expected[primary])*50+Object.entries(z.expected).reduce((s,[k,on])=>s+(on?(k==='WARN'?-2:1):0),0);
    row=F.rows.reduce((i,t,j)=>score(t)>score(F.rows[i])?j:i,0);
    element='';dgReset();lastV=v;fault=0;corner=0;pair=null;heat=[0,0];dcKey='feed';pos=0;shot=null;clearReserve();
  }
}
function dgReset(){delete zoomState.line;delete zoomState.rack}
function resetTip(){const t=$('#tip');t.hidden=true;t.textContent=''}
function tooltip(e,text){
  const t=$('#tip');t.textContent=text;t.hidden=false;
  t.style.left=Math.min(e.clientX+15,innerWidth-t.offsetWidth-8)+'px';t.style.top=Math.min(e.clientY+15,innerHeight-t.offsetHeight-8)+'px';
}
function plot(w,h,content,id){
  return `<div class="canvas" id="plot" data-id="${id}" data-w="${w}" data-h="${h}"><svg xmlns="http://www.w3.org/2000/svg" aria-label="${H(areaNames[tab])}"><g id="plane">${content}</g></svg><div class="zoom">${button('zoom','out','−','','Отдалить')}${button('zoom','fit','Вписать')}${button('zoom','in','+','','Приблизить')}</div></div>`
}
let adjust=null;
function canvasReady(){
  const div=$('#plot');if(!div){adjust=null;return}
  const id=div.dataset.id,w=+div.dataset.w,h=+div.dataset.h,el=$('#plane');
  if(!el||!div.clientWidth)return;
  const fit=()=>{let s=Math.min((div.clientWidth-24)/w,(div.clientHeight-24)/h,1.55);return {s,x:(div.clientWidth-s*w)/2,y:(div.clientHeight-s*h)/2}};
  function nearby(){
    const a=el.querySelector('[data-do="jump"][data-key="'+v+'"]');
    if(!a)return fit();
    const box=a.getBBox(),s=Math.min(1.15,Math.max(.87,div.clientWidth/1080));
    const x=Math.min(30,Math.max(div.clientWidth-w*s-18,div.clientWidth*.68-s*(box.x+box.width/2)));
    const y=Math.min(24,Math.max(div.clientHeight-h*s-12,div.clientHeight*.41-s*(box.y+box.height/2)));
    return {x,y,s}
  }
  let state=zoomState[id]||(id==='tree'?nearby():fit()),drag=null,moved=false;
  const apply=()=>{el.setAttribute('transform',`translate(${state.x} ${state.y}) scale(${state.s})`);zoomState[id]=state};
  adjust=(cmd,px=div.clientWidth/2,py=div.clientHeight/2)=>{
    if(cmd==='fit')state=fit();
    else if(cmd==='here')state=nearby();
    else{
      const t=Math.min(6,Math.max(.02,state.s*(cmd==='in'?1.25:.8))),f=t/state.s;
      state={s:t,x:px-(px-state.x)*f,y:py-(py-state.y)*f}
    }apply()
  };apply();
  div.addEventListener('wheel',e=>{e.preventDefault();let r=div.getBoundingClientRect();adjust(e.deltaY<0?'in':'out',e.clientX-r.left,e.clientY-r.top)},{passive:false});
  div.onpointerdown=e=>{if(e.target.closest('button'))return;moved=false;drag={x:e.clientX,y:e.clientY,state:{...state}}};
  div.onpointermove=e=>{if(!drag)return;let dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!moved&&Math.hypot(dx,dy)>4){moved=true;div.setPointerCapture(e.pointerId);div.classList.add('drag')}
    if(moved){state.x=drag.state.x+dx;state.y=drag.state.y+dy;apply()}};
  div.onpointerup=div.onpointercancel=()=>{drag=null;div.classList.remove('drag')};
  div.addEventListener('click',e=>{if(moved){e.stopPropagation();moved=false}},true);
}
const line=(x,y,X,Y,stroke='#415c65',weight=1.8,extra='')=>`<path d="M${x} ${y}L${X} ${Y}" stroke="${stroke}" stroke-width="${weight}" fill="none" ${extra}/>`;
const dot=(x,y,r=3,c='#264c57')=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`;
const rect=(x,y,w,h,r=5,c='white',stroke='#d0dfe1',cl='')=>`<rect class="${cl}" x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}" stroke="${stroke}"/>`;
const txt=(x,y,s,sz=13,color='#1a3642',align='middle',weight=500,mono=false)=>`<text x="${x}" y="${y}" style="font-size:${sz}px;fill:${color};font-weight:${weight}" text-anchor="${align}" class="${mono?'mono':''}">${H(s)}</text>`;
const crop=(s,n=22)=>String(s).length>n?String(s).slice(0,n-1)+'…':s;
const clickable=(a,id,body,text)=>`<g tabindex="0" data-do="${a}" data-key="${H(id)}"><title>${H(text||id)}</title>${body}</g>`;
const live='#007f6b',wire='#516f7a',muted='#667e88',dark='#163741',danger='#b52a3b';

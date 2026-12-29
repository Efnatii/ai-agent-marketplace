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
const modeNames={normal:'Пуск',gap:'Пауза',stop:'STOP',tie:'Совпадение',transfer:'Переключение'};
const objective={housings:'Реле',width:'Ширина',coil_ma:'Катушки',price:'Стоимость',warnings:'Предупреждения',contacts:'Группы'};
const why={equipment_domain:'Ни один из разрешённых аппаратов не соответствует условиям',supply_overlap:'Нарушение питания при смещении входов',switch_overload:'Ток при переключении',switch_skew:'Питание при разбросе времени',unit_guard:'Проверка защиты на стенде',unit_terminal:'Вывод локального модуля',separation:'Недостаточно времени между контактами',separation_drift:'Расхождение расчёта и опыта',invalid_tolerance:'Разброс допускает нулевую задержку',same_cause:'Причина осталась',two_failures:'Две попытки без улучшения',transient:'Ложный импульс',overlap:'Совпадение выходов',no_power:'Потеря питания',timing_drift:'Время вне расчёта',not_equivalent:'Схема изменила логику',missing_trigger:'Нет команды на привод',sag:'Просадка',overload:'Ток выше предела',coil_voltage:'Напряжение катушки',deadline:'Позднее включение',no_equipment:'Нет подходящего исполнения',infeasible:'Не хватает ресурсов',criterion:'Не выполнено требование',weld:'Ложное включение при залипании',no_pole:'Нет доступной группы',separation_limit:'Не хватает независимых механизмов',transition_budget:'Исчерпан бюджет переходов',delay_corners_limited:'Проверена часть разбросов',indication:'Импульс индикации',extra_pass:'Дополнительный поиск',contact_current:'Ток контакта вне диапазона',not_exercised:'Нет включений',wave_drift:'Расхождение моментов событий'};
const methods={direct:'Исходная логика',priority:'Основные цели',factor:'Общее условие',guard:'Защитная группа',duplicate:'Две группы',expand:'Раскрытие скобок',separate:'Раздельные реле',feedback:'Повторное условие',balance:'Подбор задержек',cascade:'Общее питание',substitute:'Повтор логики',synchronize:'Фронты',quiet:'Индикация',opposite:'Второе положение',...objective};
const textMethod=q=>q.branches.map(k=>methods[k]||k).join(' · ');
const cause=q=>[why[q.reason]||q.reason,q.output||q.ref||q.key||q.drive||'',q.case!=null?'№'+q.case:''].filter(Boolean).join(' · ');
const role={alarm:'Индикация',control:'Управление',interlock:'Блокировка'};
const symbol=x=>String(x).replace(/^K\./,'').replace(/^Y\./,'').replace(/\.(position|current|resume|end|grant)$/,(a,b)=>'.'+({position:'поз.',current:'ток',resume:'повт.',end:'конец',grant:'допуск'})[b]);
const areaNames={overview:'Обзор',review:'Испытания',ledger:'Требования',logic:'Логика',circuit:'Схема',search:'Дерево',comparison:'Сравнение',time:'Матрица времени',reserve:'Запас',transfer:'Переходы',power:'Пики тока',faults:'Отказы',sensor:'Пороги',apparatus:'Оборудование',symbols:'УГО',library:'Исполнения реле',trace:'Сборка',
  terminals:'Выводы',contacts:'Группы реле',links:'Стыки',scope:'Осциллограммы',windows:'Интервалы',pulse:'Ток и напряжение',
  channels:'Карта режимов',margins:'Пределы',trade:'Подбор',replacement:'Различия реле',reasons:'Повторы',outcomes:'Отсев',coverage:'Покрытие',impact:'Влияние входов'};
let v=D.selected||C[0]?.id,q=null,pack=null,d={},net=null,proof={},tab='circuit',view='line',row=0,element='',filter='all',lastV='',show='normal',mode='normal',timerOut=D.timers[0],param='',req='',book='',left='',right='',band=D.sensors[0],shot=null,heat=[0,-1],pos=0,focus='',fault=0,faultMode='all',pair=null,corner=0,tableMode='matrix',dcKey='feed';
function useVariant(id){
  motion=null;
  q=C.find(t=>t.id===id)||null;v=q?.id||'';pack=R[q?.pack];net=q?.stages?pack?.net||null:null;proof=R[q?.proof]||(!q?D.proof:{});
  d=Object.fromEntries(Object.entries(q?.stages||{}).map(([k,x])=>[k,R[x]]));
  if(lastV!==v){
    const primary=D.order.find(k=>k==='RUN')||D.order.find(k=>D.functions[k].role==='control')||D.order[0];
    const score=z=>Number(z.expected[primary])*50+Object.entries(z.expected).reduce((s,[k,on])=>s+(on?(k==='WARN'?-2:1):0),0);
    row=F.rows.reduce((i,t,j)=>score(t)>score(F.rows[i])?j:i,0);
    element='';lastV=v;fault=0;corner=0;pair=null;heat=[0,-1];dcKey='feed';pos=0;shot=null;clearReserve();
  }
}
function resetTip(){const t=$('#tip');t.hidden=true;t.textContent=''}
function tooltip(e,text){
  const t=$('#tip');t.textContent=text;t.hidden=false;
  t.style.left=Math.min(e.clientX+15,innerWidth-t.offsetWidth-8)+'px';t.style.top=Math.min(e.clientY+15,innerHeight-t.offsetHeight-8)+'px';
}
function plot(w,h,content,id){
  return `<svg xmlns="http://www.w3.org/2000/svg" data-id="${id}" viewBox="0 0 ${w} ${h}"><g id="plane">${content}</g></svg>`
}
const line=(x,y,X,Y,stroke=wire,weight=1.35,extra='')=>`<path d="M${x} ${y}L${X} ${Y}" stroke="${stroke}" stroke-width="${weight}" fill="none" ${extra}/>`;
const dot=(x,y,r=3,c=wire)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`;
const rect=(x,y,w,h,r=0,c='var(--plate)',stroke='var(--line)',cl='')=>`<rect class="${cl}" x="${x}" y="${y}" width="${w}" height="${h}" rx="${Math.min(1,r)}" fill="${c}" stroke="${stroke}"/>`;
const txt=(x,y,s,sz=13,color=dark,align='middle',weight=500,mono=false)=>`<text x="${x}" y="${y}" style="font-size:${sz}px;fill:${color};font-weight:${weight}" text-anchor="${align}" class="${mono?'mono':''}">${H(s)}</text>`;
const crop=(s,n=22)=>String(s).length>n?String(s).slice(0,n-1)+'…':s;
const clickable=(a,id,body,text)=>`<g tabindex="0" data-do="${a}" data-key="${H(id)}"><title>${H(text||id)}</title>${body}</g>`;
const live='var(--current)',wire='var(--wire)',muted='var(--dim)',dark='var(--ink)',danger='var(--bad)';

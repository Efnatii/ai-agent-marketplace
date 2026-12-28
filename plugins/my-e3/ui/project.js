// The snapshot stays useful before a graph exists. Each panel names its own revision.
names.draft='До расчёта';
Object.assign(why,{sensor_range:'Нет устойчивых порогов',sensor_route:'Расхождение реакции на датчик',
  sensor_unused:'Нет реакции потребителей',sensor_missing_state:'Нет пары состояний для датчика',
  steady_mismatch:'Отличается установившееся состояние',wrong_final:'Неверное конечное состояние',
  transition_drift:'События расходятся',unknown:'Решатель не завершил поиск',size_limit:'Превышен предел поиска',
  pair_escape:'Событие вне окна',rail:'Питание',voltage:'Неверное напряжение'});
let logicOut='',compView='options',histL=0,histR=0;
const ctrl=D.control, changes=ctrl.delta||{}, changed=new Set(changes.affected||[]);
const changedProblems=area=>(ctrl.issues||[]).filter(x=>x.area===area);
const absent=()=>!q&&!D.build;
const pips=(label,links)=>links.length?`<div class="minihead">${H(label)}</div><div class="pills">${links.join('')}</div>`:'';
const atFunction=n=>button('func',n,n,'compact');
const atCondition=k=>button('req',k,k,'compact');
function reach(n){
 const out=D.functions[n],status=proof[out?.ref]?.state;
 if(changedProblems(n).length)return badge('Проверить связь','danger');
 if(status)return verdict(status);
 return badge(changed.has(n)?'Нужен пересчёт':'Нет результата','warn')
}
function overview(){
 const total=D.active.length,all=Object.entries(proof),hit=all.filter(([,x])=>x.state==='passed').length;
 const open=D.active.filter(id=>proof[id]?.state!=='passed');
 const candidates=C.filter(c=>c.state==='passed'&&!c.same_as).length;
 const errors=D.stale.filter(z=>!['no_build','unfinished'].includes(z.reason));
 const usable=D.current&&S.status==='passed';
 const banner=D.draft?'Расчёт не запускался':D.partial?'Идёт расчёт':!D.current?'Архивный результат':names[S.status];
 const viewNote=net?`Просматривается ${short(v)} · ${names[q.state]}`:D.draft?'Формулы и основания доступны до компиляции':'Выберите ветвь с назначенными контактами';
 title('Обзор проекта',viewNote,net?button('go','circuit','Открыть схему →','primary'):button('go','logic','Проверить логику →','primary'));
 let top=pad(`<div class="between">${label('Редакция '+D.revision+' · '+(D.build?'сборка '+D.build:'данные проекта'))}${badge(banner,usable?'good':'warn')}</div>
 <h2 style="font-size:23px;margin:8px 0">${H(D.name)}</h2>
 <div class="overview-flow">${[
 ['ledger','P0–P2',total,'условий'],['logic','P3',D.order.length,'функций'],
 ['search','Поиск',C.length,'ветвей'],['comparison','P4',candidates,'прошли']].map(([dest,k,x,j])=>`<button data-do="go" data-key="${dest}" ${!C.length&&['search','comparison'].includes(dest)?'disabled':''}><span>${H(k)}</span><strong>${fmt(x)}</strong><small>${H(j)}</small></button>`).join('')}</div>
 <div class="between"><span>${H(q?short(v)+' · критерии модели':'Критерии модели')}</span><b>${fmt(hit)} / ${fmt(total)}</b></div>
 <div class="line"><i style="width:${total?100*hit/total:0}%"></i></div>`);
 if(!D.draft)top+=scoreCard();
 let alerts='';
 for(const id of ctrl.pending)alerts+=`<p>${atCondition(id)} · Нужно решение владельца</p>`;
 for(const t of errors.slice(0,12))alerts+=`<p>${D.functions[t.area]?atFunction(t.area):badge(t.area,'warn')} ${H(t.text)}</p>`;
 if(errors.length>12)alerts+=`<small>Ещё ${errors.length-12}. Полная выборка во вкладке «Логика».</small>`;
 if(!D.draft&&open.length)alerts+=pips('Без подтверждения в этой ветви',open.slice(0,24).map(atCondition));
 if(q)for(const item of q.issues.slice(0,3))alerts+=`<p>${item.ref?atCondition(item.ref):item.output?atFunction(item.output):badge(short(v),'danger')} ${H(cause(item))}</p>`;
 if(q?.warnings)alerts+=`<div class="note">${fmt(q.warnings)} предупреждений. ${D.order.filter(n=>D.functions[n].role==='alarm').length?'Проверьте индикацию и совпадение выходов.':''} ${button('go','transfer','События →','link')}</div>`;
 if(!alerts)alerts=flag(D.draft?'Формулы готовы к сборке. Подтверждений ещё нет.':D.partial?'До завершения расчёта доступны отдельные ветви.':'Нет открытых критериев выбранной ветви.',usable?'good':'warn');
 top+=pad(`<h2>Что требует внимания</h2>${alerts}${S.incomplete?'<p class="sub">Область поиска проверена частично. Минимум среди всех возможных схем не установлен.</p>':''}`);
 const leader=C.find(x=>x.id===S.leader);
 const alt=C.filter(x=>x.state==='passed'&&!x.same_as&&x.metrics&&x!==leader).sort((a,b)=>a.warnings-b.warnings)[0];
 const marks=[leader,alt].filter(Boolean);
 if(marks.length)top+=card(strip(`<h2>${marks.length>1?'Выбор и альтернатива':'Выбранный вариант'}</h2>${button('go','comparison','Сравнить','compact')}`)+table(['Ветвь','Реле','Группы','мм','Замечания','Переходы'],marks.map(z=>tr([button('diagram',z.id,short(z.id)+(z===leader?' ✓':''),'link'),z.metrics.housings,z.metrics.contacts,fmt(z.metrics.width),fmt(z.warnings),fmt(z.summary.transfers)],'diagram',z.id,z.id===v)).join('')));
 let side=pad(`<h2>Основание расчёта</h2>${kv('Входы / выходы',D.inputs.length+' / '+D.order.length)}${kv('Состояния',F.rows.length||'—')}
 ${kv('Шина',D.supply?fmt(D.supply.mv/1000)+' В · '+fmt(D.supply.limit_ma)+' мА':'Не задана')}${kv('Лимит ширины',D.supply?fmt(Math.min(S.options.width_mm,D.supply.width_mm))+' мм':'—')}
 ${kv('Каталог',S.options.catalog.join(' · '))}<hr>${label('Приоритеты')}<p>${S.costs.map(k=>objective[k]).join(' → ')}</p>
 ${button('go','trace','Открыть расчётные условия','link')}`);
 if(D.pins.length)side+=pad(`<h2>Родительские проекты</h2>${D.parents.map(p=>`<div class="note">${H(p.name)} · ред. ${p.revision}<br>${badge(p.retained?'Сохранена прежняя':p.requires_review?'Проверить': 'Закреплена',p.requires_review?'warn':'good')} ${H(p.retained||'')}</div>`).join('')}`);
 if(ctrl.parent)side+=pad(`<h2>После редакции ${ctrl.parent}</h2><p>${H(D.note)}</p>${pips('Основания',(changes.requirements||[]).filter(k=>D.history[k]).map(atCondition))}${pips('Затрагивает', [...changed].map(atFunction))}${pips('Вне изменения логики', (changes.unchanged||[]).map(atFunction))}
 ${changes.settings?.length?kv('Параметры',changes.settings.join(' · ')):''}${button('go','logic','Смотреть зависимости','link')}`);
 side+=pad(`<h2>Граница результата</h2><p>Модель 24 В DC. Смена входов одновременная, кроме явно заданных испытаний на разброс. Производственная проверка в результат не входит.</p>
 ${net?flag('За пределами проверенных задержек возможны другие результаты.'):'Для этой ветви отсутствует проверенная реализация.'}`);
 return split(cols(top),side)
}
function logicMap(){
 title('Формальная логика и зависимости','Строка влияет на столбец. Выберите функцию для просмотра условий, контактов и результата.');
 const outs=D.order;
 if(!outs.length)return pad('Сейчас это библиотека без активных выходов. '+button('go','ledger','Проверить основания','link'));
 if(!outs.includes(logicOut))logicOut=outs.find(n=>changedProblems(n).length)||outs.find(n=>changed.has(n))||outs[0];
 const rows=outs.map(n=>{
   const rule=D.functions[n],formula=D.logic[n];
   return tr([button('func',n,n,'link'),`<b>${H(formula?.title||'Без формулы')}</b><br><code>${H(formula?.expr||'—')}</code>`,
             atCondition(rule.ref),reach(n)],'func',n,n===logicOut)
 }).join('');
 const cells=[...D.inputs,...outs].map(sig=>tr([H(sig),...outs.map(n=>{
    const direct=(ctrl.predecessors[n]||[]).includes(sig),coupled=(ctrl.successors[sig]||[]).includes(n),self=sig===n;
    if(!direct&&!coupled&&!self)return '<span style="color:#bdcbcc">·</span>';
    return button('func',n,self?'—':direct?'●':'○',n===logicOut?'compact active':changed.has(n)?'compact inkwarn':'compact',sig+' → '+n);
  })])).join('');
 const n=logicOut,c=D.functions[n],l=D.logic[n],issues=changedProblems(n);
 const input=ctrl.predecessors[n]||[],down=ctrl.successors[n]||[];
 let panel=pad(`<div class="between"><h2>${H(n)}</h2>${reach(n)}</div><p>${H(l?.title)}</p>
 ${label('Критерий · '+c.ref)}<div class="code">${H(c.expr)}</div>
 ${label('Предложенная логика')}<div class="code">${H(l?.expr||'Не задана')}</div>
 ${kv('Назначение',role[c.role])}${kv('Нагрузка',fmt(c.load_ma)+' мА')}
 ${pips('Входы',input.map(x=>outs.includes(x)?atFunction(x):badge(x,'blue')))}
 ${pips('Зависимые функции',down.map(atFunction))}
 ${pips('Основания P3', (l?.refs||[]).map(atCondition))}
 ${issues.map(x=>flag(x.text,'danger')).join('')}
 ${net?`<hr>${button('el','Y.'+n,'На схеме →','primary')}${pips('Собственные группы',net.contacts.filter(t=>t.owner===n).map(x=>button('el',x.id,x.id,'compact')))}`:''}`);
 panel+=pad(`<h2>Применимые условия</h2>${Object.entries(D.bindings).filter(([,a])=>a.includes(n)).map(([k])=>`<p>${atCondition(k)} · ${H(crop(D.history[k].text,82))}</p>`).join('')}`);
 const extra=ctrl.issues.length?pad(`<h2>Требуется проверка</h2>${ctrl.issues.map(x=>`<p>${badge(x.area,'warn')} ${H(x.text)}</p>`).join('')}`):'';
 return split(cols(card(table(['Выход','Формула P3','Условие','Проверка'],rows)),extra,card(strip('<h2>Матрица влияния</h2>')+table(['Источник',...outs],cells,'table-tight')+'<p class="strip">● Вход формулы　○ Связь через другие функции или критерий　— Сам выход</p>')),panel,true)
}

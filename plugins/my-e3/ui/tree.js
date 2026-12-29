function branchBody(c){
 const r=R[c.pack]||{},m=c.metrics,errors=c.issues;
 let base=`<div class="between">${badge(short(c.id),'blue')}${verdict(c.state)}</div><h2 style="margin-top:10px">${H(textMethod(c))}</h2>`+
 `<small class="mono">${H(c.id)}</small>`;
 if(c.parent)base+=`<p>Из ветви ${button('jump',c.parent,short(c.parent),'link')} · ${H(cause(c.trigger||{}))}</p>`;
 if(c.same_as)base+=`<p>Совпала с ${button('jump',c.same_as,short(c.same_as),'link')}. Использованы её испытания.</p>`;
 if(c.decision||c.origin)base+=attemptNote(c);
 if(m)base+=grid(stat('Реле',m.housings),stat('Ширина',fmt(m.width)+' мм'),stat('Контакты',m.contacts),stat('Функций',c.verified_functions==null?'—':c.verified_functions+' / '+D.order.length));
 if(c.summary)base+=kv('Переходы',fmt(c.summary.transfers)+' из '+fmt(c.summary.required))+kv('Сравнений DC',fmt(c.summary.dc));
 if(!r.ok)base+=flag(r.note||why[r.cause]||r.cause||'Нет физической реализации','danger');
 for(const err of c.state==='skipped'?[]:errors){
   let txt=cause(err),detail=err.detail?.example;
   if(err.transitions)txt+=' · '+err.transitions.map(e=>fmt(e[0])+' мс → '+e[1]).join(', ');
   if(err.actual!=null)txt+=' · '+fmt(err.actual)+' при пределе '+err.limit;
   if(detail)txt+=' · '+detail.item+' · №'+detail.row+' · '+detail.path.join(' → ');
   base+=flag(txt,'danger')
 }
 if(c.margin_us===0)base+=flag('Номинальные фронты допускают совпадение. Дополнительный запас не доказан.');
 if(c.unverified?.length)base+=flag('Открыты '+c.unverified.join(', '));
 let actions='';
 if(m&&c.stages){
   const reasons=new Set(c.issues.map(i=>i.reason));
   actions=`<div class="items">${button('go','circuit','Открыть схему','primary')}${button('go','comparison','Сравнить')}
    ${d.separation?.complete?button('go','reserve','Запас времени'):''}
    ${reasons.has('weld')?button('go','faults','Путь отказа'):''}
    ${reasons.has('transient')||c.warnings?button('go','transfer','Показать событие'):''}
    ${r.ok?button('go','power','Питание'):''}</div>`
 }
 base+=actions+`<hr>${label('Построение выходов')}${Object.entries(c.methods||{}).map(([out,parts])=>kv(out,parts.map(x=>methods[x]||x).join(' / '))).join('')}`;
 return pad(base)
}
function searchBasis(){
 const budget=kv('Проверено разных вариантов',S.unique||0)+kv('Лимит ветвей',S.options.budget)+kv('Вне бюджета',S.untried||0);
 const adjustments=S.coordination?.length?table(['Построение','Запас, мс','Подбор задержек · Z3'],S.coordination.map(x=>tr([H(methods[x.mode]||'Отдельные катушки'),fmt(x.margin_us/1000),({sat:'Найден кандидат',unsat:'Нет в проверенной области',not_applicable:'Симуляция',unknown:'Не определено'})[x.status]||'—'])).join('')):'';
 return pad(budget+adjustments)
}
function compareHistory(menu){
 const all=D.builds;
 if(!all.length)return pad('У этой редакции пока нет рассчитанных предшественников.');
 if(!all.some(x=>x.id===histR))histR=all.find(x=>x.id===D.build)?.id||all[0].id;
 if(!all.some(x=>x.id===histL))histL=all.find(x=>x.id<histR)?.id||all.find(x=>x.id!==histR)?.id||histR;
 const u=all.find(t=>t.id===histL),w=all.find(t=>t.id===histR);
 const choices=all.map(b=>[b.id,'Сборка '+b.id+' · ред. '+b.rev]);
 const head=(b,n)=>pad(`<div class="between">${choice(n,choices,b.id,'Сохранённая сборка')}${verdict(b.state)}</div>
 <p>${H(b.note)}</p>${kv('Цель',b.goals.map(k=>objective[k]).join(' → '))}${kv('Из кэша',b.reused+' / '+b.total)}
 ${kv('Критерии выполнены',b.coverage.passed)}${kv('Вариант',b.id_selected||'Не выбран')}<small>${H(b.at)}</small>`);
 const a=u.metrics,b=w.metrics;
 const stats=Object.entries(objective).map(([k,x])=>{
   const diff=a[k]==null||b[k]==null?null:b[k]-a[k];
   return tr([x+({width:', мм',coil_ma:', мА'}[k]||''),fmt(a[k]),fmt(b[k]),`<b class="${diff>0?'inkwarn':diff<0?'inkgood':''}">${diff>0?'+':''}${fmt(diff)}</b>`])
 }).join('');
 const ids=[...new Set([...Object.keys(u.formula),...Object.keys(w.formula)])],detail=(f,k)=>f[k]?`<code>${H(f[k].expr)}</code><br><small>${H(f[k].refs.join(' · '))}</small>`:'—';
 const logic=ids.map(k=>tr([H(k),detail(u.formula,k),detail(w.formula,k),JSON.stringify(u.formula[k])===JSON.stringify(w.formula[k])?badge('Без изменений'):badge('Изменено','warn')])).join('');
 return cols(`<div class="halves">${head(u,'histL')}${head(w,'histR')}</div>`,u.engine!==w.engine?flag('Расчётное ядро изменилось. Для строгого сравнения повторите расчёт обеих редакций одной версией.'):'',
 compareEvidence(u.progress,w.progress),
 card(table(['Показатель','Сборка '+u.id,'Сборка '+w.id,'Изменение'],stats)),card(strip('<h2>Формулы и основания</h2>')+table(['Функция','Редакция '+u.rev,'Редакция '+w.rev,'Статус'],logic)))
}
function compare(){
 const can=C.filter(c=>c.stages),options=can.map(c=>[c.id,short(c.id)+' · '+textMethod(c)]);
 const menu=D.builds.length>1&&can.length?tabs('compView',{options:'Варианты',revisions:'Сборки'},compView):'';
 if(!can.length||compView==='revisions'&&menu)return compareHistory(menu);
 if(!can.some(c=>c.id===left))left=q?.stages?v:can[0].id;
 if(!can.some(c=>c.id===right))right=(can.filter(c=>c.state==='passed'&&c.id!==left).sort((x,y)=>x.warnings-y.warnings)[0]||can.find(c=>c.id!==left)||can[0]).id;
 const a=can.find(c=>c.id===left),b=can.find(c=>c.id===right);
 const header=(obj,key)=>pad(`<div class="between">${choice(key,options,obj.id,'Вариант')}${verdict(obj.state)}</div>${grid(stat('Реле',obj.metrics.housings),stat('Ширина',fmt(obj.metrics.width)+' мм'),stat('Замечания',obj.warnings))}${button('diagram',obj.id,'Открыть '+short(obj.id),'link')}`);
 const fields=['housings','contacts','width','coil_ma','warnings','price'];
 const compareRows=fields.map(k=>{
  const x=k==='warnings'?a.warnings:a.metrics[k],y=k==='warnings'?b.warnings:b.metrics[k],diff=y!=null&&x!=null?y-x:null;
  return tr([objective[k]+({width:', мм',coil_ma:', мА'}[k]||''),fmt(x),fmt(y),
    `<b class="${diff>0?'inkwarn':diff<0?'inkgood':''}">${diff>0?'+':''}${fmt(diff)}</b>`])
 }).join('');
 const contacts=z=>Object.fromEntries(R[z.pack].net.contacts.map(k=>[k.id,`${k.relay} · ${k.pins.join('–')} · ${k.left} → ${k.right}`]));
 const ca=contacts(a),cb=contacts(b),rows=[...new Set([...Object.keys(ca),...Object.keys(cb)])].filter(k=>ca[k]!==cb[k]);
 return cols(`<div class="halves">${header(a,'left')}${header(b,'right')}</div>`,
 compareEvidence(R[a.progress],R[b.progress]),
 split(card(table(['Показатель',short(left),short(right),'Разница'],compareRows)),pad(`<h2>Приоритеты</h2>${S.costs.map((k,i)=>kv('№ '+(i+1),objective[k])).join('')}<hr><p>Сначала обязательные проверки. Сравнение по очереди приоритетов только среди прошедших кандидатов. Прочерк у цены означает отсутствие данных.</p>${button('go','search','Условия отбора')}`)),
 card(strip(`<h2>Группы и точки присоединения</h2><small>Сопоставлено по месту в ветви</small>`)+table(['Место',short(left),short(right)],rows.map(n=>tr([n,H(ca[n]||'—'),H(cb[n]||'—')])).join('')||tr(['—','Совпадают','Совпадают']))))
}

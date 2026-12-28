function branchBody(c){
 const r=R[c.pack]||{},m=c.metrics,errors=c.issues.slice(0,4);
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
function graph(){
 const queue=C.filter(c=>!c.parent),forks={},nodes=[],links=[];
 for(const q of C){const key=q.parent||q.tree_id;(forks[key]??=[]).push(q)}
 const roots=[...new Set(queue.map(c=>c.tree_id))],xstep=246,ystep=87,head='__ROOT__';
 const rootNode={id:head,header:'Формальная логика',sub:D.order.length+' выходов · '+F.count+' состояний',fill:'#163d49',text:'#fff'};
 let y=10,maxX=0;
 function place(id,entry,dep){
   const children=forks[id]||[],x=13+xstep*dep;maxX=Math.max(x,maxX);
   const coords=children.map(c=>place(c.id,c,dep+1));
   let pos=coords.length?Math.round((coords[0].y+coords[coords.length-1].y)/2):y+37;
   if(!coords.length)y+=ystep;
   const item={x,y:pos,entry,id};
   nodes.push(item);
   for(const end of coords)links.push([item,end]);
   return item
 }
 forks[head]=roots.map((k,i)=>({id:k,header:'Логика '+(i+1),sub:[...new Set(Object.values(forks[k][0].methods).flat())].map(s=>methods[s]||s).join(' · ')}));
 place(head,rootNode,0);
 let art=links.map(([a,b])=>{
    const x=a.x+207,X=b.x,mid=(x+X)/2;
    return `<path d="M${x} ${a.y} H${mid} V${b.y} H${X}" stroke="${b.id===v?live:'#a0b9be'}" fill="none" stroke-width="${b.id===v?2.3:1.4}"/>`
 }).join('');
 for(const {x,y,entry:a,id} of nodes){
   const active=v===id,leader=id===S.leader,varied=!!a.state;
   const sw=a.state==='passed'?live:a.state==='rejected'?danger:'#927027';
   const ink=a.text||dark;
   let g=rect(x,y-34,207,68,8,a.fill||(active?'#e1f6ef':'#fff'),active?live:'#bfd2d5','frame');
   if(varied){
     const icon=a.same_as?'=':a.state==='passed'?'✓':a.state==='rejected'?'×':a.state==='skipped'?'–':'?';
     const m=a.metrics;
     g+=dot(x+18,y-15,10,sw)+txt(x+18,y-10,icon,15,'#fff','middle',650)+txt(x+35,y-10,short(id),14,ink,'start',700,true)+
        txt(x+196,y-11,leader?'ВЫБРАН':a.same_as?'= '+short(a.same_as):m?fmt(m.width)+' мм':'—',12,leader?live:muted,'end',620)+
        txt(x+10,y+7,crop(textMethod(a),27),12.7,ink,'start',600)+
        txt(x+10,y+24,crop(a.issues[0]?cause(a.issues[0]):a.warnings?fmt(a.warnings)+' предупрежд.':names[a.state],28),11.7,sw,'start');
     g=clickable('jump',id,g,short(id)+' · '+textMethod(a)+' · '+names[a.state])
   }else g+=txt(x+12,y-5,a.header,15,ink,'start',640)+txt(x+12,y+16,crop(a.sub,28),12,a.text||muted,'start');
   art+=g
 }
 return plot(maxX+220,y+9,art,'tree')
}
function search(){
 const n=S.unique||0;
 title('Как шёл поиск',`${C.length} ветвей · ${n} испытано · ${S.passed||0} прошли · ${S.policy?.stopped.length||0} пропущено · предел ${S.options.budget}`,
       tabs('filter',{all:'Дерево',list:'Список',passed:'Прошли',rejected:'Отсев',skipped:'Повторы'},filter));
 const rows=C.filter(x=>filter==='list'||filter===x.state);
 const trail=[];
 let parent=q;
 while(parent&&trail.length<C.length){trail.unshift(parent);parent=C.find(c=>c.id===parent.parent)}
 const path=filter==='all'?strip(`<div class="pills">${label('Путь')} ${trail.map(x=>button('jump',x.id,short(x.id),x.id===v?'active':'',textMethod(x))).join(' → ')}</div>${button('zoom','here','К выбранному','compact')}`):'';
 const leftBody=filter==='all'?graph():table(['Ветвь','Проход','Реле','мм','Результат'],rows.map(c=>tr(
    [short(c.id),H(textMethod(c)),c.metrics?.housings,fmt(c.metrics?.width),c.issues.length?H(cause(c.issues[0])):verdict(c.state)],'jump',c.id,v===c.id)).join(''));
 let below=S.coordination?.length?`<details class="pad"><summary>Подбор задержек групп · Z3</summary>${table(['Построение','Заданный запас','Результат'],S.coordination.map(x=>tr([methods[x.mode]||'Отдельные катушки',fmt(x.margin_us/1000)+' мс',({sat:'Найден кандидат',unsat:'Нет в проверенной области',not_applicable:'Проверяется симуляцией',unknown:'Не определено'})[x.status]||x.status])).join(''))}</details>`:'';
 return split(cols(card(path+strip(klegend([live,'Прошёл'],[danger,'Отклонён'],['#c0d7dc','Отдельная логика'])+`<small>${S.untried?H(S.untried)+' ветвей вне бюджета':'Ограниченная область поиска'}</small>`)+leftBody),below),
    q?branchBody(q):pad('Расчёт ещё не дал ветвей.'))
}
function compareHistory(menu){
 const all=D.builds;
 title('Сравнение сборок','Данные зафиксированы при расчёте каждой редакции. Повторную проверку выполняет команда verify.',menu);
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
 title('Сравнение вариантов','Разница считается от левого варианта к правому. Меньшие значения выделены зелёным.',menu);
 const header=(obj,key)=>pad(`<div class="between">${choice(key,options,obj.id,'Вариант')}${verdict(obj.state)}</div>${grid(stat('Реле',obj.metrics.housings),stat('Ширина',fmt(obj.metrics.width)+' мм'),stat('Замечания',obj.warnings))}${button('diagram',obj.id,'Открыть '+short(obj.id),'link')}`);
 const fields=['housings','contacts','width','coil_ma','warnings','price'];
 const compareRows=fields.map(k=>{
  const x=a.metrics[k],y=b.metrics[k],diff=y!=null&&x!=null?y-x:null;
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

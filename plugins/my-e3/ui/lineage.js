/* A function may have a usable direct witness while its upstream chain is open. */
function lineageLinks(r){
 const c=r.chain;
 let bar=btn('Расчёт · '+(c.count-(c.calculation_gaps||c.gaps).length)+' / '+c.count,'chainDetail',r.signal);
 if(c.basis?.length)bar+=' '+pill('↺ '+c.basis.length,'alert');
 for(const i of c.probes)bar+=btn('Отклик '+(i+1),'atProbe',i);
 if((r.passive_review||r.reasons.includes('logical_only'))&&hasSection('inline_terms'))bar+=btn('Условие в цепях','embeddedSignal',r.signal);
 return split('Участки цепи',bar)
}
function lineageView(controls,all){
 const rows=all.filter(x=>x.chain),selected=opts.chainKind||'all';
 const who=x=>({all:true,effect:x.chain.probes.length,open:x.chain.gaps.length,up:x.chain.gaps.length&&!x.chain.own.length,
  target:x.target,risk:x.chain.diagnostic.length,system:x.chain.count>1,physical:x.chain.execution.length,basis:x.chain.basis?.length}[selected]);
 const list=rows.filter(x=>who(x)&&match([x.signal,x.module,x.title,x.target,x.chain.gaps,x.chain.diagnostic]));
 setbar(controls+combo('chainKind',[['all','Все выходы'],['target','С исполнителем'],['open','Есть пробелы'],
   ['system','Составные пути'],['physical','Проверить исполнение'],['basis','Проверить основание'],['up','Пробел выше по цепи'],['risk','Встречный пример'],['effect','Есть отклик']],selected,'Отбор')+spacer+inp('Функция или звено'));
 const top=stats([['В выборке',list.length],['Одно звено',pctx(list.filter(r=>r.chain.count===1&&(r.chain.calculated??r.chain.complete)).length,list.filter(r=>r.chain.count===1).length)],
  ['Все звенья по отдельности',pctx(list.filter(r=>r.chain.count>1&&(r.chain.calculated??r.chain.complete)).length,list.filter(r=>r.chain.count>1).length)],
  ['Есть замечания',list.filter(r=>r.chain.diagnostic.length).length],
  ['Открыто исполнение',list.filter(r=>r.chain.execution.length).length]]);
 sheet(top+page(list,['Выход','Действие','Расчёт звеньев','Основания','Пропуск в модели','Отклик','Исполнение открыто'],r=>{
  const c=r.chain,probes=c.probes.map(i=>chip(i+1,'atProbe',i)).join('');
  const gap=c.calculation_gaps?.[0]??(c.calculation_gaps?null:(c.own.length?r.signal:c.gaps[0]));
   const n=(c.calculation_gaps||c.gaps).length;
  return tr([readings.signal(r.signal)+'<br>'+sub(r.module),str(r.title),
   pill((c.count-n)+' / '+c.count,(c.calculated??c.complete)?'good':'plain'),c.basis?.length?pill('↺ '+c.basis.length,'alert'):sub(c.basis?'Актуальны':'—'),
   !gap?sub('—'):mono(gap)+(n>1?' '+sub('+'+(n-1)):''),
   probes||sub('—'),c.execution.length?num(c.execution.length):sub('—')],'chainDetail',r.signal)
 }),'Каждое звено учитывается один раз. Строка открывает пропуски. Номер опыта показывает отклик на сдвиг одного входа.')
}
function showDependencies(k){
 const x=rowsByKey[k];if(!x?.chain)return;
 const c=x.chain;
 let h=heading(x.title,3)+btn('Условие и источник','showFn',k)+format({'Расчёт звеньев':(c.count-(c.calculation_gaps||c.gaps).length)+' / '+c.count,'С учётом оснований':(c.count-c.gaps.length)+' / '+c.count});
 if(c.probes.length)h+=split('Отклик на сдвиг входа',c.probes.map(i=>chip('Опыт '+(i+1),'atProbe',i)).join(''));
 if(c.basis?.length)h+=split('Основания на пересмотре',c.basis.map(s=>chip(s,'showFn',s)).join(''));
 if((c.mapped||c.embedded)?.length)h+=split('Совпало в ветвях',(c.mapped||c.embedded).map(s=>chip(s,'embeddedSignal',s)).join(''));
 const sources=x.driving_inputs||[];
 h+=rows('Пробелы по пути к выходу',c.gaps,s=>{
  const a=rowsByKey[s]?.chain;
  return div(chip(s,'showFn',s)+' '+esc((a?.own||[]).map(t=>t==='condition'?'Условие не выполнено':problemLabels[t]||t).join(' · ')),'evrow')
 });
 h+=rows('Есть встречный пример',c.diagnostic,s=>div(chip(s,'showFn',s),'evrow'));
 h+=rows('Открыто по исполнению',c.execution,s=>div(chip(s,'showFn',s)+' '+
     esc((rowsByKey[s]?.execution_open||[]).map(t=>problemLabels[t]||t).join(' · ')),'evrow'));
 if(sources.length)h+=split('Исходные входы',linksFor(sources));
 side(k,h+note('Условия каждого звена и его входящие межмодульные стыки проверены по отдельности. Для подтверждения совместной работы нужен сквозной опыт.'))
}
function responseName(w){
 if(!w)return '';
 return w.status==='shift'?'Сдвиг '+(w.offset>0?'+':'')+ms(w.offset):({
   shorter:'Короче',longer:'Дольше',history:'Разная предыстория',absent:'Нет фронтов',extra:'Новые фронты',
   changed:'Иная форма'}[w.status]||'')
}
function responsePoint(k){
 const q=D.interventions[+opts.probeCase],r=q?.response?.steps.find(t=>t.signal===k);if(!r)return;
 const events=q.response.commands.filter(v=>v.signal===k);
 let h=heading(names[k]?.title||k,3)+format({'Первое различие':ms(r.ms),'Исходное значение':r.base,'После сдвига':r.trial,
   'От события':ms(r.ms-q.at_ms),'Получатель':r.target||'—'});
 if(r.parents.length)h+=split('Изменились на входе',r.parents.map(n=>chip(n,'responsePoint',n)).join(''));
 if(!r.single)h+=note(r.linked?'Несколько возможных путей. Вклад каждой ветви по отдельности неизвестен.':'Путь от входа до этой точки не установлен.',true);
 if(r.wave){
  const measured=[['Основа',r.wave.base],['Сдвиг',r.wave.trial]];
  h+=split('Команда · '+responseName(r.wave),measured.map(([name,v])=>{
   let signals=v.spans.map(([a,b,dt])=>div(mono(ms(a)+' → '+ms(b))+' · '+esc(ms(dt)),'evrow')).join('');
   if(v.before)signals+=note('Активна до начала сравнения.');
   if(v.unfinished)signals+=note('На границе наблюдения не завершена.',true);
   return heading(name,4)+(signals||sub('Нет полного импульса в этом интервале'))
  }).join(''))
 }
 if(events.length)h+=split('Различия команд на исполнитель',table(['Вариант','Время','Команда'],
       events.map(e=>tr([str(e.run==='base'?'Основа':'Сдвиг'),str(ms(e.ms)),mono(e.value)]))));
 h+=btn('Сценарий','quickCase',q.case)+btn('Условие','showFn',k);
 side(k,h+note('Направление команды известно в модели. Исполнение и обратная связь требуют собственных подтверждений.'))
}
function responseView(controls){
 const all=D.interventions,optsList=all.map((x,i)=>[i,(i+1)+' · '+x.case+' · '+x.input+' · '+ms(x.at_ms)]);
 let i=+opts.probeCase;if(!Number.isInteger(i)||!all[i])i=0;
 opts.probeCase=String(i);
 const q=all[i],proof=q.response;
 setbar(controls+combo('probeCase',optsList,i,'Сценарий и вход')+btn('Сценарий','quickCase',q.case)+spacer);
 if(!proof?.valid)return sheet(note('Не удалось изолировать изменение одного входа. Результат исключён из сравнения.',true));
 const seq=proof.steps;
 const cols=[['Сигнал',40],['Различия на входах',301],['Первое Δ',655],['Основа',761],['Сдвиг',842],['Команда',934]];
 let s=txt(40,33,q.case+'     /     '+q.input,'zone','start')+
   txt(40,58,ms(q.at_ms)+'   →   '+ms(q.shifted_ms)+'     ·     один вход','tech','start')+
   txt(1118,33,'Изменились функции    '+(seq.length-1),'tech','end')+
   txt(1118,58,q.retained?'Ожидания сохранились':'Изменилось исходное наблюдение',q.retained?'g':'warn','end',13);
 cols.forEach(([n,x])=>s+=txt(x,102,n,'caption',[655,761,842].includes(x)?'middle':'start'));
 let y=112;
 for(const row of seq){
   const names0=row.parents,labels=names0.length?names0:[row.signal===q.input?'Сдвинуто событие':'Источник не выделен'];
   const level=Math.max(60,labels.length*19+16),mid=y+level/2;
   let part=rect(24,y+1,1110,level-2,'hotzone',0)+ln(24,y+level-1,1134,y+level-1,'thin')+
     schemaInk.figure(schemaInk.signal(row.signal),43,mid,.95)+txt(70,mid-3,clipped(row.signal,26),'tech','start')+
     txt(70,mid+15,clipped(names[row.signal]?.title||'',30),'caption','start');
   for(let n=0;n<labels.length;n++)part+=txt(301,mid+4+(n-(labels.length-1)/2)*19,clipped(labels[n],36),row.single?'tech':'warn','start',13);
   part+=txt(655,mid+4,ms(row.ms),'small')+txt(761,mid+5,row.base,row.base?'blue':'tech')+
     txt(842,mid+5,row.trial,row.trial?'blue':'tech')+txt(934,mid+(row.wave?-4:4),row.event||row.wave?clipped(row.target,22):'—',row.event||row.wave?'tech':'caption','start');
   if(row.wave)part+=txt(934,mid+15,responseName(row.wave),row.wave.status==='shift'?'blue':'warn','start',12);
   s+=group('responsePoint',part,row.signal,row.signal+' · '+ms(row.ms));y+=level;
 }
 if(q.mismatch){s+=txt(40,y+30,ms(q.mismatch.t)+'    '+clipped(q.mismatch.expr,112),'warn','start',13);y+=34}
 draw(1158,y+23,s,'Первые различия после сдвига. Янтарным выделены неоднозначные пути и изменения формы команды. Нажмите сигнал для сравнения.')
}

const embeddedLabel={matched:'Пара различает',coupled:'Связанные входы',mismatch:'Расхождение',
 no_proof:'Нет доказательства',no_leg:'Нет ветви',unknown:'Нет вывода'};
const embeddedLeg={SET:'Включить',TRIGGER:'Взвод',RESET:'Снять'};
function embeddedView(controls){
 const entries=D.inline_terms,keys=uniq(entries.map(x=>x.signal)).sort();
 const chosen=keys.includes(opts.embeddedSignal)?opts.embeddedSignal:'*';
 setbar(controls+combo('embeddedSignal',[['*','Все условия'],...keys.map(x=>[x,x])],chosen,'Условие')+spacer+inp('Прибор, функция или контакт'));
 const seen=entries.map((x,i)=>({...x,i})).filter(x=>(chosen==='*'||chosen===x.signal)&&match([x.signal,x.output,x.owners,x.contacts,x.branch,embeddedLabel[x.status]]));
 const top=stats([['Встроено условий',uniq(seen.map(x=>x.signal)).length],['Ветвей с условием',seen.length],
  ['Пара различает',seen.filter(x=>x.matched).length],['Связанные входы',seen.filter(x=>x.status==='coupled').length],
  ['Расхождения',seen.filter(x=>x.status==='mismatch').length]]);
 sheet(top+page(seen,['Условие','Потребитель','Назначение','Ветвь','Контакты','Проводимость','Сверка'],x=>tr([
 readings.signal(x.signal),readings.signal(x.output),str(names[x.output]?.title||''),str(embeddedLeg[x.branch]||x.branch),
 num(x.contacts.length),x.actual?mono(x.actual.join(' → ')):sub('—'),
 pill(embeddedLabel[x.status],x.matched?'good':x.status==='mismatch'?'bad':'plain')],'embeddedDetail',x.i)),
 'Прибор не добавляется. Проверены два набора значений на входах контактов. Достижимость во времени требует отдельного опыта.')
}
function embeddedDetail(i){
 const v=D.inline_terms[i];
 const signal=names[v.signal],c=circuit?.[v.output],open=c?.supply_unassigned;
 let h=heading(signal?.title||v.signal,3)+split('Встроенное условие',div(mono(signal?.expr||v.signal),'formula'))+
    format({'Получатель':v.output,'Ветвь':embeddedLeg[v.branch]||v.branch,'Результат':embeddedLabel[v.status]})+
    btn('Условие','showFn',v.signal)+btn('Получатель','showFn',v.output);
 if(existsTab('control'))h+=btn('К цепи','gotoPath',v.output+'|'+v.branch,'on');
 if(open)h+=note('Источник не задан. Проверена только контактная часть.',true);
 if(v.status==='coupled')h+=note('Нельзя изменить это условие отдельно при сохранении остальных входов. Отдельное влияние не установлено.',true);
 if(v.actual){
   const data=[[v.signal,[0,1]],...Object.entries(v.change),['Формула',v.expected],['Контакты',v.actual]];
   h+=split('Два состояния',table(['Сигнал','I','II'],data.map(([k,x])=>tr([mono(k),num(x[0]),num(x[1])]))));
   h+=split('Остались прежними',div(mono(Object.entries(v.fixed).map(([k,s])=>k+' = '+s).join(' · ')),'evrow'))
 }
 if(v.contacts.length)h+=split('Группы в ветви',div(mono(v.contacts.join(' · ')),'evrow'));
 if(v.owners.length)h+=split('На аппаратах',div(mono(v.owners.join(' · ')),'evrow'));
 side(v.signal+' → '+v.output,h+note('Статический расчёт. Отклик во времени и наличие питания проверяются отдельно.'))
}

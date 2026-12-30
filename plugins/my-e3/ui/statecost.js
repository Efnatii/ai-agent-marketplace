/* Separation of observed histories. A distinguishing column does not prescribe a physical relay. */
const stateRole={
 exclusive:['Единственное различие','info'],chosen:['В выбранном наборе','info'],
 shared:['Различается вместе с другими','plain'],unseen:['Нет различающей пары','alert']
};
function memoryTable(mode){
 const p=D.history_cost,cols=D.history_columns,rows=D.history_groups;
 const top=stats([['Заданные точки',p.points===p.requested?num(p.points):pctx(p.points,p.requested)],['Сравнено пар',num(p.examined)],['Разный ответ',num(p.contrasts)],
  ['Признаки состояния',p.discrete_cells],['Единственное различие',p.fixed.length],['В наборе для этих пар',num(p.minimum)]]);
 const foot=p.scope;
 if(mode==='pairs')return sheet(top+page(rows.filter(x=>match(x)),['Первый опыт','мс','Второй опыт','мс','Разный ответ','Чем различаются состояния','Пар'],
   x=>tr([mono(x.first.case),num(x.first.t),mono(x.second.case),num(x.second.t),readings.signals(x.outputs),x.different.length?readings.signals(x.different):pill('Нет различий','bad'),num(x.occurrences)],'equalInputs',x.id)),
   'Один пример из каждой группы с одинаковым набором различий. Число пар учитывает все исходные наблюдения.')
 sheet(top+(p.limited?note('Достигнуто ограничение числа пар. Приведена часть сравнений.',true):'')+
  page(cols.filter(x=>match([x,D.logic[x.signal]?.title,stateRole[x.role][0]])),['Состояние','Функция','Режим','Различает пар','Самостоятельность','В наборе'],x=>
   tr([readings.signal(x.signal),str(D.logic[x.signal]?.title),str(timerName[D.logic[x.signal]?.behavior]||({latch:'Память',comb:'По входам'})[D.logic[x.signal]?.behavior]||D.logic[x.signal]?.behavior),num(x.pairs),pill(...stateRole[x.role]),x.selected==null?'—':x.selected?'✓':'·'],'showColumn',x.signal)),foot)
}
function timePair(q,signal){
 const select=x=>chip(x.case+'  ·  '+ms(x.t),'atTime',timeAnchor(x.case,signal,x.t,x.t));
 return table(['При равных входах','А','Б'],q.outputs.map(k=>tr([readings.signal(k),num(+q.first_high.includes(k)),num(+!q.first_high.includes(k))])))+
   split('Что различается в памяти',table(['Признак','А','Б'],q.different.map(k=>tr([readings.signal(k),num(+q.first.high.includes(k)),num(+q.second.high.includes(k))],'showFn',k))))+
   split('А · Б',select(q.first)+select(q.second))+raw(q,'Обе истории')
}
function historyWitness(r){
 const info=r.pair?timePair(r.pair,r.output):note('Нет установленной пары по этой проверке.',true);
 return heading(D.logic?.[r.output]?.title||r.output,3)+linksFor([r.output])+info+note(r.scope)
}
function showColumn(k){
 const rec=D.history_columns.find(v=>v.signal===k);if(!rec)return;
 const examples=D.history_groups.filter(r=>r.different.includes(k));
 const items=examples.map(x=>tr([num(x.id+1),mono(x.first.case),mono(x.second.case),num(x.different.length)],'equalInputs',x.id));
 side(k,heading(D.logic[k]?.title||k,3)+pill(...stateRole[rec.role])+linksFor([k])+
   (items.length?table(['№','Опыт А','Опыт Б','Признаки'],items):note('Пары с этими условиями не найдены. Удаление не обосновано.'))+
   note(D.history_cost.scope)+references(D.logic[k]?.refs))
}
function showEqual(i){
 const q=D.history_groups[i];if(!q)return;
 side('Группа '+(i+1),heading('Те же входы, разные требования',3)+
  timePair(q,q.outputs[0])+linksFor(q.outputs)+
  note(q.occurrences===1?'Единственная пара с этим набором различий.':'Всего пар с этим набором различий — '+num(q.occurrences)+'. Показан один пример.'))
}

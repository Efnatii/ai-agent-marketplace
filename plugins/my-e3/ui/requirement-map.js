/* One row per source, one row per trial. Never promote a routing hint to a proof. */
const requirementMap=(()=>{
 const flows={check:'Проверить',screen:'Определить',transfer:'Передать',omit:'Исключить',mapped:'В проекте'};
 const roles={require:'Обязательно',assess:'Оценить',idea:'Вариант',reference:'Основание',exclude_resource:'Запрет'};
 function refLink(k){return k?(src[k]?chip(k,'basis',k):chip(k,'scopeDetail',k)):''}
 function supplements(k){
   const screen=M.screening;
   if(!screen)return '';
   const x=screen.rows.find(r=>r.id===k),tags=screen.policies.filter(r=>r.ref===k);
   const more=x?.extra||{};
   const group=D.requirement_groups?.families?.find(r=>r.id===(x?.lead||k));
   const headline=more.clarification?split('Уточнение',div(esc(more.clarification),'excerpt')):'';
   const related=more.linked?split('Связанный итог',screen.rows.some(r=>r.id===more.linked)?refLink(more.linked):esc(more.linked)):'';
   const parts=group&&group.parts.length>1?split('Условия группы',group.parts.map(refLink).join('')+
        div(sub('Опытов '+group.experiments+' · без именного опыта '+group.untested.length),'evrow')):'';
   const checks=(D.scope_tests||[]).filter(v=>v.refs.includes(k)).map(v=>chip(className[v.kind],'scopeCompare',v.id)).join('');
   const endpoints=(D.source_interfaces||[]).some(v=>v.id===k)?chip('Сигналы','scopePort',k):'';
   return checks+endpoints+headline+related+parts+tags.map(p=>split(roles[p.role],div(esc(p.reason),'evrow')+
      (p.role==='idea'?div(esc(p.quote),'excerpt'):''))).join('')
 }
 function detail(k){
   const d=M.screening,x=d?.rows.find(r=>r.id===k);
   if(!x)return;
   if(x.selected)return openBasis(k);
   const routes=d.plan.routing||[];
   const owner=x.owners.join(', ');
   const rules=x.routes.map(n=>routes.find(r=>r.id===n)).filter(Boolean);
   side(k,format({'Строка':x.row,'Раздел':x.area,'В работу':x.work,'Проверяет':owner})+
     div(esc(x.excerpt),'excerpt')+supplements(k)+
     (x.lead!==k?split('Ведущий пункт',refLink(x.lead)):'')+
     rows('Основание отбора',rules,v=>div(sub(v.owner)+' '+esc(v.reason),'evrow'))+
     (x.unread.length?note('Не прочитаны поля · '+x.unread.join(', '),true):'')+
     raw(x,'Сверка с источником'))
 }
 function routes(){
    const d=M.screening,items=d.rows,s=d.summary;
    const owner=opts.sourceOwner||'*',role=opts.scopeRoute||'*';
    const list=items.filter(x=>(owner==='*'||x.owners.includes(owner))&&(role==='*'||x.action===role||
       role==='outside'&&!x.selected||role==='needs'&&(x.unread.length||x.conflict))&&match([x,src[x.id]?.text]));
    setbar(modeBar()+combo('scopeRoute',[['*','Все строки'],['outside','Вне проекта'],...Object.entries(flows).filter(([a])=>s.actions[a]),['needs','Пробелы']],role,'Решение')+
      combo('sourceOwner',[['*','Все разделы'],...uniq(items.flatMap(r=>r.owners)).sort().map(v=>[v,v])],owner,'Ответственный раздел')+
      spacer+inp('ID, текст, уточнение'));
    const top=stats([['Строк книги',s.total],['В проекте',s.selected],['Вне проекта',s.outside],['Пробелы чтения',s.unread],
                    ['Приложения',pctx(s.checked_files,d.references.length)]]);
    sheet(top+page(list,['Строка','Основание','Раздел','Пункт','Действие','Проверяет'],x=>
       tr([num(x.row,0),mono(x.id),str(x.area),str(clipped(src[x.id]?.text||x.excerpt||x.extra?.clarification||'—',104)),
        pill(flows[x.action],x.conflict?'bad':x.action==='check'?'alert':'plain'),sub(x.owners.join(' · '))],'scopeDetail',x.id),55),
        'Отбор направляет строку на проверку. Переход к тексту и связанному решению по ID.')
 }
 function conditions(){
    const d=M.screening,live=dict(D.requirement_groups?.policies||[]),sel=opts.roleScope||'*';
    const list=d.policies.filter(q=>(sel==='*'||q.role===sel||sel==='block'&&live[q.id]?.blocking)&&match(q));
    setbar(modeBar()+combo('roleScope',[['*','Все роли'],['block','Препятствия'],...Object.entries(roles)],sel,'Роль')+spacer+inp('ID или цитата'));
    const top=stats([['Правил',d.policies.length],['Исходных пунктов',uniq(d.policies.map(x=>x.ref)).length],
        ['Препятствия',Object.values(live).filter(x=>x.blocking).length]]);
    sheet(top+page(list,['Основание','Роль','Цитата','Назначение','Связи','Оценка'],p=>{
       const v=live[p.id],action=v?.blocking?'bad':v?.diagnostic_failures?.length?'alert':'plain';
       const label=['reference','idea'].includes(p.role)?'—':v?.passed===true?'Совпало':v?.passed===false?'Расхождение':'Нужна проверка';
       return tr([refLink(p.ref),str(roles[p.role]),esc(clipped(p.quote,102)),sub(p.reason),num(v?.tests.length),
         pill(label,action)+(v?.in_review?sub(' ↺'):'')],'policyDetail',p.id)
    }),'На один пункт может приходиться несколько условий. Подсказка не отменяет ограничение.')
 }
 function policy(k){
   const p=M.screening?.policies.find(v=>v.id===k),q=D.requirement_groups?.policies?.find(v=>v.id===k);
   if(!p)return;
   side(p.ref,refLink(p.ref)+split(roles[p.role],div(esc(p.quote),'excerpt'))+sub(p.reason)+
    (q?.tests.length?split('Привязки',q.tests.map(x=>chip(x,'named',x)).join('')):'')+
    (q?.conflict?.length?split('Запрещённое оборудование',q.conflict.map(v=>mono(v.id)).join(' ')):'')+
    (q?.diagnostic_failures?.length?split('Отдельные расхождения',q.diagnostic_failures.map(x=>chip(x,'named',x)).join('')):'')+raw(q,'Наблюдения'))
 }
 function experiments(){
    const all=D.requirement_groups?.experiments||[],cases=dict(D.contract_results||[]);
    const rows=all.filter(x=>match([x,cases[x.tests[0]]?.title]));
    const top=stats([['Опытов',all.length],['Ссылок',all.reduce((s,x)=>s+x.tests.length,0)],['Обязательных',all.filter(x=>x.required).length],
       ['Общих',all.filter(x=>x.tests.length>1).length]]);
    sheet(top+page(rows,['Опыт','Основания','Ссылки','Назначение','Результат'],x=>{
       const c=cases[x.tests[0]];
       return tr([str(c?.title),x.refs.map(refLink).join(''),x.tests.map(t=>chip(t,'named',t)).join(''),
          sub(x.required?'Условие':'Диагностика'),modelGrade(c?.passed)],'named',c?.id)
    },45),'Каждый отпечаток считается один раз. Ссылки открывают критерии отдельных пунктов.')
 }
 const className={stack_mm:'Габарит',capacity_n_plus:'Резервирование',loss_inventory:'Потери в шкафу'};
 const compareIcon={stack_mm:'sheet',capacity_n_plus:'split',loss_inventory:'analog'};
 const typeTitle=x=>readings.signed(compareIcon[x.kind],str(className[x.kind]));
 const labelParts={unknown:'Граница не определена',enclosure:'Корпус',support:'Основание',clearance:'Зазор'};
 const suff=(a,unit)=>a==null?sub('—'):num(a,2)+' '+sub(unit);
 function metrics(x){
   const f=x.values;
   if(x.kind==='stack_mm')return [
     str('Корпус до ')+suff(f.limit_mm,'мм'),
     suff(f.least_mm,'мм')+(f.unassigned_mm?' … '+suff(f.most_mm,'мм'):''),
     sub('Габарит сборки')+' '+suff(f.stated_mm,'мм')];
   if(x.kind==='capacity_n_plus')return f.missing?
     [str(f.measure),mono(f.missing.join(' · ')),sub('Нет данных')]:
     [str('Требуется ')+num(f.required),str('В модели ')+num(f.channels)+' · '+str('В предложении ')+num(f.offered),
      suff(f.offer_case.after_loss_va,'В·А')+' / '+suff(f.demand_va,'В·А')];
   return [str('Аппараты и нагрузки'),num(f.power_devices)+' + '+num(f.control_components),
     num(f.current_missing)+' '+sub('без тока')];
 }
 function comparisons(){
    const a=D.scope_tests||[];
    return sheet(stats([['Сопоставлений',a.length],['Различий',a.filter(x=>x.passed===false).length],
       ['Нужны данные',a.filter(x=>x.passed==null).length]])+
       page(a.filter(match),['Проверка','Основания','Проверяет','Условие','По данным проекта','Сопоставление','Итог'],x=>
       tr([typeTitle(x),x.refs.map(refLink).join(''),str(x.owner),...metrics(x),modelGrade(x.passed)],'scopeCompare',x.id)),
       'Откройте расчёт, чтобы проверить исходные цитаты и допущения.')
 }
 function compare(k){
   const x=D.scope_tests?.find(r=>r.id===k);if(!x)return;
   const f=x.values;
   let h=typeTitle(x)+' '+modelGrade(x.passed)+div(esc(x.interpretation),'excerpt');
   if(x.kind==='stack_mm'){
     h+=table(['Часть','мм'],f.parts.map(z=>tr([str(labelParts[z.role]),num(z.mm,2)])))+
       format({'По слагаемым, мм':f.sum_mm,'Зафиксировано, мм':f.stated_mm,'Предел корпуса, мм':f.limit_mm,
         'Часть без назначения, мм':f.unassigned_mm});
     if(!f.matches_total)h+=note('Не сходится сумма размеров.',true)
   }else if(x.kind==='capacity_n_plus'){
     if(f.missing)h+=note('Нет данных · '+f.missing.join(' · '),true);
     else h+=format({'Измерение':f.measure,'Нагрузка, В·А':f.demand_va,'На один модуль, В·А':f.unit_va,
         'В работе':f.minimum,'В резерве':f.reserve})+
       table(['Состав','Всего','Осталось','В·А','Запас, В·А'],[['Модель',f.model_case],['Предложение',f.offer_case]].map(([key,t])=>
         tr([str(key),num(t.units),num(t.remaining),num(t.after_loss_va),num(t.difference_va)])))+
       note('Проверена только мощность после отказа. Независимость каналов и состав поставки требуют подтверждения.')
   }else{
     h+=format({'Силовых аппаратов':f.power_devices,'Катушек':f.coils,'Ток не задан':f.current_missing})+
       table(['Цепь','Все катушки, В·А','Токи заданы'],f.rails.map(z=>tr([mono(z.source),num(z.all_energised_va,3),sub(z.all_known?'Да':'Частично')])))+
       note('Для расчёта в ваттах нужны потери аппаратов, одновременность, теплоотдача корпуса, температура и условия монтажа.')
   }
   if(x.changed?.length)h+=note('Изменены основания · '+x.changed.join(' · '),true);
   side(x.owner,h+split('Основания',x.basis.map(b=>refLink(b.ref)+div(esc(b.quote),'excerpt')).join(''))+raw(x,'Данные'))
 }
 const missing={no_profile:'Без описания сигнала',missing_external_signal:'Нет внешней точки',incomplete:'Неполные данные',
    outside:'За границей',no_intervention:'Без изменения входа',no_clause_test:'Нет именной проверки'};
 function sourcePorts(){
    const all=D.source_interfaces||[],sel=opts.scopeBoundary||'*';
    setbar(modeBar()+combo('scopeBoundary',[['*','Все стыки'],['points','Есть сигналы'],['checks','Есть проверка'],...Object.entries(missing)],sel,'Состояние')+
         spacer+inp('Основание, сигнал, получатель'));
    const rows=all.filter(x=>(sel==='*'||sel==='points'&&x.points.length||sel==='checks'&&x.checks.length||x.reasons.includes(sel))&&match([x,src[x.id]?.text]));
    return sheet(stats([['Строк стыков',all.length],['Есть сигналы',all.filter(x=>x.points.length).length],
       ['С именной проверкой',all.filter(x=>x.checks.length).length],['Отобрано',rows.length]])+
       page(rows,['Основание','Раздел','Пункт','Задано точек','Опыты','Проверить'],x=>tr([
         mono(x.id),sub(x.area),str(clipped(src[x.id]?.text||x.id,96)),num(x.points.length),num(x.checks.length),
         sub(x.reasons.map(k=>missing[k]).join(' · ')||'Назначение проверки')],'scopePort',x.id),45),
       'Связь определяется по назначенным входам и интерфейсам. Изменение входа само по себе не доказывает реакцию на обрыв.')
 }
 function boundary(k){
   const x=D.source_interfaces?.find(r=>r.id===k);if(!x)return;
   let s=refLink(x.id)+' '+sub('Строка '+x.row)+div(esc(src[k]?.text||''),'excerpt');
   const states={low:'0',high:'1',unknown:'?',invalid:'Недостоверно',hold:'Удержание',zero:'Задание 0'};
   const label=v=>states[v]||'—';
   if(!x.points.length)s+=note('Для этой строки нет привязки к сигналу. Проверьте, требуется ли она.');
   if(x.points.length)s+=table(['Источник','Величина','Получатель','Норма','Обрыв'],x.points.map(p=>{
      const idx=(D.port_points||[]).findIndex(a=>a.interface===p.interface&&a.signal===p.signal&&a.test===p.test);
      return tr([str(p.origin),idx<0?mono(p.signal):chip(p.signal,'portTrace','points|'+idx),
        str(p.receiver),mono(label(p.normal)),mono(label(p.on_break))])
   }));
   if(x.missing_signals.length)s+=split('Без внешней точки',linksFor(x.missing_signals));
   s+=split('Приёмники',linksFor(uniq(x.points.flatMap(z=>z.consumers))))+
       split('Проверки пункта',x.checks.map(t=>chip(t,'named',t)).join(''))+
       split('Опыты с входами',uniq(x.points.flatMap(z=>z.changes)).map(t=>chip(t,'named',t)).join(''));
   side(x.id,s+raw(x,'Привязки'))
 }
 return {supplements,detail,routes,conditions,experiments,policy,compare,comparisons,sourcePorts,boundary}
})();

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
   return headline+related+parts+tags.map(p=>split(roles[p.role],div(esc(p.reason),'evrow')+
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
 return {supplements,detail,routes,conditions,experiments,policy}
})();

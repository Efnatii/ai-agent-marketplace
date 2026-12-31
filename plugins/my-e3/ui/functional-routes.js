/* Functional routes and test evidence. Values refer only to the selected build. */
const functionalRoutes=(()=>{
 const stages={routes:'signal_routes',effects:'effect_paths',feedback:'module_loops',followup:'link_followup',
               contrast:'contrast_runs',transfer:'transfer_paths'};
 const tasks={covered:'Отдельно',joint_observed:'Вместе',fault_feedback:'Отказ датчика',
              joint:'Совместный опыт',history:'Две истории',trajectory:'Нужен сценарий',
              invariant:'Проверить запрет',review:'Проверить'};
 const roles={logic:'Логика',duties:'Силовая часть',properties:'Условия',inputs:'Входы',scenarios:'Испытания',
              external:'Внешние сигналы',resources:'Библиотека',measures:'Расчёты',modes:'Режимы',
              obligations:'Задание',basis:'Основания'};
 const experiments={transfer:'Возврат',fast_stuck:'Отказ контактора',cb_stuck:'Отказ автомата',
                    both_stuck:'Два отказа',lost_watch:'Потеря контроля',sync:'Синхронизм',sync_path:'Цепь синхронизации'};
 const times={loss:'Исчезло питание',opened:'Ввод отключён',request:'Включить секцию',closed:'Автомат замкнут',
     fast:'Включить контактор',made:'Контактор замкнут',supply:'Питание восстановлено',return_request:'Вернуть ввод',
     return_contact:'Ввод замкнут',begin:'Начало параллели',fast_off:'Снять контактор',breaker_off:'Отключить секцию',
     reserve:'Сработал резерв',end:'Разрыв параллели',q_off:'Автомат разомкнут',k_off:'Контактор разомкнут'};
 const checkNames={stable:'Итоговое состояние',pulse:'Выдержка',transfer:'Перенос',return:'Возврат',
    release:'Выдача отключения',separation:'Разрыв',inhibited:'Блокировка',remove_both:'Два аппарата',
    backup:'Резерв',reserve:'Таймер резерва',stuck:'Отключение вводов'};
 const graph=k=>schemaInk.swatch(schemaInk.signal(k))+mono(k);
 const name=(key,values)=>values[key]||key;
 const n=v=>v?.length?num(v.length):'—';
 const cases=v=>v.map(k=>chip(k,'quickCase',k)).join(' ');
 const meaning={supply:'Питание',expr:'Условие',required:'Допуск',reset:'Сброс',derived:'Влияние',unresolved:'Нет связи'};
 const sourceName={feed:'Источник питания',station:'Пост управления',auxiliary:'Контакт аппарата',external:'Внешний вход',sensor:'Контроль',
      card:'Оборудование',text:'Назначение',unmapped:'Источник не указан'};
 const label=r=>r.origin?.feed||r.origin?.station||r.origin?.mounts?.[0]?.device||r.origin?.interfaces?.join(' · ')||
       r.origin?.article||r.original||r.resource||(r.primary?'Нет назначения':r.owners.join(' · '));
 const endpoint=x=>x.interfaces.length?mono(x.interfaces.join(' · ')):x.target?mono(x.target):sub('Внутри');
 const sourceReview=r=>{
   const o=r.origin;
   let h='';
   if(o){
     h+=format({'Роль':name(o.kind,sourceName),'Питание':o.feed,'Цепь':o.supply_nodes?.join(' · '),'Пост':o.station,'Серия':o.station_family,'Исполнение':o.article,
         'Сигнал':o.sensing,'Описание':o.source});
     if(o.mounts.length)h+=split('Привязка контакта',table(['Аппарат','Место','Исполнение'],
         o.mounts.map(x=>tr([mono(x.device),mono(x.mount),mono(x.article)]))));
     if(o.conflicts.length)h+=note('Проверить принадлежность или функцию контакта на '+o.conflicts.map(x=>x.device).join(', ')+'.',true);
     if(!o.connected)h+=note('В модели нет назначенного аппарата или внешнего подключения.',true)
   }
   if(r.outlets?.length)h+=split('Граница системы',table(['Сигнал','Сторона','Передача','Статус'],r.outlets.map(x=>tr([
        mono(x.id),str(x.owner),str(x.medium),x.confirmed?sub('Заявлен'):pill('Уточнить','alert')]))));
   if(r.command_paths?.length)h+=split('От запроса до привода',r.command_paths.map(p=>
      div(p.forward.length?p.forward.map(n=>chip(n,'signalPath',n)).join(' → '):mono(p.command),'row')+
      format({'Допуск':word(p.conditions),'Занят':p.claim,'Исполнитель':p.target,'Завершение':word(p.response)})+
      (p.claim&&D.logic?.[p.claim]?.reset?format({'Сброс':word(D.logic[p.claim].reset)}):'')+
      div(p.checks.map(id=>chip(id,'named',id)).join(' '),'row')+
      (p.shadow.length?split('Внутренняя заявка',cases(p.shadow)):'')).join(''));
   if(r.responses?.length)h+=split('При изменении входа',table(['Выход','мс','Основа → опыт','Условие'],
       r.responses.map(x=>tr([mono(x.target),val(x.t),mono(x.values.join(' → ')),grade(x.passed)],'named',x.test))));
   return h
 };
 const links=v=>v.map(k=>chip(k,'signalPath',k)).join(' ');
 const cov=v=>v?.total?readings.count(v.isolated,v.total):'—';
 const grade=x=>x==null?pill('Нет данных','alert'):test(x,'Совпало','Расхождение');
 const key=(mode,i)=>mode+'|'+i;
 const compact=v=>v?.length?sub(v.slice(0,2).join(' · ')+(v.length>2?' +'+num(v.length-2):'')):'—';
 function modules(menu,summary,header){
   const mods=dict(D.module_roles,'module'),select=opts.partRole||'*';
   const rows=summary.map(s=>({...s,part:mods[s.module]}));
   if(!rows.some(x=>x.part))return false;
   const q=rows.filter(x=>(select==='*'||x.part?.roles.includes(select))&&match([x.module,x.title,x.part?.elements]));
   setbar(menu+combo('partRole',[['*','Все назначения'],...uniq(rows.flatMap(r=>r.part?.roles||[])).map(k=>[k,name(k,roles)])],
           select,'Назначение')+spacer+inp('Модуль, функция, аппарат'));
   sheet(header+page(q,['Модуль','Назначение','Действительная роль','Функций','Силовых цепей','Опытов','Оба уровня','Все связи'],x=>{
     const m=x.part||{roles:[],count:{}};
     return tr([readings.moduleLabel(x.module),str(x.title),sub(m.roles.map(k=>name(k,roles)).join(' · ')),
          num(x.total),num(m.count.duties||0),num(m.count.scenarios||0),
          x.total?readings.count(x.both,x.total):'—',x.has_joins?readings.count(x.joins,x.has_joins):'—'],'routeModule',x.module)
   }),'Роли определены по содержимому. Откройте строку для перехода к функциям и испытаниям.');
   return true
 }
 function moduleDetail(k){
   const x=D.module_roles?.find(v=>v.module===k);if(!x)return;
   let h=heading(x.title,3);
   if(x.count.logic)h+=chip('Проверки функций','filterModule',k);
   for(const role of x.roles){
      const ids=x.elements[role];
      h+=split(name(role,roles)+' · '+num(ids.length),role==='inputs'||role==='logic'?links(ids):
           role==='scenarios'?cases(ids):mono(ids.join(' · ')))
   }
   side(k,h)
 }
 function board(mode,menu){
   const all=D[stages[mode]]||[];
   let body='',hint='',control='';
   const items=all.map((r,i)=>({r,i}));
   const list=items.filter(({r})=>match(r));
   if(mode==='routes'){
      const kind=opts.originType||'*';
      control=combo('originType',[['*','Все сигналы'],['primary','Первичные'],['derived','Вычисляемые'],['device','С аппаратами'],['missing','Без назначения']],kind);
      const q=items.filter(({r})=>(kind==='*'||(kind==='device'?(r.target||r.origin?.connected||r.resource):
          kind==='missing'?r.origin&&!r.origin.connected:r.primary===(kind==='primary')))&&
          match([r.signal,r.title,r.owners,r.original,r.origin,r.target,r.aspect,r.refs,r.incoming,r.outgoing]));
      body=page(q,['Сигнал','Назначение','Источник','Входы','Выходы','Исполнитель','Опыты'],({r})=>{
         const x=rowsByKey[r.signal];
         return tr([graph(r.signal),str(r.title),mono(label(r)),
              r.primary?sub('Первичный'):cov(x?.connections?.in),x?cov(x.connections?.out):n(r.outgoing),
              mono(r.target||'—'),n(r.checks)],'signalPath',r.signal)});
      hint='Входы и выходы показывают отдельно проверенные связи. По строке доступны источник, потребители и опыты.'
   }else if(mode==='effects'){
      const from=opts.effectFrom||'*',to=opts.effectTo||'*';
      const options=(k,title)=>[[ '*',title],...uniq(all.map(x=>x[k])).sort().map(v=>[v,v])];
      control=combo('effectFrom',options('source','Все источники'),from,'Источник')+
              combo('effectTo',options('sink','Все получатели'),to,'Получатель');
      const use=list.filter(({r})=>(from==='*'||from===r.source)&&(to==='*'||to===r.sink));
      body=stats([['Связей до результата',use.length],['С отдельными проверками всех звеньев',use.filter(({r})=>r.isolated).length]])+
         page(use,['Откуда','Куда','Действие','Назначение','Связей','Отдельно','Совместно','Открыто'],({r,i})=>
           tr([graph(r.source),graph(r.sink),str(names[r.sink]?.title),endpoint(r),num(r.legs.length),num(r.tasks.covered||0),
             num(r.tasks.joint_observed||0),num(r.legs.length-(r.tasks.covered||0)-(r.tasks.joint_observed||0))],'routeDetail',key(mode,i)));
      hint='Показан один короткий маршрут влияния до каждого выхода. Выберите строку, затем нужное звено для перехода к опыту.'
   }else if(mode==='feedback'){
      body=page(list,['Связанные модули','Переходы','Состояния','Без сброса в опытах','Цикл формул'],({r,i})=>
        tr([mono(r.modules.join(' ↔ ')),n(r.crossings),n(r.history),compact(r.missing),r.acyclic?pill('Нет'):pill('Есть','bad')],
           'routeDetail',key(mode,i)));
      hint='Повтор модуля на пути возможен при разных функциях в нём. Выберите строку для просмотра установки и сброса.'
   }else if(mode==='contrast'){
      body=page(list,['Опыт','Различие','Изменённые входы','Сравнение, мс','Входы совпали','Отклонения','Результат'],({r,i})=>
        tr(['<span style="white-space:nowrap">'+mono(r.case)+'</span>',str(r.title),compact(r.inputs_changed),val(r.same_inputs_at),r.same_inputs==null?'—':test(r.same_inputs),
          compact(r.unexpected),grade(r.passed)],'routeDetail',key(mode,i)));
      hint='Слева и справа проверяются две истории одного опыта. Критерий задаёт ожидаемый уровень для каждой.'
   }else if(mode==='transfer'){
      const kind=opts.transferKind||'*';
      control=combo('transferKind',[['*','Все режимы'],...uniq(all.map(x=>x.kind)).map(k=>[k,name(k,experiments)])],kind);
      const filtered=list.filter(({r})=>kind==='*'||r.kind===kind);
      const durations=filtered.map(({r})=>r.parallel_ms).filter(t=>t!=null);
      body=stats([['Траекторий',filtered.length],['Порядок совпал',filtered.filter(({r})=>r.ordered).length],
                  ['Параллель, мс',durations.length?num(Math.min(...durations))+' … '+num(Math.max(...durations)):'—']])+
       page(filtered,['Режим','Ввод','Профиль','Команда, мс','Восстановлено, мс','Параллель, мс','Первым разомкнулся','Порядок'],
          ({r,i})=>tr([str(name(r.kind,experiments)),mono(r.zone),mono(r.profile),val(r.pulse_ms),val(r.stamps.supply),val(r.parallel_ms),
              mono(r.release_by.join(' · ')||'—'),grade(r.ordered)],'routeDetail',key(mode,i)));
      hint='Длительности получены из переходов модели. Условие допустимости параллели проверяется отдельно.'
   }else{
      const kind=opts.linkTask||'*';
      control=combo('linkTask',[['*','Все способы проверки'],...uniq(all.map(r=>r.task)).map(k=>[k,name(k,tasks)])],kind);
      body=page(list.filter(({r})=>kind==='*'||r.task===kind),['Источник','Получатель','Принадлежность','Влияние','Связанные входы','Действие'],({r})=>
        tr([graph(r.source),graph(r.sink),sub(r.internal?'Внутри':'Между модулями'),r.critical?pill('Критично','alert'):'—',
            compact(r.companions),pill(name(r.task,tasks),r.task==='joint_observed'?'plain':'alert')],'pair',r.index));
      hint='Нажмите на связь для сравнения реальных кадров и условий поиска.'
   }
   setbar(menu+control+spacer+inp('Функция, опыт, модуль'));
   return sheet(body,hint)
 }
 async function signal(k){
   await dataStage('signal_routes');
   const r=D.signal_routes?.find(x=>x.signal===k);if(!r)return;
   const proof=rowsByKey[k];
   const content=heading(r.title,3)+chip('Условие','showFn',k)+' '+((r.incoming.length||r.outgoing.length)?chip('Связи','joinFn',k):'')+
       (r.target&&D.logic?.[k]?chip('На схеме','centerFn',k):'')+
       (hasSection('effect_paths')&&r.destinations.some(n=>n!==r.signal)?chip('До действия','effectFrom',k):'')+
       format({'Модуль':r.owners.join(' · '),'Источник':label(r),
               'Что наблюдаем':r.aspect,'Аппарат':r.resource,'Питание датчика':r.feedback_supply,'Получатель':r.target})+
       sourceReview(r)+split('Подают команду',links(r.drives))+split('Входы',links(r.incoming))+split('Далее',links(r.outgoing))+
       split('Обратная связь',links(r.feedback))+split('До исполнительных функций',links(r.destinations))+
       split('Первичные причины',links(r.boundary.filter(v=>v!==k)))+
       split('Проверки на выходе',cases(r.checks))+split('Внешнее воздействие',cases(r.stimuli))+
       split('Критерии',r.contracts.map(n=>chip(n,'named',n)).join(' '))+
       split('Основания',references(r.refs));
   side(k,content+raw(proof||r,'Состояние проверки'))
 }
 function detail(v){
   const [mode,i]=v.split('|'),r=D[stages[mode]]?.[+i];if(!r)return;
   let h='',title=r.id;
   if(mode==='effects'){
      title=r.source+' → '+r.sink;
      h=heading(names[r.sink]?.title||r.sink,3)+div(links([r.source,r.sink]),'row')+
        format({'Получатель':r.target,'Граница':r.interfaces.join(' · ')||'Внутри системы'})+
        split('Влияние',table(['Сигнал','Роль','На что влияет','Проверка'],r.legs.map((j,m)=>{
           const pair=j==null?null:D.joins?.[j];
           const cells=[mono(r.nodes[m]),str(r.roles[m].map(v=>name(v,meaning)).join(' · ')),mono(r.nodes[m+1]),
                pair?pill(name(pair.task,tasks),pair.demonstrated?'plain':'alert'):pill('Нет данных','bad')];
           return pair?tr(cells,'pair',j):tr(cells)
        })))+note('Это зависимости функций. Для подтверждения сквозной реакции нужен опыт на всём маршруте.')
   }else if(mode==='contrast'){
      h=heading(r.title,3)+chip(r.case,'quickCase',r.case)+' '+references([r.ref]);
      if(r.points){
       h+=split('Входы',table(['мс','Вход','Уровень'],r.changes.map(x=>tr([val(x.t),mono(x.input),num(Number(x.level))]))))+
          split('Исходный / опыт',table(['мс','Сигнал','Ожидание','В модели'],r.points.map(s=>tr([val(s.t),mono(s.signal),
             mono(s.expected.join(' / ')),pill(s.observed.join(' / '),s.passed?'plain':'bad')],'signalPath',s.signal))));
       if(r.divergences?.length)h+=split('Первое различие состояния',r.divergences.map(x=>
           div(chip(x.signal,'signalPath',x.signal)+' · '+num(x.t)+' мс · '+mono(x.levels.join(' / ')),'evrow')+
           (x.roles.length?table(['Роль','Основа / опыт','Изменились'],x.roles.map(p=>tr([
             str(name(p.role,meaning)),mono(p.levels.join(' / ')),links(p.changed)]))):note('Прямые условия в этот момент совпадают. Сравните предыдущие состояния.'))+
           (x.joined_at==null?note('Уровни различались до конца наблюдения.'):format({'Совпали снова, мс':x.joined_at}))).join(''));
       if(r.pair)h+=split('Пара при изменённой обратной связи',format({'Источник':r.pair.source,'Получатель':r.pair.sink,
         'Моменты, мс':[r.pair.from_ms,r.pair.to_ms].join(' · '),'Другие изменения':r.pair.disturbed.join(' · ')||'Нет'}));
       h+=split('Условия исходного опыта',format({'Расхождений в исходном опыте':r.trial_original_failed.length,
                     'Сравнимы':r.comparable?'Да':'Нет'}));
      }
   }else if(mode==='transfer'){
      h=heading(name(r.kind,experiments),3)+links(r.signals)+
         split('События',table(['Действие','мс'],Object.entries(r.stamps).filter(([k,t])=>t!=null).sort((a,b)=>a[1]-b[1]).map(([k,t])=>tr([str(times[k]),val(t)]))))+
         split('Проверка',table(['Условие','Результат'],Object.entries(r.checks).map(([k,t])=>tr([str(checkNames[k]),grade(t)]))));
   }else if(mode==='feedback'){
      title=r.modules.join(' ↔ ');
      h=table(['Память','Начало','Взвод, мс','Сброс, мс'],r.history.map(x=>tr([mono(x.signal),val(x.example?.initial),val(x.example?.first),
          val(x.example?.off)],'showFn',x.signal)))+split('Переходы',links(r.signals))+
          split('Опыты',cases(uniq(r.history.flatMap(x=>x.example?[x.example.case]:[]))))
   }
   side(title,h+raw(r,'Данные модели'))
 }
 function join(x){
   let extra=x.task?pill(name(x.task,tasks)):'';
   if(x.joint?.joint_observed)extra+=note(x.joint.scope);
   if(x.coherent?.result==='unsat'){
     extra+=split('Согласованное положение',note(x.coherent.scope,true)+table(['Аппарат','Замкнут','Исключает'],
       x.coherent.constraints.map(v=>tr([mono(v.device),mono(v.closed),mono(v.opposite)]))));
   }
   return extra
 }
 return {board,detail,signal,join,modules,moduleDetail,stages}
})();

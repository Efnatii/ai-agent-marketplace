/* Read a release decision from the same materialized or hosted project. */
const checkpointBoard=(()=>{
 const routes={release:'progress',chainDelta:'progress',priority:'progress',protocol:'trace',
     overlap:'current',objectives:'journal',effort:'journal',groupDelta:'ownership'};
 const stages={release:['findings'],protocol:['trial_sources'],overlap:['limit_points','limit_membership','limit_totals','electrical_observations','dispatch_effects'],
     priority:['blocking_dependencies'],objectives:['test_origins']};
 const names={model_only:'Модель прошла',open:'Есть открытые вопросы',failed:'Есть отказ',invalid_counts:'Сводка расходится'};
 const labels={complete:'Полные цепочки',calculated:'Расчёт цепочки',reviewable:'Готовы к проверке',approved:'Принято',
   unassigned:'Группы без выводов',invalid_scenarios:'Не прошли сценарии',active_failures:'Отказы по условиям',
   scenarios:'Сценарии',passed_scenarios:'Сценарии пройдены',functions:'Функции'};
 const groups={calculation_gaps:'Расчёт',basis:'Основания',execution:'Исполнение',diagnostic:'Отрицательный опыт',gaps:'До выхода'};
 const process={compile:'Сборка',verify:'Повтор',reopen:'Чтение'};
 const namesOf={inputs:'Входы',field:'С приводом',bench:'Стенд'};
 const states={still_failed:'Отказ остался',lost:'Потеря',added:'Новая проверка',removed:'Снята проверка',changed_basis:'Смена условия',
       new_evidence:'Новые данные',recovered:'Отказ устранён',new_failure:'Новый отказ'};
 const has=(t,k)=>Object.hasOwn(routes,k)&&t===routes[k];
 const requires=k=>stages[k]||[];
 const count=v=>v==null?'—':num(v,0);
 const items=(xs,labels={})=>(xs||[]).map(x=>labels[x]||x).join(' · ')||'—';
 const signal=x=>readings.signal(x);
 const sign=(k,x)=>readings.signed(k,x);
 const short=txt=>String(txt||'').slice(0,12)||'—';
 const words=xs=>esc(items(xs));
 const more=(key,t)=>btn(t,'jump',routes[key]+'|'+key);
 const colored=(ok)=>test(ok,'Да','Нет');
 const issueLabel=s=>str(names[s]||s);
 const list=(xs)=>(xs||[]).map(x=>signal(x)).join(' ')||sub('—');
 const group=q=>q?['no','nc','co'].map((s,i)=>q[s]?sign(['open','closed','transferPair'][i],val(q[s],0)):'').filter(Boolean).join(sep)||'—':'—';
 function rows(k){
   const d=M.delivery||{};
   if(k==='chainDelta')return d.changes?.functions||[];
   if(k==='groupDelta')return d.groups||[];
   if(k==='effort')return d.recent||[];
   return D[stages[k]?.[0]]||[]
 }
 function board(k){
   const d=M.delivery||{},c=d.counters||{},a=d.earlier||{},z=d.changes||{};
   const header= d.before?d.before+' → '+M.build:'Сборка '+M.build;
   const optsFor={protocol:[['*','Все опыты'],...Object.entries(namesOf),['given','Задан отклик']],
     priority:Object.entries(groups),
     chainDelta:[['*','Все изменения'],['lost','Потери'],['gained','Новые']],
     objectives:[['*','Все проверки'],['failed','Отказы'],['before','Прежний отказ'],['new','Другой риск'],['open','Нет ответа']],
     overlap:[['*','Все точки'],['common','Общие для всех'],['exclusive','Только одно условие'],
      ...(D.limit_membership||[]).map(q=>[q.id,q.id+' · '+count(q.failed)])],
     effort:[['*','Все операции'],...Object.entries(process),['error','Сбой']]};
   const menu=optsFor[k],which='scope_'+k;
   const active=menu?.find(x=>x[0]===opts[which])?.[0]??menu?.[0]?.[0];
   let bar=modeBar();
   if(menu)bar+=combo(which,menu,active,'Отбор');
   if(k==='release'){
     setbar(bar+spacer);
     const order=Object.keys(labels);
     const r=order.map(key=>{
       const change=z.differences?.find(v=>v.metric===key);
       let valNow=c[key],prior=a[key];
       const delta=prior==null||valNow==null?null:valNow-prior;
       const diff=delta==null?sub('—'):delta===0?sub('0'):pill((delta>0?'+':'')+delta,change?change.loss?'bad':'good':'plain');
       return tr([sign(({complete:'trial',unassigned:'open',invalid_scenarios:'alarm',calculated:'formula',approved:'trial'})[key]||'list',str(labels[key])),
                   val(prior,0),val(valNow,0),diff])
     });
     const focus=d.decision||{};
     const issue=(D.findings||[]).find(q=>('findings.'+q.id===focus.address||q.id===focus.address||
       'contract_results.'+q.id.replace(/^criterion\./,'')===focus.address&&q.section==='contract_results'));
     const address=issue&&existsTab('findings')?chip(issue.label,'receiptIssue',issue.id):mono(focus.address);
     return sheet(stats([['Функции с цепями',pctx(c.complete,c.functions)],['Сценарии',pctx(c.passed_scenarios,c.scenarios)],
       ['Расхождения проводимости',count(c.conduction?.violations)],['Потеряно цепей',count(z.lost?.length),z.lost?.length?'badtext':''],
       ['Новые цепи',count(z.gained?.length)]])+
       div(pill('Выпуск запрещён','bad')+sep+issueLabel(focus.decision)+sep+address+sep+
          sub(d.replay?.replay?'Повтор совпал':'Нет совпавшего повтора'),'actionLinks')+
       table(['Показатель',d.before?'Сборка '+d.before:'Ранее','Сборка '+M.build,'Изменение'],r,'scroll')+
       div((d.before?more('chainDelta','Изменения цепей'):'')+more('priority','Зависимости')+more('objectives','Условия')+more('effort','Время работы'),'actionLinks'),
       header+(d.before?(z.same_engine?' · Один движок':' · Движок изменился'):'')+' · '+short(d.engine)+' · Приёмку оборудования проводит владелец.')
   }
   setbar(bar+spacer+inp('Сигнал, условие, опыт'));
   const all=rows(k);
   const v=all.map((q,i)=>({...q,_row:i})).filter(q=>match(q)&&(!active||active==='*'||(
     k==='protocol'?active==='given'?q.imposed.length:q.kind===active:
     k==='priority'?active===q.group:k==='chainDelta'?q[active]?.length:
     k==='objectives'?active==='failed'?q.passed===false:active==='before'?q.purpose?.kind==='prior_failure':
            active==='new'?q.purpose?.kind==='separate_risk':q.passed==null:
     k==='overlap'?['common','exclusive'].includes(active)?q[active]:q.tests.includes(active):
     k==='effort'?active==='error'?q.state==='error':q.kind===active:true
   )));
   const row=(q,cells)=>tr(cells,'receiptDetail',k+'|'+q._row);
   if(k==='chainDelta')return sheet(page(v,['Функция','Потеряно','Добавлено','Новые препятствия','Было открыто'],q=>
     row(q,[signal(q.signal),q.lost.length?pill(items(q.lost,labels),'bad'):'—',
        q.gained.length?pill(items(q.gained,labels),'good'):'—',words(q.added_gaps.slice(0,5)),
        str(items(q.previous,problemLabels))])),header+' · Данные об исполнении и испытаниях доступны в строке функции.');
   if(k==='priority')return sheet(page(v,['Функция','Модуль','Открыто','Зависит функций','Критичных','В группе¹','Во всех группах¹'],q=>
     row(q,[signal(q.signal),mono(q.module),str(items(q.reasons,problemLabels)),val(q.affected),val(q.critical),
            q.sole?pill(count(q.sole),'alert'):val(0),val(q.one_owner?.length)])),
       '¹ Число функций, у которых препятствия относятся к одному сигналу. Перепроверка обязательна.');
   if(k==='protocol')return sheet(page(v,['Опыт','Режим','Задано','Задан отклик','Рассчитано','Совместно','Условий','Итог'],q=>
      row(q,[mono(q.id),sign(q.kind==='inputs'?'inputPair':'feedback',str(namesOf[q.kind])),
          val(q.supplied.length),q.imposed.length?pill(count(q.imposed.length),'alert'):val(0),val(q.calculated.length),val(q.combined?.length),val(q.criteria),colored(q.passed)])),
       'Заданный отклик не подтверждает действие привода. Нажмите на опыт для списка входов и перехода к событиям.');
   if(k==='overlap'){
     const p=D.limit_totals||{};
     return sheet(stats([['Условий',p.tests],['Срабатываний',p.memberships],['Разных точек',p.union],
          ['Общих',p.common],['Одиночных',p.exclusive]])+
        page(v,['Индекс','Профиль','Режим','Сеть','На ЗУ, А','Аппарат','Фаза','Ток, А','Предел, А','Запас, А','Условий'],q=>
          row(q,[mono('#'+q.point),str(q.profile),str(q.mode),str(q.area),val(q.unit),mono(q.line),mono(q.pole),val(q.current_a),val(q.limit_a),
            pill(num(q.delta,3),'bad'),val(q.tests.length)])), 'Индекс считается с нуля. Одна строка расчёта может нарушать несколько условий.')
   }
   if(k==='objectives'){
     const old=dict(d.checks?.items||[]);
     return sheet(page(v,['Опыт','Пункт','Задача','Роль','Изменение','Результат'],q=>{
       const o=old[q.id],state=o?.state==='recovered'&&!o.verified_recovery?'Результат изменён':states[o?.state];
       return row(q,[mono(q.id),mono(q.ref),str(q.risk),q.use==='condition'?pill('Условие') :sub('Диагностика'),str(state),
                  q.retired?sub('Основание снято'):colored(q.passed)])
     }),header+' · Нажмите на опыт для перехода к цитате и фактическому отказу.')
   }
   if(k==='groupDelta')return sheet(page(v,['Вход','Групп до','Групп после','Логика до','Логика после','Исполнение','Поместилось','Подтверждено'],q=>
      row(q,[signal(q.signal),val(q.before?.groups),val(q.after?.groups),group(q.before?.demand),group(q.after?.demand),
             group(q.after?.physical_demand),colored(q.after?.fits),colored(q.after?.verified)])),header+' · Показаны входы с изменившейся потребностью или назначением.');
   if(k==='effort'){
     const p=d.costs||{};
     return sheet(stats([['Заданий',p.attempts],['Сбоев заданий',p.job_errors],['Сумма, с',num(p.jobs?.sum_s,1)],['Без наложений, с',num(p.jobs?.union_s,1)],
         ['Пересечения, с',num(p.jobs?.overlap_s,1)]])+
       page(v,['Начало, UTC','Операция','Редакция','Сборка','Движок','Время, с','Задание','Воспроизведение','Модель'],q=>
       row(q,[mono(new Date(q.began).toISOString().slice(5,19).replace('T',' ')),sign('timer',str(process[q.kind])),
              val(q.revision),val(q.build),mono(short(q.engine)),val(q.seconds),
              q.state==='complete'?pill('Выполнено'):q.state==='running'?pill('В работе','alert'):pill('Ошибка','bad'),
              q.kind==='verify'?colored(q.replay):sub('—'),colored(q.passed)])),
         'Время в сводке охватывает все задания. В таблице — последние 60. Совпадение повтора не разрешает выпуск.')
   }
 }
 function detail(key){
   const [k,i]=key.split('|'),q=rows(k)[Number(i)];if(!q)return;
   let h='',title=q.id||q.signal||q.line||process[q.kind];
   if(k==='priority'||k==='chainDelta'){
     h=div(signal(q.signal),'actionLinks')+split('Один сигнал во всех группах',list(q.one_owner))+split('В выбранной группе',list(q.single))+
        split('Появились пробелы',list(q.added_gaps))+split('Исполнение',list(q.execution))+
        split('Зависимые функции',list(q.destinations))+split('Опыты',words(q.evidence))
   }else if(k==='protocol'){
     h=div(btn('События опыта','receiptTrial',key),'actionLinks')+split('Заданные положения и питание',list(q.imposed))+
       split('Вычисляет модель',list(q.calculated))+split('Совместно',list(q.combined))+
       split('Заданные входы',list(q.supplied))+split('Исполнительные команды',list(q.commanded))+split('В проверке',list(q.observed))+
       split('Условия стенда',(q.predicates||[]).map(x=>div(str(x))).join(''))+split('Исходные значения',list(q.defaulted))
   }else if(k==='objectives'){
     const a=q.purpose,p=a?.reading?.first;
     h=heading(q.risk,3)+div(chip(q.ref,'basis',q.ref)+' '+str(q.quote))+
        (q.case?div(btn(q.case,'quickCase',q.case),'actionLinks'):'')+div(str(a?.risk||q.risk))+
        (a?.prior_test?split('Сборка '+a.build,mono(a.prior_test)+sep+str(a.detected?'Условие выявило прежний отказ':'Связь с исходным отказом')):'')+
        (p?format({'Сигнал':p.signal,'Время, мс':p.t,'Контакты':+p.contacts,'Формула':+p.intent}):'')+
        split('Выходы',list(q.outputs))+(q.first?raw(q.first,'Наблюдение'):'')
   }else if(k==='overlap'){
     const entry=(D.electrical_observations||[]).find(x=>x.kind==='load'&&x.index===q.point&&x.reading?.line===q.line);
     h=format({'Индекс':q.point,'Состав':q.family,'Режим':q.mode,'Питание':q.area,'Фаза':q.pole,
        'Ток, А':num(q.current_a,4),'Предел, А':num(q.limit_a),'Запас, А':num(q.delta,4)})+
        split('Условия',q.tests.map(x=>div(mono(x))).join(''))+div((entry&&existsTab('findings')?btn('Строка '+(q.point+1),'receiptPoint',pointKey(entry)):'')+
        (D.dispatch_effects?.some(r=>r.index===q.point&&r.family===q.family)?btn('Изменение заряда','receiptRelief',key):''),'actionLinks')
   }else if(k==='groupDelta'){
     h=div(signal(q.signal),'actionLinks')+table(['Состав','До','После'],[
        tr(['Потребность',group(q.before?.demand),group(q.after?.demand)]),
        tr(['Исполнение',group(q.before?.physical_demand),group(q.after?.physical_demand)])])+
        div(btn('Контакты входов','jump','ownership|inputs'),'actionLinks')
   }else h=format({'Начало':q.began,'Редакция':q.revision,'Версия':q.plugin,'Движок':q.engine,
             'Участок':q.stage,'Длительность, с':q.seconds,'Ошибка':q.failure});
   side(title,h)
 }
 function action(t,k){
   if(t==='receiptDetail'){detail(k);return true}
   if(t==='receiptRelief'){
     const [kind,i]=k.split('|'),q=rows(kind)[Number(i)];if(!q)return true;
     opts.phaseGroup=q.family;opts.pendingRelief=q.point;hide();jump('current','relief');return true
   }
   if(t==='receiptPoint'||t==='receiptIssue'){
     opts.issueLink=k;hide();jump('findings',t==='receiptPoint'?'points':'all');return true
   }
   if(t==='receiptTrial'){
     const [kind,i]=k.split('|'),q=rows(kind)[Number(i)];if(!q)return true;
     const mode=q.kind==='bench'?'bench':'local';
     opts.trialAddress={view:'trace',mode,id:q.id};hide();jump('trace',mode);return true
   }
   return false
 }
 return {has,requires,board,action}
})();

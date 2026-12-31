/* A historical request, a changed field and a required replay are three different things. */
const reviewWindow=(()=>{
 const role={edited:'Изменено',downstream:'Зависит от правки',replay:'Общий опыт',history:'Только история',amendment:'Изменён текст'};
 const operation={added:'Добавлено',removed:'Снято',changed:'Изменено'};
 const verbs={replace:'Заменить',clarify:'Уточнить',restrict:'Ограничить',cancel:'Снять'};
 const states={pending:'На рассмотрении',confirmed:'Рассмотрено',rejected:'Отклонено',accepted:'Принято',
   observed:'Наблюдалось',disproved:'Противоречие',inconclusive:'Нет вывода'};
 const status=k=>pill(states[k]||k,k==='pending'||k==='inconclusive'?'alert':k==='disproved'?'bad':'plain');
 const sign=k=>pill(role[k]||k,k==='edited'||k==='amendment'?'info':'plain');
 const nodeName=n=>n.slice(n.indexOf('.')+1);
 const nodeLink=n=>chip(n,'windowPath',n);
 const claimLink=n=>chip(n,'basis',n);
 const datum=(v,k)=>!Object.hasOwn(v,k)?sub('отсутствует'):v[k]===null?mono('null'):mono(String(v[k]));
 const compact=(a,max=3)=>a.slice(0,max).map(mono).join('<br>')+
   (a.length>max?'<br>'+sub('Ещё '+(a.length-max)):'');
 const modeNames={logic:'Логика',inputs:'Входы',duties:'Цепи',resources:'Оборудование',
   scenarios:'Опыты',measures:'Расчёты',contracts:'Проверки',properties:'Условия',
   settings:'Параметры',external:'Граница',obligations:'Обязательства',modes:'Режимы',regions:'Область поиска'};
 const family=n=>modeNames[n.split('.')[0]]||n.split('.')[0];
 function board(k){
   const w=M.change_window,c=w?.counts||{};
   let bar=modeBar();
   const queryBar=q=>setbar(bar+spacer+inp(q));
   const range=w?('Ред. '+c.base+' → '+c.revision):'Ред. '+M.revision;
   const pending=[...M.reviews,...M.review_log];
   const receipt=x=>x.review?.reviewer||'—';
   if(k==='decisions'){
     queryBar('Пункт, решение, источник');
     const d=M.decisions.filter(v=>match(v));
     return sheet(page(d,['Пункт','Действие','Изменение','Основание','Решение владельца'],x=>tr([
        claimLink(x.target),sub('P'+x.level)+' '+str(verbs[x.action]),mono(x.id)+'<br>'+str(clipped(x.text,185)),
        str(x.locator)+'<br>'+sub(x.edition),status(x.state)],'windowDecision',x.id))||
       note('Решений нет.'),'Предложение изменяет исходное требование после принятия владельцем.')
   }
   if(k==='receipts'){
     queryBar('Сигнал, владелец, протокол');
     return sheet(page((M.witnesses||[]).filter(v=>match(v)),['Выход','Сборка','Наблюдение','Протокол','Условия','Владелец'],q=>
       tr([mono(q.signal),num(q.build),status(q.outcome),str(q.evidence),q.design_matches?sub('Исполнение совпало'):pill('Другое исполнение','alert'),
         str(q.reviewer)],'windowReceipt',q.id)),'Тем же исполнением может пользоваться новая сборка. Сравните номер и отпечаток протокола.')
   }
   if(k==='reviews'){
     queryBar('Причина, редакция, основание');
     const info=dict(w?.requests||[]);
     return sheet((w?stats([['Начало',range],['К рассмотрению',c.requests],['Пунктов',c.distinct_references],
        ['Упоминаний',c.reference_mentions],['Зависимостей',c.distinct_dependencies],['Упоминаний связей',c.dependency_mentions]]):'')+
       page(pending.filter(q=>match(q)),['От ред.','Причина пересмотра','Правки','Зависимости','Основания','Состояние'],q=>
         tr([num(q.parent),str(clipped(q.reason||q.note||q.id,166))+(info[q.id]?.diagnostic?'<br>'+sub('Затронут объём испытаний'):''),
          num(q.changed?.length),num(q.dependent?.length),num(q.requirements?.length),status(q.state)+' '+sub(receipt(q))],
          'windowReview',q.id)),'Указан объём каждого запроса при записи. Итог по началу и концу периода доступен в «Правках».')
   }
   if(!w)return sheet(note('Открытых изменений нет.'));
   const rkey='revision_'+k;
   if(k==='grounds'){
      const filters=[['*','Все основания'],['often','Повторы'],['pending','Есть предложение'],...Object.entries(role)];
      const pick=opts[rkey]||'*';
      bar+=combo(rkey,filters,pick,'Влияние');queryBar('Основание или функция');
      const list=w.sources.filter(r=>(pick==='*'||pick===r.role||pick==='often'&&r.times>1||pick==='pending'&&r.pending.length)&&match([r,src[r.ref]?.text]));
      return sheet(stats([['Период',range],['Пунктов в запросах',c.distinct_references],['Запросов',c.requests],
         ['Предложений',c.open_decisions]])+page(list,['Основание','В запросах','Влияние','Правки','Зависимости','Общие опыты','Без изменений','Результат'],
        z=>tr([mono(z.ref)+'<br>'+sub(clipped(src[z.ref]?.text||z.ref,94)),num(z.times),sign(z.role),
         num(z.changed.length),num(z.dependent.length),num(z.shared.length),num(z.unchanged),
         sourceGrade(z.ref)],'windowSource',z.ref)),'Каждое основание показано один раз. Откройте строку для перехода к исходной цитате и цепочке влияния.')
   }
   const ref=opts.windowRef||'*';
   const tags=Object.keys(modeNames).filter(f=>(k==='paths'?w.paths:w.fields).some(x=>x.node.split('.')[0]===f));
   const filter=opts[rkey]||'*';
   bar+=combo('windowRef',[['*','Все основания'],...w.sources.map(z=>[z.ref,z.ref])],ref,'Основание')+
      combo(rkey,[['*','Все виды'],...tags.map(t=>[t,modeNames[t]])],filter,'Вид записи');
   const accept=r=>(ref==='*'||r.refs.includes(ref))&&(filter==='*'||r.node.split('.')[0]===filter)&&match(r);
   if(k==='fields'){
     queryBar('Поле, старое или новое значение');
     return sheet(stats([['Период',range],['Узлов',c.edited],['Полей',c.changed_fields],
       ['Вернулись к исходному',c.unchanged_after_edits]])+
       page(w.fields.filter(accept),['Вид','Узел','Поле','Ред. '+c.base,'Ред. '+c.revision],z=>
         tr([sub(family(z.node)),mono(nodeName(z.node)),str(z.field==='*'?({added:'Добавлено',removed:'Снято'})[z.op]||'Запись':z.field),
           datum(z,'old'),datum(z,'new')+(z.unchanged_policy?'<br>'+sub('Значение по умолчанию'):'')],'windowField',String(w.fields.indexOf(z)))),
       'Отсутствующее поле отличается от нуля. Длинные значения сокращены до начала записи и отпечатка.')
   }
   const pf=opts.windowInfluence||'*';
   bar+=combo('windowInfluence',[['*','Всё влияние'],['downstream',role.downstream],['replay',role.replay],['history',role.history],['outside','Вне прямых запросов'],['restored','Вернулись к исходному'],...Object.entries(operation)],pf,'Влияние');
   queryBar('Причина, функция или проверка');
   const selected=w.paths.filter(z=>accept(z)&&(pf==='*'||pf===z.role||pf===z.op||
      pf==='outside'&&z.role==='edited'&&!z.edits||pf==='restored'&&z.role!=='edited'&&z.edits>0));
   return sheet(stats([['Период',range],['Изменено',c.edited],['Зависит',c.dependent],['Общие опыты',c.replay],
     ['Добавлено',c.operations?.added||0],['Снято',c.operations?.removed||0]])+
      page(selected,['Узел','Вид','Что изменилось','Начало пути','Участков','В запросах на правку','Пересмотров'],x=>tr([
        mono(nodeName(x.node)),sub(family(x.node)),x.op?pill(operation[x.op],'info'):sign(x.role),x.path.length?mono(x.path[0]):compact(x.shared),
        num(Math.max(x.path.length-1,0)),num(x.edits),num(x.rechecks)],'windowPath',x.node)),
      'Различия даны по двум редакциям. В запросах учитываются только открытые пересмотры. У дополнений может не быть запроса.')
 }
 function sourceGrade(key){
   const e=M.assessment?.[key];
   if(e?.status==='wrong')return pill('Расхождение','bad');
   if(e?.in_review)return pill('Пересмотр','alert');
   if(e?.status==='past')return sub('Снято');
   return sub(M.proof?.[key]?.stage||'Нет результата')
 }
 function sourceLinks(key,rows){
   const v=rows.filter(q=>q.target);
   return v.map(q=>chip(q.id,'windowDecision',q.id)).join('')+
      (rows.length!==v.length?(M.change_window?.sources.some(x=>x.ref===key)?
        chip('Пересмотры · '+(rows.length-v.length),'windowSource',key):
        rows.filter(q=>!q.target).map(q=>chip('От ред. '+q.parent,'windowReview',q.id)).join('')):'')
 }
 function action(t,n){
    if(typeof t!=='string'||!t.startsWith('window'))return false;
    const w=M.change_window;
    const req=()=>[...M.reviews,...M.review_log].find(q=>q.id===n);
    const refs=a=>a.map(claimLink).join(' ');
    const owner=v=>v?.review?format({'Владелец':v.review.reviewer,'Когда':v.review.time,'Основание':v.review.evidence,
       'Запись':v.review.note}):'';
    const renderData=(label,z,html)=>{side(label,html+raw(z));return true};
    if(t==='windowSelect'){
      const i=n.indexOf('~'),key=n.slice(0,i);
      if(!['fields','paths'].includes(key))return false;
      opts.windowRef=n.slice(i+1);opts['revision_'+key]='*';opts.windowInfluence='*';
      hide();jump('journal',key);return true
    }
    if(t==='windowReceipt'){
       const v=M.witnesses.find(x=>x.id===n);if(!v)return false;
       return renderData(v.signal,v,status(v.outcome)+format({'Протокол':v.evidence,'Проверял':v.reviewer,
          'Сборка':v.build,'SHA‑256':v.sha256,'Наблюдение':v.note}))
    }
    if(t==='windowDecision'){
       const v=M.decisions.find(x=>x.id===n);if(!v)return false;
       return renderData(n,v,status(v.state)+' '+claimLink(v.target)+
          format({'Вид':verbs[v.action],'Область':v.scope==='whole'?'Весь пункт':v.scope,'От редакции':v.proposed_on})+
          split('Предложение',div(str(v.text),'excerpt'))+split('Причина',div(str(v.reason),'excerpt'))+
          split('Источник',format({'Документ':v.source,'Редакция':v.edition,'Место':v.locator}))+owner(v))
    }
    if(t==='windowReview'){
       const q=req();if(!q)return false;
       return renderData('От редакции '+q.parent,q,status(q.state)+div(str(q.reason||q.note),'excerpt')+
         format({'Изменено':q.changed?.length,'Зависит':q.dependent?.length,'Оснований':q.requirements?.length,
             'Общих испытаний':Object.keys(q.replay||{}).length,'Параметры':q.policy?.join(' · ')||'—'})+
         split('Правки',(q.changed||[]).slice(0,15).map(k=>w?.paths.some(z=>z.node===k)?nodeLink(k):mono(k)).join(' '))+
         (q.changed?.length>15?sub('Ещё '+(q.changed.length-15)+' в данных'):'')+owner(q))
    }
    if(t==='windowSource'){
      const q=w?.sources.find(x=>x.ref===n);if(!q)return false;
      return renderData(n,q,claimLink(n)+sign(q.role)+sourceGrade(n)+
         div(str(src[n]?.text||''),'excerpt')+
         format({'В запросах':q.times,'Прямые правки':q.changed.length,'Зависимости':q.dependent.length,
           'Общие опыты':q.shared.length,'Вне пересмотра':q.unchanged})+
         (q.changed.length?chip('Изменённые поля','windowSelect','fields~'+n):'')+
         chip('Пути влияния','windowSelect','paths~'+n)+
         split('Решения',M.decisions.filter(x=>x.target===n).map(v=>chip(v.id,'windowDecision',v.id)).join(''))+
         split('Запросы',q.requests.map(id=>chip('От ред. '+M.reviews.find(x=>x.id===id)?.parent,'windowReview',id)).join(' ')))
    }
    if(t==='windowField'){
      const q=w?.fields[+n];if(!q)return false;
      return renderData(q.node,q,heading(q.field,3)+table(['Ред. '+w.counts.base,'Ред. '+w.counts.revision],[
         tr([datum(q,'old'),datum(q,'new')])])+(w.paths.some(x=>x.node===q.node)?nodeLink(q.node):'')+split('Основания',refs(q.refs)))
    }
    if(t==='windowPath'){
      const q=w?.paths.find(z=>z.node===n);if(!q)return false;
      const key=nodeName(n);
      const link=n.startsWith('logic.')&&fn[key]?chip('Функция','showFn',key):
         n.startsWith('contracts.')&&M.contracts?.some(x=>x.id===key)?chip('Критерий','openCriterion',key):'';
      const fields=w.fields.map((v,i)=>[v,i]).filter(([v])=>v.node===n);
      return renderData(n,q,(q.op?pill(operation[q.op],'info'):sign(q.role))+link+
         (q.op&&!q.edits?note('Изменение видно при сравнении редакций. В открытых запросах прямой правки этой записи нет.'):
            !q.op&&q.edits?note('Запись вернулась к исходному значению.'):'')+
         format({'Модуль':q.module||'—','Запросов с правкой':q.edits,'Пересмотров':q.rechecks})+
         split('Путь влияния',q.path.map((v,i)=>div(sub((i+1)+' · '+family(v))+' '+(v===n||!w.paths.some(a=>a.node===v)?mono(v):nodeLink(v)),'evrow')).join(''))+
         split('Общий опыт',q.shared.map(x=>mono(x)).join(' '))+
         split('Поля',fields.map(([v,i])=>chip(v.field,'windowField',String(i))).join(' '))+
         split('Основания',refs(q.refs)))
    }
    return false
 }
 return {board,action,sourceLinks}
})();

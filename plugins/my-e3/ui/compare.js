/* Compare one criterion and the whole design independently. Rejected
   candidates stay visible but have no physical or calculated metrics. */
function compareDesigns(study,base){
 const all=study.choices||[],grid=study.observations;
 const iGoal=grid?.ids?.findIndex(id=>'contract_results.'+id===study.target)??-1;
 const current=all.find(r=>r.id===opts.studyPick)||all.find(r=>r.id===M.variant)||all[0];
 opts.studyPick=current?.id;
 const length=6,at=Math.max(0,all.indexOf(current)),offset=Math.floor(at/length)*length;
 const rows=[base,...all.slice(offset,offset+length)];
 const title=trialSubject(study)||'Проверки изделия';
 const count=all.filter(q=>q.state==='computed').length;
 const ready=all.filter(r=>r.eligible).length;
 const headingText=!all.length?'Вариантов нет':ready?'Для проверки   '+ready:!count?'Расчёт не начат':'Нет прошедших вариантов';
 const metrics=[['Функции','qualified',1],['До выхода','chain',1],['Стыки','links',1],['Расхождения','failed',-1],['Открыто','pending',-1],['Корпуса','bodies',-1]].filter(([,k])=>base.metrics[k]!=null);
 const w=1310,rowH=80,start=166,last=start+(rows.length-1)*rowH,baseX=538,pitch=610/Math.max(metrics.length,1);
 const codeFor=id=>iGoal<0?undefined:grid.series.find(t=>t.id===id)?.result?.[iGoal];
 function goalStatus(r){
   if(r.id!=='BASE'&&r.state!=='computed')return ['—','caption'];
   const code=codeFor(r.id);
   return code==='+'?['Выполнено','g']:code==='-'?['Отказ','r']:code==='?'?['Неизвестно','warn']:['—','caption']
 }
 const actions=grid?.ids?cadButton('Сравнить условия','switch','checks','state'):'';
 setbar(modeBar()+(current?combo('studyPick',all.map(r=>[r.id,r.id+' · '+r.title]),current.id,'Сравнить с исходной схемой'):'')+
    actions+(current?cadButton('Основание решения','studyDetail',current.id,'findings'):'')+
    (hosted&&current?.state==='computed'&&current.id!==M.variant?cadButton('Открыть схему этого варианта','studyOpen',current.id,'control'):''));
 let s=txt(28,28,'ЦЕЛЬ','zone','start')+txt(28,57,clipped(title,98),'title','start')+
    txt(w-28,29,headingText,ready?'tech g':'tech warn','end')+
    txt(w-28,57,'Расчёт   '+count+'   ·   Остановлено до расчёта   '+(all.length-count),'caption','end')+
    ln(28,79,w-28,79,'thin')+txt(50,111,'Изменение','caption','start')+txt(411,111,'Цель','caption')+
    txt(1210,111,'Весь вариант','caption');
 metrics.forEach(([name],j)=>s+=txt(baseX+pitch*j,111,name,'caption'));
 rows.forEach((row,i)=>{
    const y=start+i*rowH,[label,colour]=goalStatus(row),computed=i===0||row.state==='computed',selected=row===current;
    const [badge,cls]=trialBadge(row);
    let art=rect(28,y-35,w-56,70,selected?'cadSelect':'hotzone',0)+
       txt(50,y-5,row.id,'zone','start')+txt(50,y+16,clipped(row.title,43),'caption','start')+
       txt(411,y+5,label,'tech '+colour)+txt(1210,y+5,badge,cls);
    if(computed)metrics.forEach(([,key,dir],j)=>{
       const cur=row.metrics?.[key],v=base.metrics[key],x=baseX+pitch*j,diff=cur==null||v==null?null:cur-v;
       art+=txt(x,y-(i?4:-5),num(cur),'tech');
       if(i)art+=txt(x,y+17,diff==null?'—':diff===0?'=':(diff>0?'+':'')+num(diff),!diff?'caption':diff*dir>0?'g':'r');
    });
    else art+=txt(baseX-35,y+4,clipped(row.reason||trialReason[row.state]||row.state,86),'warn','start');
    s+='<g data-trial="'+esc(row.id)+'">'+group(selected||!i?'studyDetail':'trialCompare',art,row.id,row.title)+'</g>';
    if(i!==rows.length-1)s+=ln(35,y+40,w-35,y+40,'thin')
 });
 let foot=last+84;
 if(current){
   const pre=current.state!=='computed',issues=(current.blocked_by||[]).map(k=>trialBlock[k]||k);
   const message=pre?current.reason||trialReason[current.state]||current.state:issues.length?issues.join('   ·   '):current.eligible?'Выполнены условия отбора':'Требуется проверка';
   s+=ln(28,foot-33,w-28,foot-33,'thin')+txt(44,foot,current.id,'zone','start')+txt(44,foot+28,clipped(message,153),current.eligible?'g':'cadOrange','start');
   if(!pre){
     const n=x=>Number.isFinite(x)?num(x):Array.isArray(x)?num(x.length):'—';
     s+=txt(44,foot+60,'Исправлено   '+n(current.recovered)+'         Новые отказы   '+n(current.new)+'         Осталось   '+n(current.repeated),'tech','start')
   }
   if(iGoal>=0&&current.state==='computed'&&existsTab('catalogue')){
      const record=grid.series.find(x=>x.id===current.id);
      if(record&&(hosted||M.variant===current.id))s+=group('studyTest',txt(w-40,foot+60,'Открыть проверку  →','cadBlue','end'),record.n+'~'+iGoal,title)
   }
 }
 draw(w,foot+(current?95:0),s,'Изменения к исходной схеме · расхождения по записям проверок · «До выхода» учитывает цепи перед выходом');
 viewLegend([['energised','Улучшение'],['denied','Ухудшение'],['selected','Выбрано']])
}

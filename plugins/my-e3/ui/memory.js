/* The electrical audit is produced by the compiler. Columns are ordered events, not a linear time axis. */
const memoryReasons={loss:'Нет питания',cancel:'Сброс',release:'Снят вход',pickup:'Включение',delayed:'Выдержка',expired:'Истекло время'};
const memoryMode={ton:'Задержка включения',tof:'Задержка отключения',edge:'Импульс',hold:'Удержание',
 latch:'Фиксация',qualify:'Подтверждение',watchdog:'Контроль времени'};
const memKey=e=>e.group+'~'+e.case;
function openMemory(name){
  opts.memPath=name;opts.memShot='';hide();jump('memory','path')
}
function memoryBoard(){
  const scope=D.memory_scope,list=D.memory_paths||[];
 let bar=modeBar();
  if(sel.memory==='motion')return apparatusLedger.board('motion');
  if(sel.memory==='lifecycle')return chronology.board('lifecycle',bar);
  if(sel.memory!=='path'||!list.length){
    setbar(bar+spacer+inp('Функция или катушка'));
    const head=stats([['Узлы',scope.cells],['Катушки',scope.coils],['Оба уровня',scope.changed],
      ['Опыты',scope.cases],['Расхождения',scope.errors]]);
    return sheet(head+page(list.filter(x=>match([x.signal,x.coils,x.supply,names[x.signal]?.title])),
      ['Функция','Действие','Питание','Уставка','Катушки','Вкл.','Выкл.','Сверка'],
      a=>tr([schemaInk.swatch(schemaInk.signal(a.signal))+mono(a.signal),str(names[a.signal]?.title),mono(a.supply),a.ms?ms(a.ms):str('—'),num(a.coils.length),
        num((a.edges.pickup||0)+(a.edges.delayed||0)),num((a.edges.cancel||0)+(a.edges.expired||0)+(a.edges.loss||0)+(a.edges.release||0)),
        a.passed===false?pill(num(a.errors),'bad'):a.passed==null?pill('Нет опыта','alert'):
          a.levels.length===2?pill('Совпало','good'):pill('Один уровень','alert')],'memPath',a.signal))+note(scope.scope),
        'Сравнение уровней в модели · выберите функцию для проверки по времени')
  }
  if(opts.memDirect&&!list.some(x=>x.signal===opts.memPath)){
    delete opts.memDirect;setbar(bar);return sheet(note('Указанного узла нет в этом варианте.',true))
  }
  const q=list.find(x=>x.signal===opts.memPath)||list.find(x=>x.errors)||list[0];
  const seq=D.memory_episodes.filter(x=>x.signal===q.signal);
  const score=x=>x.failed?4:x.changes.some(r=>r[9])?3:x.changes.length>1?2:1;
  seq.sort((a,b)=>score(b)-score(a));
  const picked=seq.find(x=>memKey(x)===opts.memShot);
  const missing=opts.memDirect&&opts.memShot&&!picked;
  delete opts.memDirect;
  const event=picked||seq[0];
  opts.memPath=q.signal;
  bar+=combo('memPath',list.map(x=>[x.signal,x.signal+' · '+(names[x.signal]?.title||'')]),q.signal,'Выход');
  if(!event||missing){
    setbar(bar);return sheet(note(missing?'Такого опыта в этом варианте нет.':'Нет полной последовательности событий.',true))
  }
  opts.memShot=memKey(event);
  setbar(bar+combo('memShot',seq.map(x=>[memKey(x),(x.group==='rig'?'Стенд':'Сценарий')+' · '+x.case+(x.failed?' ×':'')]),
    opts.memShot,'Опыт')+btn('Формула','showFn',q.signal));
  const changes=event.changes;
  const labels=[['Питание',q.supply,2],['Пуск',q.start,3]];
  if(q.reset)labels.push(['Сброс',q.reset,4]);
  if(q.trigger)labels.push(['Вход взвода',q.trigger,5]);
  labels.push(['По истории',memoryMode[q.kind]||q.kind,6],['В модели',q.output,7]);
  if(q.coils.length)labels.push(['Катушки',q.coils.length===1?q.coils[0]:'В работе / '+q.coils.length,8]);
  const col=Math.max(113,Math.min(181,720/changes.length)),left=290,right=left+col*changes.length;
  const w=Math.max(840,right+32),y=i=>146+i*51+(labels[i][2]>=6?20:0);
  const h=y(labels.length-1)+101;
  let s=txt(20,28,q.signal,'zone','start')+txt(20,53,clipped(names[q.signal]?.title,50),'title','start')+
    txt(w-20,28,event.case,'tech','end')+txt(w-20,53,(q.ms?ms(q.ms)+'  ·  ':'')+
      (event.offset_ms?'Δ '+ms(event.offset_ms)+'  ·  ':'')+num(event.steps)+' отсч.','caption','end');
  s+=ln(20,74,w-20,74,'thin')+txt(20,99,'Время, мс','caption','start');
  labels.forEach(([label,name,key],i)=>{
    const at=y(i);
    if(key===6)s+=ln(20,at-37,w-20,at-37,'thin');
    const tag=({2:schemaInk.signal(q.supply),3:'signal',4:'reset',5:'trigger',6:({ton:'onDelay',tof:'offDelay',hold:'pulse',edge:'trigger'})[q.kind]||'memory',
       7:schemaInk.signal(q.signal),8:'coil'})[key];
    s+=schemaInk.figure(tag,39,at,.95,key===6?'var(--accent)':'var(--ink)')+
       txt(69,at-4,label,key===6?'zone':'','start')+txt(69,at+14,clipped(name,27),'small','start')
  });
  changes.forEach((r,j)=>{
    const [t,frame,pwr,set,rst,trg,calc,actual,active,why]=r,mis=calc!==actual||active!==q.coils.length*calc;
    const x=left+col*j,mid=x+col/2;
    let p=rect(x+1,80,col-2,h-121,'hotzone')+txt(mid,99,num(t),'tech');
    labels.forEach(([, ,key],i)=>{
      const at=y(i),on=!!r[key],bad=key>=6&&mis;
      const coord=y=>at+(y?-12:12);
      if(bad)p+=rect(x+3,at-22,col-6,44,'failure',1);
      if(key!==8){
        const prev=j?!!changes[j-1][key]:on;
        p+=path('M'+x+' '+coord(prev)+'V'+coord(on)+'H'+(x+col),'wire '+(on?'live':'dead'));
      }else p+=schemaInk.figure('coil',mid-32,at,.84,on?'var(--safe)':'var(--muted)');
      p+=txt(key===8?mid+7:mid,at+(key===8?5:on?8:-1),key===8?r[key]+' / '+q.coils.length:r[key],bad?'tech r':on?'tech g':'small');
    });
    p+=txt(mid,h-46,memoryReasons[why]||('№ '+frame),mis?'small r':'caption');
    s+=group('memPoint',p,String(j),event.case+' · '+ms(t)+' · кадр '+frame)
  });
  s+=txt(20,h-10,'Шаг по событиям. Время указано над столбцом.','caption','start')+
    txt(w-20,h-10,event.failed?'Расхождений  '+event.failed:'Состояния совпали',event.failed?'tech r':'tech g','end');
  draw(w,h,s,'По истории питания и контактов · столбец открывает момент, ветви и катушки');
  if(opts.memFocus!=null){
    const index=opts.memFocus;delete opts.memFocus;
    if(changes[index])memoryDetail(index)
  }
}
function memoryDetail(index){
 const q=D.memory_paths.find(x=>x.signal===opts.memPath);
 const ep=D.memory_episodes.find(x=>x.signal===q.signal&&memKey(x)===opts.memShot);
 const [t,id,power,start,reset,trigger,calc,actual,count,reason]=ep.changes[index];
  const link=kind=>btn(({SET:'Пуск',RESET:'Сброс',TRIGGER:'Взвод'})[kind],'memContact',id+'|'+q.signal+'|'+kind+'|'+index);
 const timing=ep.group==='scenario'?btn('На диаграмме','atTime',timeAnchor(ep.case,q.signal,t,t)):'';
 side(q.signal+' · '+ms(t),heading(ep.case,3)+format({'Событие':memoryReasons[reason]||'Изменение входа','Питание':power,
    'Пуск':start,'Сброс':q.reset?reset:'—','Вход взвода':q.trigger?trigger:'—','По истории':calc,
   'В модели':actual,'Катушки':count+' / '+q.coils.length})+
   (existsTab('control')?split('Положение контактов · кадр '+id,link('SET')+(q.reset?link('RESET'):'')+
     (q.trigger&&q.trigger!==q.start?link('TRIGGER'):'')+timing):'')+
   split('Питание и возврат',mono(q.supply)+' · '+mono(q.pair.join(' → ')))+
   rows('Катушки',q.coils,k=>div(mono(k),'evrow'))+note(D.memory_scope.scope))
}

// Preserve the occurrence in an experiment. Several instants can reuse one frame.
function locateOccurrence(signal,id,source){
 if(!source)return null;
 const [group,caseID,idx,...rest]=String(source).split('~');
 const ep=D.memory_episodes?.find(x=>x.signal===signal&&x.group===group&&x.case===caseID);
 const row=!rest.length&&/^\d+$/.test(idx)?ep?.changes[+idx]:null;
 if(!row||row[1]!==id)return null;
 return {signal,id,group,caseID,at:row[0],index:+idx,slug:[group,caseID,idx].join('~')}
}
function showOccurrence(k){
 const [id,signal,kind,idx]=k.split('|');
 const origin=locateOccurrence(signal,+id,opts.memShot+'~'+idx);
 if(!origin)return side('Событие',note('Выбранный шаг отсутствует в этом варианте.',true));
 opts.pathLink={signal,seq:+id,branch:kind,source:origin.slug};
 hide();jump('control',kind)
}
function backToOccurrence(){
 const c=opts.occurrence;
 if(!c)return;
 opts.memPath=c.signal;opts.memShot=c.group+'~'+c.caseID;opts.memDirect=true;opts.memFocus=c.index;
 hide();jump('memory','path')
}

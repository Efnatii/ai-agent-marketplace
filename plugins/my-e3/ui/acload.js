/* Signed headroom in the compiled board and the search that selected its phases. */
const acName={split:'Раздельно',only_A:'Ввод A',only_B:'Ввод B'};
const acLeg={source:'Ввод',transfer:'Секция',load:'Отходящая'};
const acKey=x=>x.case+'~'+x.service;
function acAssignment(x){
 // Mixed-radix identifier from the compiler. Never infer currents in the browser.
 const fields=D.ac_plan.free.map(z=>z.allowed);let id=BigInt(x.index);const chosen={};
 for(let i=fields.length-1;i>=0;i--){
  const n=BigInt(fields[i].length);
  chosen[D.ac_plan.free[i].service]=fields[i][Number(id%n)];id/=n;
 }
 return chosen
}
function acBar(x){
 if(!x)return sub('·');
 const color=x.passed===false?'danger':x.passed==null?'hot':x.pole==='N'?'violet':'accent';
 const w=Math.max(0,Math.min(104,Math.round((x.use||0)*88)));
 const label=num(x.amps,3)+(x.passed==null?' ?':x.passed?'':' !');
 return '<div class="mono">'+esc(label)+'</div><svg width="108" height="8" viewBox="0 0 108 8" aria-label="'+esc(x.use==null?'Лимит не задан':pct(x.use))+'">'+
  '<title>'+esc(num(x.amps,4)+' А из '+num(x.limit,4)+' А')+'</title><rect y="2" width="88" height="4" fill="var(--edge)"/>'+
  '<rect y="1" width="'+w+'" height="6" fill="var(--'+color+')"/><path d="M88 0v8" stroke="var(--ink)"/></svg>'
}
function acBoard(){
 const mode=sel.balance,p=D.ac_plan,r=D.ac_review;
 const filter=['paths','phase'].includes(mode);
 if(!p.cases.includes(opts.acCase))opts.acCase='all';
 const show=x=>(!filter||opts.acCase==='all'||opts.acCase===x.case)&&match(x);
 setbar(modeBar()+
  (filter?combo('acCase',[['all','Все режимы'],...p.cases.map(k=>[k,k])],opts.acCase,'Режим'):'')+spacer+inp('Ветвь, режим, полюс'));
 const top=stats([['Задано режимов',num(r.cases)],['Рассмотрено',num(r.tried)+' / '+r.total],['Максимум на вводах и связи секций',pct(r.maximum)],
  ['Пути',pctx(r.paths-r.invalid_paths,r.paths)],['Превышений',num(r.failed)],['Полюса без оценки',num(r.unknown)]])+
  (r.missing.length?note(r.missing.map(x=>x.service+' · '+x.reason).join(' / '),true):'')+
  (r.consistent?'':note('После синтеза изменились расчётные значения. Выбор требует повторной проверки.',true));
 if(mode==='paths')return sheet(top+page(D.ac_paths.filter(show),['Режим','Нагрузка','Назначение','Фазы','Питание','Связь секций','Доля','До нагрузки'],x=>
  tr([mono(x.case),mono(x.branch),str(x.title),mono(x.phase),mono(x.from_section+' → '+x.section),str(x.tie?'Через секцию':'Своя секция'),str(pct(x.multiplier)),test(x.passed,'Проверено','Разрыв')],'acDetail','path~'+x.case+'~'+x.branch)),
  'Выберите нагрузку, чтобы увидеть маршрут каждого проводника до источника.');
 if(mode==='loads')return sheet(top+page(D.ac_loads.filter(show),['Нагрузка','Секция','Мощность, Вт','Коэф. мощности','THD I','Закон','Допустимо','Фаза','Основание'],x=>
  tr([mono(x.key),mono(x.section),val(x.w,3),val(x.pf,4),str(pct(x.thd)),str(({power:'P',current:'I',impedance:'Z'})[x.law]+' = const'),x.automatic?mono(x.choices.join(' · ')):sub('Задано'),mono(x.automatic?p.selected[x.service]:x.phase),references(x.refs)])),
  'Для каждого входа преобразователя показана заданная входная нагрузка. Доля нагрузки зависит от режима.');
 if(mode==='options')return sheet(top+(r.limited?note('Перебор ограничен. Показан лучший из рассчитанных вариантов.',true):'')+
  page(D.ac_trials.filter(show),['Вариант','Превышений','Режим','Аппарат','Полюс','Ток, А','Предел, А','Загрузка','Макс. N, А'],x=>
   tr([x.index===p.best.index?pill('№ '+x.index+' · в схеме','info'):mono('№ '+x.index),x.failed?pill(num(x.failed),'bad'):val(0),mono(x.case),mono(x.service),mono(x.pole),val(x.amps,4),val(x.limit,4),str(pct(x.peak)),val(x.neutral,4)],'acDetail','order~'+x.index)),p.scope);
 const groups=by(D.ac_poles.filter(x=>opts.acCase==='all'||opts.acCase===x.case),acKey)
  .map(([key,rows])=>({key,rows,h:rows[0],w:rows.filter(x=>x.delta!=null).sort((x,y)=>x.delta-y.delta)[0]}))
  .filter(x=>match(x.rows)).sort((a,b)=>p.cases.indexOf(a.h.case)-p.cases.indexOf(b.h.case)||['source','transfer','load'].indexOf(a.h.role)-['source','transfer','load'].indexOf(b.h.role));
 sheet(top+page(groups,['Режим','Источник','Аппарат','Роль','L1, А','L2, А','L3, А','N, А','Мин. запас, А'],({key,rows,h,w})=>
  tr([mono(h.case),str(acName[h.grid]),mono(h.service),str(acLeg[h.role]),...['L1','L2','L3','N'].map(pin=>acBar(rows.find(x=>x.pole===pin))),
      !w?pill('Нет данных','alert'):pill(w.pole+' · '+num(w.delta,4),w.passed===false?'bad':rows.some(x=>x.passed==null)?'alert':'good')],'acDetail','poles~'+key)),r.scope)
}
function acDetail(key){
 const [kind,k,n]=key.split('~');
 if(kind==='order'){
  const x=D.ac_trials.find(z=>z.index===k),assignment=acAssignment(x);
  return side('Раскладка № '+k,table(['Нагрузка','Вариант','В схеме'],D.ac_plan.free.map(f=>tr([mono(f.service),mono(assignment[f.service]),mono(f.chosen)])))+
   split('Закреплённые фазы',table(['Нагрузка','Фаза'],Object.entries(D.ac_plan.fixed).map(([s,v])=>tr([mono(s),mono(v)]))))+
   format({'Худший режим':x.case,'Аппарат':x.service,'Полюс':x.pole,'Загрузка':pct(x.peak),'Превышений':x.failed})+
   (x.index===D.ac_plan.best.index?btn('Проверить выбранный режим','acMode',x.case):note('Полные пути рассчитаны для варианта в схеме.'))+raw(x))
 }
 if(kind==='path'){
  const x=D.ac_paths.find(t=>t.case===k&&t.branch===n);
  return side(k+' · '+n,heading(x.title,3)+x.poles.map(v=>split(v.pole+' · '+v.source,test(v.passed,'Источник подтверждён','Проверить путь')+
   table(['Ход','Участок'],[v.source,...v.edges,v.end].map((e,i)=>tr([num(i+1),mono(e)])))+sub('Источники · '+(v.origins.join(' · ')||'нет')))).join('')+references(x.refs)+raw(x))
 }
 const group=D.ac_poles.filter(x=>x.case===k&&x.service===n),h=group[0];
 const links=D.ac_paths.filter(x=>x.case===k&&(x.service===n||x.poles.some(p=>p.edges.some(e=>e.startsWith(n+'.')))));
 side(k+' · '+n,table(['Полюс','Ток, А','Предел','Запас','Состояние'],group.map(x=>tr([mono(x.pole),val(x.amps,4),val(x.limit,4),val(x.delta,4),test(x.passed,'В норме','Превышен')])) )+
  split('Присоединения',links.map(x=>chip(x.branch+' · '+x.phase,'acDetail','path~'+k+'~'+x.branch)).join('')||sub('В этом режиме подключений нет'))+
  split('Основания',references(h.refs))+raw(group))
}

function acDiagram(){
 const cases=D.ac_plan.cases,values=M.modules.flatMap(b=>b.modes||[]).filter(q=>q.category==='ac_case');
 const mode=(values.find(q=>q.id===opts.acCase)||values.find(q=>q.values.grid==='split')||values[0]);
 const list=dutyList(), entries=list.filter(v=>v.class==='entry').sort((a,b)=>a.zone.localeCompare(b.zone));
 const tie=list.find(v=>v.class==='tie'),grid=mode.values.grid,both=entries.length===2;
 opts.acCase=mode.id;
 const c=690,gap=265,top=184,width=c*2, poles=D.ac_poles.filter(v=>v.case===mode.id);
 const paths=D.ac_paths.filter(x=>x.case===mode.id);
 const live=k=>grid==='split'||grid.endsWith(k);
 const ink=b=>b?'var(--ink)':'var(--muted)';
 const line=(x,y,h,v,b=true)=>ln(x,y,h,v,b?'wire':'wire faint');
 const tag=v=>clipped(v.tag||v.id,16);
 const has=(v,kind)=>D.network.devices.some(x=>x.service===v.id&&x.kind===kind);
 const peak=id=>poles.filter(x=>x.service===id).sort((a,b)=>(b.use||0)-(a.use||0))[0];
 const amps=v=>v?num(v.amps,2)+' А · '+v.pole+(v.passed==null?' ?':v.passed?'':' !'):'нет расчёта';
 const tone=v=>v?.passed===false?'r':v?.passed==null?'caption':'tech';
 const fuse=(kind,x,y,vertical=false,b=true)=>syms[kind]?glyph(kind,x,y,2,vertical,ink(b)):
  rect(x-16,y-16,32,32)+txt(x,y+4,kind==='breaker'?'QF':kind==='fuse'?'FU':'K','caption');
 const onbus=(v,k)=>v.zone===k&&!['entry','tie','pe','dc_bank'].includes(v.class);
 const axis=zone=>both?c+(zone==='A'?-gap:gap):c;
 const lowest=Math.max(0,...entries.map(v=>list.filter(d=>onbus(d,v.zone)).length));
 const y0=top+97,itemHeight=70,lower=y0+itemHeight*lowest;
 const banks=(D.network.banks||[]).filter(z=>z.selected);
 const h=lower+banks.length*100+55;
 setbar(modeBar()+
  combo('acCase',values.map(q=>[q.id,q.title]),mode.id,'Режим')+
  combo('boardRoute',[['','Перейти к ветви…'],...list.map(x=>[x.id,(x.tag||x.id)+' · '+x.title])],'','Открыть ветвь')+
  cadButton('Запас по полюсам','acMode',mode.id,'balance'));
 let s=txt(22,27,clipped(mode.title,39),'zone','start')+
   txt(width-22,27,num(mode.values.v_ll)+' / '+num(mode.values.v_ln)+' В','tech','end');
 const feedYs=(side)=>banks.map((b,i)=>b.selected.feeds.includes(side)?lower+100*i:null).filter(x=>x!==null);
 for(const v of entries){
   const x=axis(v.zone),side=both?(v.zone==='A'?-1:1):1,align=side>0?'start':'end';
   const out=list.filter(d=>onbus(d,v.zone)),energized=live(v.zone),p=peak(v.id);
   const yEnd=Math.max(top,...feedYs(v.zone),y0+(out.length-1)*itemHeight);
   s+=group('duty',txt(x,43,clipped(v.title,31),'title')+line(x,56,x,85,energized)+
     (energized?tri(x,71,90):'')+fuse('breaker',x,101,true,energized)+line(x,117,x,top,energized)+
     txt(x+side*27,98,tag(v)+' · '+v.poles+'P','tech',align)+
     txt(x+side*27,119,energized?amps(p):'Отключён',tone(p),align)+
     txt(x+side*27,top+5,'Секция '+v.zone,'zone',align)+ln(x,top,x,yEnd+14,'wire bus')+
     rect(x-19,55,38,81,'hotzone'),v.id,v.title);
   out.forEach((d,i)=>{
     const y=y0+i*itemHeight,j=x+side*84,to=x+side*166;
     const r=paths.find(t=>t.branch===d.id),aa=peak(d.id);
     const active=r?.passed===true,known=has(d,'breaker');
     const status=active?amps(aa):d.class==='spare'&&!r?'Резерв':r?'Проверить путь':'Нет расчёта';
     let segment=dot(x,y)+line(x,y,j-side*16,y,active)+
      (known?fuse('breaker',j,y,false,active):rect(j-16,y-11,32,22)+txt(j,y+4,'…','caption'))+
      line(j+side*16,y,to,y,active)+tri(to,y,side<0?180:0,ink(active))+
      txt(j,y-15,tag(d),'tech')+txt(j,y+21,r?.phase||d.phase,'caption')+
      txt(to+side*10,y-4,clipped(d.title,28),'title',align)+txt(to+side*10,y+17,status,tone(aa),align)+
      rect(side<0?x-405:x,y-28,405,56,'hotzone');
     s+=group('duty',segment,d.id,d.title)
   })
 }
 if(both&&tie){
  const on=grid!=='split',k=tie.id,y=top,m=has(tie,'contactor'),left=c-(m?76:0),p=peak(k);
  s+=group('duty',dot(c-gap,y)+dot(c+gap,y)+line(c-gap,y,left-16,y,on)+fuse('breaker',left,y,false,on)+
    (m?line(left+16,y,c+60,y,on)+fuse('contact_no',c+76,y,false,on):'')+
    line(m?c+92:left+16,y,c+gap,y,on)+txt(c,y-58,clipped(tie.title,28),'title')+
    txt(left,y-17,tag(tie),'tech')+(m?txt(c+76,y-17,'Контактор','tech'):'')+
    txt(c,y+32,on?amps(p):'Разомкнуто',tone(p))+rect(c-125,y-48,250,90,'hotzone'),k,tie.title)
 }
 banks.forEach((b,i)=>{
  const y=lower+100*i,v=DUTY[b.id];if(!v)return;
  const middle=both?c:c+317;
  let branch='',connected=0;
  for(const side of b.selected.feeds){
   const x=axis(side),direction=x<middle?1:-1;
   if(!entries.some(e=>e.zone===side))continue;
   connected++;
   const pathRow=paths.find(p=>p.branch===b.id+'.'+side);
   const q=x+direction*44,j=x+direction*115,di=x+direction*183;
   const mirror=(center,h)=>direction>0?h:'<g transform="translate('+(2*center)+' 0) scale(-1 1)">'+h+'</g>';
   const converter=syms.g737_convert_rectifier?mirror(j,glyph('g737_convert_rectifier',j,y,2,true)):rect(j-24,y-14,48,28)+txt(j,y+4,'AC/DC','caption');
   const diode=devices[b.id+'.OR_'+side]?.kind==='diode';
   branch+=dot(x,y)+ln(x,y,q-direction*16,y)+fuse('fuse',q,y)+ln(q+direction*16,y,j-direction*24,y)+converter+
    txt(q,y-20,pathRow?.phase||'','caption')+txt(j,y-24,clipped(b.selected.source,13),'tech')+
    (diode?ln(j+direction*24,y,di-direction*16,y)+
      (syms.g730_diode?mirror(di,glyph('g730_diode',di,y,2,true)):rect(di-16,y-10,32,20)+txt(di,y+4,'OR','caption'))+
      ln(di+direction*16,y,middle,y):ln(j+direction*24,y,middle,y))
  }
  if(connected)s+=group('duty',branch+(connected>1?dot(middle,y):'')+edge(middle,y,middle,y+32)+txt(middle,y+53,clipped(v.title,31)+' · 24 В','title'),v.id,v.title)
 });
 const open=D.ac_review.invalid_paths||D.ac_review.missing.length;
 draw(width,h,s,'Схема по назначениям · УГО в исходном положении. '+(open?'Есть непроверенные нагрузки. ':'')+'Выберите аппарат для просмотра полюсов и оснований.')
}

// Interactive projections of the immutable build. The browser never recompiles it.
const CanvasViews=(()=>{
 const navy=dark,mint='var(--good)',ice='var(--mint)',steel='var(--blue)',amber='var(--amber)',red=danger;
 const soft='var(--line)',slate=muted;
 const T=(x,y,s,sz=13,color=navy,anchor='middle',weight=580,mono=false)=>txt(x,y,s,sz,color,anchor,weight,mono);
 const cap=(x,y,str)=>T(x,y,str,11.5,slate,'start',650);
 const cmd=(a,title,val='')=>`<button type="button" data-cmd="${a}" data-value="${H(val)}">${H(title)}</button>`;
 const action=(a,id,body,t='')=>`<g tabindex="0" role="button" data-cmd="${a}" data-value="${H(id)}" aria-label="${H(t||id)}"><title>${H(t||id)}</title>${body}</g>`;
 const path=(d,color=soft,w=1.6)=>`<path d="${d}" stroke="${color}" stroke-width="${w}" fill="none" stroke-linejoin="miter"/>`;
 const field=(s,b)=>`<span class="field">${H(s)} ${b}</span>`;
 const chip=(s,n,cl='')=>`<span class="chip ${cl}">${H(s)}<b>${H(n)}</b></span>`;
 const gap='<i class="division"></i>';
 const blank=(s,note='',extra='')=>({art:T(0,0,s,17,slate),tools:extra,note:H(note)});
 const numState=(i,act,l)=>choice(act,F.rows.map((u,k)=>[k,'№ '+k]),i,l);
 const group=(html,sel)=>{const t=document.createElement('template');t.innerHTML=html;return t.content.querySelector(sel)};
 const inner=(html,sel)=>group(html,sel)?.innerHTML||'';
 const readingPage=(caption,body)=>body?`<div data-reading="${H(caption)}">${body}</div>`:'';
 const groups={overview:'Область и ограничения',review:'Статистика и связи',logic:'Состав функций',trace:'Параметры и история сборок',
   time:'Критерии выдержки',power:'Точки сети и расчёт',transfer:'Условия испытаний',library:'Способы реализации',
   reserve:'Границы и допуски',ledger:'Все требования',faults:'Все испытания'};
 function side(html){
   const tmpl=document.createElement('template');tmpl.innerHTML=html;
   const part=tmpl.content.querySelector('.split');
   if(!part)return html;
   const context=part.lastElementChild.innerHTML,data=part.firstElementChild;
   const notes=[...tmpl.content.children].filter(x=>x!==part&&x.matches('.flag')).map(x=>x.outerHTML);
   data.querySelectorAll('.cards,.viz,.switch,.overview-flow').forEach(el=>el.remove());
   let more=data.innerHTML;
   if(tab==='sensor')more='';
   return context+notes.join('')+readingPage(groups[tab]||'Дополнительные данные',more)
 }
 const inspector=fn=>()=>side(fn());
 const tone=status=>({passed:mint,failed:red,rejected:red,open:amber,skipped:slate})[status]||slate;
 function activeRow(){
   const inputs=F.rows[row]?.inputs||{},c=d.continuity?.normal[row];
   const names=D.inputs.filter(k=>inputs[k]).join(' · ');
   return pad(`<h2>Состояние № ${row}</h2><p>${H(names||'Все входы сняты')}</p>`+
    table(['Сигнал','Задано','Схема'],D.order.map(n=>{
      const b=F.rows[row].expected[n],a=c?.outputs[n];
      return tr([H(n),Number(b),a==null?'—':badge(Number(a),a===b?'good':'danger')])
    }).join(''))+button('rowDiagram',row,'Показать на схеме','primary'))
 }
 let labelsVisible=false,outputFilter='';
 function outputGroups(){
   const groups=new Map();
   for(const [key,frame] of Object.entries(d?.continuity?.normal||{})){
     const i=Number(key);
     if(!F.rows[i])continue;
     for(const id of D.order){
       const value=frame?.outputs?.[id];
       if(![0,1,false,true].includes(value))continue;
       const key=JSON.stringify([id,Number(value)]);
       if(!groups.has(key))groups.set(key,{label:id+' = '+Number(value),indices:[]});
       groups.get(key).indices.push(i)
     }
   }
   return groups
 }
 function selectOutput(key){
   const group=outputGroups().get(key);
   outputFilter=group?key:'';
   if(group&&!group.indices.includes(row))row=pos=group.indices[0];
   element='';Devices.stopTest()
 }
 function schematic(){
   const src=view==='rack'?rack():drawCircuit(!labelsVisible);
   const dims=group(src,'svg').getAttribute('viewBox').split(' ').map(Number);
   const art=inner(src,'#plane')+(motion?recordedStrip(dims[2],dims[3]):'');
   let toggle=tabs('view',{line:'Цепи',rack:'Корпуса'},view);
   const groups=motion||restSigns||view!=='line'?new Map():outputGroups();
   if(groups.size&&!groups.get(outputFilter)?.indices.includes(row))outputFilter='';
   const filter=groups.size?choice('outputGroup',[['','Все выходы'],...[...groups].map(([k,g])=>[k,g.label+' · '+g.indices.length])],outputFilter,'Состояние выхода'):'';
   let tools=toggle+gap+(restSigns&&view==='line'?'':filter+field('Входы',stateChoice(groups.get(outputFilter)?.indices)));
   if(motion){
     const m=motion;
     const f=m.powerTrace?.find(x=>x[0]===Math.round(m.frame.ms*1000));
     tools=button('backTime','','← '+m.record.title)+(m.times.length>1?cmd('play',playing?'Ⅱ Пауза':'▶ По событиям'):'')+button('step','-1','‹','compact','Предыдущее событие')+
       choice('stamp',m.times.map(x=>[x,fmt(x)+' мс']),m.frame.ms,'Время события')+button('step','1','›','compact','Следующее событие')+
       (f?chip('Ток',fmt(f[1])+' мА',f[3]?'bad':'')+chip('Шина',fmt(f[2]/1000,4)+' В'):'')+button('steady','','К режимам');
   }else tools+=view==='line'?cmd('rest',restSigns?'Вернуть режим':'Исходные УГО')+cmd('labels',labelsVisible?'Скрыть выводы':'Показать выводы'):chip('Реле',q.metrics.housings);
   tools+=Devices.testTools();
   if(!restSigns&&!motion&&Engineering.can('scope')&&view==='line'&&d.waves.cases.some(t=>t.row===row))tools+=cmd('startCase','Пуск № '+row+' →');
   const note=view==='rack'?chip('Ширина',fmt(q.metrics.width)+' мм'):!motion&&restSigns?'Нормальное положение · без расчётной подсветки':klegend([live,motion?'Есть путь':'Есть ток'],[wire,motion?'Нет пути':'Без тока'],...(element?[[amber,'Выбор']]:[]));
   return {id:'circuit-'+v+'-'+view+'-'+labelsVisible+'-'+(motion?'motion':'still'),art,tools,note,title:element?'Свойства · '+element:'Состав · '+short(v),
     command:k=>{if(k==='exercise'){Devices.testMode();display()}if(k==='undoInput'){Devices.undo();display()}if(k==='rest'){Devices.stopTest();restSigns=!restSigns;display()}if(k==='play')toggleReplay();if(k==='startCase'){Engineering.showStartup(row);return}if(k==='labels'){labelsVisible=!labelsVisible;display()}},
     details:()=> (motion?motionBar():restSigns&&view==='line'?flag('На поле исходные положения. В свойствах — значения режима № '+row+'.'):'')+(element?partPanel(element):overviewPanel())}
 }
 function tree(){
   if(!C.length)return blank('Ветвей пока нет','',button('go','review','Причины'));
   const roots=new Map(),nodes=[],forks=new Map(),byId=new Map(C.map(x=>[x.id,x]));
   for(const x of C){
     if(!x.parent&&!roots.has(x.tree_id))roots.set(x.tree_id,{id:x.tree_id,group:roots.size+1});
     const key=x.parent||x.tree_id;
     if(!forks.has(key))forks.set(key,[]);
     forks.get(key).push(x)
   }
   const start={id:'@root'};forks.set(start.id,[...roots.values()]);
   const track=new Set(),visited=new Set();
   let sel=q;while(sel&&!track.has(sel.id)){track.add(sel.id);if(!sel.parent)track.add(sel.tree_id);sel=byId.get(sel.parent)}
   // Compact, ordered left-to-right lanes. Each leaf occupies one row. Branches
   // retain the same coordinates when a sibling or the failed root is inspected.
   const X=[0,175,364],wid=[126,122,246],next=306;
   const xx=level=>X[level]??X[2]+(level-2)*next;
   let last=0;
   function assign(r,level){
     if(visited.has(r.id))return null;
     visited.add(r.id);
     const kids=(forks.get(r.id)||[]).map(k=>assign(k,level+1)).filter(Boolean);
     const y=kids.length?(kids[0].y+kids.at(-1).y)/2:last;
     if(!kids.length)last+=37;
     const node={r,x:xx(level),y,w:wid[Math.min(level,2)],kids};
     nodes.push(node);return node
   }
   assign(start,0);
   let lines='',hot='',body='';
   for(const {r,x,y,w,kids}of nodes){
     for(const k of kids){
       const x1=x+w,mid=(x1+k.x)/2;
       const p=`M${x1} ${y}H${mid}V${k.y}H${k.x}`;
       if(track.has(k.r.id))hot+=path(p,live,2.05);else lines+=path(p,'var(--lead)',1.25)
     }
     if(r.group||r===start){
       const origin=r===start;
       const t=origin?'Логика':'Ветвь '+r.group;
       const selected=origin||track.has(r.id);
       body+=rect(x,y-15,w,30,0,selected?'var(--lit)':'var(--plate)',selected?live:soft)+
         T(x+w/2,y+4.5,t.toUpperCase(),13,selected?live:navy,'middle',650,true);
       continue
     }
     const on=v===r.id,lead=S.leader===r.id,trail=track.has(r.id),c=tone(r.state);
     const tag=r.same_as?'=':({passed:'✓',skipped:'–',rejected:'×',open:'?'})[r.state]||'·';
     const method=r.branches.map(k=>({priority:'Цели',width:'Ширина',cascade:'Питание',synchronize:'Фронты',quiet:'Индикация',opposite:'Инверсия',balance:'Задержки',feedback:'Повтор',substitute:'Замена',separate:'Разделение'})[k]||methods[k]||k).join(' · ');
     let a=rect(x,y-14,w,28,0,on?'var(--lit)':'var(--plate)',on||trail?live:soft,'frame'+(on?' picked':''));
     a+=line(x+1.5,y-13,x+1.5,y+13,c,3)+T(x+16,y+4.5,tag,14,c,'middle',680)+
          T(x+31,y+4.5,short(r.id),13.3,on?live:navy,'start',680,true);
     a+=line(x+58,y-8,x+58,y+8,soft,1)+T(x+68,y+4.5,crop(method,lead?22:25),12.9,r.state==='skipped'?slate:navy,'start',on?650:480);
     if(lead)a+=path(`M${x+w-18} ${y-6}h10v12l-5 -3.5 -5 3.5Z`,mint,1.5);
     body+=clickable('jump',r.id,a,short(r.id)+' · '+textMethod(r)+'\n'+(names[r.state]||r.state)+(r.issues.length?'\n'+cause(r.issues[0]):''))
   }
   return {art:lines+hot+body,id:'tree',title:short(v)+' · '+(q?names[q.state]:'Вариант'),
     tools:chip('Ветвей',C.length)+chip('Испытано',S.unique||0)+chip('Прошли',S.passed||0,'good-text')+gap+cmd('here','К ветви '+short(v))+
      (net?button('go','circuit','Схема →'):S.leader?cmd('returnLeader','К '+short(S.leader)):''),
     note:klegend([mint,'Прошёл'],[red,'Отклонён'],[amber,'Проверить'],[slate,'Пропуск']),
     details:()=>q?branchBody(q)+readingPage('Условия поиска',searchBasis()):pad('Вариант не выбран')}
 }
 function states(){
   const count=F.rows.length,n=D.inputs.length,outs=D.order,total=n+outs.length;
   if(!count)return blank('Нет комбинаций');
   const w=Math.max(46,Math.min(112,7.6*Math.max(...D.inputs.concat(outs).map(k=>k.length))+10));
   const cards=count>96?4:count>32?2:1,rows=Math.ceil(count/cards),dx=w*total+50,dy=21;
   let body='',bad=0;
   for(let b=0;b<cards;b++){
     const x=b*(dx+28);
     const col=i=>x+38+i*w+(i>=n?12:0);
     body+=T(x+38+n*w/2,13,'Входы',13,steel)+T(col(n)+outs.length*w/2,13,'Выходы',13,mint);
     body+=line(col(0),22,col(n)-14,22,'var(--blue)')+line(col(n),22,col(total)-2,22,'var(--good)');
     body+=T(x+16,42,'№',11,slate);
     D.inputs.concat(outs).forEach((k,i)=>body+=T(col(i)+w/2,42,crop(k,14),12,i>=n?mint:steel,'middle',650,true));
     for(let i=b*rows;i<Math.min((b+1)*rows,count);i++){
       const f=F.rows[i],z=d.continuity.normal[i]?.outputs,yy=48+(i%rows)*dy;
       let g=T(x+16,yy+14,i,12.4,i===row?navy:slate,'middle',i===row?750:500,true);
       for(let j=0;j<total;j++){
         const arg=j<n,k=arg?D.inputs[j]:outs[j-n],val=arg?f.inputs[k]:z?.[k],mismatch=!arg&&val!=null&&f.expected[k]!==val;
         if(mismatch)bad++;
         const fill=mismatch?'var(--danger)':val?arg?'var(--sky)':'var(--mint)':'var(--empty)';
         g+=rect(col(j),yy,w-2,dy-2,2,fill,'none')+
           T(col(j)+(w-2)/2,yy+14,val==null?'–':Number(val),12.6,mismatch?red:val?arg?'var(--blue)':'var(--good)':'var(--quiet)','middle',val?670:500,true)
       }
       g+=rect(x,yy-.5,dx,dy-1,3,'transparent',row===i?mint:'transparent','frame'+(row===i?' picked':''));
       body+=action('state',i,g,'№ '+i+' · '+outs.filter(k=>z?.[k]).join(' · '))
     }
   }
   return {art:body,id:'states-'+count,title:'Входы и выходы',
     tools:field('Состояние',numState(row,'row','Номер комбинации'))+chip('Из',count)+chip('Расхождений',bad,bad?'bad':'good-text')+button('rowDiagram',row,'На схему →'),
     note:klegend(['var(--blue)','Вход 1'],['var(--good)','Выход 1'],['var(--bad)','Расхождение']),
     details:activeRow,command:(k,i)=>{if(k==='state'){row=+i;element='';Studio.inspect()}}}
 }
 // Group cells of equal colour into a single path. A 256 × 256 matrix has
 // a constant number of hit targets, even at maximum scale.
 function matrix(n,selected,cell,tip,onPick,labels=null){
   const timing=!!labels;
   const size=timing?34:n>128?7:n>64?9:n>32?12:n>16?22:n>8?39:66;
   const width=size*n,delta=size<=10?.45:1;
   const [i0,j0]=selected||[-1,-1],paints=new Map();
   let art='',glyphs='';
   const freq=timing?1:Math.max(1,Math.ceil(27/size));
   for(let i=0;i<n;i++){
     const y=(i+.5)*size,lab=timing?crop(symbol(labels[i]),16):i;
     if(i%freq===0||i===i0||i===j0){
       const near=p=>i!==p&&Math.abs(i-p)*size<18;
       if(timing||i===i0||i%freq===0&&!near(i0))art+=T(-10,y+4.5,lab,13,i===i0?mint:slate,'end',i===i0?760:500,true);
       if(timing)art+=`<g transform="translate(${y-3}, -9) rotate(-53)">${T(0,0,lab,13,i===j0?mint:slate,'start',i===j0?760:500,true)}</g>`;
       else if(i===j0||i%freq===0&&!near(j0))art+=T(y,-10,lab,13,i===j0?mint:slate,'middle',i===j0?750:510,true)
     }
     for(let j=0;j<n;j++){
       const [color,num,ink]=cell(i,j);
       if(!paints.has(color))paints.set(color,[]);
       paints.get(color).push(`M${j*size} ${i*size}h${size-delta}v${size-delta}h-${size-delta}z`);
       if(num!=null&&size>=20)glyphs+=T((j+.5)*size-.5,y+4,num,Math.min(13,1.55*(size-5)/Math.max(1,String(num).length)),ink||navy,'middle',590,true)
     }
   }
   art+=rect(0,0,width,width,0,'var(--canvas)','none');
   for(const [color,list]of paints)art+=`<path fill="${color}" d="${list.join('')}"/>`;
   art+=glyphs;
   if(i0>=0&&j0>=0&&i0<n&&j0<n){
     art+=rect(-.5,i0*size-.5,width,size,0,'none','var(--axis)')+
       rect(j0*size-.5,-.5,size,width,0,'none','var(--axis)')+
       `<rect x="${j0*size-.5}" y="${i0*size-.5}" width="${size}" height="${size}" fill="none" stroke="var(--focus)" stroke-width="2.1" class="picked"/>`
   }
   art+=`<rect x="0" y="0" width="${width}" height="${width}" class="matrix-hit" fill="transparent"/>`;
   const at=e=>{
     if(!e.target.classList.contains('matrix-hit'))return null;
     const m=e.target.getScreenCTM(),pt=new DOMPoint(e.clientX,e.clientY).matrixTransform(m.inverse());
     const i=Math.floor(pt.y/size),j=Math.floor(pt.x/size);
     return i>=0&&i<n&&j>=0&&j<n?[i,j]:null
   };
   return {art,size,maxZoom:timing?1.5:n<=8?1.17:1.5,
      hover:e=>{const p=at(e);if(!p){resetTip();return}tooltip(e,tip(...p))},
      pick:e=>{const p=at(e);if(!p)return false;resetTip();onPick(...p);return true}}
 }
 function times(){
   if(tableMode==='timer'&&D.timers.length)return timingSetup();
   const opts={normal:'Пуск'};
   if(d.matrix?.modes.length>1)opts.gap='Пауза';
   if(d.transfers?.matrix)opts.transfer='Переключение';
   if(!opts[show])show='normal';
   const m=activeTime();
   if(!m?.labels?.length||!m.matrix)return blank('Нет совместных событий');
   if(!m.matrix[heat[0]]||heat[1]<0||heat[1]>=m.labels.length)
     heat=[0,Math.max(0,m.matrix[0].findLastIndex(Boolean))];
   const [a,b]=heat,c=m.matrix[a][b],list=m.labels.map((x,i)=>[i,symbol(x)]);
   const grid0=matrix(m.labels.length,heat,(i,j)=>{
     const r=m.matrix[i][j];if(!r)return ['var(--empty)',null];
     const x=r.predicted?.[1]??0;
     return [!r.ok?'var(--danger)':i===j?'var(--line)':x>0?'var(--mint)':x<0?'var(--sky)':'var(--module)',r.ok?fmt(x,1):'!',r.ok?navy:red]
   },(i,j)=>pairText(m,i,j),(i,j)=>{heat=[i,j];Studio.inspect()},m.labels);
   const readout=c?chip('Расчёт',span(c.predicted)+' мс')+chip('Симуляция',span(c.observed)+' мс',c.ok?'good-text':'bad'):chip('Нет пары','');
   return {...grid0,id:'time-'+show+'-'+v,title:'Интервал',tools:tabs('show',opts,show)+gap+
     choice('startPoint',list,a,'От события')+' → '+choice('endPoint',list,b,'До события')+gap+readout+
     (D.timers.length?cmd('timer','Выдержка'):''),
     note:klegend(['var(--blue)','Раньше'],['var(--good)','Позже'],['var(--bad)','Расхождение'])+'<span>Макс. · мс</span>',
     details:()=>side(timing()),command:k=>{if(k==='timer')runUI('tableMode','timer')}}
 }
 function transitions(){
   const t=d.transfers,n=F.rows.length;
   if(shot!=null||!t?.index?.length||n<2)return startTrace();
   const count=n*(n-1),batches=Math.ceil(t.index.length/count);
   if(corner>=batches)corner=0;
   const get=(a,b)=>a===b?undefined:t.index[posId(a,b,n)]?.[1];
   if(!pair||get(...pair)==null){
     const first=t.index.slice(corner*count,(corner+1)*count);
     const fail=first.findIndex(x=>x[1]===2),warn=first.findIndex(x=>x[1]===1);
     pair=endpoints(fail>=0?fail:Math.max(0,warn),n)
   }
   const [a,b]=pair,z=get(a,b),curves=t.switching?.curves?.filter(r=>r.corner===corner&&r.start!==r.end)||[];
   const faultSet=new Set(curves.filter(r=>r.points.some(p=>p[3])).map(r=>r.start*n+r.end));
   const curve=curves.find(r=>r.start===a&&r.end===b),bad=faultSet.has(a*n+b);
   const peak=curve?Math.max(...curve.points.map(k=>k[1])):null;
   const grid0=matrix(n,pair,(i,j)=>{
     const k=get(i,j);
     return [['var(--heatOk)','var(--amber)',red][k]||'var(--empty)',n<=16?['✓','!','×'][k]||'–':null,k===1||k===2?'var(--solid-ink)':navy]
   },(i,j)=>'№ '+i+' → № '+j+'\n'+(i===j?'Без смены':transferName(get(i,j))+(faultSet.has(i*n+j)?' · Ограничение питания':'')),
     (i,j)=>{if(get(i,j)!=null){powerCell=null;pair=[i,j];shot=null;Studio.inspect()}});
   if(faultSet.size){
     const r=grid0.size;
     let marks='';
     for(const code of faultSet){
       const px=(code%n+1)*r-1,py=Math.floor(code/n)*r;
       marks+='M'+px+' '+py+'h-'+(r*.64)+'l'+r*.64+' '+r*.64+'z'
     }
     grid0.art+='<path class="supply-flags" d="'+marks+'" pointer-events="none" stroke="var(--canvas)" stroke-width=".5" fill="'+red+'"/>'
   }
   const cfg=batches>1?choice('corner',Array.from({length:batches},(_,i)=>[i,'Границы '+(i+1)]),corner,'Границы'):'';
   return {...grid0,id:'transfer-'+n,title:'Переход '+a+' → '+b,
     tools:cfg+numState(a,'pairA','Исходное состояние')+' → '+numState(b,'pairB','Конечное состояние')+
       chip('',transferName(z),['good-text','caution','bad'][z])+gap+(curve?chip('Пик',fmt(peak)+' мА',bad?'bad':'')+cmd('electric','Ток и напряжение →'):'')+chip('Проверено',fmt(t.count)+' / '+fmt(t.total))+
       cmd('startup','Пуск и снятие питания')+button('go','scope','Осциллограммы'),
     details:()=> (curve?pad(kv('Пик тока',fmt(peak,5)+' мА')+kv('Предел',fmt(D.supply.limit_ma)+' мА')+
         (bad?flag('Нарушено ограничение питания','danger'):'')+cmd('electric','Ток и напряжение →')):'')+side(transferView()),
     note:klegend(['var(--good)','Логика'],['var(--amber)','Замечание'],[red,'Ошибка'],...(faultSet.size?[[red,'◥ Питание · '+faultSet.size]]:[]),['var(--line)','Нет пары']),
     command:k=>{if(k==='startup')runUI('transView','start');
       if(k==='electric'&&curve){powerCell={variant:v,start:a,end:b,corner};powerMode='switch';runUI('go','pulse')}}}
 }
 function power(){
   const s=d.transfers?.switching;
   const toggle=s?.curves?.length?tabs('powerMode',{switch:'Переключение',steady:'Установившийся режим'},powerMode):'';
   if(!toggle||powerMode==='steady'){
     const x=d.dc,point=x.matrix.find(z=>z.key===dcKey)||x.matrix[0],vals=x.readings.map(z=>z[point.key]),lim=point.key==='feed'?D.supply.limit_ma:null;
     const highest=Math.max(1,...vals,lim||0),step=Math.min(64,Math.max(8,920/vals.length)),W=step*vals.length;
     let art='';
     for(let i=0;i<=4;i++){const y=i*92;art+=line(0,y,W,y,soft,1)+T(-8,y+4,fmt(highest*(4-i)/4,2),12,slate,'end')}
     vals.forEach((u,i)=>{
       const h=368*u/highest,c=lim!=null&&u>lim?red:i===row?mint:'var(--heatMed)';
       art+=action('point',i,rect(i*step+1,368-h,step-2,Math.max(1,h),1,c,'none','frame')+rect(i*step,0,step,370,0,'transparent','none'),'№ '+i+' · '+fmt(u,4)+' '+point.units);
       if(i%Math.ceil(26/step)===0)art+=T((i+.5)*step,388,i,12,slate)
     });
     if(lim!=null)art+=line(0,368-368*lim/highest,W,368-368*lim/highest,red,1.6,'stroke-dasharray="6 4"');
     return {art,id:'steady-'+v,title:'По режимам',tools:toggle+choice('dcKey',x.matrix.map(a=>[a.key,dcName(a.key)]),point.key,'Точка')+
       chip('№ '+row,fmt(vals[row],4)+' '+point.units),note:lim!=null?chip('Предел',fmt(lim)+' мА'):'Номер состояния',
       details:inspector(showSupply),command:(k,i)=>{if(k==='point'){row=+i;Studio.inspect()}}}
   }
   // Ask the original reader to map observations to their exact corner.
   const raw=showSupply(),{n,cells,cur,lim}=powerData,at=(a,b)=>cells.get(a*n+b);
   const grid0=matrix(n,[cur.start,cur.end],(i,j)=>{
     const a=at(i,j),pct=(a?.max||0)/lim;
     return [!a?'var(--empty)':a.bad?red:pct>=.95?'var(--amber)':pct>=.75?'var(--heatHi)':pct>=.55?'var(--heatMed)':'var(--heatLo)',
       a&&n<=16?fmt(a.max,n<=8?2:0):null,a&&(a.bad||pct>=.75)?'var(--solid-ink)':navy]
   },(i,j)=>'№ '+i+(i===j?' · пуск':' → № '+j)+'\n'+(at(i,j)?fmt(at(i,j).max)+' мА':'Нет измерений'),
   (i,j)=>{if(at(i,j)){powerCell={variant:v,start:i,end:j,corner:cur.corner};Studio.inspect()}});
   const extra=group(raw,'[data-set="powerCorner"]')?.outerHTML||'';
   const label=cur.case<0?'Пуск № '+cur.start:cur.start+' → '+cur.end;
   return {...grid0,id:'power-'+n,title:label+' · ток',tools:toggle+extra+gap+
     chip(label,fmt(cur.max)+' мА',cur.bad?'bad':'good-text')+chip('Предел',fmt(lim)+' мА')+button('go','pulse','График I и U')+button('peakPower','','К максимуму')+
     (s.issues?.length?button('failedPower','','К нарушению','inkbad'):''),
     note:klegend(['var(--heatMed)','<75 %'],['var(--heatHi)','75–95 %'],['var(--amber)','≥95 %'],[red,'Нарушение']),
     details:()=>side(raw)}
 }
 function overviewScene(){
   const count=stageFacts(),passed=D.active.filter(k=>proof[k]?.state==='passed').length;
   const rows=[['ledger','Требования',D.active.length,'P0–P2'],['logic','Функции',D.order.length,'P3'],
     ['search','Варианты',C.length,'Поиск'],['comparison','Прошли',S.passed||0,'P4']];
   let art='';
   const arrow=(a,y,b)=>line(a,y,b,y,'var(--lead)')+path(`M${b-7} ${y-5}l7 5 -7 5`,'var(--lead)');
   for(const [i,[key,label,value,mark]]of rows.entries()){
     const x=i*201;
     let box=rect(x,0,156,108,12,i===3&&value?'var(--lit)':'var(--plate)',soft,'frame')+
       T(x+14,22,mark,11.3,slate,'start',600,true)+T(x+14,60,value,29,i===3&&value?mint:navy,'start',670)+
       T(x+14,87,label,13,navy,'start',550);
     if(i>0)art+=arrow(x-39,54,x-7);
     art+=D.draft&&key==='search'?box:clickable('go',key,box,label)
   }
   const active=net?['circuit','Схема '+short(v)]:D.draft?['logic','Логика']:['review','Проверки'];
   const title=D.draft?'До расчёта':D.partial?'В работе':!D.current?'Архив':names[S.status]||'';
   let head=T(0,-54,crop(D.name,47),23,navy,'start',660)+T(0,-27,title,13,D.current?tone(S.status):amber,'start');
   if(!D.draft){
     const summary=count?.functions?count.count+' / '+count.total:'—';
     const measures=[['ledger','Условия',passed+' / '+D.active.length],['review','Функции и связи',summary],
       net?['transfer','Переходы',fmt(count?.verified_transitions)]:['trace','Шаги',Object.keys(D.cache).length]];
     const sel=q?short(v):'Сборка';
     head+=T(0,168,sel,15,navy,'start',650,true);
     for(const [i,[key,s,t]]of measures.entries()){
       const x=73+i*235;
       head+=clickable('go',key,rect(x,138,216,51,8,'var(--plate)',soft,'frame')+T(x+13,168,s,13,slate,'start')+T(x+202,168,t,15,mint,'end',660,true),s)
     }
   }
   return {art:head+art,title:D.name,tools:chip('Редакция',D.revision)+chip('Сборка',D.build||'—')+
     button('go',active[0],active[1]+' →')+button('go','trace','История'),note:H('MY E3 '+D.version),
     details:()=>{const err=(S.feasibility?.conflicts||[]).map(it=>flag(conflictText(it),'danger')).join('');
       return err+pad(kv('Модель','24 В DC')+kv('Редакция',D.revision)+kv('Активных условий',D.active.length)+
         kv('Ожидают решения',D.control.pending?.length||0)+kv('Статус',title)+flag('Применимость ограничена расчётной моделью.'))+side(overview())}}
 }
 function requirements(){
   const list=[...rowList].sort((a,b)=>(a.level||0)-(b.level||0)||a.id.localeCompare(b.id,'ru',{numeric:true}));
   if(!list.length)return blank('Нет требований');
   let art=cap(12,-12,'РЕЕСТР')+cap(228,-12,'КРИТЕРИЙ')+cap(429,-12,'ОСНОВАНИЕ');
   let count=0;
   for(let [i,r]of list.entries()){
     const y=i*35,p=proof[r.id],live=D.active.includes(r.id),yes=live&&p?.state==='passed';
     if(yes)count++;
     const selected=req===r.id,t=live?(p?names[p.state]:'Нет проверки'):r.action?judgment[r.state]:'Заменено';
     const c=live?tone(p?.state):r.state==='pending'?amber:slate;
     const item=rect(0,y,945,31,5,selected?'var(--lit)':'var(--plate)',selected?mint:soft,'frame')+
        T(13,y+20,'P'+(r.level||0),12,slate,'start',560,true)+T(52,y+20,crop(r.id,21),12.8,live?navy:slate,'start',660,true)+
        T(228,y+20,crop(recordsNames[r.check?.kind]||changesNames[r.action]||'—',23),12.3,navy,'start')+
        T(429,y+20,crop(r.source||'—',41),12.5,slate,'start',480)+
        T(926,y+20,t,12.5,c,'end',600);
     art+=clickable('req',r.id,item,r.id+' · '+r.text)
   }
   return {art,tools:chip('Действуют',D.active.length)+chip('Выполнены',count)+chip('Ждут решения',ctrl.pending.length,ctrl.pending.length?'caution':''),
     title:'Основание',note:'P0 · P1 · P2',details:inspector(registry)}
 }
 function logic(){
   if(!D.order.length)return blank('Нет функций','',button('go','ledger','Требования'));
   const sources=D.inputs.concat(D.order),step=Math.max(73,Math.min(156,550/D.order.length)),height=37;
   const rw=step*D.order.length,x0=-105;
   let art=cap(x0,-57,'ВЛИЯНИЕ');
   D.order.forEach((key,j)=>{
     const x=j*step,c=key===logicOut?mint:navy;
     let name=T(x+step/2,-16,crop(key,Math.floor(step/7)),13,c,'middle',690,true);
     art+=clickable('func',key,name,key+' · '+(D.logic[key]?.title||''));
   });
   for(const [i,sig]of sources.entries()){
     const y=i*height+(i>=D.inputs.length?14:0),out=i>=D.inputs.length;
     art+=T(-14,y+23,crop(sig,18),13,out?mint:slate,'end',630,true);
     for(const [j,key] of D.order.entries()){
       const direct=(ctrl.predecessors[key]||[]).includes(sig),link=(ctrl.successors[sig]||[]).includes(key),self=key===sig,x=step*j;
       const text=self?'—':direct?'●':link?'○':'';
       let cell=rect(x,y,step-3,height-3,4,self?'var(--empty)':direct?'var(--mint)':link?'var(--sky)':'var(--empty)',key===logicOut?'var(--heatMed)':'none','frame');
       if(text)cell+=T(x+(step-3)/2,y+23,text,14,direct?mint:slate);
       art+=clickable('func',key,cell,sig+(direct?' → ':link?' ⇢ ':' · ')+key)
     }
   }
   const x=rw+39;
   art+=cap(x,-57,'ФОРМУЛЫ P3');
   for(let [i,n]of D.order.entries()){
     const l=D.logic[n],active=n===logicOut,yy=i*75;
     const tile=rect(x,yy,340,63,8,active?'var(--lit)':'var(--plate)',active?mint:soft,'frame')+
       T(x+13,yy+23,crop(n,17),14,mint,'start',690,true)+T(x+327,yy+23,crop(l?.title||'',23),12.5,slate,'end')+
       T(x+13,yy+46,crop(l?.expr||'Не задана',38),13,navy,'start',530,true);
     art+=clickable('func',n,tile,n+' = '+(l?.expr||'—'))
   }
   return {art,title:'Формальная логика',tools:chip('Входы',D.inputs.length)+chip('Выходы',D.order.length)+
     button('go','ledger','Основания'),note:klegend([mint,'Прямое'],['var(--blue)','Косвенное']),details:inspector(logicMap)}
 }
 function checks(){
   if(checkPage!=='functions')return checkSection();
   const p=stageFacts(),g=S.feasibility;
   const controls=button('checkPage','gate','До перебора')+button('checkPage','attempts','Повторы')+button('checkPage','delta','Изменения');
   if(!p?.id||!Object.keys(p.functions||{}).length){
     const issues=(g?.conflicts||[]).map(conflictText);
     const text=issues[0]||q?.issues?.[0]&&cause(q.issues[0])||'Нет результатов испытаний';
     return {...blank(crop(text,90),'',controls),details:()=>pad(issues.map(s=>flag(s,'danger')).join('')||(q?attemptNote(q):H(text)))}
   }
   const counts=chip('Функции',p.count+' / '+p.total)+chip('Связи',p.connected+' / '+p.connections.length);
   let art=cap(12,-18,'ФУНКЦИЯ')+cap(250,-18,'УСЛОВИЯ')+cap(480,-18,'СВЯЗИ');
   for(const [i,n]of D.order.entries()){
      const x=p.functions[n];if(!x)continue;
      const y=i*70,passed=x.requirements.length-x.failed.length-x.open.length,
       linked=x.connections.filter(idx=>p.connections[idx].ok).length,col=x.passed?mint:x.failed.length?red:amber;
      let a=rect(0,y,754,57,8,focusFn===n?'var(--lit)':'var(--plate)',focusFn===n?mint:soft,'frame')+
        T(14,y+22,crop(n,22),14,navy,'start',700,true)+T(14,y+42,crop(D.logic[n]?.title||'',32),12,slate,'start',470);
      for(const [dx,z,t]of [[250,passed,x.requirements.length],[480,linked,x.connections.length]]){
        a+=rect(dx,y+25,116,8,4,'var(--line)','none')+(t?rect(dx,y+25,116*z/t,8,4,t===z?mint:amber,'none'):'')+
           T(dx+132,y+33,t?z+' / '+t:'—',13,navy,'start',600,true)
      }
      a+=dot(720,y+28,11,col)+T(720,y+33,x.passed?'✓':x.failed.length?'×':'?',13,'var(--solid-ink)');
      art+=clickable('pickFunction',n,a,n+' · '+D.logic[n]?.title)
   }
   return {art,title:'Проверка функции',tools:counts+gap+controls,note:chip('Переходы',fmt(p.verified_transitions)),details:inspector(functionView)}
 }
 function parts(){
   const stock=S.options.catalog,devs=Object.values(net?.devices||{});
   const list=Object.values(D.cards).sort((a,b)=>Number(stock.includes(b.code))-Number(stock.includes(a.code))||a.code.localeCompare(b.code));
   const columns=Math.min(4,Math.ceil(Math.sqrt(list.length*1.28)));
   let art='';
   for(const [i,a]of list.entries()){
     const x=(i%columns)*226,y=Math.floor(i/columns)*147,on=a.code===book;
     const count=devs.filter(z=>z.code===a.code).length,allowed=stock.includes(a.code);
     const c=count?mint:allowed?steel:slate;
     let body=rect(x,y,210,130,10,on?'var(--lit)':'var(--plate)',on?mint:soft,'frame')+
       T(x+15,y+24,a.code,15,c,'start',700,true)+T(x+195,y+24,count?count+' шт.':allowed?'В подборе':'Вне подбора',11.5,c,'end')+
       T(x+15,y+89,crop(a.designation,26),12.2,navy,'start')+
       T(x+15,y+112,fmt(a.mm)+' мм',12,slate,'start')+T(x+195,y+112,a.groups.length+' · '+a.contact,12,slate,'end',620,true);
     const countG=a.groups.length,n=Math.max(countG,1),w=Math.min(33,178/n);
     for(const [j,pins]of a.groups.entries()){
       const cx=x+105+(j-n/2+.5)*w;
       const kind=pins[1]&&pins[2]?'co':pins[1]?'nc':'no';
       body+=UGO.make(kind,cx,y+55,Math.min(1.8,w/(kind==='co'?20:15)),c,{w:1.3})
     }
     art+=clickable('book',a.code,body,a.designation+' · '+a.article)
   }
   return {art,title:'Исполнение',tools:chip('Конфигурации',list.length)+chip('В подборе',stock.length)+chip('Назначено реле',devs.length),
     note:klegend([mint,'Установлено'],[steel,'Доступно'],[slate,'Вне подбора']),details:inspector(catalog)}
 }
 function compareScene(){
   const rows=C.filter(c=>c.stages);
   if(!rows.length||compView==='revisions'&&D.builds.length>1)return newerBuilds();
   if(!rows.some(c=>c.id===left))left=q?.stages?v:rows[0].id;
   if(!rows.some(c=>c.id===right))right=(rows.find(c=>c.id!==left&&c.state==='passed')||rows.find(c=>c.id!==left)||rows[0]).id;
   const a=rows.find(z=>z.id===left),b=rows.find(z=>z.id===right);
   const opt=rows.map(x=>[x.id,short(x.id)]);
   const fields=['housings','contacts','width','coil_ma','warnings','price'];
   const get=(x,k)=>k==='warnings'?x.warnings:x.metrics[k];
   let art='';
   for(const [i,k]of fields.entries()){
     const x=get(a,k),y=get(b,k),peak=Math.max(1,x||0,y||0),yy=59*i;
     art+=T(0,yy+5,objective[k]+({width:' · мм',coil_ma:' · мА'}[k]||''),13.5,navy);
     for(const [obj,z,dir]of [[a,x,-1],[b,y,1]]){
       const w=z!=null?215*z/peak:0;
       art+=rect(dir<0?-313:98,yy-7,215,14,4,'var(--line)','none');
       if(w>0)art+=rect(dir<0?-98-w:98,yy-7,w,14,4,dir<0?steel:mint,'none');
       art+=T(dir*326,yy+5,fmt(z),14,navy,dir<0?'end':'start',660,true)
     }
   }
   for(const [obj,off,color]of [[a,-206,steel],[b,206,mint]]){
      art+=clickable('diagram',obj.id,rect(off-108,-84,216,46,9,'var(--plate)',soft,'frame')+T(off-88,-56,short(obj.id),15,color,'start',700,true)+
        T(off+91,-57,names[obj.state],12,tone(obj.state),'end'),textMethod(obj))
   }
   return {art,title:'Сравнение',tools:field('Слева',choice('left',opt,left,'Левый вариант'))+field('Справа',choice('right',opt,right,'Правый вариант'))+
    (D.builds.length>1?cmd('versions','По сборкам'):''),note:'Масштаб по каждой строке',
    details:()=>compare(),
    command:k=>{if(k==='versions')runUI('compView','revisions')}}
 }
 function historyScene(){
   const all=Object.entries(D.cache),reused=all.filter(([,hit])=>hit).length;
   const groups=new Map();
   for(const [name,reuse]of all){
     const kind=name.split('.')[0].split(':')[0];
     if(!groups.has(kind))groups.set(kind,[]);
     groups.get(kind).push([name,reuse])
   }
   const list=[...groups],wid=Math.max(6,Math.min(24,Math.ceil(Math.sqrt(all.length)*1.4)));
   let art='',top=0;
   for(const [k,rows]of list){
     const y=top;
     art+=T(-20,y+15,crop(k,26),13,navy,'end',570,true);
     rows.forEach(([stage,hit],i)=>{
       const x=i%wid*24,py=y+Math.floor(i/wid)*24;
       art+=action('stage',stage,rect(x,py,21,21,4,hit?'var(--blue)':'var(--good)','none','frame'),stage+(hit?' · Из кэша':' · Пересчитано'))
     });
     top+=Math.ceil(rows.length/wid)*24+12
   }
   if(!list.length)art=T(0,0,D.draft?'Нет расчёта':'Шаги не сохранены',17,slate);
   const last=selectedStage&&D.cache[selectedStage]!==undefined?selectedStage:all[0]?.[0];
   return {art,id:'build',title:'Сборка',tools:chip('Шагов',all.length)+chip('Повторно использовано',reused)+
     chip('Пересчитано',all.length-reused)+(D.builds.length>1?cmd('history','Сравнить сборки'):''),
     note:klegend(['var(--good)','Пересчитано'],['var(--blue)','Из кэша']),
     details:()=>pad((last?`<h2>${H(last)}</h2>`+badge(D.cache[last]?'Из кэша':'Пересчитано'):'')+
       kv('Редакция',D.revision)+kv('Сборка',D.build)+kv('Зерно',S.options.seed)+kv('Лимит ветвей',S.options.budget)+kv('Время',D.at))+
       side(trace()),
     command:(key,value)=>{if(key==='stage'){selectedStage=value;Studio.inspect()}
       if(key==='history'){tab='comparison';runUI('compView','revisions')}}}
 }
 let selectedStage='';
 function failureScene(){
   const f=d.continuity;
   const rows=f.faults.map((z,i)=>[z,i]).filter(([z])=>faultMode==='all'||faultMode==='changes'&&z.deviations||faultMode==='guard'&&z.mandatory_failures.length);
   const toggle=tabs('faultMode',{all:'Все',changes:'Отклонения',guard:'Запреты'},faultMode);
   if(!rows.length)return blank('Нет записей в этой выборке','',toggle);
   const pairs=new Map();
   for(const [r,i]of rows){if(!pairs.has(r.item))pairs.set(r.item,[]);pairs.get(r.item)[r.forced?1:0]=[r,i]}
   const names=[...pairs.keys()],cols=names.length>18?2:1,per=Math.ceil(names.length/cols);
   let art='';
   names.forEach((k,i)=>{
     const x=Math.floor(i/per)*460,y=(i%per)*41;
     if(i%per===0)art+=cap(x+2,-18,'ЭЛЕМЕНТ')+cap(x+130,-18,'ОБРЫВ / ОТКЛ.')+cap(x+286,-18,'ЗАЛИПАНИЕ / ВКЛ.');
     art+=T(x+2,y+21,crop(k,15),13,navy,'start',640,true);
     pairs.get(k).forEach(([r,z],j)=>{
       const c=r.mandatory_failures.length?red:r.deviations?amber:mint,xx=x+125+j*155,n=r.deviations,w=145*(r.checked?n/r.checked:0);
       art+=clickable('fault',z,rect(xx,y,145,32,6,z===fault?'var(--lit)':'var(--plate)',z===fault?mint:soft,'frame')+
         T(xx+12,y+20,n,13,c,'start',660,true)+T(xx+131,y+20,'из '+r.checked,11,slate,'end')+
         (w?line(xx+3,y+30,xx+Math.max(3,w-3),y+30,c,2.6):''),k+' · '+r.deviations+' отклонений · '+r.mandatory_failures.join(', '))
     })
   });
   return {art,id:'faults-'+v+'-'+faultMode,title:'Одиночный отказ',tools:toggle+gap+chip('Случаи',fmt(f.tests))+
     chip('Нарушено запретов',Object.values(f.guards).reduce((n,r)=>n+r.violations,0)),
     note:klegend([mint,'Совпало'],[amber,'Отклонение'],[red,'Нарушен запрет']),details:inspector(faults)}
 }
 function reserves(){
   const info=reserveData();
   if(!info)return blank('Запас не проверен','',button('go','search','Дерево →'));
   const {order,keys,s,group}=info,menu=choice('profile',keys.map(k=>{
      const x=s.profiles[k];return [k,k==='0:0'?'По карточкам':'Входы +'+fmt(x.skew_us)+' мкс, реле ±'+fmt(x.tolerance_us)+' мкс']
   }),reserveKey,'Допуски');
   if(!order.length)return blank('Нет конкурирующих пар','',menu);
   const peak=Math.max(1,...order.map(z=>Math.max(Math.abs(z.e.gap_us),Math.abs(z.limit||0))));
   const scale=103/peak,blocks=Math.min(3,Math.ceil(order.length/23)),height=Math.ceil(order.length/blocks);
   let art='';
   for(const [n,{i,e,limit,exp}] of order.entries()){
     const y=n%height*32,xx=443,gap=e.gap_us,delta=gap*scale;
     const startX=Math.floor(n/height)*650;
     if(n%height===0)art+=cap(startX+8,-16,'ВЫХОД')+cap(startX+108,-16,'КОНТАКТЫ')+cap(startX+387,-16,'ЗАПАС · мкс');
     const col=limit!=null&&gap<limit?red:gap<=0?amber:mint;
     let mark=rect(0,y,625,28,5,edgeNo===i?'var(--lit)':'var(--plate)',edgeNo===i?mint:soft,'frame')+
       T(10,y+18,crop(e.output,11),13,navy,'start',610,true)+
       T(108,y+18,crop(e.first+' → '+e.last,28),12.7,slate,'start',500,true)+line(xx-103,y+14,xx+103,y+14,'var(--line)',2)+
       line(xx,y+7,xx,y+21,slate,1)+line(xx,y+14,xx+delta,y+14,col,4)+dot(xx+delta,y+14,3.5,col)+
       T(612,y+18,fmt(gap),13,col,'end',680,true);
     if(limit!=null)mark+=line(xx+limit*scale,y+4,xx+limit*scale,y+24,navy,1.8);
     const text=e.output+' · '+e.first+' → '+e.last+'\n'+e.start+' → '+e.end+' · '+fmt(gap)+' мкс'+(exp?.pulses?.some(z=>z.output===e.output)?' · Импульс':'');
     art+=`<g transform="translate(${startX} 0)">${clickable('edge',i,mark,text)}</g>`
   }
   return {art,id:'reserve-'+v+'-'+reserveKey,title:'Запас времени',tools:menu+chip('Переходов',fmt(group.checked)),note:'Тёмная черта · требуемый минимум',
     details:inspector(reserveView)}
 }
 function sensorScene(){
   const a=R['sensor.'+band];if(!a)return blank('Канал не испытан');
   const src=sensor(),first=group(src,'.split > :first-child svg');
   const tools=choice('band',D.sensors.map(k=>[k,k]),band,'Вход')+
       (d.analog?.channels?.[band]?.examples?.length?tabs('senseView',{grid:'Пороги',trace:'Сигнал'},senseView):'')+
       (senseView==='trace'?tabs('senseStart',{'0':'Снизу','1':'Сверху'},senseStart):chip('Допустимо',a.valid+' / '+a.variants.length));
   return {art:first?.innerHTML||T(0,0,'Нет данных'),id:'sensor-'+band+'-'+senseView,title:'Порог '+band,tools,
     note:senseView==='trace'?H(a.criteria.units):klegend([mint,'Выбор'],['var(--heatMed)','Допустимо'],['var(--bad)','Отказ']),
     details:()=>side(src)}
 }
 function timingSetup(){
   const data=R['timer.'+timerOut],pool=R['pool.'+timerOut];
   const top=tabs('tableMode',{matrix:'Матрица',timer:'Выдержка'},tableMode)+
     choice('timer',D.timers.map(t=>[t,t]),timerOut,'Выход');
   if(!pool?.length||!data?.selected)return blank('Нет проверенных уставок','',top);
   const current=pool.find(t=>t.key===param)||pool.find(t=>t.key===data.selected.key);
   const settings=data.settings;
   const series=[...new Set(pool.map(t=>t.policy+'.'+t.stop_first))],
         columns=[...new Set(pool.map(t=>t.d))].sort((a,b)=>a-b),step=Math.min(43,Math.max(8,800/columns.length));
   const start=199,width=columns.length*step;
   let art=cap(0,-30,'НАЧАЛО ОТСЧЁТА')+cap(start,-30,'УСТАВКА · мс');
   const idx=Object.keys(modeNames).indexOf(mode),checks=current.detail[idx][0];
   for(const t of pool){
     const y=series.indexOf(t.policy+'.'+t.stop_first)*35,x=start+columns.indexOf(t.d)*step;
     const allowed=t.d>=settings.ms[0]&&t.d<=settings.ms[1]&&settings.policies.includes(t.policy)&&settings.priority.includes(t.stop_first);
     const status=allowed?t.ok?'Проходит':'Отказ':'Вне настроек',color=!allowed?'var(--line)':t.ok?mint:'var(--bad)';
     const label=policyName[t.policy]+' · '+(t.stop_first?'STOP':'Таймер');
     if(t.d===columns[0])art+=T(start-15,y+18,label,12.6,navy,'end');
     art+=clickable('timerPick',t.key,rect(x,y,step-.75,27,1.8,color,'none','frame'),label+' · '+fmt(t.d)+' мс · '+status)
   }
   const yy=series.length*35;
   columns.forEach((k,i)=>{if(i%Math.ceil(45/step)===0)art+=T(start+(i+.5)*step,yy+14,k,12,slate,'middle',630,true)});
   const xx=start+columns.indexOf(current.d)*step,cy=series.indexOf(current.policy+'.'+current.stop_first)*35;
   art+=`<rect stroke="${navy}" x="${xx-1.5}" y="${cy-2}" width="${step+2.5}" height="31" fill="none" stroke-width="2" pointer-events="none"/>`;
   art+=T(0,yy+61,policyName[current.policy]+' · '+(current.stop_first?'STOP первым':'Таймер первым')+' · '+current.d+' мс',16,navy,'start',660);
   const cols=[0,250,465,699];
   ['КРИТЕРИЙ','ГРАНИЦА','РАСЧЁТ','СИМУЛЯЦИЯ'].forEach((s,i)=>art+=cap(cols[i],yy+97,s));
   checks.forEach(([k,limit,calc,sim,margin,pass],i)=>{
      const y=yy+121+i*34;
      art+=line(0,y-13,Math.max(927,start+width),y-13,soft,1);
      const cells=[tExplanation[k]||k,limitText(limit),span(calc),span(sim)];
      cells.forEach((z,j)=>art+=T(cols[j],y+9,z,13.6,j===3?(pass?mint:red):navy,'start',j===3?700:510));
      art+=T(Math.max(910,start+width-20),y+9,pass?'✓':'×',16,pass?mint:red)
   });
   return {art,id:'timer-'+timerOut+'-'+mode,title:'Уставка · '+current.d+' мс',
     tools:top+gap+tabs('mode',{normal:'Пуск',gap:'Пауза',stop:'STOP',tie:'Совпадение'},mode)+
       button('timerPick',data.selected.key,data.ok?'К выбранной':'К диагностике'),
     note:klegend([mint,'Все режимы'],['var(--bad)','Отказ'],['var(--line)','Вне настроек']),details:inspector(timeDetail)}
 }
 function startTrace(){
   const z=d.waves,cases=z?.cases||[],back=z&&d.transfers?.count?button('transView','sweep','← Переходы'):'';
   if(!cases.length)return blank('Нет записи пуска','',back);
   if(shot==null||!cases[shot])shot=z.issues.find(t=>t.case!=null)?.case??z.warnings?.[0]?.case??0;
   const record=cases[shot],signals=z.labels,events=record.events;
   const W=835,H=signals.length*31,limit=Math.max(1,...events.map(e=>e[0])),x=t=>124+t*W/limit;
   let art=cap(0,-27,'СИГНАЛЫ')+cap(124,-27,'ВРЕМЯ · мс'),overlay='';
   for(let i=0;i<=10;i++){
     const t=i*limit/10;art+=line(x(t),0,x(t),H,soft,1)+T(x(t),H+23,fmt(t,1),12,slate)
   }
   for(const [j,id]of signals.entries()){
     const y=j*31+22,hi=y-13;
     art+=T(111,y-1,crop(symbol(id),14),12.5,navy,'end',620,true);
     let t0=0,active=false;
     function segment(t){
       if(active)art+=rect(x(t0),hi,x(t)-x(t0),13,0,'var(--mint)','none');
       art+=line(x(t0),active?hi:y,x(t),active?hi:y,active?mint:'var(--lead)',active?2:1.5)
     }
     for(const [ms,k,state]of events){
       if(id!==k)continue;segment(ms);
       if(active!==!!state)art+=line(x(ms),y,x(ms),hi,mint);
       active=!!state;t0=ms;
       overlay+=clickable('moment',shot+'@'+ms+'@'+k,dot(x(ms),active?hi:y,3.9,mint)+dot(x(ms),active?hi:y,8,'transparent'),
        fmt(ms)+' мс · '+k+' → '+Number(state))
     }
     segment(limit)
   }
   const changes=choice('shot',cases.map((z,i)=>[i,'№ '+i+' · '+z.row+' → '+z.next]),shot,'Сценарий запуска');
   return {art:art+overlay,id:'start-'+v,title:'Пуск · № '+shot,tools:back+field('Сценарий',changes)+chip('Снятие питания',fmt(z.power_off_ms)+' мс')+
       button('moment',shot+'@0@','На схему →'),note:klegend([mint,'Включено'],['var(--lead)','Снято']),details:inspector(startView)}
 }
 function checkSection(){
   const buttons=tabs('checkPage',{functions:'Функции',gate:'До перебора',attempts:'Повторы',delta:'Изменения'},checkPage);
   if(checkPage==='gate'){
     const g=S.feasibility;
     if(!g)return blank('Проверка ещё не закончена','',buttons);
     let art=T(0,-26,g.ok&&F.ok?'Перебор разрешён':'Перебор остановлен',19,g.ok&&F.ok?mint:red,'start',680);
     const bars=[['Ширина','мм',g.minimum_width,g.max_width],['Пиковый ток','мА',g.minimum_peak,g.max_current]];
     bars.forEach(([name,units,z,lim],i)=>{
       const y=i*92,w=520/Math.max(z||0,lim||0,1);
       art+=T(0,y+20,name,14,navy,'start')+T(681,y+20,fmt(z)+' / '+fmt(lim)+' '+units,14,navy,'end',640,true)+
          rect(0,y+40,520,12,4,'var(--line)','none');
       if(z!=null)art+=rect(0,y+40,w*z,12,4,z>lim?red:mint,'none');
       if(lim!=null)art+=line(lim*w,y+33,lim*w,y+59,navy,2)
     });
     for(const [j,z]of g.conflicts.entries()){
       const t=conflictText(z),r=T(0,205+j*32,crop(t,83),14,red,'start');
       art+=z.ref?clickable('req',z.ref,r,t):r
     }
     return {art,id:'gate',tools:buttons,title:'Достижимость',note:'Минимум / предел',details:inspector(gateView)}
   }
   if(checkPage==='attempts'){
     const list=S.policy?.stopped||[];
     if(!list.length)return {...blank('Нет остановленных повторов','',buttons),details:attemptsView};
     let art=cap(0,-20,'ВЕТВЬ')+cap(112,-20,'НАБЛЮДЕНИЕ')+cap(400,-20,'ПРИЧИНА ПРОПУСКА');
     list.forEach((r,i)=>{
       const y=i*37;
       art+=clickable('jump',r.case,rect(0,y,750,32,5,'var(--plate)',soft,'frame')+T(12,y+21,short(r.case),13,mint,'start',690,true)+
         T(112,y+21,crop(causeName(r.label),34),13,navy,'start')+T(400,y+21,crop(why[r.reason]||r.reason,40),13,amber,'start'),causeName(r.label))
     });
     return {art,id:'attempts',tools:buttons,title:'Повторы',note:chip('Пропуски',list.length),details:inspector(attemptsView)}
   }
   const delta=q?.id===(S.leader||S.example)||!q?S.delta:q.delta;
   if(!delta)return blank('Нет предыдущего сопоставимого прогона','',buttons+button('go','comparison','Сравнить'));
   const types=[['gained','Подтверждены',mint],['lost','Потеряны',red],['stable','Без изменений',slate],['unchanged_issues','Повторный отказ',red],['fixed','Отказы устранены',mint],['broken','Новые отказы',red]];
   let art='';
   types.forEach(([k,title,c],i)=>{
     const y=i*51,list=delta[k]||[];
     art+=T(0,y+24,title,14,navy,'start')+T(203,y+24,list.length,15,c,'end',650,true)+
       T(238,y+24,crop(list.join(' · ')||'—',52),13,slate,'start',520,true)+line(0,y+41,718,y+41,soft,1)
   });
   return {art,id:'delta',tools:buttons,title:'Изменения',details:changesView}
 }
 function newerBuilds(){
   const list=D.builds;
   if(!list.length)return blank('Сохранённых сборок пока нет','',button('go','trace','К проекту'));
   if(!list.some(t=>t.id===histR))histR=list.find(t=>t.id===D.build)?.id||list[0].id;
   if(!list.some(t=>t.id===histL))histL=list.find(t=>t.id<histR)?.id||list.find(t=>t.id!==histR)?.id||histR;
   const a=list.find(t=>t.id===histL),b=list.find(t=>t.id===histR),opts=list.map(t=>[t.id,'Сборка '+t.id+' · ред. '+t.rev]);
   const tools=(C.some(c=>c.stages)?button('compView','options','← Варианты'):'')+choice('histL',opts,histL,'Слева')+' → '+choice('histR',opts,histR,'Справа');
   let art='';
   const measures=[['Прошли',o=>o.accepted],['Реле',o=>o.metrics?.housings],['Контакты',o=>o.metrics?.contacts],['Ширина, мм',o=>o.metrics?.width],['Шаги',o=>o.total],['Повторно использовано',o=>o.reused]];
   for(let [i,e]of [a,b].entries()){
     const x=385*i;
     art+=rect(x,0,348,377,12,'var(--plate)',soft)+T(x+20,38,'Сборка '+e.id,18,navy,'start',650)+
     T(x+20,68,names[e.state]||e.state,13,tone(e.state),'start');
     for(let [j,[s,fn]] of measures.entries()){
       const y=113+j*43;art+=line(x+20,y-23,x+328,y-23,soft,1)+T(x+20,y,s,14,slate,'start')+
         T(x+327,y,fmt(fn(e)),15,navy,'end',700,true)
     }
   }
   return {art,id:'revisions',tools,title:'Сборки',note:a.engine===b.engine?'':'Разные версии ядра',
     details:()=>compareHistory('')}
 }
 function page(){
   if(Atlas.has(tab))return Atlas.page(tab);
   const scenes={...Engineering.views,circuit:schematic,apparatus:Devices.view,symbols:Devices.gallery,search:tree,time:times,transfer:transitions,power,states,
     overview:overviewScene,ledger:requirements,logic,review:checks,library:parts,trace:historyScene,
     comparison:compareScene,faults:failureScene,reserve:reserves,sensor:sensorScene};
   return scenes[tab]()
 }
 return {page,selectOutput};
})();

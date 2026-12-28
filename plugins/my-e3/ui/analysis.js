// Numerical results remain available without relying on colors.
const tExplanation={continuous:'Непрерывный ток',deadline:'До допуска',response:'После команды',position:'Положение',stop:'Приоритет STOP'};
const limitText=x=>String(x).replace('within[','').replace(']','').replace(', ','…').replace('>=','≥ ').replace('<=','≤ ');
const eventName={request:'Команда',current:'Есть ток',position:'Положение',break:'Пауза',resume:'Ток вернулся',STOP:'STOP',grant_edge:'Ложный допуск',grant:'Допуск',end:'Конец'};
const policyName={cmd:'От команды',sum:'Сумма времени',run:'Без перерыва'};
const viewL=['Время','Событие'];
const dims=(sel,w,h)=>{
 const canvas=$(sel),ctx=canvas.getContext('2d'),px=Math.min(devicePixelRatio||1,2);
 canvas.width=Math.ceil(w*px);canvas.height=Math.ceil(h*px);canvas.style.width=w+'px';canvas.style.height=h+'px';
 ctx.scale(px,px);ctx.font='12px Segoe UI';ctx.fillStyle='#fff';ctx.fillRect(0,0,w,h);
 return [canvas,ctx]
};
const localPoint=(t,e)=>{const b=t.getBoundingClientRect();return [(e.clientX-b.left)*(parseFloat(t.style.width)||b.width)/b.width,(e.clientY-b.top)*(parseFloat(t.style.height)||b.height)/b.height]};
function plotGrid(selector,labels,paint,labelAt,onPick,selected,wide=false){
 const n=labels.length,area=$(selector).parentElement,W=area.clientWidth;
 const margin=wide?92:40,top=wide?88:40;
 const fit=Math.min(830,W-(wide?42:8),Math.max(280,innerHeight*.67-50));
 const cap=wide?32:n<=4?78:n<=8?62:n<=16?32:15;
 const size=Math.max(wide?14:3,Math.min(cap,Math.floor((fit-Math.max(margin,top))/n)));
 const width=margin+n*size+(wide?40:8),height=top+n*size+4;
 const [can,c]=dims(selector,width,height);
 c.font=wide?'12px Consolas':size>42?'bold 14px Segoe UI':'12px Segoe UI';c.textBaseline='middle';
 const drawLabel=i=>wide||i%Math.max(1,Math.ceil(23/size))===0;
 for(let i=0;i<n;i++){
   const center=top+size*(i+.5);
   if(drawLabel(i)){
     c.fillStyle=i===selected?.[0]?live:dark;
     c.textAlign='right';c.fillText(crop(symbol(labels[i]),13),margin-7,center);
     c.save();c.translate(margin+size*(i+.5),top-7);
     c.rotate(wide?-Math.PI/3:size>=24?0:-Math.PI/2);
     c.textAlign=!wide&&size>=24?'center':'left';c.fillStyle=i===selected?.[1]?live:dark;c.fillText(crop(symbol(labels[i]),13),0,!wide&&size>=24?-4:0);c.restore()
   }
   for(let j=0;j<n;j++){
     const [ink,text,color]=paint(i,j);
     c.fillStyle=ink;c.fillRect(margin+j*size,top+i*size,size-1,size-1);
     if(text!=null&&size>=18){c.fillStyle=color||dark;c.textAlign='center';c.fillText(text,margin+(j+.5)*size,center,size-2)}
   }
 }
 if(selected){
   const [a,b]=selected;
   c.strokeStyle='#e08219';c.lineWidth=1.5;c.strokeRect(margin+b*size-1,top+a*size-1,size+1,size+1);
   c.strokeStyle='#0b493595';c.lineWidth=.6;c.strokeRect(margin-1,top+a*size-1,size*n+1,size+1);
   c.strokeRect(margin+b*size-1,top-1,size+1,n*size+1)
 }
 const apply=(e,fn)=>{const [x,y]=localPoint(can,e),i=Math.floor((y-top)/size),j=Math.floor((x-margin)/size);
   if(i>=0&&i<n&&j>=0&&j<n)fn(i,j);else resetTip()};
 can.onpointermove=e=>apply(e,(i,j)=>tooltip(e,labelAt(i,j)));
 can.onpointerleave=resetTip;can.onclick=e=>apply(e,onPick)
}
function timeline(entries,inputs,limit,labels){
 if(!entries?.length&&!labels?.length)return '<p>В этом окне выходы сохраняют состояние.</p>';
 let keys=labels||[...new Set(entries.map(e=>e[1]))];
 const max=Math.max(1,limit||0,...entries.map(e=>e[0]))*1.08, W=620,H=48+keys.length*33;
 const x=t=>108+t*(W-124)/max;
 let art='';
 for(let i=0;i<=5;i++){
   const u=max*i/5;
   art+=line(x(u),14,x(u),H-24,'#d2dfe0',1)+txt(x(u),H-7,fmt(u,1),11,muted);
 }
 keys.forEach((id,i)=>{
   let prev=0,on=inputs?.[id]||false;
   const Y=30+i*33,ly=b=>Y-(b?14:0);
   art+=txt(97,Y-3,symbol(id),12,dark,'end',560,true);
   const part=t=>{art+=line(x(prev),ly(on),x(t),ly(on),on?live:'#7596a0',on?3:1.7)};
   for(const [t,key,bit]of entries)if(key===id){
     part(t);art+=line(x(t),ly(on),x(t),ly(bit),live,1.5);prev=t;on=bit
   }
   part(max)
 });
 return `<svg aria-label="События, мс" viewBox="0 0 ${W} ${H}" width="100%">${art}</svg>`
}


function activeTime(){
 const mm=d.matrix?.modes||[];return show==='transfer'?d.transfers:mm.find(x=>x.mode===show)||mm[0]
}
const showPoint=(o,i,j)=>o.labels[i]+' → '+o.labels[j];
const pairText=(o,i,j)=>{
 const cell=o.matrix[i][j];
 return showPoint(o,i,j)+'\n'+(cell?'Расчёт '+span(cell.predicted)+' мс\nПовтор '+span(cell.observed)+' мс\nСовместных режимов '+cell.count:'Нет совместных событий')
};
function timing(){
 const menu={normal:'Пуск'};if(d.matrix.modes.length>1)menu.gap='Пауза';
 if(d.transfers.matrix)menu.transfer='Переключение';
 if(!Object.hasOwn(menu,show))show='normal';
 title('Время между событиями','Строка задаёт начало, столбец — конец. Разница в мс. Отрицательное значение означает обратный порядок.',
     D.timers.length?tabs('tableMode',{matrix:'Общая матрица',timer:'Выдержка'},tableMode):'');
 if(tableMode==='timer'&&D.timers.length)return timeDetail();
 const o=activeTime();let [i,j]=heat;
 if(!o.matrix[i]||j>=o.labels.length){i=0;j=0}
 if(i===j&&i===0){const k=o.matrix[0].findLastIndex(Boolean);j=k>0?k:0}
 heat=[i,j];
 const c=o.matrix[i][j],warn=c&&!c.ok;
 const spanTxt=(values)=>values?span(values)+' мс':'—';
 let panel=`<div class="items">${badge(o.labels[i],'blue')} → ${badge(o.labels[j],'blue')}</div>`;
 if(c){
  panel+=grid(stat('Расчёт',spanTxt(c.predicted)),stat('Симуляция',spanTxt(c.observed),warn?'inkbad':'inkgood'));
  panel+=kv('События в одних условиях',fmt(c.count));
  if(c.extremes&&show!=='transfer'){
   const min=d.waves.cases[c.extremes[0]],max=d.waves.cases[c.extremes[1]];
   if(min&&max)panel+=`<div class="items" style="margin-top:10px">${button('caseRow',min.row,'Минимум №'+min.row,'compact')}${button('caseRow',max.row,'Максимум №'+max.row,'compact')}</div>`;
  }
  if(c.extremes&&show==='transfer'){const code=c.extremes[1],n=F.rows.length,k=code%(n*(n-1)),a=Math.floor(k/(n-1)),b=k%(n-1);
   panel+=button('pair',a+','+(b+(b>=a?1:0)),'Открыть переход максимума','link')}
  panel+=flag(warn?'Событие вне расчётного окна.':'Края симуляции укладываются в расчёт.',''+(warn?'danger':'good'))
 }else panel+=flag('События не встречались вместе. Интервал не определён.','blue');
 panel+=`<p>${H(o.scope)}</p>`;
 if(!d.waves.ok)panel+=flag('Есть нарушение переходного режима. Совпадение расчёта с симуляцией само по себе не даёт допуска.','danger');
 const timeList=o.labels.map((x,k)=>[k,x]);
 panel+=`<div class="items">${choice('startPoint',timeList,i,'Начало окна')} → ${choice('endPoint',timeList,j,'Конец окна')}</div>`;
 const aside=pad(panel)+pad(`<h2>Управляющие выходы</h2>${Object.entries(d.waves.worst).map(([key,x])=>kv(key,x?fmt(x[0])+' мс · №'+d.waves.cases[x[1]].row:'—')).join('')}<p class="sub">Наибольшее время установления при пуске. Нажмите ячейку матрицы для проверки границ.</p>`);
 return split(card(strip(tabs('show',menu,show)+badge(o.labels.length+' × '+o.labels.length))+
   `<div class="pad scroll"><div class="viz" style="display:flex;justify-content:center"><canvas id="pairs" aria-label="Матрица диапазонов в миллисекундах"></canvas></div></div>`+
   strip(klegend(['#96badc','Раньше'],['#8cd0b9','Позже'],['#efbabd','Расхождение'],['#eff2f3','Нет пары'])+'<small>В ячейках верхняя граница расчёта, мс</small>')),aside,true)
}
function timeDetail(){
 const pool=R['pool.'+timerOut],selection=R['timer.'+timerOut];
 if(!pool||!selection)return pad('Подбор уставки ещё не выполнен.');
 const x=pool.find(a=>a.key===param)||selection.selected,slot=Object.keys(modeNames).indexOf(mode);
 const exact=pool.find(r=>r.key===x.key);
 const [checks,trace,edges]=exact.detail[slot];
 const option=selection.settings;
 const eligible=t=>option.ms[0]<=t.d&&option.ms[1]>=t.d&&option.policies.includes(t.policy)&&option.priority.includes(t.stop_first);
 let headings=strip(choice('timer',D.timers.map(n=>[n,'Команда '+n]),timerOut,'Команда')+button('req',selection.ref,selection.ref,'link'));
 let legend=strip(klegend([live,'Проходит'],['#cf5b5b','Отказ'],['#dde5e8','Вне настроек'])+`<small>${selection.passed} из ${selection.examined} допустимы</small>`);
 const controls=`<div class="pad">${tabs('mode',{normal:'Пуск',gap:'Пауза',stop:'STOP',tie:'Совпадение'},mode)}
 <div class="viz" style="margin-top:12px"><canvas id="pulses" aria-label="Дерево настроек выдержки"></canvas></div>
 <p class="sub">Каждый столбец — уставка. Каждая строка — способ отсчёта и приоритет при одновременных событиях. Цвет учитывает все четыре режима.</p>
 <div class="between">${choice('timerPick',pool.map(t=>[t.key,policyName[t.policy]+' · '+(t.stop_first?'STOP':'Таймер')+' · '+t.d+' мс']),x.key,'Уставка')}
 ${button('timerPick',selection.selected.key,selection.ok?'К выбранной':'К диагностике','compact')}</div></div>`;
 let detail=table(['Критерий','Норма','Расчёт','Симуляция','Итог'],
   checks.map(([k,limit,calc,sim,margin,ok])=>tr([H(tExplanation[k]||k),H(limitText(limit)),span(calc),span(sim),badge(ok?'Да':'Нет',ok?'good':'danger')])).join(''));
 let box=`<h2>${H(policyName[x.policy])} · ${fmt(x.d)} мс</h2><div class="items">${badge(x.stop_first?'STOP первым':'Таймер первым','blue')}${badge(!eligible(x)?'Вне настроек':x.ok?'Проходит':'Отклонено',!eligible(x)?'':x.ok?'good':'danger')}</div>`;
 box+=kv('Минимальный запас',fmt(x.margin)+' мс')+kv('Режим',modeNames[mode])+`<hr>${label('События контрольного прогона')}`;
 box+=table(['мс','Событие'],trace.map(([t,k])=>tr([fmt(t),H(eventName[k]||k)])).join(''),'table-tight');
 box+=`<p class="sub">Показан один прогон на границе условий. В таблице приведены интервалы всей серии.</p>`;
 if(!x.ok)box+=flag('Причина отклонения по всем режимам — '+x.cause.map(k=>tExplanation[k]||k).join(', '),'danger');
 return split(card(headings+controls+detail+legend),pad(box),true)
}
function drawTimers(){
 const pool=R['pool.'+timerOut],key=param||R['timer.'+timerOut].selected.key,options=R['timer.'+timerOut].settings;
 const arr=[...new Set(pool.map(k=>k.policy+'.'+k.stop_first))],n=pool.length/arr.length;
 const w=Math.max(300,$('#pulses').parentElement.clientWidth),off=w<480?87:149,b=(w-off-3)/n,h=200;
 const [can,ctx]=dims('#pulses',w,h);
 let target=null;
 ctx.font=(w<480?'10px':'12px')+' Segoe UI';
 pool.forEach((o,k)=>{
   const x0=off+(k%n)*b,y=9+Math.floor(k/n)*27;
   const out=!(o.d>=options.ms[0]&&o.d<=options.ms[1]&&options.policies.includes(o.policy)&&options.priority.includes(o.stop_first));
   ctx.fillStyle=out?'#dde5e8':o.ok?live:'#cf5b5b';
   ctx.fillRect(x0,y,Math.max(.4,b-(b>=5?1:0)),22);
   ctx.fillStyle=dark;
   if(k%n===0)ctx.fillText(policyName[o.policy]+' · '+(o.stop_first?'STOP':'Таймер'),0,y+14,off-7);
   if(o.key===key)target=[x0,y];
   if(k<n&&k%Math.max(1,Math.ceil(38/b))===0)ctx.fillText(o.d,x0-5,191);
 });
 if(target){ctx.strokeStyle='#132a44';ctx.lineWidth=2;ctx.strokeRect(target[0]-1,target[1]-1,Math.max(3,b+1),24)}
 function find(e){const [x,y]=localPoint(can,e),i=Math.floor((x-off)/b),j=Math.floor((y-9)/27);return i>=0&&i<n&&j>=0&&j<arr.length?pool[j*n+i]:null}
 can.onpointermove=e=>{const x=find(e);if(!x)return resetTip();tooltip(e,policyName[x.policy]+' · '+x.d+' мс\n'+(x.ok?'Допустимо':x.cause.map(k=>tExplanation[k]||k).join(' · ')))};
 can.onpointerleave=resetTip;can.onclick=e=>{const x=find(e);if(x)runUI('timerPick',x.key)}
}


function posId(a,b,n){return corner*n*(n-1)+a*(n-1)+b-Number(b>a)}
function endpoints(k,n){const value=k%(n*(n-1)),a=Math.floor(value/(n-1)),i=value%(n-1);return [a,i+Number(i>=a)]}
function transferName(value){
 return value===2?'Нарушение':value===1?'Предупреждение':value===0?'Чисто':'Не проверено'
}
function transferView(){
 const t=d.transfers,n=F.rows.length,scope=t.index||[];
 const start=corner*n*(n-1),part=scope.slice(start,start+n*(n-1));
 if(!part.length)return pad('Нет завершённых переходов для этих границ.');
 if(!pair||pair[0]===pair[1]){
   let idx=part.findIndex(p=>p[1]===2);if(idx<0)idx=part.findIndex(p=>p[1]===1);
   pair=endpoints(Math.max(0,idx),n)
 }
 const [a,b]=pair,id=posId(a,b,n),slot=scope[id];
 const controls=[...Array(n)].map((_,i)=>[i,'№ '+i]);
 if(!slot)return pad('Эта пара ещё не проверена.');
 const [pattern,state]=slot,events=t.patterns[pattern],seq=Object.entries(events).flatMap(([key,r])=>r.map(([x,v])=>[x,key,v])).sort((x,y)=>x[0]-y[0]);
 const fa=F.rows[a],fb=F.rows[b];
 const diff=D.inputs.filter(z=>fa.inputs[z]!==fb.inputs[z]);
 const warn=t.issues.concat(t.warnings).filter(x=>x.case===id);
 const profile=eventProfile(a,b,corner);
 let summary=`<div class="between"><h2>Смена входов</h2>${badge(transferName(state),['good','warn','danger'][state])}</div>
 <div class="items" style="margin-top:12px">${choice('pairA',controls,a,'Из строки')} → ${choice('pairB',controls,b,'В строку')}</div>
 <p class="sub">${diff.map(k=>H(k)+' '+Number(fa.inputs[k])+' → '+Number(fb.inputs[k])).join(' · ')}</p>`;
 summary+=`<hr>${label('Изменения на выходах, мс')}`;
 summary+=timeline(seq,fa.expected,null,D.order);
 summary+=inspectPulse(a,b,events,profile);
 if(profile)summary+=moment('transfer',0,'','Показать момент переключения');
 summary+=table(['мс','Событие'],seq.map(([x,k,z])=>tr([fmt(x),profile?moment('transfer',x,'Y.'+k,k+' → '+z):H(k)+' → '+z])).join('')||tr(['—','Выходы не менялись']),'table-tight');
 if(state===2)summary+=flag('Есть нарушение управляющей функции. Проверьте моменты отпускания и включения.','danger');
 if(state===1)summary+=flag('Есть кратковременная индикация или наложение. Условия устойчивого режима проверены отдельно.');
 const w=profile?{events:profile.records}:warn.find(z=>z.events?.length);
 if(w)summary+=`<details><summary>Контактные группы во времени</summary>${table(['мс','Событие'],w.events.map(([x,k,z])=>tr([fmt(x),profile?moment('transfer',x,k,k+' → '+z):H(k)+' → '+z])).join(''),'table-tight')}</details>`;
 summary+=`<hr><div class="items">${button('rowDiagram',a,'До · '+a)}${button('rowDiagram',b,'После · '+b)}</div>`;
 const side=pad(summary);
 const chart=card(strip(`<h2>От строки к столбцу</h2>${choice('corner',Array.from({length:Math.ceil(scope.length/(n*(n-1)))},(_,i)=>[i,'Границы '+(i+1)]),corner,'Набор задержек')}`)+
    `<div class="pad scroll"><div class="viz" style="display:flex;justify-content:center"><canvas id="transfers" aria-label="Результат перехода между двумя комбинациями входов"></canvas></div></div>`+
    strip(klegend(['#96d3c0','Без замечаний'],['#f3b453','Предупреждение'],[danger,'Нарушение'],['#dfe7e9','Пропуск'])+
      `<small>${fmt(t.count)} из ${fmt(t.total)}</small>`));
 const notes=pad(`<h2>Область проверки</h2><p>${H(t.scope)}</p><div class="items">${Object.entries(t.notes_by||{}).map(([k,x])=>badge((k==='overlap'?'Наложение':k)+' · '+fmt(x),'warn')).join('')}${Object.entries(t.failures_by||{}).map(([k,x])=>badge(k+' · '+fmt(x),'danger')).join('')}</div>`);
 return split(cols(chart,notes),side,true)
}
function startView(){
 const t=d.waves;
 const idx=shot??t.issues.find(x=>x.case!=null)?.case??t.warnings.filter(x=>x.phase===0)[0]?.case??row;
 const chosen=t.cases[idx]||t.cases[0];
 const issues=[...t.issues,...t.warnings].filter(e=>e.case===idx);
 const traces=chosen.events;
 const affected=[...new Set(issues.map(x=>x.output||x.key).filter(n=>D.functions[n]))];
 const side=pad(`<h2>Сценарий №${idx}</h2>${kv('Начальное состояние',chosen.row)}${kv('Следующее',chosen.next)}${kv('Смена входов',fmt(t.switch_ms)+' мс')}${kv('Потеря питания',fmt(t.power_off_ms)+' мс')}
 ${issues.map(l=>flag(cause(l)+(l.transitions?' · '+l.transitions.map(x=>fmt(x[0])+' мс → '+x[1]).join(', '):''),t.issues.includes(l)?'danger':'warn')).join('')}
 ${affected.map(linksFor).join('')}${button('rowDiagram',chosen.row,'Открыть схему · №'+chosen.row,'link')}<hr>${table(['мс','Переход'],traces.map(([ms,k,u])=>tr([fmt(ms),moment(idx,ms,k,k+' → '+u)])).join(''),'table-tight')}`);
 const list=t.cases.map((z,i)=>[i,'Сценарий '+i+' · '+z.row+' → '+z.next+(z.pulses.length?' · '+z.pulses.join(', '):'')]);
 const body=strip(choice('shot',list,idx,'Сценарий запуска')+badge(fmt(t.startup_notes)+' предупрежд. при старте',t.startup_notes?'warn':'good'))+
  `<div class="pad">${timeline(traces,{},null,t.labels)}<p class="sub">${H(t.scope)}</p></div>`;
 return split(card(body),side,true)
}
function transition(){
 const t=d.transfers,ready=t?.count>0;
 const choice=ready&&shot==null?'sweep':'start';
 title('Переходы и импульсы',ready?'Проверьте любую смену состояния. В каждой ячейке сохранена последовательность выходных событий.':'Выход из отбора до полного перебора. Ниже доступен исходный сценарий.',
   ready?tabs('transView',{sweep:'Все переходы',start:'Пуск и снятие питания'},choice):'');
 return choice==='sweep'?transferView():startView()
}
function paintCharts(){
 if($('#powerHeat'))drawSupply();
 if($('#pairs')){
   const m=activeTime();
   plotGrid('#pairs',m.labels,(i,j)=>{
    const cell=m.matrix[i][j];if(!cell)return ['#eff2f3',null];
    const x=cell.predicted?.[1]??0;
    return [!cell.ok?'#f5aab1':i===j?'#d7e3e4':x>0?'#a3dcca':x<0?'#bad4ec':'#e4f2ec',
            cell.ok?fmt(x,1):'!',cell.ok?dark:danger]
   },(i,j)=>pairText(m,i,j),(i,j)=>{heat=[i,j];display()},heat,true)
 }
 if($('#transfers')){
  const t=d.transfers,n=t.states;
  const val=(i,j)=>i===j?undefined:t.index[posId(i,j,n)]?.[1];
  plotGrid('#transfers',Array.from({length:n},(_,i)=>i),(i,j)=>[['#96d3c0','#f3b453',danger][val(i,j)]||'#e1e8ea',
    n<=16?['✓','⚠','×'][val(i,j)]||'–':null,val(i,j)===2?'#fff':dark],
   (i,j)=>'№ '+i+' → № '+j+'\n'+(i===j?'Без смены входов':transferName(val(i,j))),
   (i,j)=>{if(i!==j&&val(i,j)!=null){pair=[i,j];display()}},pair)
 }
 if($('#pulses'))drawTimers()
}


const dcName=k=>({feed:'Ток источника',rail:'Общая шина'})[k]||k.replace(/^outputs\./,'Выход ').replace(/^coils\./,'Катушка ').replace(/^poles\./,'Группа ');
let powerMode='switch',powerCell=null,powerData=null;
function boundPanel(b){
 if(!b)return '';
 const ok=b.status==='bounded',blocked=b.status==='failed';
 const text=ok?'Предел доказан':blocked?'Есть нарушение':b.status==='open'?'Не доказан':'Справочно';
 const status=ok?'good':blocked?'danger':'warn';
 const exp=b.experiment,pk=exp?.power?.peak;
 const note=blocked?'Один из опытов нарушил условие.':ok?'Условие выполняется при любом порядке замыканий для резистивной модели.':
    'Граница завышает ток. Само превышение оценки ещё не доказывает перегрузку.';
 return pad(`<div class="between"><h2>Ток при любом порядке</h2>${badge(text,status)}</div>`+
   kv('Сумма токов катушек',fmt(b.coil_ma)+' мА')+
   kv('Все нагрузки',fmt(b.loads_ma)+' мА')+
   kv('Снижение сопротивлений',fmt(b.drop_pct)+' %')+
   kv('Напрямую от источника',fmt(b.direct_ma)+' мА')+
   kv('С общим проводником',fmt(b.upper_ma)+' мА')+
   (ok?kv('Гарантированный запас',fmt(b.reserve_ma)+' мА'):'')+
   `<p class="sub">${H(note)} В оценке одновременно запитаны все нагрузки и катушки. Сопротивления контактов приняты нулевыми.</p>`+
   (b.tests?kv('Отдельные опыты',b.tests):'')+
   (b.skew_us?kv('Разброс входов',fmt(b.skew_us)+' мкс'):'')+
   (pk?`<hr><b>Опыт № ${exp.start} → № ${exp.end}</b>${kv('Пиковый ток',fmt(pk.ma)+' мА')}
   <div class="sub">${Object.entries(exp.skews).map(([n,u])=>H(n)+' +'+fmt(u)+' мкс').join(' · ')}</div>
   ${button('boundTime',pk.at_us,'Показать в '+fmt(pk.at_us/1000)+' мс →','link')}`:''))
}
function showBound(us){
 const exp=d.separation?.supply?.experiment;
 if(!exp)return;
 const p=probeFrame({exp});
 motion={record:p,origin:'power',powerTrace:exp.power.profile,
    times:[...new Set([0,...p.records.map(t=>t[0]),...p.changes.map(x=>x[0]/1000),us/1000])].sort((a,b)=>a-b)};
 freezeAt(us/1000);element=''
}
function powerNotice(p,steady){
 const bound=d.separation?.supply,exp=bound?.experiment;
 let result='';
 if(bound?.status==='failed'&&exp){
    const first=exp.power.issues?.[0],peak=exp.power.peak;
    const at=first?.at_us??peak.at_us;
    const changes=Object.entries(exp.skews).filter(([s,t])=>t).map(([s,t])=>H(s)+' +'+fmt(t)+' мкс').join(' · ');
    const msg=first?.reason==='overload'?'Ток '+fmt(first.actual)+' мА при пределе '+fmt(first.limit)+' мА':
        first?H(cause(first))+' · '+fmt(first.actual)+' при пределе '+fmt(first.limit):'Расчёт расходится с воспроизведением';
    result+=`<div class="between flag danger" role="alert"><div><b>${msg}</b><br>Опыт № ${exp.start} → № ${exp.end}${changes?' · '+changes:''} · ${H(D.supply.ref)}</div>${button('boundTime',at,'К отказу в '+fmt(at/1000)+' мс →','compact')}</div>`
 }else if(bound?.status==='open'){
    result+=flag('Запас при разбросе не подтверждён. Верхняя оценка '+fmt(bound.upper_ma)+' мА при пределе '+fmt(bound.limit_ma)+' мА. В выполненных опытах превышение не воспроизведено.')
 }
 if(steady&&!p.ok)result+=`<div class="between flag danger">Есть нарушение при переключении ${button('powerMode','switch','Открыть переключения →','compact')}</div>`;
 if(d.transfers.state!=='complete'||!d.waves.full_corners)result+=flag('Проверена только часть переходов или крайних точек. Максимум относится к проверенной части.');
 return result
}
function showSupply(){
 const p=d.transfers?.switching;
 if(!p?.curves?.length)return electrical();
 const action=tabs('powerMode',{switch:'Переключения',steady:'Постоянный режим'},powerMode);
 if(powerMode==='steady'){
    const view=electrical();$('#bar').insertAdjacentHTML('beforeend',action);return powerNotice(p,true)+view
 }
 title('Ток во время переключений','Строка задаёт исходное состояние, столбец — новое. На диагонали показана подача питания.',action);
 const peak=p.peak,n=F.rows.length,lim=D.supply.limit_ma;
 const select=powerCell?.variant===v?powerCell:{...peak,variant:v};
 const cells=new Map();
 for(const c of p.curves){
    if(c.corner!==select.corner)continue;
    const max=Math.max(...c.points.map(z=>z[1]));
    cells.set(c.start*n+c.end,{...c,max,bad:c.points.some(z=>z[3])})
 }
 const cur=cells.get(select.start*n+select.end)||cells.values().next().value;
 powerData={cells,cur,n,lim};
 const band=d.transfers.state==='complete'&&d.waves.full_corners;
 const label=cur.case<0?'Подача питания · '+cur.start:'№ '+cur.start+' → № '+cur.end;
 const total=Math.max(...p.curves.map(x=>x.corner))+1;
 const highlights=grid(stat('При одновременной смене',fmt(peak.ma,3)+' мА'),stat('Предел',fmt(lim)+' мА'),
     stat('Запас',fmt(peak.reserve_ma,3)+' мА',peak.reserve_ma<0?'inkbad':peak.reserve_ma<lim*.05?'inkwarn':'inkgood'),
     stat('Кадры с нарушением',fmt(p.violating)+' / '+fmt(p.frames),p.ok?'inkgood':'inkbad'));
 const panels=card(strip(`<h2>Максимум тока · мА</h2>${button('peakPower','','К наибольшему току','compact')}${total>1?choice('powerCorner',Array.from({length:total},(_,i)=>[i,'Границы '+(i+1)]),select.corner,'Набор задержек'):''}`)+
   `<div class="pad scroll"><div class="viz" style="display:flex;justify-content:center"><canvas id="powerHeat" aria-label="Токи по состояниям и переключениям"></canvas></div></div>`+
   strip(klegend(['#bfe6e4','До 75 %'],['#2c877c','75–95 %'],['#f3b453','От 95 %'],[danger,'Нарушение'],['#e1e8ea','Нет данных'])));
 const eventRows=cur.points.map(([t,i,u,failed])=>tr([button('powerTime',t,fmt(t/1000)+' →','link'),
    badge(fmt(i),failed?'danger':(i>lim*.95?'warn':'')),fmt(u/1000,4)],null,null,cur.max===i)).join('');
 const relevant=p.issues.find(a=>a.corner===cur.corner&&a.start===cur.start&&a.end===cur.end);
 const fail=relevant?flag(dcName(relevant.key)+' · '+fmt(relevant.actual)+' при ограничении '+relevant.limit,'danger'):'';
 const info=pad(`<div class="between"><h2>${H(label)}</h2>${badge(cur.bad?'Нарушение':'В пределах',cur.bad?'danger':'good')}</div>`+
    kv('Пик в этом режиме',fmt(cur.max)+' мА')+kv('Запас по току',fmt(lim-cur.max)+' мА')+
    `<p class="sub">Нажмите время. Откроются реальные положения контактов по журналу симуляции.</p>`+
    table(['мс','мА','В'],eventRows,'table-tight')+fail+
    (relevant||p.ok?'':p.issues.length?`<hr>${button('failedPower','','Показать первое нарушение →','link')}`:''));
 const all=card(strip('<h2>Все снимки сети</h2>')+table(['Точка','Ед.','Расчёт','По узлам','Нарушения'],
    p.matrix.map(item=>tr([H(dcName(item.key)),H(item.units),span(item.calculated),span(item.observed),item.issues?badge(fmt(item.issues),'danger'):badge('✓','good')])).join(''),'table-tight'));
 return powerNotice(p,false)+split(cols(highlights,panels,all),cols(info,boundPanel(d.separation?.supply),pad(`<h2>Область проверки</h2>`+
    kv('Полнота перебора',band?'Все заданные переходы':'Часть переходов')+
    kv('Состояний контактов и входов',fmt(p.distinct))+kv('Сравнений двух методов',fmt(p.points))+
    kv('Расхождение, мВ или мА',fmt(p.peak_error,8))+`<p class="sub">${H(p.scope)}</p>`+
    `<p class="sub">Цвет при 95 % служит для навигации. Проверяемый предел взят из ${button('req',D.supply.ref,D.supply.ref,'link')}.</p>`)),true)
}
function drawSupply(){
 const {n,cells,cur,lim}=powerData,cell=(i,j)=>cells.get(i*n+j);
 plotGrid('#powerHeat',Array.from({length:n},(_,i)=>i),(i,j)=>{
   const a=cell(i,j),val=a?.max/lim;
   const text=n<=8?(a?fmt(a.max,2):'–'):n<=16?(a?fmt(a.max,0):'–'):null;
   return [!a?'#e1e8ea':a.bad?danger:val>=.95?'#f3b453':val>=.75?'#2c877c':'#bfe6e4',text,
     a&&(a.bad||val>=.75&&val<.95)?'#fff':dark]
 },(i,j)=>`№ ${i} → № ${j}\n${cell(i,j)?fmt(cell(i,j).max)+' мА':'Нет данных'}`,
 (i,j)=>{if(cell(i,j)){powerCell={variant:v,start:i,end:j,corner:cur.corner};display()}},[cur.start,cur.end])
}
function contactAt(t){
 const c=powerData.cur;
 corner=c.corner;pair=c.case<0?null:[c.start,c.end];
 const index=d.waves.cases.findIndex(x=>x.row===c.start&&x.corner===corner);
 openTime((c.case<0?index:'transfer')+'@'+(+t/1000)+'@');
 if(motion){motion.origin='power';motion.powerTrace=c.points}
}
function electrical(){
 title('Питание и токи','Расчёт по ветвям и решение сети методом узловых потенциалов. Для одной строки показаны значения второго метода.',stateChoice());
 const x=d.dc,m=x.matrix,item=m.find(v=>v.key===dcKey)||m[0];
 const source=m.find(k=>k.key==='feed'),rail=m.find(k=>k.key==='rail'),supply=D.supply;
 const rows=m.map(p=>tr([H(dcName(p.key)),H(p.units),span(p.calculated),span(p.observed),fmt(x.readings[row][p.key]),p.issues?badge(p.issues,'danger'):badge('✓','good')],'dcKey',p.key,p.key===item.key)).join('');
 const marks=grid(stat('Пик без переключений',fmt(source.observed[1],2)+' мА'),stat('Предел',fmt(supply.limit_ma)+' мА'),
   stat('Мин. шины',fmt(rail.observed[0]/1e3)+' В'),stat('Проверено точек',fmt(x.points)));
 const info=`<h2>${H(dcName(item.key))}</h2>${label('Режим №'+row)}<div class="large">${fmt(x.readings[row][item.key],4)} ${H(item.units)}</div>`+
   kv('В рабочем состоянии',span(item.active))+kv('Максимум',fmt(item.observed[1]))+kv('Расхождение методов',fmt(x.peak_error,8))+
   `<hr>${button('caseRow',item.worst_row,'Максимум · №'+item.worst_row,'link')}
   ${item.active_low_row!=null?`<br>${button('caseRow',item.active_low_row,'Минимум при работе · №'+item.active_low_row,'link')}`:''}
   <hr>${button('rowDiagram',row,'Открыть путь тока','primary')} ${button('req',supply.ref,supply.ref,'link')}`;
 const issue=x.issues.filter(k=>k.key===item.key)[0];
 const block=issue?flag(`${cause(issue)}. №${issue.row} · ${fmt(issue.actual)} при пределе ${issue.limit}`,'danger'):'';
 return split(cols(marks,card(table(['Точка','Ед.','Расчёт','По узлам','№'+row,'Итог'],rows,'table-tight'))),
   pad(info+block)+pad(`<h2>Модель цепи</h2><p>${H(x.scope)}</p>${kv('Подача и возврат',fmt(supply.feed_mohm)+' мОм')}${kv('Замкнутый контакт',fmt(supply.contact_mohm)+' мОм')}${kv('Напряжение нагрузки от',fmt(supply.min_mv/1000)+' В')}<p class="sub">Катушки и нагрузки представлены постоянными сопротивлениями, полученными из токов при 24 В. Привод задан временной моделью и отдельным входным током команды.</p>`))
}
function protectiveContacts(key){
 const rule=q.audit?.protected?.find(g=>g.ref===key);
 if(!rule||!rule.contacts.length)return '';
 const parts=rule.contacts.map(id=>net.contacts.find(t=>t.id===id)).filter(Boolean);
 if(!parts.length)return '';
 const group=new Set(parts.map(t=>t.relay));
 const branch=parts.map(t=>{
   const more=net.contacts.filter(n=>n.relay===t.relay&&!rule.contacts.includes(n.id));
   return '<div class="pills">'+button('el',t.id,t.relay+' · '+t.pins.join('–')+' → '+t.owner,'compact')+
    more.map(n=>button('el',n.id,n.pins.join('–')+' → '+n.owner,'link','Другая группа того же реле')).join('')+'</div>'
 }).join('');
 return '<div data-protection="'+H(key)+'">'+label('Защита '+rule.output+' по '+rule.drive)+
    kv('Контактов / механизмов',parts.length+' / '+group.size)+branch+
    (parts.some(t=>net.devices[t.relay].uses.some(x=>!rule.contacts.includes(x)))?'<p class="sub">На одной строке показаны разные группы одного реле. При заклинивании якоря все его группы остаются в одном механическом положении.</p>':'')+'</div>'
}
function faults(){
 const f=d.continuity;
 const selected=f.faults.map((item,i)=>[item,i]).filter(([r])=>faultMode==='all'||faultMode==='guard'&&r.mandatory_failures.length||faultMode==='changes'&&r.deviations);
 if(!selected.some(([,i])=>i===fault))fault=selected[0]?.[1]??-1;
 if(fault===-2&&f.faults.some(t=>t.mandatory_failures.length))fault=f.faults.findIndex(z=>z.mandatory_failures.length);
 title('Что откажет вместе',f.assumption,tabs('faultMode',{all:'Все отказы',changes:'Есть изменения',guard:'Нарушен запрет'},faultMode));
 const name=r=>r.kind==='pole'?(r.forced?'Залипание':'Обрыв'):(r.forced?'Механизм включён':'Механизм отключён');
 const rows=selected.map(([r,i])=>tr([H(r.item),name(r),r.checked,r.deviations,r.hazards,r.missed,r.mandatory_failures.length?badge(r.mandatory_failures.join(', '),'danger'):badge('—')],'fault',i,i===fault)).join('');
 const r=f.faults[fault],cases=Object.entries(f.guards);
 let panel=cases.length?pad(`<h2>Обязательная проверка</h2>${cases.map(([k,o])=>`<div class="between">${button('req',k,k,'link')}${badge(fmt(o.violations)+' наруш. из '+fmt(o.cases),o.violations?'danger':'good')}</div>
   <p>${H(D.history[k].text)}</p>${protectiveContacts(k)}${o.example?`<p class="code">${H(o.example.path.join(' → '))}</p>${button('rowDiagram',o.example.row,'Штатное состояние №'+o.example.row,'link')}`:''}`).join('')}`):pad('В реестре нет обязательных запретов на одиночный отказ.');
 if(r){
   const sample=r.sample;
   const view=`<h2>${H(r.item)}</h2>${badge(name(r),'blue')}${kv('Отклонения',r.deviations)}${kv('Ложная выдача',r.hazards)}${kv('Нет выдачи',r.missed)}
   ${sample?`<p class="note">Первое отклонение в строке №${sample.row}</p>${button('rowDiagram',sample.row,'Посмотреть исходный режим','link')}`:'<p>В проверенных состояниях изменений выходов нет.</p>'}
   <hr>${button('el',r.item,'К аппарату','primary')}`;
   panel+=pad(view)
 }
 return split(card(strip(`<h2>${fmt(f.tests)} комбинаций</h2>${badge('Без питания выключено · '+f.loss+' / '+F.count,'blue')}`)+table(['Группа','Отказ','Режимы','Отличия','Ложные','Пропуски','Норма'],rows||tr(['—','Ничего не найдено']),'table-tight')),panel)
}
let senseView='grid',senseStart='0';
function sensorTrace(r,band,c){
 const z=r.examples[+senseStart]||r.examples[0];
 const list=z.points, columns=z.responsive;
 const y=38, dx=100;
 let draw='';
 const values=list.map(t=>t.value);
 const floor=Math.min(...values),ceiling=Math.max(...values);
 const min=58,dy=t=>min+120*(ceiling-t)/Math.max(.00001,ceiling-floor);
 for(const [i,p]of list.entries()){
   const u=70+i*dx,t=dy(p.value);
   draw+=`<line x1="${u}" y1="38" x2="${u}" y2="201" stroke="#deebe8"/>`;
   if(i)draw+=`<path d="M${u-dx} ${dy(list[i-1].value)} H${u} V${t}" fill="none" stroke="${live}" stroke-width="2.5"/>`;
   draw+=`<circle cx="${u}" cy="${t}" r="4.5" fill="${live}"/>`+txt(u,t-12,fmt(p.value),14,dark,'middle',700)
 }
 const graph=`<svg viewBox="0 0 740 210" width="100%">${txt(22,22,'Показание · '+c.units,14,muted,'start')}${draw}</svg>`;
 const rows=list.map((p,i)=>tr([fmt(i*r.interval_ms),fmt(p.value),badge(p.signal?'1':'0',p.signal?'good':''),...columns.map(n=>badge(String(+p.actual[n]),p.expected[n]!==p.actual[n]?'danger':p.actual[n]?'good':'')),button('rowDiagram',p.row,'№ '+p.row,'link')],'rowDiagram',p.row)).join('');
 return pad(`<div class="between"><h2>${H(band)} · изменение показаний</h2>${tabs('senseStart',{'0':'Снизу','1':'Сверху'},senseStart)}</div>
 ${graph}${table(['Время, мс',c.units,band,...columns,'Схема'],rows)}
 <small>В таблице показаны состояния к концу каждого шага. Нажмите строку, чтобы проследить ток в соответствующем состоянии. После снятия питания ${Object.values(z.power_off).some(Boolean)?'остался активный выход':'все выходы сняты'}.</small>`)
}
function sensor(){
 const a=R['sensor.'+band];
 title('Границы аналогового входа','Два порога с памятью состояния. Проверка крайних отклонений датчика и уставок.',
      (d.analog?.channels?.[band]?.examples?.length?tabs('senseView',{grid:'Пороги',trace:'Сигнал и выходы'},senseView):'')+choice('band',D.sensors.map(z=>[z,z]),band,'Аналоговый вход'));
 if(!a)return pad('Канал ещё не испытан');
 const c=a.criteria,rows=a.variants,k=a.pick;
 const lows=[...new Set(rows.map(p=>p.low))],highs=[...new Set(rows.map(p=>p.high))];
 const x=focus?.split('/').map(Number),point=rows.find(z=>z.low===x?.[0]&&z.high===x?.[1])||k||rows[0];
 const w0=640,H0=440,dx=548/highs.length,dy=346/lows.length;
 let body=txt(344,25,'Включение · '+c.units,15,dark,'middle',650);
 for(const [i,L] of lows.entries())if(i%Math.max(1,Math.ceil(18/dy))===0)body+=txt(53,62+i*dy+dy/2+4,L,13,muted,'end');
 for(const [j,U]of highs.entries())if(j%Math.max(1,Math.ceil(32/dx))===0)body+=txt(63+j*dx+dx/2,52,U,13,muted);
 body+=`<g transform="translate(17 238) rotate(-90)">${txt(0,0,'Снятие · '+c.units,15,dark,'middle',650)}</g>`;
 for(const o of rows){
    const xp=63+highs.indexOf(o.high)*dx,yp=62+lows.indexOf(o.low)*dy;
    const a=rect(xp+1,yp+1,dx-1.8,dy-1.8,Math.min(3,dx/4,dy/4),o===k?'#087968':o.ok?'#b8e5d7':'#fae0d9',o===point?dark:'transparent','frame')+
      (dy>=18&&dx>=22?txt(xp+dx/2,yp+dy/2+4,o===k?'✓':o.score,11,o===k?'#fff':o.ok?live:'#934439'):'');
    body+=clickable('focus',o.low+'/'+o.high,a,`${o.low} / ${o.high} · ${o.ok?'Допустимо':o.cause.join(', ')}`)
 }
 const lab={off:'Не снимается на нижней границе',on:'Не включается на верхней границе',chatter:'Риск дребезга от шума'};
 let panel=pad(`<h2>Выбранные пороги</h2>${k?grid(stat('Снять',k.low+' '+c.units),stat('Выдать',k.high+' '+c.units)):flag('Допустимых пар нет','danger')}
 ${kv('Погрешность', '±'+c.tolerance+' '+c.units)}${kv('Шум','±'+c.noise+' '+c.units)}${kv('Корректных пар',a.valid+' из '+rows.length)}
 <p>${H(D.history[a.ref].text)}</p>${button('req',a.ref,'Источник · '+a.ref,'link')}`);
 const r=d.analog?.channels?.[band];
 if(r){
   panel+=pad(`<h2>Действие на выходы</h2>${r.examples.length?`${kv('Режимов остальных входов',r.backgrounds)}${kv('Реакций датчика',r.samples)}${kv('Разных траекторий сети',r.tests)}${kv('Состояний выходов',r.checks)}<p>${H(r.consumers.join(' · '))}</p>`:''}${!r.ok?flag('Нарушение при проверке · '+(r.issues[0]?.reason||band),'danger'):badge('Расчёт совпал с симуляцией','good')}
   ${r.examples.length&&senseView==='grid'?button('senseView','trace','Показать процесс →','link'):''}`);
   if(senseView==='trace'&&r.examples.length)return split(sensorTrace(r,band,c),panel)
 }
 panel+=pad(`<h2>Проверка ${point.low} / ${point.high} ${H(c.units)}</h2>${point.ok?flag('Запас '+point.score+' '+c.units,'good'):point.cause.map(s=>flag(lab[s]||s,'danger')).join('')}
 <small>Число в ячейке показывает наименьший запас в целых единицах. Галочка у выбранной пары.</small>`);
 return split(card(`<div class="pad"><svg viewBox="0 0 ${w0} ${H0}" width="100%">${body}</svg>${klegend([live,'Выбор'],['#b8e5d7','Допустимо'],['#fae0d9','Отказ'])}</div>`),panel)
}

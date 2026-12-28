// Contact sequence margins. Distinguish a calculated bound from a witnessed pulse.
let reserveKey='',edgeNo=-1;
function clearReserve(){reserveKey='';edgeNo=-1}
function reserveData(){
 const s=d.separation;
 if(!s?.complete)return null;
 const keys=Object.keys(s.profiles);
 if(!keys.includes(reserveKey))reserveKey=Object.values(s.rules)[0]?.profile||'0:0';
 const group=s.profiles[reserveKey];
 const rules=Object.entries(s.rules).filter(([,r])=>r.profile===reserveKey);
 const trials=s.probes?.[reserveKey];
 const result=group.edges.map((e,i)=>{
   const needs=rules.filter(([k,r])=>Object.hasOwn(r.worst,e.output));
   const limit=needs.length?Math.max(...needs.map(([,r])=>r.minimum_us)):null;
   const proof=trials?.records.find(t=>t.index===i);
   const diagnostic=reserveKey==='0:0'?s.witnesses.find(t=>['output','first','last','start','end'].every(key=>t.edge[key]===e[key])):null;
   return {i,e,needs,limit,proof,diagnostic,exp:(proof||diagnostic)?.experiment}
 });
 const order=result.slice().sort((a,b)=>Number(b.limit!=null)-Number(a.limit!=null)||
   a.e.gap_us-b.e.gap_us||Number(!!b.exp)-Number(!!a.exp)||a.i-b.i);
 if(!result[edgeNo]||edgeNo===-1)edgeNo=order[0]?.i??0;
 return {s,group,rules,trials,keys,order,selected:result[edgeNo]}
}
function probeFrame(x){
 const exp=x.exp;
 return {title:'Опыт № '+exp.start+' → № '+exp.end,initial:d.continuity.normal[exp.start],
   records:exp.events,changes:exp.inputs,to:exp.end,start:exp.start,transition:true,live:true}
}
function freezeProbe(token){
 const chosen=reserveData().selected;
 if(!chosen?.exp)return;
 const [ms,tag]=token.split('@'),p=probeFrame(chosen);
 motion={record:p,origin:'reserve',times:[...new Set([0,...p.records.map(t=>t[0]),...p.changes.map(x=>x[0]/1000),+ms])].sort((a,b)=>a-b)};
 motion.powerTrace=chosen.exp.power?.profile;
 freezeAt(+ms);element=tag||'Y.'+chosen.e.output
}
const probeButton=(ms,tag,name)=>button('experimentTime',ms+'@'+tag,name||fmt(ms)+' мс →','link');
function probeChart(exp,initial,signals,out){
 const duration=Math.max(0.001,...exp.events.map(x=>x[0]));
 const errors=exp.pulses.filter(p=>p.output===out);
 const critical=errors[0];
 const center=critical?(critical.end_us+critical.begin_us)/2000:0;
 const space=critical?Math.max(.003,critical.width_us/1000*1.4):duration;
 const lo=critical?Math.max(0,center-space):0,hi=critical?center+space:duration*1.07;
 const x=value=>98+(value-lo)/(hi-lo)*293;
 const Y=k=>30+34*k;
 const fmtMs=t=>fmt(t,4);
 const shade=errors.filter(p=>p.begin_us/1000<hi&&p.end_us/1000>lo).map(p=>{
   const a=x(Math.max(lo,p.begin_us/1000)),b=x(Math.min(hi,p.end_us/1000));
   return `<rect x="${a}" y="1" height="108" width="${b-a}" fill="#fee3e5"/>`
 }).join('');
 let art=shade;
 for(let i=0;i<4;i++){
    const t=lo+(hi-lo)*i/3,at=x(t);
    art+=line(at,5,at,109,'#c9dadd',.8)+txt(at,125,fmtMs(Math.round(t*1000)/1000),11,muted,'middle')
 }
 signals.forEach((id,k)=>{
   const y=Y(k);
   let high=!!initial[id],at=lo;
   const stroke=id==='Y.'+out&&critical?danger:live;
   const move=t=>{art+=line(x(at),y-16*high,x(t),y-16*high,high?stroke:'#76959a',high?2.6:1.6);at=t};
   art+=txt(87,y-5,crop(id,12),11,dark,'end',600,true);
   for(const [ms,key,bit]of exp.events){
     if(key!==id||ms>hi)continue;
     if(ms>=lo){move(ms);art+=line(x(ms),y-16*high,x(ms),y-16*bit,stroke,1.6)}
     high=!!bit
   }
   move(hi)
 });
 return `<svg aria-label="Участок времени, мс" viewBox="0 0 414 135" width="100%">${art}</svg>`
}
function probeCard(z){
 const {e,limit,proof,diagnostic,exp,needs}=z;
 const bad=limit!=null&&e.gap_us<limit;
 let detail=`<div class="between"><h2>${H(e.output)} · № ${e.start} → ${e.end}</h2>${badge(e.gate==='&'?'Последовательно':'Параллельно','blue')}</div>`;
 detail+=grid(stat('Запас, мкс',fmt(e.gap_us),bad?'inkbad':e.gap_us<=0?'inkwarn':'inkgood'),stat('Требуется, мкс',limit==null?'—':fmt(limit)))+
   `<div class="pills">${needs.map(x=>atCondition(x[0])).join('')}${atFunction(e.output)}${button('pair',e.start+','+e.end,'Номинальный переход','compact')}</div>`;
 const side=(id,tag,tick)=>{
   const pole=net.contacts.find(x=>x.id===id);
   return tr([tag,pole?button('el',pole.relay,id,'link'):H(id),H(pole?.relay),fmt(tick/1000)])
 };
 detail+=`<hr>${table(['Контакт','Группа','Реле','мс'],side(e.first,'Первый ≤',e.latest_first_us)+side(e.last,'Второй ≥',e.earliest_last_us))}`+
   `<p class="sub">${e.gate==='&'?'Разорвать цепь до замыкания другого пути.':'Замкнуть новый путь до потери прежнего.'} Из раннего момента второго события вычитается поздний момент первого.</p>`;
 if(!exp)return pad(detail+flag(bad?'Расчётный запас меньше требуемого. Отдельной записи импульса здесь нет.':'Для этой пары сохранена только расчётная оценка.'));
 const errors=exp.pulses.filter(p=>p.output===e.output);
 const t=errors[0];
 const notice=!exp.match?flag('События расчёта и симуляции разошлись.','danger'):
   t?flag((t.bit?'Ложное включение':'Провал сигнала')+' · '+fmt(t.width_us)+' мкс. '+fmt(t.begin_us/1000)+' → '+fmt(t.end_us/1000)+' мс.','danger'):
   flag('В этом опыте лишнего переключения '+e.output+' нет.',bad?'warn':'good');
 let sub=`<h2>${diagnostic?'Проба чувствительности':'Испытание на границе'}</h2>${notice}`;
 const lags=[...Object.entries(exp.adjust).filter(([k,z])=>z.some(Boolean)).map(([k,z])=>k+' · '+z.map(t=>t>0?'+'+t:t).join(' / ')),
             ...Object.entries(exp.skews).map(([k,v])=>k+' · +'+v)];
 const previous={...d.continuity.normal[e.start].positions,...Object.fromEntries(Object.entries(F.rows[e.start].expected).map(([k,v])=>['Y.'+k,v]))};
 const names=[...new Set([e.first,e.last].map(k=>net.contacts.find(p=>p.id===k)?.relay).filter(Boolean).concat('Y.'+e.output))];
 sub+=probeButton(t?t.begin_us/1000:0,'Y.'+e.output,t?'Показать ложное переключение на схеме →':'Показать этот опыт на схеме →');
 sub+=probeChart(exp,previous,names,e.output);
 if(lags.length)sub+=`<p class="sub">Поправки, мкс · отпускание / включение</p><div class="mono">${lags.map(H).join('<br>')}</div>`;
 if(proof?.gap_us!=null)sub+=kv('Разница этих фронтов',fmt(proof.gap_us)+' мкс');
 if(diagnostic)sub+=`<small>Диагностический сдвиг вне номинала. Приёмка требует своего критерия.</small>`;
 sub+=`<div class="between"><h3>Состояние схемы</h3>${probeButton(t?t.begin_us/1000:0,'Y.'+e.output,t?'К импульсу →':'К началу →')}</div>`;
 const ev=exp.events.map(([ms,k,b])=>[ms,k,b,false]);
 for(const [us,updates] of exp.inputs)for(const [k,b]of Object.entries(updates))ev.push([us/1000,k,b,true]);
 const eventList=ev.sort((a,b)=>a[0]-b[0]).map(([ms,k,b,isInput])=>tr([probeButton(ms,isInput?'Y.'+e.output:k,fmt(ms)),H(k),badge(b?'Вкл':'Откл',b?'blue':'')])).join('');
 sub+=table(['мс','Сигнал','Состояние'],eventList);
 return pad(detail)+pad(sub)
}
function reserveView(){
 const data=reserveData();
 if(!data){
   title('Запас между событиями','Доступен после проверки переходов');
   return pad(flag('Нет полной записи по этой ветви.')+button('go','search','Показать причину →','link'))
 }
 const {s,group,trials,keys,order,selected}=data;
 const menu=choice('profile',keys.map(k=>{const p=s.profiles[k];return [k,k==='0:0'?'По карточкам':'Входы до '+fmt(p.skew_us)+' мкс · реле ±'+fmt(p.tolerance_us)+' мкс']}),reserveKey,'Расчётный разброс');
 title('Запас между событиями',short(v)+' · границы по контактным группам. Отрицательный запас указывает на риск изменения порядка.',menu);
 let msg=grid(stat('Проверено переходов',fmt(group.checked)),stat('Пар по выходам',group.comparisons),
   stat('Опытов на границе',trials?trials.tested:'—'),stat('Лишних импульсов',trials?trials.pulses:'—',trials?.pulses?'inkbad':''));
 if(trials?.invalid.length)msg+=flag('Допуск включает неположительное время. Уточните данные реле '+trials.invalid.join(', '),'danger');
 if(!trials)msg+=flag('Приведены расчётные границы по задержкам из карточек. Для обязательного запаса задайте отдельное требование.');
 const rows=order.map(({e,i,limit,proof,diagnostic,exp})=>{
   const failed=limit!=null&&e.gap_us<limit;
   const pulse=exp?.pulses.some(p=>p.output===e.output);
   const verdict=!exp?'—':!exp.match?badge('Расхождение','danger'):pulse?badge('Импульс','danger'):badge('Без импульса','good');
   return tr([H(e.output),H(e.first)+' → '+H(e.last),e.start+' → '+e.end,badge(fmt(e.gap_us),failed?'danger':e.gap_us<=0?'warn':limit!=null?'good':'blue'),fmt(limit),verdict],'edge',i,i===edgeNo)
 }).join('');
 const main=cols(pad(msg),card(strip(`<h2>Контакты, определяющие порядок</h2><small>мкс · худшая пара режимов</small>`)+table(['Выход','Порядок','Режимы','Запас','Нужно','Опыт'],rows||tr(['—','Нет конкурирующих пар','','','','']))));
 const panel=selected?probeCard(selected):pad('В этой ветви нечего сравнивать по порядку событий.');
 return split(main,panel,true)
}

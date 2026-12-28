// Decode SimPy observations. Never solve a new design in the viewer.
let motion=null;
function eventProfile(a,b,c){
 const n=F.rows.length,t=d.transfers,idx=c*n*(n-1)+a*(n-1)+b-Number(b>a);
 const book=t.profiles?.[c],entry=t.index?.[idx];
 if(!book||!entry)return null;
 const initial=d.continuity.normal[a],target=F.rows[b].inputs,prior=F.rows[a].inputs,pattern=t.patterns[entry[0]];
 const records=[];
 for(const [name,item] of Object.entries(net.devices)){
    const src=item.drive;
    let key=String(Number(initial.positions[name]));
    if(Object.hasOwn(prior,src)){
       if(prior[src]!==target[src])key+='|0:'+Number(target[src])
    }else for(const [ms,value] of pattern[src]||[])key+='|'+Math.round(ms*1000)+':'+value;
    const h=book[name]?.[key];
    if(!h)return null;
    for(const [ms,val] of h)records.push([ms,name,val])
 }
 for(const [out,points]of Object.entries(pattern))for(const [ms,val] of points)records.push([ms,'Y.'+out,val]);
 records.sort((x,y)=>x[0]-y[0]||x[1].localeCompare(y[1]));
 return {title:'№ '+a+' → № '+b,initial,records,inputs:target,to:b,start:a,transition:true,live:true}
}
function startProfile(id){
 const t=d.waves,rec=t.cases[id];
 if(!rec)return null;
 return {title:'Пуск № '+id,initial:{positions:{},outputs:{}},records:rec.events,to:rec.row,
         next:rec.next,transition:false,live:false,switch:t.switch_ms,stop:t.power_off_ms}
}
function captured(p,ms){
 const positions={...p.initial.positions},outputs={...p.initial.outputs},paths={};
 let powered=p.live;
 for(const key in net.devices)positions[key]??=false;
 for(const out of D.order)outputs[out]??=false;
 for(const [stamp,id,bit]of p.records){
    if(stamp>ms)break;
    if(id==='24V')powered=!!bit;
    else if(Object.hasOwn(net.devices,id))positions[id]=!!bit;
    else if(id.startsWith('Y.'))outputs[id.substring(2)]=!!bit
 }
 const address=p.transition||ms<p.switch?p.to:p.next;
 const actual={...F.rows[p.changes?p.start:address].inputs};
 if(p.changes)for(const [at,delta] of p.changes)if(at<=Math.round(ms*1000))Object.assign(actual,delta);
 const energized=Object.fromEntries(Object.entries(net.devices).map(([id,k])=>[id,powered&&!!(actual[k.drive]??outputs[k.drive])]));
 // Independent terminal walk: reachable output and recorded bit must agree.
 const adj={},seen=new Map(),queue=[];
 if(powered){seen.set('24V',[]);queue.push('24V')}
 for(const k of net.contacts){
   if((k.kind==='no')!==positions[k.relay])continue;
   (adj[k.left]??=[]).push([k.right,k.id]);
   (adj[k.right]??=[]).push([k.left,k.id])
 }
 for(let i=0;i<queue.length;i++){
   const key=queue[i];
   for(const [other,id]of adj[key]||[])if(!seen.has(other)){
     seen.set(other,[...seen.get(key),id]);queue.push(other)
   }
 }
 const errors=[];
 for(const k of D.order){
   paths[k]=seen.get('Y.'+k)||[];
   if(Boolean(paths[k].length)!==outputs[k])errors.push(k)
 }
 return {positions,outputs,paths,errors,energized,powered,ms,address,actual}
}
const visibleCircuit=()=>motion?.frame||d.continuity.normal[row];
function freezeAt(ms){
 if(!motion)return;
 motion.frame=captured(motion.record,ms);
 if(motion.frame.errors.length)throw Error('Несогласованная запись контактов · '+motion.frame.errors.join(', '));
 row=motion.frame.address;view='line';tab='circuit'
}
function openTime(spec){
 const [source,k,key]=spec.split('@'),p=source==='transfer'?eventProfile(pair[0],pair[1],corner):startProfile(+source);
 if(!p)return;
 motion={record:p,origin:source,times:[...new Set([0,...p.records.map(x=>x[0]),+k])].sort((x,y)=>x-y)};
 freezeAt(+k);
 element=key||''
}
function motionBar(){
 if(!motion)return '';
 const {record:p,frame:f,times}=motion;
 const index=times.indexOf(f.ms);
 const arrows=`<button class="compact" data-do="step" data-key="-1" ${index<1?'disabled':''} aria-label="К предыдущему событию">←</button>${choice('stamp',times.map(t=>[t,fmt(t)+' мс']),f.ms,'Время события')}<button class="compact" data-do="step" data-key="1" ${index+1===times.length?'disabled':''} aria-label="К следующему событию">→</button>`;
 const now=p.records.filter(e=>e[0]===f.ms);
 const load=motion.powerTrace?.find(x=>x[0]===Math.round(f.ms*1000));
 const supply=load?badge('Шина · '+fmt(load[1])+' мА',load[3]?'danger':'blue'):'';
 return pad(`<div class="between"><b>${H(p.title)} · ${p.transition?'от смены входов':'от подачи питания'}</b><div class="items">${arrows}${button('backTime','','К событиям','compact')}${button('steady','','Установившийся режим','compact')}</div></div>
 <div class="pills" style="margin-top:7px">${badge(f.powered?'Шина под напряжением':'Питание снято',f.powered?'blue':'warn')}${supply}${now.map(([t,k,z])=>k==='24V'?'':button('el',k,k+' '+(z?'↑':'↓'),'compact')).join('')}</div>`)
}
const moment=(origin,t,tag,label)=>button('moment',origin+'@'+t+'@'+(tag==='24V'?'':tag),label||'В '+fmt(t)+' мс →','link');
function linksFor(n){
 const item=D.functions[n];if(!item)return '';
 return `<div class="items">${button('func',n,'Логика '+n,'compact')}${button('req',item.ref,'Условие '+item.ref,'link')}${button('el','Y.'+n,'Группы','link')}</div>`
}
function inspectPulse(a,b,events,profile){
 const old=F.rows[a].expected,final=F.rows[b].expected;
 let right='';
 for(const k of D.order){
   const list=events[k]||[],different=old[k]!==final[k];
   if(list.length<=Number(different))continue;
   const j=different?1:0,start=list[j],end=list[j+1];
   if(!start||!end)continue;
   const text=(start[1]?'Лишнее включение ':'Пропадание ')+k+' · '+fmt(end[0]-start[0])+' мс';
   right+=flag(text,D.functions[k].role==='alarm'?'warn':'danger')+linksFor(k);
   if(profile)right+=moment('transfer',start[0],'Y.'+k,'Открыть в '+fmt(start[0])+' мс →')
 }
 return right
}

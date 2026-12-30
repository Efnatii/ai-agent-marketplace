/* The comparison is a projection of calculated alternatives. No acceptance
   or circuit edits go through this viewer. A result key is a test, not a count
   of independent experiments. The first selected column is the reference. */
const variantFacts=(()=>{
 const key=c=>String(c.build)+'.'+String(c.n);
 const stores={apparatus:'network',paths:'network',bodies:'bodies',coils:'coils',contacts:'wire_contacts',functions:'logic',
    feeds:'circuits',links:'joins',operating:'operating_limits',limits:'limit_checks',pickups:'group_usage'};
 const names={results:'Проверки',functions:'Логика',links:'Стыки',apparatus:'Аппараты',bodies:'Корпуса',coils:'Катушки',
    contacts:'Контакты',pickups:'Входы повторителей',feeds:'Питание',paths:'Силовые пути',timing:'Время',operating:'Режимы',limits:'Ограничения'};
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 function reason(a,b,x,y){
   if(a.engine!==b.engine)return 'Разные версии расчёта';
   if(a.register!==b.register)return 'Разные основания';
   if(x&&y&&x.definition!==y.definition)return 'Изменилось условие';
   if(x?.support?.some(k=>!y?.support?.includes(k)))return 'Сократился набор опытов';
   return ''
 }
 function outcome(a,b,x,y){
   const why=reason(a,b,x,y);
   if(!x||!y)return {type:x?'absent':y?'added':'same',why};
   if(x.status==='x'||y.status==='x')return {type:x.status===y.status?'retired':'history',why:'Условие снято'};
   if(why)return {type:'other',why};
   if(x.status==='-'&&y.status==='+')return {type:'fixed'};
   if(x.status!=='-'&&y.status==='-')return {type:'new'};
   if(x.status!=='?'&&y.status==='?')return {type:'lost'};
   if(x.status==='?'&&y.status==='+')return {type:'covered'};
   if(x.status==='?')return {type:'open'};
   const delta=x.reading!==y.reading||x.unit!==y.unit||x.mode!==y.mode;
   if(y.status==='-')return {type:delta||x.witness!==y.witness?'witness':'repeat'};
   return {type:delta?'value':'same'}
 }
 const projected=new WeakMap();
 function project(c){
   if(projected.has(c))return projected.get(c);
   const out={...c};
   for(const zone of ['bodies','coils']){
     const groups=Object.create(null);
     for(const [id,item] of Object.entries(c[zone]||{})){
       const name=item.driver||id;
       (groups[name]??={items:[]}).items.push({id,...item})
     }
     out[zone]=groups
   }
   projected.set(c,out);
   return out
 }
 function base(c,zone,v){
   if(!v)return null;
   if(zone==='bodies'||zone==='coils')return v.items.map(({id,...facts})=>JSON.stringify(facts)).sort();
   if(zone==='contacts'){
     const {owner,...other}=v,body=c.bodies?.[owner];
     return {...other,owner:body?.occupancy?[body,c.coils?.[owner]||null]:owner}
   }
   return v
 }
 function changedFields(x,y){
   if(!x||!y)return [];
   return [...new Set([...Object.keys(x),...Object.keys(y)])].filter(f=>!same(x[f],y[f]))
 }
 function difference(zone,a,b,x,y,id){
   const present=(col,v)=>zone==='timing'?col.scopes[v?.signal?'timer_choices':'timing_couplings']:col.scopes[stores[zone]];
   if(!present(a,x||y)||!present(b,y||x))return {type:'other',why:'Нет исходного раздела'};
   if(!x||!y)return {type:x?'absent':y?'added':'same'};
   if(zone==='contacts'&&x.owner===y.owner&&x.owner&&(a.bodies[x.owner]?.driver!==b.bodies[y.owner]?.driver||
      a.bodies[x.owner]?.article!==b.bodies[y.owner]?.article))return {type:'modified',fields:['owner']};
   if(same(x,y))return {type:'same'};
   const fields=changedFields(x,y);
   return {type:same(base(a,zone,x),base(b,zone,y))?'rename':'modified',fields}
 }
 const important=['new','lost','fixed','covered','value','witness','history','absent','added','modified'];
 const order=['new','lost','fixed','covered','witness','value','modified','absent','added','other','repeat','open','history','retired','rename','same'];
 const rank=t=>order.indexOf(t);
 const compareText=new Intl.Collator('ru',{numeric:true});
 function rows(columns,zone){
   const a=columns[0],data=columns.map(c=>project(c)[zone]||{});
   const ids=[...new Set(data.flatMap(d=>Object.keys(d)))];
   const byType=Object.create(null);
   const all=ids.map(id=>{
     const values=data.map(t=>Object.hasOwn(t,id)?t[id]:null),x=values[0];
     const state=columns.map((b,i)=>!i?{type:'ref'}:zone==='results'?outcome(a,b,x,values[i]):difference(zone,a,b,x,values[i],id));
     let kinds=[...new Set(state.slice(1).map(s=>s.type))].sort((x,y)=>rank(x)-rank(y));
     if(kinds.length>1)kinds=kinds.filter(k=>k!=='same');
     if(kinds.some(k=>important.includes(k)))kinds=kinds.filter(k=>k!=='rename');
     const ref=values.find(Boolean),label=ref.label||ref.title||id;
     const row={id,zone,values,state,kinds,label,ref};
     for(const k of kinds)(byType[k]??=[]).push(row);
     return row
   });
   all.sort((p,q)=>(rank(p.kinds[0])-rank(q.kinds[0])||compareText.compare(p.ref.ref||'',q.ref.ref)||compareText.compare(p.id,q.id)));
   const delta=all.filter(r=>r.kinds.some(k=>important.includes(k)));
   return {all,delta,byType}
 }
 function scores(columns,results){
   const tally=(type,index)=>results.all.reduce((v,r)=>v+(r.state[index]?.type===type),0);
   return columns.map((c,i)=>{
     const types=(...ts)=>ts.reduce((sum,k)=>sum+tally(k,i),0);
     return {incompatible:i>0&&reason(columns[0],c),fixed:types('fixed'),fresh:types('new'),repeat:types('repeat'),
        changed:types('witness'),lost:types('lost'),incomparable:types('other'),covered:types('covered'),
        missing:results.all.filter(r=>r.values[i]?.status==='?').length,
        bad:results.all.filter(r=>r.values[i]?.status==='-').length}
   })
 }
 return {key,rows,scores,names,reason}
})();

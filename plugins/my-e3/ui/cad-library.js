/* Draw an actual library sample for each family. A list of terminals alone
   never determines a mechanical contact, its normal state or a connection. */
const cadLibrary=(()=>{
 const families=cadFamilies;
 const familyName=k=>Object.hasOwn(families,k)?families[k]:k||'Без группы';
 const samples=new Map();
 function familyPicker(){
   samples.clear();
   const counts=new Map();
   for(const item of G){
     const k=item.family||'?';
     counts.set(k,(counts.get(k)||0)+1);
     if(!samples.has(k)&&item.draw?.length&&item.box)samples.set(k,item.id)
   }
   if(!counts.has(opts.glyphFamily))opts.glyphFamily='*';
   const list=Array.from(counts,([k,n])=>[k,familyName(k)+' · '+num(n)]).sort((a,b)=>a[1].localeCompare(b[1],'ru'));
   return combo('glyphFamily',[['*','Все группы · '+num(G.length)],...list],opts.glyphFamily,'Группа УГО')
 }
 function familyMark(k){
   const id=samples.get(k);
   return id?glyphSample(id,45,36).replace('class="sample"','class="cadMark" aria-hidden="true" data-mark="atlas"'):''
 }
 function visible(x){
   return (opts.glyphFamily==='*'||(x.family||'?')===opts.glyphFamily)&&match([x.id,x.code,x.title,x.family,familyName(x.family),x.source])
 }
 function terminals(q){
   const src=q.data?.pins?.length?q.data.pins.map(t=>t[0]):q.terminals?.length?q.terminals:q.data?.term||q.data?.terminals;
   const tokens=Array.isArray(src)?src:typeof src==='string'?src.trim().split(/[\s,]+/):[];
   return tokens.length&&tokens.every(t=>typeof t==='string'&&t.length<=24&&!t.includes('…')&&/^[\wА-Яа-яЁё./+−-]+$/.test(t))&&
     tokens.some(t=>/\d/.test(t))?tokens:[]
 }
 function peer(q){
   // Cross-reference an explicit maker + article and a complete, identical
   // group of terminal names. Never infer a normally open pair from "13 14".
   const norm=s=>String(s||'').toUpperCase().trim().replace(/\s+/g,' ');
   const code=norm(q.article),pins=terminals(q).slice().sort(),sig=JSON.stringify(pins);
   if(!code||!pins.length||new Set(pins).size!==pins.length)return;
   const candidates=A.filter(p=>{
     const maker=norm(p.maker);
     if(q===p||!maker||code!==norm(p.article)||!p.groups?.length)return false;
     if(q.maker?maker!==norm(q.maker):!norm(q.title).startsWith(maker+' '))return false;
     return JSON.stringify(p.groups.flat().filter(t=>t!=null).sort())===sig
   });
   if(!candidates.length||new Set(candidates.map(e=>JSON.stringify(e.groups))).size!==1)return;
   const p=candidates[0],signs=p.groups.map(([a,b,c])=>a&&(b&&c?'g755_co':b?'g755_nc':c?'g755_no':null));
   if(!signs.every(key=>key&&syms[key]?.box&&syms[key]?.draw?.length))return;
   return {mode:'peer',signs,groups:p.groups,peer:p.id,reason:'Совпали изготовитель, артикул и выводы · '+p.maker+' '+p.article}
 }
 const accessories={
   RELAY_SOCKET:['socketBase','Колодка реле'],SOCKET:['socketBase','Колодка'],BASE:['mounting','Основание'],
   RETAINER:['clamp','Фиксатор'],FUSE_HOLDER:['holder','Держатель вставки'],MECH:['couple','Механическая принадлежность'],
   BUS_CONNECTOR_SET:['busPart','Соединитель шин'],FERRULE:['sleeve','Наконечник'],COUPLER:['couple','Модуль сопряжения']
 };
 function extra(q){
   const tied=peer(q);if(tied)return tied;
   const p=q.data?.params||{},pins=terminals(q);
   const accessory=Object.hasOwn(accessories,q.kind)?accessories[q.kind]:
     (p.slots||q.data?.characteristics?.slots||/держатель/i.test(q.title))?['mounting','Держатель']:
     p.front_mm&&/крышка/i.test(q.title)?['cover','Крышка']:null;
   if(accessory)return {mode:'accessory',symbol:accessory[0],reason:accessory[1],signs:[]};
   if(p.set_mA!=null&&p.reset_mA!=null&&p.ms_min!=null)
     return {mode:'role',role:'memory',reason:'Установка и сброс отдельными импульсами',signs:[]};
   if(p.cutout_poles!=null&&p.trip_C!=null)
     return {mode:'role',role:'thermalCut',reason:'Отключение по температуре',signs:[]};
   if(pins.length)return {mode:'layout',symbol:'terminal',reason:'Выводы · '+pins.join(' · '),signs:[]};
   return {mode:'no',signs:[],reason:'Нет привязки к чертежу или функции'}
 }
 function row(q,v){
   if(v.signs.length)return glyphSample(v.signs[0],58,39)+(v.signs.length>1?sub('+'+(v.signs.length-1)):'');
   if(v.role)return schemaInk.swatch(v.role,v.reason);
   if(v.mode==='layout')return cadMarks.icon('terminal')+sub(String(terminals(q).length));
   return cadMarks.icon(v.symbol||'gap',v.reason,'accessoryMark')
 }
 function pins(q){
   const keys=terminals(q);
   return keys.length?'<div class="knownPins" aria-label="Обозначения выводов">'+keys.map(pin=>
      '<span>'+cadMarks.icon('terminal')+esc(pin)+'</span>').join('')+'</div>':''
 }
 return {extra,familyPicker,familyMark,familyName,visible,row,pins}
})();

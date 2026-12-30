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
 const stockOrigin={yes:'УГО из фонда',pins:'По выводам',groups:'Состав групп',peer:'По артикулу',catalog:'По каталогу',role:'Знак функции',accessory:'Принадлежность',review:'Проверить выводы',layout:'Только выводы',no:'Нет знака'};
 function lookup(A,syms,ink){
   const uniq=v=>[...new Set(v)],memo=new WeakMap();
  function linkedSigns(item){
   return uniq((item.related||[]).filter(k=>syms[k]?.draw?.length&&syms[k]?.box))
  }
  // Family-level marks can contain mutually exclusive contact forms.
  // Prefer a declared group, then explicit port roles. Terminal numbers
  // by themselves are never a declaration of the contact's normal state.
  const contactKeys=new Set(['g755_co','g755_no','g755_nc','g755_contactor_no','g755_contactor_nc']);
  const available=k=>Boolean(syms[k]?.box&&syms[k]?.draw?.length);
  const norm=s=>String(s??'').trim().toUpperCase().replace(/\s+/g,' ');
  const samePins=(a,b)=>{
    const p=terminals(a),q=terminals(b);
    return p.length>0&&p.length===q.length&&new Set(p).size===p.length&&
      JSON.stringify([...p].sort())===JSON.stringify([...q].sort())
  };
  function contactView(q,base){
   if(!base.some(k=>contactKeys.has(k))||['OPERATOR','B_ITEM'].includes(q.kind))return;
   const other=base.filter(k=>!contactKeys.has(k)),tally=new Map();
   const add=(k,n)=>tally.set(k,n===null||tally.get(k)===null?null:(tally.get(k)||0)+n);
   let groups=q.groups||[],peer=null;
   const spec=q.data?.ports?.contact_groups||[];
   if(!groups.length&&!spec.length&&norm(q.article)&&norm(q.maker)){
     const matches=A.filter(c=>c!==q&&c.kind===q.kind&&c.groups?.length&&norm(c.article)===norm(q.article)&&
       norm(c.maker)===norm(q.maker)&&samePins(c,q));
     if(matches.length&&new Set(matches.map(c=>JSON.stringify(c.groups))).size===1){
       groups=matches[0].groups;peer=matches[0].id
     }
   }
   for(const [common,nc,no] of groups){
     if(!common||!nc&&!no)continue;
     const main=q.kind==='CONTACTOR'&&/^(?:[1357]|[1357]L[1234])$/.test(common);
     add(nc&&no?'g755_co':(main?'g755_contactor_':'g755_')+(no?'no':'nc'),1)
   }
   if(!groups.length)for(const entry of spec){
     for(const term of norm(entry.kind).split('+')){
       const m=/^(\d*)(NO|NC|CO)$/.exec(term.trim());
       if(!m)continue;
       const count=Number(m[1]||entry.count);
       const main=q.kind==='CONTACTOR'&&[3,4].includes(count)&&term===norm(entry.kind)&&m[2]!=='CO';
       add((main?'g755_contactor_':'g755_')+m[2].toLowerCase(),Number.isSafeInteger(count)&&count>0?count:null)
     }
   }
   const contact=[...tally.keys()].filter(available);
   const summary={g755_co:'Переключающий',g755_no:'Замыкающий',g755_nc:'Размыкающий',
     g755_contactor_no:'Силовой НО',g755_contactor_nc:'Силовой НЗ',g756_coil:'Катушка'};
   const signs=uniq([...base.filter(k=>!contactKeys.has(k)||contact.includes(k)),...contact]);
   if(!contact.length){
     const reason='Состав контактных групп не подтверждён';
     if(!other.length)return {mode:'layout',symbol:'terminal',reason,signs:[],caution:reason};
     return {mode:'yes',signs:other,reason,caution:reason}
   }
   const captions=signs.map(k=>(summary[k]||syms[k].title)+(tally.get(k)?' × '+tally.get(k):''));
   const reason=peer?'По карточке '+q.maker+' '+q.article:groups.length?'По заданным группам аппарата':'По составу контактных групп';
   const lines=groups.map(([common,nc,no])=>[common,nc,no]);
   return {mode:peer?'peer':'groups',reason,peer,signs,captions,lines}
  }
  function mapped(q,product){
    const pairs=product.samples.filter(([k])=>available(k));
    if(pairs.length===product.samples.length&&(pairs.length||product.icon)){
      return {mode:'catalog',product,reason:product.role,signs:pairs.map(a=>a[0]),
        captions:pairs.map(a=>a[1]),symbol:product.icon,caution:product.check?.(terminals(q))}
    }
  }
  function explicit(item){
    const base=linkedSigns(item);
    const product=cadProducts.get(item);
    const result=contactView(item,base)||{mode:'yes',signs:base,reason:'Прямая привязка в библиотеке'};
    if(!product)return result;
    if(result.caution)return mapped(item,product)||result;
    return {...result,product,caution:product.check?.(terminals(item))}
  }
  function resolve(q){
   const local=linkedSigns(q);
   if(local.length)return explicit(q);
   const groups=q.groups||[];
   const legs=groups.map(([common,nc,no])=>common&&(nc&&no?'g755_co':nc?'g755_nc':no?'g755_no':null));
   if(legs.length&&legs.every(x=>x&&syms[x]?.draw?.length))return {mode:'pins',signs:legs,reason:'Группы по конфигурации выводов'};
   const code=norm(q.article),maker=norm(q.maker);
   // Do not infer a device from a part number shared by multiple incompatible models.
   const found=code?A.filter(p=>p!==q&&norm(p.article)===code&&linkedSigns(p).length&&
     (!linkedSigns(p).some(k=>contactKeys.has(k))||samePins(q,p))&&
      ((maker&&maker===norm(p.maker))||(!maker&&norm(q.title)&&norm(q.title)===norm(p.title)))):[];
   if(found.length&&new Set(found.map(t=>JSON.stringify([explicit(t).signs,explicit(t).lines]))).size===1){
     const other=found[0];
     return {...explicit(other),mode:'peer',peer:other.id,reason:'По карточке '+(other.maker||'')+' '+other.article}
   }
   const type={ORING:['mergePower','Объединение источников'],BUFFER:['storedPower','Буфер питания'],DC_UPS:['dcBackup','Резерв постоянного тока'],
      PHASE_MONITOR:['phaseCheck','Контроль фаз'],MONITOR:['monitor','Контроль'],MEASURE:['monitor','Измерение'],
      TRANSDUCER:['analog','Измерительное преобразование'],INRUSH:['limitInrush','Ограничение пускового тока']};
   let role=Object.hasOwn(type,q.kind)?type[q.kind]:null;
   const p=q.data?.params||{},has=(...ks)=>ks.every(k=>p[k]!=null);
   // A schematic role may follow explicitly stored characteristics. Do not
   // assign terminals, infer ratings or change the compiler's parts catalogue.
   if(!role){
     if(has('cutover','storage','idle_buffer'))role=['storedPower','Буфер питания'];
     else if(has('curve','poles')&&(has('rated_A')||has('In_A')))role=['breaker','Защита от сверхтока'];
     else if(has('rated_A','poles','magnetic_A'))role=['breaker','Электромагнитное отключение'];
     else if(has('rated_A','poles','delta'))role=['rcd_sensor','Дифференциальный контроль'];
     else if(has('CO')&&Number(p.CO)>0)role=['transferPair','Переключающий контакт'];
     else if(has('NO')&&Number(p.NO)>0&&Object.keys(p).length===1)role=['open','Замыкающий контакт'];
     else if(has('NC')&&Number(p.NC)>0&&Object.keys(p).length===1)role=['closed','Размыкающий контакт'];
     else if(has('contact','operate_typ_ms','release_typ_ms'))role=['coil','Электромагнитное реле'];
     else if(has('AC1_60_A','close_ms','open_ms')||has('coil_voltage','main_poles_NO','closing_time'))role=['contactor','Силовая коммутация'];
     else if(has('I1_A','I2_A','VA'))role=['current_sensor','Трансформатор тока'];
     else if((has('Iin_A','Iout_A')&&/DIODE/i.test(q.title))||p['диод'])role=['diode','Диод'];
     else if(has('battery_V','output_V','VA'))role=['storedPower','Резервное питание'];
     else if(has('input_V','loss0_W','loss_k_W','Hz')&&/разделител/i.test(q.title))role=['isolation','Разделительный трансформатор'];
     else if(has('U_VDC','Q','SY'))role=['feedback','Состояние аппарата'];
     else if(has('V','VA_max','RH35')&&/\d+\s*В\s+\d+\s*Гц/i.test(q.article))role=['monitor','Измерение напряжения'];
     else if(has('вход_A','VA_max'))role=['monitor','Измерение тока'];
     else if(has('interrupt','capacitance','undervoltage'))role=['ecb','Электронная защита'];
     else if(has('AC_kA','In_A')&&/\bgG\b|Class CC/i.test(q.title))role=['fuse','Плавкая вставка'];
     else if(has('количество положений','Ith_A'))role=['selector','Переключение'];
     else if(has('paired')&&/блокировк/i.test(q.title))role=['interlock','Блокировка пары'];
     else if(has('reserve','continuous')&&/ORING/i.test(q.title))role=['mergePower','Объединение источников']
   }
   if(q.kind==='SUPPRESSION_MODULE'&&/\bdiode\b|диод/i.test(q.title))role=['diode','Диод'];
   if(q.kind==='TIMER_ACCESSORY'&&/on.delay/i.test(q.title))role=['onDelay','Задержка включения'];
   if(q.kind==='TIMER_ACCESSORY'&&/impulse/i.test(q.title))role=['pulse','Импульс'];
   if(q.kind==='MEASURE'&&['L1','L2','L3'].every(k=>q.data?.pins?.some(t=>t[0]===k&&t[1]==='SENSE')))role=['phaseCheck','Контроль фаз'];
   if(q.kind==='SSR')role=['ssr','Бесконтактная коммутация'];
   if(q.kind==='ECB')role=['ecb','Электронная защита'];
   if(role&&ink.figure(role[0],0,0))return {mode:'role',role:role[0],reason:role[1],signs:[]};
   return extra(q)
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
     const product=cadProducts.get(q);
     const item=product&&mapped(q,product);if(item)return item;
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
   return q=>{
     if(!memo.has(q))memo.set(q,resolve(q));
     return memo.get(q)
   }
 }
 // A part may expose more than one sign, or the same one several times.
 // Count records once per sign. Use the selected sign in the list preview.
 function shapeIndex(cards,visual,syms,ink,escape){
   const map=new Map(),keys=new Map();
   const labels={terminal:'Клемма',socketBase:'Колодка',mounting:'Основание',holder:'Держатель вставки',
     phases:'Контроль фаз',timer:'Реле времени',couple:'Механическое сопряжение',gap:'Без привязки'};
   for(const q of cards){
     const v=visual(q),list=v.signs.length?[...new Set(v.signs)].map(k=>'g:'+k):[v.role?'f:'+v.role:'i:'+(v.symbol||'gap')];
     keys.set(q,list);
     for(const key of list){
       const id=key.slice(2);
       if(!map.has(key))map.set(key,{id,n:0,title:key.startsWith('g:')?syms[id]?.title||id:
         key.startsWith('i:')&&Object.hasOwn(labels,id)?labels[id]:v.reason});
       map.get(key).n++;
     }
   }
   // The same caption can mean a functional illustration, a product icon,
   // or a specific drawing in the atlas. Never merge their counts or links.
   const titles=new Map();
   for(const [code,v] of map){
     if(!titles.has(v.title))titles.set(v.title,[]);
     titles.get(v.title).push(code)
   }
   const tag=key=>key.startsWith('g:')?'УГО':key.startsWith('f:')?'функция':'значок';
   const source=key=>key.startsWith('g:')?familyName(syms[key.slice(2)]?.family):tag(key);
   const suffix=(key,all)=>{
     if(all.length===1)return '';
     for(const which of [tag,source]){
       const part=which(key);
       if(all.every(other=>other===key||which(other)!==part))return ' · '+part
     }
     return ' · '+key.slice(2)
   };
   const list=Array.from(map,([code,v])=>[code,v.title+suffix(code,titles.get(v.title))+' · '+v.n])
     .sort((a,b)=>a[1].localeCompare(b[1],'ru',{numeric:true}));
   function picture(key){
     if(!map.has(key))return cadMarks.icon('stack');
     const {id}=map.get(key);
     if(key.startsWith('i:'))return cadMarks.icon(id);
     let art;
     if(key.startsWith('g:')){
       const [a,b,c,d]=syms[id].box,s=Math.min(35/Math.max(.1,c-a),26/Math.max(.1,d-b),9);
       art=ink.glyph(id,-(a+c)*s/2,(b+d)*s/2,s,true,'currentColor')
     }else art=ink.figure(id,0,0,1,'currentColor');
     return art?'<svg class="cadMark" aria-hidden="true" data-mark="'+escape(key)+'" viewBox="-22 -18 44 36">'+art+'</svg>':''
   }
   return {list,picture,has:key=>map.has(key),includes:(q,key)=>!key||keys.get(q)?.includes(key)}
 }
 function row(q,v,selected){
   if(v.signs.length)return glyphSample(selected?.startsWith('g:')?selected.slice(2):v.signs[0],58,39)+(v.signs.length>1?sub('+'+(v.signs.length-1)):'');
   if(v.role)return schemaInk.swatch(v.role,v.reason);
   if(v.mode==='layout')return cadMarks.icon('terminal')+sub(String(terminals(q).length));
   return cadMarks.icon(v.symbol||'gap',v.reason,'accessoryMark')
 }
 function pins(q){
   const keys=terminals(q);
   return keys.length?'<div class="knownPins" aria-label="Обозначения выводов">'+keys.map(pin=>
      '<span>'+cadMarks.icon('terminal')+esc(pin)+'</span>').join('')+'</div>':''
 }
 return {lookup,shapeIndex,stockOrigin,terminals,familyPicker,familyMark,familyName,visible,row,pins}
})();

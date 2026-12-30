// Offline reader for immutable MY E3 catalogs. No mutations of D, net or project data.
const Atlas=(()=>{
 const storeNode=$('#atlas-catalog'),signNode=$('#atlas-symbols');
 if(!storeNode||!signNode)return {has:()=>false,find:()=>{},links:()=>'',keys:[],status:()=>''};
 const book=JSON.parse(storeNode.textContent),local=book.local,signs=JSON.parse(signNode.textContent);
 const titles={parts:'Карточки',glyphs:'УГО Spec2CAD',kits:'Комплекты',pick:'Сопоставление'};
 if(local)Object.assign(titles,{wiring:'Выводы',feeders:'Отходящие линии',screening:'Варианты питания',checks:'Границы',audit:'Разборы УГО'});
 const assignRefs=D.active.filter(k=>D.history[k]?.check?.kind==='equipment');
 if(assignRefs.length)titles.assigned='Подбор в схеме';
 Object.assign(areaNames,titles);
 const cards=book.cards,sets=book.configs,geo=signs.symbols,byId=new Map(cards.map(c=>[c.id,c])),
   byKey=new Map(geo.map(g=>[g.id,g])),setKey=new Map(sets.map(c=>[c.id,c])),
   family=cadFamilies,classes=cadClasses;
 const counts=new Map();
 for(const c of cards)if(c.article)counts.set(c.article,(counts.get(c.article)||0)+1);
 const ink=cadInk(key=>byKey.get(key),H,(x,y,t)=>txt(x,y,t,12,dark,'middle'));
 const geometry=Object.fromEntries(byKey),visual=cadLibrary.lookup(cards,geometry,ink);
 let filters;
 const maker=c=>c.maker||visual(c).product?.maker||'';
 const partLabel=c=>visual(c).product?.role||visual(c).role&&visual(c).reason||getLabel(c);
 const getLabel=c=>classes[c?.kind]||c?.kind||'Без типа',has=k=>Object.hasOwn(titles,k),keys=Object.keys(titles);
 const refs={V4:'Каталог',A:'Архив A',B:'Архив B',R:'Модели реле',G7:'Исполнения',T7:'Датчики',C2:'Дополнения',CAT:'Компоненты'};
 const profiles=Object.keys(book.profiles||{}).reverse().sort((a,b)=>b.split('/')[0].localeCompare(a.split('/')[0])||a.localeCompare(b));
 let profile=profiles[0], now=cards.find(z=>z.kind==='CONTACTOR'&&z.groups.length>=4)?.id||cards[0]?.id;
 const pState={assigned:{id:assignRefs[0],offset:0},parts:{id:now},glyphs:{id:'g755_co'},kits:{id:sets[0]?.id},pick:{group:'BREAKER'},wiring:{id:'QF1'},
     screening:{id:book.trials?.[0]?.id},audit:{id:book.audit?.[0]?.id},checks:{},feeders:{}};
 for(const s of Object.values(pState))Object.assign(s,{page:0,q:'',group:s.group||'',second:'',solo:false});
 let dotsOn=true,flip=false,turn=0,selectedPin='',selectedNet='',pinOffset=0,lastPick='',compare=[],countNeeded=[1,0,0],
     pickField='',pickOp='ge',pickValue='',pickOnly=false,cardDetail=0;
 const graph=new Map(),i18n=n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:5}),lcd=(x,y,v,c=dark,sz=13,a='start')=>txt(x,y,v,sz,c,a,550,true);
 const col='var(--line)',plate='var(--plate)',em='var(--amber)',ok='var(--good)',bg='var(--canvas)',weak='var(--quiet)';
 const numeric=v=>typeof v==='number'?i18n(v):v??'—',norm=v=>String(v??'').trim().toLowerCase().replaceAll('ё','е'),
   match=(q,...v)=>{if(!q)return true;const h=norm(v.join(' '));return norm(q).split(/\s+/).every(part=>h.includes(part))},
   unique=a=>[...new Set(a)],order=(a,b)=>String(a).localeCompare(String(b),'ru',{numeric:true}),slug=v=>profileName(v).replace(' · ',' / '),
   profileName=k=>k==='A'?'Архив A':({S7:'Срез 7',S6:'Срез 6',B:'Архив B'}[k.split('/')[0]]||k)+' · '+k.split('/')[1],
   sub=(a,k,t)=>button(a,k,t,'compact'),panelKey=(label,v)=>kv(label,typeof v==='object'?JSON.stringify(v):numeric(v)),
   take=(x,n=34)=>crop(String(x??'—'),n),joiner=a=>a.filter(x=>x!==''&&x!=null).join(' · '),
   hr=(x,y,w)=>line(x,y,x+w,y,col,1),vr=(x,y,h)=>line(x,y,x,y+h,col,1),
   lead=(x,y,s,max=36,c=muted)=>txt(x,y,take(s,max),11.8,c,'start',560),
   field=(x,y,text,max=32,c=dark,size=14)=>txt(x,y,take(text,max),size,c,'start',530),
   legend=(id,title,c)=>'<span class="chip"><i style="background:'+c+'"></i>'+H(title)+'</span>',
   sum=(label,value)=>'<span class="chip">'+H(label)+' <b>'+H(value)+'</b></span>';
 function pickList(cmd,options,selected,label){
   return choice(cmd,[['',label],...options],selected,label)
 }
 function searchBox(s){
    return '<input type="search" id="atlas-query" class="atlas-query" value="'+H(s.q)+'" aria-label="Фильтр библиотеки" placeholder="Поиск по названию или коду" autocomplete="off" spellcheck="false">'
 }
 function listPage(rows,s,size,t=''){
   const max=Math.max(1,Math.ceil(rows.length/size));s.page=Math.max(0,Math.min(s.page,max-1));
   const a=s.page*size,b=Math.min(rows.length,a+size);
   const nav='<div class="atlas-nav">'+button('atMove',-1,'‹','','Назад')+sum('',(rows.length?(a+1)+'–'+b:'0')+' / '+rows.length)+button('atMove',1,'›','','Далее')+'</div>';
   return {list:rows.slice(a,b),a,nav:nav+t}
 }
 function current(rows,s,k='id'){
   return rows.find(r=>r[k]===s.id)||rows[0]
 }
 function record(target,key){
   return {id:target+'-'+String(key),maxZoom:1.44}
 }
 function outline(x,y,w,h,sel){
   return rect(x,y,w,h,1,sel?'var(--lit)':plate,sel?live:col,'atlas-tile')+(sel?line(x,y,x,y+h,live,3):'')
 }
 const empty=(hint='Ничего не найдено')=>clickable('atClear','',txt(0,-14,hint,17,dark)+txt(0,20,'Сбросить фильтры',14,live),hint);
 const header=(x,y,key,name,rest='')=>lcd(x,y,key,live,13)+field(x,y+31,name,52,dark,20)+(rest?lead(x,y+55,rest,74):'');
 const words=(value,n)=>{const out=[''];for(const word of String(value||'').split(' ')){
    if(out.at(-1).length+word.length>n&&out.at(-1))out.push('');
    out[out.length-1]=(out.at(-1)+' '+word).trim()
   }return out};
 const wrap=(x,y,value,n,size=14,c=dark,rows=2)=>{let l=words(value,n);return l.slice(0,rows).map((v,i)=>field(x,y+i*(size+6),i===rows-1&&l.length>rows?v+'…':v,n+1,c,size)).join('')};
 function brief(v){return Array.isArray(v)?v.map(brief).join(' · '):v&&typeof v==='object'?Object.entries(v).map(([k,x])=>k+' '+brief(x)).join(' / '):String(numeric(v))}
 function sourceButtons(v){
    if(!v)return '';
    const items=Array.isArray(v)?v:[v];
    return items.map(d=>{
     const s=typeof d==='string'?d:d.url||d.locator||d.id||d.file||brief(d);
     let h='';try{let u=new URL(s);if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password)h='<a class="atlas-link" href="'+H(u.href)+'" target="_blank" rel="noreferrer noopener">'+H(u.hostname)+' ↗</a>'}catch{}
     return h?'<p>'+h+' '+H(d?.locator||'')+'</p>':'<p>'+H(s)+'</p>'
    }).join('')
 }
 // The payload preserves millimetres and native Y-up coordinates. Glyphs are never stretched.
 function glyph(g,x,y,w,h,{pins=false,names=false,rot=0,color=dark,labels=null}={}){
   if(!g)return '';
   const [a,b,c,d]=g.box,angle=((rot%360)+360)%360,odd=angle===90||angle===270;
   const size=Math.min((odd?h:w)/Math.max(.25,c-a),(odd?w:h)/Math.max(.25,d-b)),half=(a+c)/2,mid=(b+d)/2;
   const u=v=>Math.round(v*1000000)/1000000;
   const x1=v=>u((v-half)*size),y1=v=>u((mid-v)*size);
   const points=vertices=>vertices.map(([i,j],n)=>(n?'L':'M')+x1(i)+' '+y1(j)).join('');
   let body='';
   for(const [op,...z] of g.draw||[]){
     if(op==='L')body+='<path d="'+points(z[1])+'" fill="none" stroke="'+color+'" stroke-width="'+(z[0]===2?1.04:1.52)+'"/>';
     else if(op==='F')body+='<path d="'+z.map(t=>points(t)+'Z').join('')+'" fill-rule="evenodd" fill="'+color+'"/>';
     else if(op==='T')body+='<text x="'+x1(z[0])+'" y="'+y1(z[1])+'" transform="rotate('+(-z[3])+' '+x1(z[0])+' '+y1(z[1])+')" style="font-size:'+u(size*z[2]*1.17)+'px;fill:'+color+'">'+H(z[4])+'</text>';
     else {
       const [cx,cy,r,inner]=z,px=x1(cx),py=y1(cy),radius=u(r*size);
       if(inner>0){
         const ring=r=>'M'+(px-r)+' '+py+'a'+r+' '+r+' 0 1 1 '+2*r+' 0a'+r+' '+r+' 0 1 1 '+(-2*r)+' 0Z';
         body+='<path fill-rule="evenodd" fill="'+color+'" d="'+ring(radius)+ring(u(inner*size))+'"/>'
       }else body+='<circle cx="'+px+'" cy="'+py+'" r="'+radius+'" stroke-width="1.5" stroke="'+(op==='C'?color:'none')+'" fill="'+(op==='C'?'none':op==='W'?bg:color)+'"/>'
     }
   }
   if(pins||g.kind==='construction')for(const [key,[a,b]]of Object.entries(g.pins||{})){
     const px=x1(a),py=y1(b),name=labels?.[key]??key;
     const nearTop=py<-1,extra=nearTop?-9:18,r=names?3.8:2.4;
     body+='<g><title>'+H(name+' · '+a+', '+b+' мм')+'</title>'+dot(px,py,r+1.25,bg)+dot(px,py,r,live)+
       (names?lcd(px,py+extra,name,live,12,'middle'):'')+'</g>'
   }
   return '<g class="atlas-glyph" data-glyph="'+H(g.id)+'" transform="translate('+x+' '+y+') rotate('+angle+')" stroke-linejoin="round" stroke-linecap="round">'+body+'</g>'
 }
 const sourceLine=g=>joiner([g.source,g.page?'с. '+g.page:'',g.table?'табл. '+g.table:'',g.designation||g.code]);
 const pinsInfo=g=>Object.entries(g.pins||{}).map(([k,p])=>kv(k,p.map(i18n).join('  ·  ')+' мм')).join('');
 function glyphDetails(g){
   if(!g)return pad('Выберите знак');
   const related=cards.filter(c=>visual(c).signs.includes(g.id)),approx=Object.values(g.adjust||{}).length;
   return pad('<h2>'+H(g.title)+'</h2>'+kv('ID',g.id)+kv('Семейство',family[g.family]||g.family)+
    kv('Источник',sourceLine(g))+(g.representation?kv('Исполнение',g.representation):'')+
    (g.ref_status==='Поиск'?'<p>В указателе нужна сверка страницы.</p>':'')+
    (g.kind==='construction'?'<p>Служебная точка без собственного контура.</p>':'')+
    (approx?'<p class="atlas-warn">Изменено размещение подписи. Контур и точки сохранены.</p>':'')+
    kv('Ширина × высота',[g.box[2]-g.box[0],g.box[3]-g.box[1]].map(i18n).join(' × ')+' мм')+
    kv('Примитивы',g.draw?.length||0)+label('Выводы · X / Y')+(pinsInfo(g)||'<p>Именованных выводов нет.</p>')+
    (g.params?label('Параметры образца')+Object.entries(g.params).map(([k,z])=>kv(k,brief(z.default??z))).join(''):'')+
    (g.continuity?label('Связность')+'<p>'+H(brief(g.continuity))+'</p>':'')+
    (g.dimensions?'<p>'+H(brief(g.dimensions))+'</p>':'')+
    (related.length?label('Родственные приборы')+related.slice(0,12).map(c=>sub('atCard',c.id,c.article||c.title)).join(''):'')+
    (local?button('go','audit','Разборы по проекту →','link'):''))
 }
 function gallery(){
   const s=pState.glyphs;
   const featured=['g755_co','g755_co_neutral','g755_contactor_no','g755_switch','g755_button_auto','g755_sel4_motion','g756_coil','fuse','terminal_cell','g723_fig1','g723_ct_i','g737_convert_rectifier','g767_q_sync','g767_q_diff','g730_led','meter','g768_bank','g741_buzzer'];
   const all=[...featured.map(k=>byKey.get(k)),...geo.filter(g=>!featured.includes(g.id))].filter(Boolean);
   let rows=all.filter(g=>(!s.group||g.family===s.group)&&(!s.second||
      (s.second==='ports'?g.pins:s.second==='lookup'?g.ref_status==='Поиск':s.second==='adapt'?g.adjust:!g.draw))&&
      match(s.q,g.id,g.title,g.representation,g.source,family[g.family],g.code,g.designation,g.table));
   const options=unique(geo.map(g=>g.family)).sort((a,b)=>order(family[a],family[b])).map(k=>[k,(family[k]||k)+' · '+geo.filter(g=>g.family===k).length]);
   const {list,nav}=listPage(rows,s,24),g=current(list,s);
   let tools=searchBox(s)+pickList('atGroup',options,s.group,'Все семейства')+pickList('atSecondary',[['ports','С выводами'],['lookup','Сверить страницу'],['adapt','Посадка текста'],['point','Опорные точки']],s.second,'Все знаки')+
     button('atDots','',dotsOn?'● Выводы':'○ Выводы',dotsOn?'active':'')+nav;
   let art='';
   if(!s.solo&&(s.q||s.group||s.second))tools+=button('atClear','','Сбросить');
   if(g&&s.solo){
     tools=(s.card?button('atReturnCard',s.card,'К карточке'):'')+button('atBack','','← К знакам')+button('atDots','',dotsOn?'● Выводы':'○ Выводы',dotsOn?'active':'')+
       sum('Знак',g.id)+sum('Поворот вида',turn+'°')+button('atTurn','','↻ 90°');
     art=header(0,10,sourceLine(g),g.title,g.representation||'')+hr(0,82,900)+
       glyph(g,450,310,625,347,{pins:dotsOn,names:Object.keys(g.pins||{}).length<=9,rot:turn})+
       hr(0,541,900)+field(0,569,family[g.family],35,muted,13)+lcd(898,569,'X '+i18n(g.box[2]-g.box[0])+'    Y '+i18n(g.box[3]-g.box[1])+'   мм',live,13,'end')
   }else{
    const columns=list.length>12?6:list.length>6?4:Math.min(3,list.length);
    for(const [i,r]of list.entries()){
      const x=i%columns*203,y=Math.floor(i/columns)*146,focus=s.id===r.id;
      art+=clickable('atGlyph',r.id,outline(x,y,194,137,focus)+lead(x+10,y+18,family[r.family],21)+
        lcd(x+182,y+18,Object.keys(r.pins||{}).length||'',live,11,'end')+
        glyph(r,x+97,y+62,147,66,{pins:dotsOn})+wrap(x+10,y+111,r.title,23,12.3,dark,2),r.title+' · '+sourceLine(r))
    }
   }
   return {...record('glyphs',[s.solo?g?.id:s.page,s.group,s.second,s.q,s.solo,turn]),art:art||empty(),tools,title:g?.title||titles.glyphs,
    note:sum('УГО',signs.counts.glyphs)+sum('Служебных опор',signs.counts.anchors),details:()=>glyphDetails(g)}
 }

 const propNames={input_voltage:'U входа',buffer_output_voltage:'U при резерве',charging_current:'Ток заряда',hold_up_at_20A:'Удержание при 20 А',hold_up_at_2A:'Удержание при 2 А',cycle:'Частота операций',rated_w:'Мощность',closing_time:'Замыкание',opening_time:'Размыкание',coil_pull_in_power:'Мощность при пуске',coil_holding_power:'Мощность удержания',main_poles_NO:'Главные НО',contact_groups:'Группы',input_voltage_AC:'Напряжение входа',s2_strict_min:'Порог S2',s4_strict_min:'Порог S4',positions:'Положений',current:'Ток',rated:'Номинал',poles:'Полюсов',ir:'Уставка фазы',irn:'Уставка N',nominal:'Номинал',umax:'U макс.',umin:'U мин.',hold:'Удержание',pull:'Втягивание',make_max:'Включение макс.',make_min:'Включение мин.',open_min:'Отключение мин.',open_max:'Отключение макс.',coil_voltage:'U катушки',coil_current:'Ток катушки',output_current:'Выходной ток',output_voltage:'U выхода',nominal_a:'Номинальный ток',derate_above:'Снижение выше',capacity:'Ёмкость',coil_w:'Катушка',operate_time:'Срабатывание',release_time:'Отпускание'};
 const prop=k=>Object.hasOwn(propNames,k)?propNames[k]:k;
 const paramList=c=>{
   const d=c?.data||{},a=(d.parameters||[]).map(f=>[prop(f.property),joiner([f.min!=null&&f.max!=null?numeric(f.min)+'…'+numeric(f.max):numeric(f.value),f.unit]).replace(' · ',' '),f.class||'',f.property]);
   for(const key of ['params','characteristics','values_'])if(d[key]&&typeof d[key]==='object'){
     for(const [k,v] of Object.entries(d[key]))a.push([prop(k),brief(v),'',k])
   }
   for(const [k,t]of [['width','Ширина, мм'],['height','Высота, мм'],['depth','Глубина, мм'],['mass_kg','Масса, кг'],['rail','Питание'],['mm','Ширина, мм'],['ma_typ','Ток, мА'],['operate_typ_ms','Вкл., мс'],['release_typ_ms','Откл., мс']])if(d[k]!=null)a.push([t,brief(d[k]),'',k]);
   return a
 };
 const mapRole={switch_no:'g755_switch',switch_nc:'g755_switch',push_no:'g755_button_auto',co:'g755_co',fuse:'fuse',no:'g755_no',nc:'g755_nc',contactor:'g755_contactor_no',coil:'g756_coil',lamp:'lamp',selector:'g755_co_neutral',breaker:'breaker',converter:'g737_convert_rectifier',transformer:'g723_fig1',battery:'g768_bank',terminal:'terminal_cell',sync:'g767_q_sync',kv:'g767_u12',kf:'g767_frequency1',dcdc:'g737_convert_dc',rotary:'g755_sel4_motion',source:'g737_convert_rectifier',resistive:'resistor'};
 const partId=id=>byId.has(id)?id:'V4/'+id,cardBy=id=>byId.get(partId(id));
 const kitRows=c=>sets.filter(set=>set.parts.some(k=>partId(k)===c.id));
 function contactArt(c,x,y){
   if(!c.groups.length)return '';
   let z=field(x,y,'Контактные группы',34)+lcd(x+462,y,flip?'Обратное положение':'Исходно',live,12,'end');
   for(const [i,[cm,nc,no]] of c.groups.entries()){
     const X=x+(i%2)*242,Y=y+36+Math.floor(i/2)*48;
     const movable=nc&&no,closed=no?flip:!flip,k=movable?'co':nc?'nc':['BREAKER','MCB','MCCB'].includes(c.kind)?'breaker':c.kind==='CONTACTOR'&&/^(?:[1357]|[1357]L[1234])$/.test(cm)?'contactor':'no';
     z+=lcd(X+48,Y+4,cm,dark,13,'end')+UGO.make(k,X+105,Y,4,closed||movable?live:muted,{on:flip,closed,offColor:wire,hot:movable?(flip?'no':'nc'):''})+
        lcd(X+160,Y+4,no||nc,closed?live:muted,13);
     if(movable)z+=lcd(X+160,Y+24,nc,flip?muted:live,13);
     z+=hr(X,Y+30,220)
   }
   return clickable('atFlip','',z,'Изменить показанное положение групп')
 }
 const cardHits=(c,pr)=>book.profiles[pr].items.filter(x=>x.card===c.id||x.spec?.includes(c.id));
 function dataDetails(c){
   if(!c)return pad('Выберите карточку');
   const src=c.data||{},numbers=paramList(c),kits=kitRows(c),related=cards.filter(o=>o.id!==c.id&&c.article&&c.article===o.article);
   let body='<h2>'+H(c.title)+'</h2>'+kv('Артикул',c.article)+kv('Карточка',c.id)+kv('Производитель',maker(c))+kv('Тип',partLabel(c))+kv('Источник',refs[c.scope]);
   const v=visual(c);
   body+=kv('Знак',cadLibrary.stockOrigin[v.mode])+cadProducts.links(v.product,H);
   if(v.caution)body+='<p class="atlas-warn">'+H(v.caution)+'</p>';
   if(v.product?.extra)body+='<p>'+H(v.product.extra)+'</p>';
   if(v.peer)body+=sub('atCard',v.peer,v.reason);
   if(kits.length)body+=label('Комплекты')+kits.map(k=>sub('atKit',k.id,k.role)).join('');
   if(local){
     const used=profiles.flatMap(pr=>cardHits(c,pr).map(z=>[pr,z.tag]));
     if(used.length)body+=label('Привязки по ID · '+used.length)+'<div class="atlas-chips">'+used.map(([pr,k])=>sub('atPos',pr+'|'+k,slug(pr)+' · '+k)).join('')+'</div>'
   }
   if(numbers.length)body+=label('Характеристики')+numbers.map(([k,v,t,f])=>'<div title="'+H(joiner([f,t]))+'">'+kv(k,v)+'</div>').join('');
   if(src.term||src.terminals||src.coil)body+=label('Подключение')+'<p>'+H(brief(src.term||src.terminals||src.coil))+'</p>';
   const pins=c.terminals.length?c.terminals:cadLibrary.terminals(c);
   if(pins.length)body+=label('Выводы · '+pins.length)+'<div class="atlas-chips">'+pins.map(t=>badge(t)).join('')+'</div>';
   if(src.ports?.contact_groups?.length)body+=label('Состав групп')+src.ports.contact_groups.map(g=>kv(g.kind,g.common_pin?joiner([g.common_pin,g.nc?'НЗ '+g.nc:'',g.no?'НО '+g.no:'']):g.count?g.count+' шт.':'Без распиновки')).join('');
   if(src.ports?.pins?.length)body+=label('Обозначения')+src.ports.pins.map(z=>kv(z.id,joiner([z.domain,z.role]))).join('');
   if(v.signs.length)body+=label('УГО')+v.signs.map((k,i)=>sub('atSign',k,v.captions?.[i]||byKey.get(k)?.title||k)).join('');
   if(related.length)body+=label('Другие записи артикула')+related.map(o=>sub('atCard',o.id,refs[o.scope]+' · '+getLabel(o))).join('');
   for(const [k,title]of [['mount','Монтаж'],['limits','Пределы'],['missing','Не подтверждено'],['restriction','Ограничения'],['scope','Область'],['note','Условия'],['characteristics','Характеристики'],['locator','Раздел источника']]){
     if(src[k]&&Object.keys(src[k]).length&&(k!=='characteristics'||typeof src[k]==='string'))body+=label(title)+'<p>'+H(brief(src[k]))+'</p>'
   }
   if(src.source||src.evidence)body+=label('Основание')+sourceButtons(src.source||src.evidence);
   return pad(body+'<p class="atlas-warn">Карточка для подбора. Назначение и пригодность проверяются для конкретной цепи.</p>')
 }
 function mark(v,x,y,scale){
   const art=v.role?ink.figure(v.role,0,0,1,'currentColor'):cadMarks.art(v.symbol||'gap');
   return '<g data-sign-source="'+H(v.mode)+'" color="'+live+'" transform="translate('+x+' '+y+') scale('+scale+')">'+art+'</g>'
 }
 function preview(c,x,y){
   const v=visual(c),g=byKey.get(pState.parts.shape?.startsWith('g:')?pState.parts.shape.slice(2):v.signs[0]);
   const shape=g?glyph(g,0,0,36,27,{color:dark}):mark(v,0,0,.9);
   return '<g data-preview="'+H(c.id)+'" data-origin="'+H(v.mode)+'" transform="translate('+x+' '+y+')">'+
     '<title>'+H(v.reason)+'</title>'+shape+'</g>'
 }
 function cardScene(c,x,y){
   if(!c)return '';
   const v=visual(c),selected=pState.parts.shape||'',slots=v.signs.map((k,i)=>({k,i}));
   const contacts=c.kind!=='TERMINAL'&&c.groups.length>0;
   const target=slots.findIndex(p=>'g:'+p.k===selected);
   if(target>=3)slots.unshift(...slots.splice(target,1));
   const shownSlots=slots.slice(0,3),show=shownSlots.map(s=>byKey.get(s.k)).filter(Boolean);
   const rows=paramList(c),t=c.terminals.length?c.terminals:cadLibrary.terminals(c),spec=c.data?.ports?.contact_groups||[];
   let z=lcd(x,y,take(joiner([maker(c)||getLabel(c),c.article||c.key]),56),live,13)+
     field(x,y+30,c.title,46,dark,17)+lead(x,y+54,joiner([partLabel(c),refs[c.scope],contacts?'Группы · '+c.groups.length:'',t.length?'Выводы · '+t.length:'']),62)+hr(x,y+76,476);
   const n=show.length;
   if(n)for(const [j,g]of show.entries()){
     const a=x+(j+.5)*476/n,b=y+152;
     z+=clickable('atSign',g.id,glyph(g,a,b,Math.min(128,434/n),82,{pins:v.mode==='yes'})+txt(a,y+221,take(v.captions?.[shownSlots[j].i]||g.title,Math.floor(68/n)),12,muted),g.title+' · '+sourceLine(g))
   }
   const marked=!n&&v.mode!=='no'&&v.mode!=='layout';
   if(n||marked)z+=lead(x,y+96,cadLibrary.stockOrigin[v.mode],35,live);
   if(v.caution)z+=txt(x+475,y+96,'Проверьте выводы',12,em,'end');
   if(marked)z+=mark(v,x+238,y+151,2.1)+txt(x+238,y+215,take(v.reason,58),12,muted);
   let y2=y+(n||marked?254:112);
   if(contacts){z+=contactArt(c,x,y2);y2+=35+Math.ceil(c.groups.length/2)*48}
   else if(spec.length){z+=field(x,y2,joiner(spec.map(g=>(g.count||'')+' '+g.kind)),50,live)+lead(x,y2+21,'Распиновка групп требуется отдельно',50);y2+=56}
   if(v.product?.extra){z+=lead(x,y2,v.product.extra,55,muted);y2+=27}
   if(!contacts&&t.length){
     z+=lead(x,y2,'Выводы · '+t.length,30,live);
     const colN=t.some(v=>v.length>7)?4:8,max=colN*3;
     for(const [i,key] of t.slice(0,max).entries()){
       const w=480/colN,a=x+(i%colN)*w,b=y2+14+Math.floor(i/colN)*34;
       z+=rect(a,b,w-5,30,0,plate,col)+lcd(a+(w-5)/2,b+20,take(key,colN===4?13:6),dark,12,'middle')
     }
     y2+=Math.ceil(Math.min(max,t.length)/colN)*34+36
   }
   let shown=0;
   for(const [k,v] of rows.slice(0,Math.max(0,Math.floor((y+575-y2)/30)))){
     const b=y2+30*shown++;z+=field(x,b,k,29,muted,13)+lcd(x+475,b,take(v,25),dark,13,'end')+hr(x,b+10,475)
   }
   if(!c.groups.length&&!n&&!marked&&!t.length&&!rows.length){
     z+=wrap(x,y2,'Нет подтверждённой геометрии или набора выводов.',43,15,em);
     if(c.data?.term)z+=wrap(x,y2+68,brief(c.data.term),46,14,dark,6)
   }
   return z
 }
 function parts(){
   const s=pState.parts,kinds=unique(cards.map(c=>c.kind)).sort((x,y)=>order(classes[x],classes[y]));
   const sources=unique(cards.map(c=>c.scope)),featured=[now,...['BREAKER','SUPPLY','MOTOR','BATTERY_MODULE','CT','SELECTOR','FUSE','DISCONNECTOR','INDICATOR','INSULATION_MONITOR','UVR','TERMINAL','CONVERTER','PRIMARY','GUIDED','RCD'].map(k=>cards.find(c=>c.kind===k)?.id)];
   const byKind=[...new Set([...featured.map(k=>byId.get(k)).filter(Boolean),...cards])].filter(c=>
     (!s.group||c.kind===s.group)&&(!s.second||c.scope===s.second));
   filters=cadLibrary.shapeIndex(byKind,visual,geometry,ink,H);
   if(!filters.has(s.shape))s.shape='';
   const rows=byKind.filter(c=>filters.includes(c,s.shape)&&match(s.q,c.id,c.article,c.title,maker(c),c.kind,
     getLabel(c),partLabel(c),visual(c).reason,cadLibrary.terminals(c).join(' '),c.key));
   const {list,nav}=listPage(rows,s,12),c=current(list,s);s.activeCard=c?.id||'';
   const tools=searchBox(s)+pickList('atGroup',kinds.map(k=>[k,(classes[k]||k)+' · '+k]),s.group,'Все типы')+
     (local?pickList('atSecondary',sources.map(k=>[k,refs[k]]),s.second,'Все источники'):'')+pickList('atShape',filters.list,s.shape,'Все знаки · '+byKind.length)+nav+
     (c?.kind!=='TERMINAL'&&c?.groups.length?button('atFlip','','Положение групп',flip?'active':''):'')+
     (c?button('atInspect',c.id,'Свойства'):'')+(s.group||s.q||s.second||s.shape?button('atClear','','Сбросить'):'');
   let art=lead(8,9,'Знак')+lead(56,9,'Назначение')+lead(257,9,'Артикул')+lead(475,9,'Производитель');
   for(const [i,row] of list.entries()){
     const y=24+i*47;
     art+=clickable('atRow',row.id,outline(0,y,647,43,c===row)+preview(row,26,y+21)+field(56,y+17,partLabel(row),26,c===row?live:dark,13)+
      lead(56,y+34,cadLibrary.stockOrigin[visual(row).mode],24)+lcd(257,y+18,take(row.article||row.key,25),c===row?live:dark,13)+
       lead(257,y+35,row.title,30)+field(475,y+18,maker(row)||'—',20,muted,12)+
       (counts.get(row.article)>1?lcd(475,y+35,take(row.id,20),muted,11):''),joiner([row.title,partLabel(row),row.article,row.key]))
   }
   if(c)art+=vr(676,0,587)+cardScene(c,706,11);
   else art=empty();
   return {...record('parts',[s.page,s.q,s.group,s.second,s.shape]),art,tools,title:c?.article||titles.parts,
      note:sum('Карточек',cards.length)+sum('Артикулов',unique(cards.map(r=>r.article).filter(Boolean)).length),
      details:()=>dataDetails(c)}
 }

 function kits(){
   const s=pState.kits;
   const rows=sets.filter(k=>match(s.q,k.id,k.role,...k.parts.flatMap(j=>[j,cardBy(j)?.article,cardBy(j)?.maker,cardBy(j)?.title])));
   const {list,nav}=listPage(rows,s,10),c=current(list,s);
   const qty=(k,id)=>k.quantities?.[id]??1,total=k=>k.parts.reduce((a,id)=>a+qty(k,id),0);
   let art=lead(10,8,'Комплект')+lead(414,8,'шт.');
   for(const [i,k]of list.entries()){
     const y=23+i*57;
     art+=clickable('atKitRow',k.id,outline(0,y,459,52,k===c)+field(10,y+19,k.role,46,k===c?live:dark,13)+
       lead(10,y+39,k.parts.map(id=>cardBy(id)?.article||id).join(' + '),53)+lcd(435,y+28,total(k),dark,15,'middle'),k.role)
   }
   if(c){
     const caution=c.status.includes('MISMATCH')||c.status.includes('NOT_COORDINATED');
     art+=vr(482,0,583)+lead(510,10,'Состав · '+total(c)+' шт.',40,live)+wrap(510,48,c.role,57,17,dark,2);
     for(const [i,key]of c.parts.entries()){
       const row=cardBy(key),y=99+i*108,mid=y+46;
       const g=byKey.get(row?.related[0]);
       art+=clickable('atCard',row.id,outline(510,y,646,94,false)+(g?glyph(g,566,mid,78,61,{pins:true}):lcd(563,mid+5,'0'+(i+1),weak,21,'middle'))+
         field(631,y+23,getLabel(row),35,muted,13)+lcd(631,y+48,take(row.article||key,45),live,15)+
         field(631,y+74,row.title,53,dark,13)+lcd(1122,mid+5,'×'+qty(c,key),dark,16,'end'),row.title)
     }
     art+=hr(510,545,646)+field(510,572,caution?(c.status.includes('MISMATCH')?'Совпадает механика, расходятся номиналы':'Совместная работа не подтверждена'):'Применимость в цепи требует проверки',69,caution?danger:em,14)
   }
   const details=()=>c?pad('<h2>'+H(c.role)+'</h2>'+kv('Идентификатор',c.id)+kv('Предметов',total(c))+
     c.parts.map(k=>sub('atCard',cardBy(k).id,qty(c,k)+' × '+(cardBy(k).article||k))).join('')+kv('Статус',c.status)+
     [c.conditions,c.limits].filter(Boolean).map(v=>'<p>'+H(v)+'</p>').join('')+sourceButtons(c.source)):'';
   return {...record('kits',s.page+'-'+s.q),art:c?art:empty(),tools:searchBox(s)+nav+button('atInspect','','Условия и источники'),title:'Комплект',details,note:sum('Комплектов',sets.length)}
 }
 function groupCap(c){
   let counts=[0,0,0],seen=new Set(),mixed=false;
   for(const [a,b,d]of c.groups){
     for(const pin of [a,b,d].filter(Boolean)){if(seen.has(String(pin)))mixed=true;seen.add(String(pin))}
     counts[b&&d?2:b?1:0]++
   }
   const substitute=Math.max(countNeeded[0]-counts[0],0)+Math.max(countNeeded[1]-counts[1],0);
   return {counts,substitute,status:!c.groups.length||mixed?'unknown':substitute+countNeeded[2]<=counts[2]?'match':'miss'}
 }
 const capTitle={match:'Совпадает',miss:'Не подходит',unknown:'Нет данных'},capColor={match:ok,miss:danger,unknown:em};
 const pKeys=c=>(c.specs||[]);
 const pk=r=>r.property+' · '+r.unit+('min'in r?' · диапазон':'');
 function compareCards(){
   const s=pState.pick;
   const groups=s.second==='groups',allowed=cards.filter(c=>groups?c.groups.length||c.data?.ports?.contact_groups?.length:pKeys(c).length);
   const kinds=unique(allowed.map(c=>c.kind)).sort((a,b)=>order(classes[a],classes[b]));
   if(!kinds.includes(s.group))s.group=kinds[0];
   const rows=cards.filter(c=>c.kind===s.group),fields=unique(rows.flatMap(c=>pKeys(c).map(pk)));
   if(!fields.includes(pickField)){pickField=fields.find(k=>k.startsWith('rated ·'))||fields[0];pickValue=''}
   const num=Number(pickValue.replace(',','.')),decided=pickValue.trim()!==''&&Number.isFinite(num);
   const inRange=pickField?.endsWith(' · диапазон'),ops={ge:'≥',le:'≤',eq:'=',gt:'>',lt:'<'};
   const result=rows.map(c=>{
      const {counts,status,substitute}=groupCap(c);
      const v=unique(pKeys(c).filter(z=>pk(z)===pickField).map(z=>JSON.stringify(inRange?[z.min,z.max]:[z.value,z.value]))),[first,a]=v.length===1?JSON.parse(v[0]):[null,null];
      const meets=inRange?first<=num&&num<=a:({ge:a>=num,le:a<=num,eq:a===num,gt:a>num,lt:a<num})[pickOp];
      return {c,first,a,counts,status:groups?status:a==null?'unknown':decided?(meets?'match':'miss'):'listed',substitute,id:c.id}
   });
   const priority=['match','listed','miss','unknown'];
   result.sort((a,b)=>priority.indexOf(a.status)-priority.indexOf(b.status)||(b.a??-Infinity)-(a.a??-Infinity));
   const shown=result.filter(z=>!pickOnly||!['unknown','miss'].includes(z.status));
   const {list,nav}=listPage(shown,s,13);
   let tools=tabs('atCompare',{numeric:'Характеристики',groups:'Контакты'},groups?'groups':'numeric')+choice('atGroup',kinds.map(k=>[k,(classes[k]||k)+' · '+k]),s.group,'Тип');
   if(groups)tools+=['НО','НЗ','Перекл.'].map((l,j)=>'<label class="atlas-need">'+l+' <input type="number" min="0" max="99" value="'+countNeeded[j]+'" data-set="atQuantity'+j+'"></label>').join('');
   else tools+=choice('atProperty',fields.map(k=>[k,k.replace(k.split(' · ')[0],prop(k.split(' · ')[0]))]),pickField,'Характеристика')+(inRange?sum('Включает','∋'):choice('atOp',Object.entries(ops),pickOp,'Условие'))+
     '<input id="atlas-value" type="text" inputmode="decimal" class="atlas-need" value="'+H(pickValue)+'" placeholder="Предел" aria-label="Предел" data-set="atValue">';
   tools+=button('atOnly','','Подходящие',pickOnly?'active':'')+nav;
   let art=field(8,8,groups?'Число независимых контактных групп':pickField?.replace(pickField.split(' · ')[0],prop(pickField.split(' · ')[0])),36,live,15)+lead(365,9,groups?'НО              НЗ              CO':'Сопоставимые значения')+
     lead(876,9,'Результат')+hr(0,24,1060);
   for(const [i,r]of list.entries()){
     const y=i*41+47,c=r.c,tone=capColor[r.status]||live;
     let z=rect(0,y-19,1060,40,0,'transparent','none','atlas-tile')+
       lcd(10,y+5,take(c.article||c.key,24),dark,13)+field(213,y+5,c.maker||getLabel(c),17,muted,12);
     if(groups){
       for(const [j,n]of r.counts.entries()){
         const x=375+j*101;
         z+=lcd(x,y+5,r.status==='unknown'?'—':n,n<countNeeded[j]?em:dark,14)
       }
       if(r.status==='match'&&r.substitute)z+=lead(682,y+5,'Через CO · '+r.substitute,20,live)
     }else{
       const x=370;
       if(r.a!=null){
         const lo=Math.min(0,...result.map(z=>z.first??0),decided?num:0),hi=Math.max(0,...result.map(z=>z.a??0),decided?num:0),pos=n=>(n-lo)/Math.max(1.e-9,hi-lo)*308,w=pos(r.a),x0=pos(inRange?r.first:0);
         z+=line(x,y,x+308,y,col,2)+line(x+x0,y,x+w,y,tone,4)+dot(x+w,y,4,tone)+(inRange?dot(x+x0,y,4,tone):'')+lcd(694,y+5,take(inRange?i18n(r.first)+'…'+i18n(r.a):i18n(r.a),21),dark,12.5);if(decided)z+=line(x+pos(num),y-12,x+pos(num),y+12,em,1.4)
       }else z+=lcd(x,y+5,'—',weak);

     }
     z+=field(875,y+5,capTitle[r.status]||'Есть данные',20,tone,13)+hr(0,y+21,1060);
     art+=clickable('atCard',c.id,z,c.title+' · '+c.id)
   }
   const n=a=>result.filter(r=>r.status===a).length;
   if(!list.length)art=txt(0,0,'Совпадений нет',18,em)+clickable('atOnly','',txt(0,30,'Показать все',14,live),'Снять фильтр');
   return {...record('pick',[groups,s.page,s.group,pickOnly]),art,tools,title:'Отбор по свойствам',
     note:sum('Совпали',n('match'))+sum('Вне',n('miss'))+sum('Неизвестно',n('unknown')),
     details:()=>pad('<h2>'+H(getLabel(rows[0]))+'</h2>'+kv('Карточек',rows.length)+
     '<p>'+(groups?'Одна переключающая группа с общим подвижным контактом может заменить только одну НО или НЗ. Для расчёта нужны номера выводов.':'Сравнивается одно свойство с той же единицей. Условия и характер величины смотри в карточке.')+'</p><p class="atlas-warn">Подбор по выбранному признаку. Изменений в схеме нет.</p>')}
 }

 function connections(pr){
   if(!graph.has(pr)){
     const profileData=book.profiles[pr],idx=new Map(profileData.items.map(z=>[z.tag,z])),tags=new Map(),nets=new Map();
     function put(d,k,r){if(k!=null&&k!==''){if(!d.has(k))d.set(k,[]);d.get(k).push(r)}}
     for(const r of profileData.pins){put(tags,r[0],r);put(nets,r[2],r)}
     graph.set(pr,{idx,tags,nets,items:profileData.items})
   }
   return graph.get(pr)
 }
 function wiring(){
   const s=pState.wiring,{idx,tags,nets,items}=connections(profile),wireA=profile==='A';
   const rows=items.filter(r=>{
     const pp=tags.get(r.tag)||[];
     return (!s.group||r.kind===s.group)&&(!s.second||s.second==='unmapped'&&!r.card&&!r.spec||s.second==='pins'&&pp.length||
       s.second==='open'&&pp.some(p=>['ОТКРЫТО','ЗАПРОС','УСЛОВНО'].includes(p[3])))&&
       match(s.q,r.tag,r.title,r.article,r.role,r.kind,r.raw,pp.map(p=>p[2]).join(' '))
   });
   const cursor=rows.findIndex(r=>r.tag===s.id);
   if(cursor>=0&&lastPick===s.id){s.page=Math.floor(cursor/11);lastPick=''}
   const {list,nav}=listPage(rows,s,11),r=current(list,s,'tag');
   const opts=unique(items.map(z=>z.kind).filter(Boolean)).sort(order);
   const tools=choice('atProfile',profiles.map(k=>[k,profileName(k)]),profile,'Срез и вариант')+searchBox(s)+
      pickList('atGroup',opts.map(k=>[k,classes[k]||k]),s.group,'Все типы')+
      pickList('atSecondary',[['pins','Есть выводы'],['unmapped','Без связи с карточкой'],['open','Есть запросы']],s.second,'Все позиции')+nav+
      (r?.card?button('atCard',r.card,'Карточка →'):'')+button('atInspect','','Сведения');
   if(!r)return {tools,art:empty(),title:'Выводы',id:'wiring-none'};
   const all=tags.get(r.tag)||[],here=all.find(z=>z[1]===selectedPin&&z[2]===selectedNet)||all[0],
     peers=here?(nets.get(here[2])||[]).filter(t=>t!==here):[],c=byId.get(r.card);
   let art=lead(10,10,'Обозначение')+lead(154,10,'Назначение')+lead(377,10,'Выв.');
   for(const [i,q]of list.entries()){
     const y=26+i*50;
     art+=clickable('atDevice',q.tag,outline(0,y,414,45,r===q)+lcd(11,y+20,take(q.tag,15),q===r?live:dark,13)+
     field(154,y+19,q.role||q.title||q.kind,26,dark,12.4)+lead(11,y+36,joiner([q.article,q.title]),53)+
     lcd(400,y+20,(tags.get(q.tag)||[]).length,muted,12,'end'),joiner([q.tag,q.title,q.role,q.article]))
   }
   art+=vr(437,-6,577)+header(462,10,r.tag+'    '+(r.article||r.raw||''),r.role||r.title||r.kind,
       joiner([r.title,r.kind,profileName(profile)]))+hr(462,89,739);
   const lo=Math.max(0,Math.min(all.length-11,pinOffset)),selected=peers[0];
   if(!all.length)art+=field(462,150,'Нет явных выводов в этом срезе',46,em);
   else {
     art+=lead(465,118,'Вывод')+lead(549,118,wireA?'Провод':'Сеть')+lead(909,118,'Другие концы · '+peers.length);
     const slice=all.slice(lo,lo+11),Y=155+37*Math.max(0,slice.indexOf(here));
     for(const [i,p]of slice.entries()){
       const y=155+37*i,tone=p===here?live:muted;
       art+=clickable('atPin',String(lo+i),rect(460,y-16,365,32,0,p===here?'var(--lit)':'transparent',p===here?live:'none','atlas-tile')+
        lcd(469,y+5,take(p[1]||'—',8),tone)+dot(529,y,3,tone)+line(529,y,548,y,tone,1.5)+
        lcd(558,y+5,take(p[2],24),tone,12)+lead(753,y+4,take(p[3],8),8,['ЗАПРОС','ОТКРЫТО','УСЛОВНО'].includes(p[3])?em:muted),
        joiner([p[0],p[1],p[2],p[3],p[4],p[5]]))
     }
     if(peers.length){
       const visible=peers.slice(0,11),end=155+37*(visible.length-1);
       if(slice.includes(here))art+=line(825,Y,869,Y,live,1.65)+line(869,Math.min(155,Y),869,Math.max(end,Y),live,1.65);
       for(const [i,p]of visible.entries()){
         const y=155+i*37,hit=idx.get(p[0]),msg=p[0]?p[0]+(p[1]?'.'+p[1]:''):p[5]||'Не указано';
         const block=rect(906,y-15,294,30,0,plate,col,'atlas-tile')+lcd(916,y+4,take(msg,32),hit?dark:em,13)+
             (hit?lcd(1184,y+5,'→',live,16,'end'):'');
         if(slice.includes(here))art+=line(869,y,906,y,live,1.55)+(i&&i<visible.length-1?dot(869,y,2.6,live):'');
         art+=hit?clickable('atNeighbor',String(i),block,joiner([msg,hit.role])):block
       }
     }else art+=field(915,Y+4,'Нет второго конца',28,em,13);
     if(peers.length>11)art+=clickable('atInspect','',field(910,570,'Ещё '+(peers.length-11)+' · открыть все →',36,live,13),'Все концы');
     if(all.length>11)art+=clickable('atPins','-1',field(462,572,'↑',3,live,18),'Выше')+lcd(517,572,(lo+1)+'–'+(lo+slice.length)+' / '+all.length,muted,12)+clickable('atPins','1',field(670,572,'↓',3,live,18),'Ниже')
   }
   const details=()=>{
    const matches=profile.startsWith('S7/')?book.contacts.filter(x=>x.model===profile.slice(3)&&(x.drive===r.tag||x.device===r.tag)):[];
    const poles=profile.startsWith('B/')?book.poles.filter(x=>x.model===profile.slice(2)&&x.tag===r.tag):[];
    const coils=profile.startsWith('B/')?book.coils.filter(x=>x.model===profile.slice(2)&&x.tag===r.tag):[];
    return pad('<h2>'+H(r.tag)+'</h2>'+kv('Редакция',profileName(profile))+kv('Назначение',r.role)+kv('Источник',r.doc)+kv('Исполнение',r.article)+
     (r.parent&&idx.has(r.parent)?sub('atPos',profile+'|'+r.parent,'Родитель '+r.parent):'')+
     (c?sub('atCard',c.id,'Карточка '+c.key):r.raw?kv('Не привязано',r.raw):'')+
     (r.spec||[]).map(z=>sub('atCard',z,'Исполнение '+byId.get(z)?.article)).join('')+
     (r.mark?'<p>'+H(r.mark)+'</p>':'')+(r.clash?'<p class="atlas-warn">Расхождение артикулов. Автопривязка исключена.</p>':'')+
     (here?label(wireA?'Провод':'Сеть')+kv(here[1],here[2])+kv('Основание',here[4])+kv('Статус',here[3])+
       (here[5]?kv('Запись',here[5]):'')+label('Концы · '+peers.length)+
       peers.map(([t,p,,,_,desc],i)=>idx.has(t)?sub('atNeighbor',i,t+'.'+p):kv(t||'Без позиции',desc||p)).join(''):'')+
     (coils.length?label('Катушки')+coils.map(k=>kv(k.rail,joiner([k.a1,k.a2,k.nominal_ma+' мА']))).join(''):'')+
     (poles.length?label('Контактные группы')+poles.map(k=>kv(joiner([k.common,k.nc,k.no]),joiner([k.src,k.on_net,k.off_net]))).join(''):'')+
     (matches.length?label('Связь с приводом')+matches.map(z=>kv(z.device+' · '+z.contact,z.left_+' → '+z.right_)+kv('Пик, мА',numeric(z.peak_mA))+'<p>'+H(z.limit_)+'</p>').join(''):'')+
     (wireA?kv('Концы без позиции во всём архиве A',book.profiles.A.unknown_ends):''))
   };
   graph.get(profile).snapshot={r,all,peers,here};
   return {...record('wiring',[profile,s.page,s.q,s.group]),tools,art,title:r.tag,note:sum('Аппараты и позиции',items.length)+sum('Концы',book.profiles[profile].pins.length),details}
 }

 function models(s,items){
   const options=unique(items.map(r=>r.model)).sort();
   if(!options.includes(s.group))s.group=options[0];
   return choice('atGroup',options.map(k=>[k,k]),s.group,'Модель')
 }
 function feeders(){
   const s=pState.feeders,choose=models(s,book.circuits);
   const rows=book.circuits.filter(z=>z.model===s.group&&match(s.q,z.qf,z.connector,z.destination,z.cable,z.article,z.phase,z.rcd));
   const {list,nav}=listPage(rows,s,8),r=current(list,s,'qf');
   let art=lead(23,6,'Источник')+lead(170,6,'Защита')+lead(357,6,'Дифф. защита')+lead(538,6,'Подключение')+lead(770,6,'Кабель')+lead(933,6,'Назначение');
   for(const [i,u]of list.entries()){
      const y=i*72+52,clr=u===r?live:dark;
      let a=outline(6,y-29,1189,66,u===r)+lcd(23,y-3,u.in_net,clr,13)+lead(23,y+19,joiner([u.neutral,u.pe]),19)+
        line(134,y,202-6.477*4,y,clr,1.5)+UGO.make('breaker',202,y,4,clr)+line(202+6.477*4,y,323,y,clr,1.5)+
        lcd(244,y-8,u.qf,clr,13)+lead(211,y+23,joiner([u.poles+'P',u.curve+u.rating_A+' А']),20)+
        field(356,y+4,u.rcd==='NONE'?'—':u.rcd,21,muted,13)+field(538,y-2,u.connector,26,clr,13)+
        lead(538,y+17,u.external_,29)+lcd(770,y-2,u.cable,clr)+lead(770,y+18,u.cores,19)+wrap(933,y-3,u.destination,29,13,clr);
      art+=clickable('atLine',u.qf,a,u.destination)
   }
   return {...record('feeders',[s.q,s.group,s.page]),art:list.length?art:empty(),tools:choose+searchBox(s)+nav+(r?button('atPos','S7/'+r.model+'|'+r.qf,'К выводам '+r.qf+' →'):''),
    title:r?.qf||titles.feeders,note:sum('Линий в модели',book.circuits.filter(u=>u.model===s.group).length),
    details:()=>r?pad('<h2>'+H(r.destination)+'</h2>'+kv('Марка кабеля',r.brand)+kv('Сечение',r.cores)+kv('Аппарат',r.article)+kv('Нейтраль',r.neutral)+kv('PE',r.pe)+kv('Клеммы',r.connector)+kv('Внешний конец',r.external_)+sub('atPos','S7/'+r.model+'|'+r.qf,'Присоединения '+r.qf)):''}
 }
 function limits(){
   const s=pState.checks,choose=models(s,book.limits),all=book.limits.filter(r=>r.model===s.group);
   const rows=all.map((r,i)=>({...r,id:String(i)})).filter(r=>(!s.second||r.result===s.second)&&match(s.q,r.case_id,r.tag,r.unit,r.scope));
   const {list,nav}=listPage(rows,s,13),r=current(list,s);
   let art=lead(11,7,'Аппарат')+lead(169,7,'Проверка')+lead(602,7,'Расчёт')+lead(777,7,'Предел')+lead(968,7,'Результат');
   for(const [i,u]of list.entries()){
     const y=22+i*43,color=u.result==='Вне границ'?danger:ok;
     art+=clickable('atLimit',u.id,outline(0,y,1115,38,r===u)+lcd(13,y+24,take(u.tag,16),dark,13)+field(169,y+24,u.case_id,50,dark,13)+
       lcd(602,y+24,numeric(u.actual)+' '+(u.unit||''),color)+lcd(777,y+24,numeric(u.threshold)+' '+(u.unit||''),muted)+
       dot(956,y+19,3.4,color)+field(972,y+24,u.result,17,color,13),u.scope||u.case_id)
   }
   const target=r&&connections('S7/'+r.model).idx.has(r.tag);
   return {...record('checks',[s.q,s.group,s.page,s.second]),art:list.length?art:empty(),tools:choose+searchBox(s)+pickList('atSecondary',[['Вне границ','Вне границ'],['В границах','В границах']],s.second,'Все результаты')+nav+
     (target?button('atPos','S7/'+r.model+'|'+r.tag,'Выводы '+r.tag):''),
     title:r?.tag||titles.checks,note:sum('Вне границ',all.filter(x=>x.result==='Вне границ').length+' / '+all.length),
     details:()=>r?pad('<h2>'+H(r.case_id)+'</h2>'+kv('Результат',r.result)+kv('Получено',numeric(r.actual)+' '+r.unit)+kv('Предел',numeric(r.threshold)+' '+r.unit)+'<p>'+H(r.scope)+'</p>'+kv('Модель',r.model)):''}
 }
 const stages=[['breaker','Автомат'],['contactor','Контактор'],['psu','Источник'],['decoupler','Развязка'],['buffer','Буфер']];
 function screening(){
   const s=pState.screening;
   const rows=book.trials.filter(e=>(!s.group||e.result===s.group)&&match(s.q,e.id,e.reason,...stages.flatMap(([k])=>[cardBy(e[k])?.article,cardBy(e[k])?.title])));
   const {list,nav,a}=listPage(rows,s,12),r=current(list,s);
   let art=lead(10,8,'Вариант')+lead(106,8,'Источник')+lead(245,8,'Средний ток')+lead(387,8,'Результат');
   for(const [j,t]of list.entries()){
    const y=j*46+21,col=t.result==='STRESS'?danger:em;
    art+=clickable('atTrial',t.id,outline(0,y,517,42,t===r)+lcd(12,y+26,'№ '+(book.trials.indexOf(t)+1),live)+
      lcd(105,y+26,numeric(t.source_A)+' А')+lcd(246,y+26,numeric(t.coil_mean_A)+' А')+
      field(387,y+26,t.result==='STRESS'?'Нагрузка':'Не доказано',18,col,13),t.reason)
   }
   if(r){
     art+=vr(544,2,568)+field(576,9,'Состав варианта № '+(book.trials.indexOf(r)+1),42,live,16);
     for(const [i,[k,label]]of stages.entries()){
       const c=cardBy(r[k]),y=i*80+30;
       art+=clickable('atCard',c.id,outline(575,y,590,72,false)+lead(590,y+22,label)+
        lcd(590,y+49,take(c.article,31),dark,13)+field(861,y+22,c.maker||'—',30,muted,12)+field(861,y+49,c.title,36,dark,13),c.title)
     }
     art+=hr(575,445,589)+lcd(577,471,'Пуск   '+numeric(r.pickup_W)+' Вт',dark,13)+lcd(877,471,'U   '+(r.screened_voltage==null?'не определено':numeric(r.screened_voltage)+' В'),muted,13)+
       wrap(576,505,r.reason,70,13,r.result==='STRESS'?danger:em,4)
   }
   return {...record('screening',[s.q,s.page,s.group]),art:r?art:empty(),tools:searchBox(s)+pickList('atGroup',[['STRESS','Есть ограничение'],['UNQUALIFIED','Совместимость открыта']],s.group,'Все варианты')+nav,
      title:'Условия варианта',note:sum('Подтверждено',book.trials.filter(z=>z.hardware_ok===1).length+' / '+book.trials.length),
      details:()=>r?pad('<h2>'+H(r.result)+'</h2><p>'+H(r.reason)+'</p>'+stages.map(([k,label])=>sub('atCard',cardBy(r[k]).id,label+' · '+cardBy(r[k]).article)).join('')+kv('Готовность',r.hardware_ok?'Да':'Не подтверждена')):''}
 }
 function audit(){
   const s=pState.audit,rows=book.audit.filter(r=>(!s.group||r.status===s.group)&&match(s.q,r.id,r.tag,r.kind,r.title,r.found,r.action));
   const {list,nav}=listPage(rows,s,10),r=current(list,s),clr=r=>r.status==='Отклонить'?danger:em;
   let art=lead(10,5,'Метка')+lead(121,5,'Предмет')+lead(407,5,'Разбор');
   for(const [i,e]of list.entries()){
     const y=20+55*i;
     art+=clickable('atCase',e.id,outline(0,y,523,51,e===r)+lcd(12,y+21,take(e.tag,11),dark,13)+lead(12,y+41,e.id,10)+wrap(121,y+20,e.title,32,12,dark,2)+field(406,y+31,e.status,13,clr(e),12),e.found)
   }
   if(r){
     art+=vr(550,0,570)+header(587,10,r.id+'   '+r.tag,r.title,r.kind)+rect(587,90,560,230,0,'#fff',col);
     if(/^[a-zA-Z0-9+/]+=*$/.test(r.image))art+='<image x="601" y="102" width="532" height="205" preserveAspectRatio="xMidYMid meet" href="data:image/png;base64,'+r.image+'"/>';
     art+=field(587,356,r.status,25,clr(r),17)+wrap(587,391,r.found,66,14,dark,4)+wrap(587,491,r.action,66,13,live,4)
   }
   return {...record('audit',[s.page,s.group,s.q]),art:r?art:empty(),
    tools:searchBox(s)+pickList('atGroup',unique(book.audit.map(t=>t.status)).map(t=>[t,t+' · '+book.audit.filter(u=>u.status===t).length]),s.group,'Все решения')+nav+button('atInspect','','Как проверить')+button('go','glyphs','К УГО →'),
    title:r?.tag||titles.audit,note:sum('Архив','Без назначения в схему'),
    details:()=>r?pad('<h2>'+H(r.tag)+'</h2>'+kv('Решение',r.status)+'<p>'+H(r.found)+'</p>'+label('Исправление')+'<p>'+H(r.action)+'</p>'+label('Проверка')+'<p>'+H(r.test)+'</p>'+r.refs.map(([norm,pg,id,reason])=>kv(norm+' · '+pg,id)+'<p>'+H(reason)+'</p>').join('')):''}
 }

 const opLabel={eq:'=',ge:'≥',le:'≤',gt:'>',lt:'<',contains:'∋'};
 const roleLabel={catalog:'Свойства',dc_source:'Запас источника',drive_window:'Импульс привода'};
 const valUnit=(x,u)=>joiner([Array.isArray(x)?x.map(i18n).join('…'):numeric(x),({count:'шт.',ms:'мс','V DC':'В DC','V AC':'В AC',A:'А'})[u]||u]).replace(' · ',' ');
 function constraint(r){
   const z=r.detail;
   if(typeof z==='string')return z;
   if(r.field==='contact_groups')return ['NO','NC','CO'].map(k=>k+' '+(z.available[k]||0)+' / '+(z.required[k]||0)).join('  ');
   if(z.unit==='count'&&z.op==='ge')return numeric(z.actual)+' из '+numeric(z.target)+' треб.';
   if(z.op==='contains')return numeric(z.target)+(r.state==='match'?' ∈ ':' ∉ ')+valUnit(z.actual,z.unit);
   const comparison=r.state==='match'?opLabel[z.op]:({eq:'≠',ge:'<',le:'>',gt:'≤',lt:'≥'})[z.op];
   return numeric(z.actual)+'  '+comparison+'  '+valUnit(z.target,z.unit)
 }
 function assigned(){
   const s=pState.assigned,rows=assignRefs.map(id=>{
     const rule=D.history[id].check,pr=proof[id],e=pr?.evidence||{};
     return {id,rule,pr,e,status:pr?.state||'unknown',opts:e.choices||[]}
   });
   const {list,nav}=listPage(rows,s,3),chosen=current(list,s);
   const titles={passed:'Проверено',open:'Открыто',failed:'Отказ',unknown:'Без проверки'};
   let art=lead(12,7,'Условие и роль')+lead(311,7,'Варианты из библиотеки')+lead(665,7,'Результат по свойствам')+hr(0,21,1140);
   for(const [i,t]of list.entries()){
     const {id,rule,e,status,opts}=t,y=36+191*i,c=status==='passed'?ok:status==='failed'?danger:em;
     const z=e.inputs||{},out=rule.output||'DC';
     let note=rule.role==='drive_window'?(z.minimum_ms==null?'Нет окна '+rule.command:'Минимум '+numeric(z.minimum_ms)+' мс · '+rule.command):
        rule.role==='dc_source'?(z.required_ma==null?'Запас '+rule.reserve_pct+' %':'С запасом '+rule.reserve_pct+' % · '+numeric(z.required_ma)+' мА'):
        'Условий · '+((rule.criteria||[]).length+(rule.contacts?1:0));
     art+=clickable('atAssign',id,outline(2,y,284,174,t===chosen)+lcd(16,y+25,take(id,20),live,13)+
        txt(273,y+25,titles[status]||status,12,c,'end',600)+field(16,y+60,classes[rule.category]||rule.category,25,dark,18)+
        field(16,y+88,roleLabel[rule.role]+' · '+out,33,muted,13)+field(16,y+116,note,31,dark,13)+
        field(16,y+151,e.selected?'Выбор · '+e.article:'Выбор не подтверждён',32,e.selected?live:muted,13),D.history[id].text);
     art+=line(286,y+87,303,y+87,col,1.3);
     const offset=t===chosen?Math.min(s.offset||0,Math.max(0,opts.length-2)):Math.max(0,opts.findIndex(x=>x.id&&x.id===e.selected)-1);
     if(!opts.length)art+=field(316,y+90,e.waiting==='pulse'?'Ожидается проверка импульса':'Для этого варианта нет проверки',60,muted);
     for(const [j,item]of opts.slice(offset,offset+2).entries()){
       const top=y+88*j,k=capColor[item.state]||muted,sel=item.id&&item.id===e.selected;
       const why=item.reasons||[];
       const reasons=why.slice().sort((x,y)=>['miss','unknown','match'].indexOf(x.state)-['miss','unknown','match'].indexOf(y.state));
       const target=byId.has(item.id)?['atCard',item.id]:['atArticle',item.article];
       let content=rect(305,top,835,83,0,'transparent','none','atlas-tile')+
         line(310,top+6,310,top+78,k,2.4)+lcd(325,top+26,take(item.article,30),dark,15)+
         lead(325,top+49,sel?(status==='passed'?'Выбран':'Предварительно'):capTitle[item.state],32,k)+
         lead(325,top+70,item.title||item.detail,43,muted)+hr(310,top+84,830);
       for(const [n,r]of reasons.slice(0,3).entries()){
         const yy=top+22+22*n;
         content+=dot(660,yy-4,3.3,capColor[r.state]||muted)+field(674,yy,prop(r.field),23,muted,12.5)+
           lcd(1136,yy,take(constraint(r),33),capColor[r.state]||dark,12.6,'end')
       }
       if(!why.length)content+=field(672,top+48,item.detail||capTitle[item.state],52,k,13);
       art+=clickable(...target,content,'Карточка · '+item.article+' · '+why.map(x=>prop(x.field)+' '+constraint(x)).join(' / '))
     }
   }
   const {id,rule,e,opts}=chosen,n=opts.length,start=Math.min(s.offset||0,Math.max(0,n-2));
   const tools=choice('atAssign',rows.map(t=>[t.id,t.id+' · '+(classes[t.rule.category]||t.rule.category)]),id,'Требование')+
    button('req',id,'Основание')+button('atInspect',id,'Все условия')+(n>2?button('atAlt',-2,'‹')+sum('',(start+1)+'–'+(start+2)+' / '+n)+button('atAlt',2,'›'):'')+
    (rule.role==='dc_source'&&d?.dc?button('go','power','Питание'):rule.role==='drive_window'&&D.timers?.length?button('go','time','Время'):'')+(rows.length>3?nav:'');
   const details=()=>{
     let html='<h2>'+H(id)+'</h2><p>'+H(D.history[id].text)+'</p>'+kv('Редакция',D.revision)+kv('Вариант',short(v))+
        kv('Статус',titles[chosen.status])+kv('Карточка сборки',e.selected)+kv('Артикул',e.article);
     const z=e.inputs||{};
     if(z.required_ma!=null)html+=label('Ток, мА')+kv('Предел шины',numeric(z.design_ma))+kv('Установившийся',numeric(z.steady_ma))+
       kv('Пик при переходе',numeric(z.peak_ma))+kv('Верхняя граница',numeric(z.bound_ma))+kv('С запасом '+z.reserve_pct+' %',numeric(z.required_ma));
     for(const [mode,rec]of Object.entries(z.cases||{}))html+=label(mode==='normal'?'Без паузы':'С паузой')+
       kv('Расчёт',valUnit(rec.calculated_ms,'мс'))+kv('Модель',valUnit(rec.simulated_ms,'мс'));
     for(const item of opts){
       html+=label(item.article)+kv('Отбор',capTitle[item.state])+kv('Карточка',item.id||'—');
       if(item.detail)html+='<p>'+H(item.detail)+'</p>';
       for(const r of item.reasons||[])html+=kv(prop(r.field),constraint(r))+(r.detail.source_class?kv(r.detail.original,r.detail.source_class+' · '+(r.detail.original_unit||r.detail.unit)):'')
     }
     return pad(html+'<p class="atlas-warn">'+H(e.scope||'Данных проверки нет')+'</p>'+
       (local?'<p>Расчёт опирается на общую библиотеку. По артикулу открываются локальные записи для сравнения.</p>':'')+(e.catalog?kv('SHA-256',e.catalog):''))
   };
   return {...record('assigned',[s.page,v]),art,tools,details,title:'Подбор в схеме',note:sum('Проверено',rows.filter(r=>r.status==='passed').length+' / '+rows.length)+sum('Сборка',D.build||'—')}
 }
 function page(){return ({assigned,parts,glyphs:gallery,kits,pick:compareCards,wiring,feeders,screening,checks:limits,audit})[tab]()}
 function focus(k,id,field='id'){
   const s=pState[k];
   Object.assign(s,{id,q:'',page:0,group:'',second:'',shape:'',card:'',solo:false});
   tab=k;
   if(k==='kits')s.page=Math.max(0,Math.floor(sets.findIndex(z=>z.id===id)/10));
   if(k==='parts')s.q=byId.get(id)?.article||id;
   if(k==='glyphs')s.solo=true;
   if(k==='wiring')lastPick=id
 }
 function action(a,x){
   const s=pState[tab];
   if(a==='atSign'||a==='atGlyph'){
     turn=0;const g=pState.glyphs;
     if(a==='atSign'){const from=tab==='parts'?pState.parts.activeCard:'';focus('glyphs',x);g.q=x;g.card=from}
     else{g.solo=true;g.id=x;g.card=''}
   }
   else if(a==='atReturnCard'&&byId.has(x)){pState.parts.id=x;tab='parts';s.card=''}
   else if(a==='atTurn')turn=(turn+90)%360;
   else if(a==='atBack'){s.solo=false;if(s.q===s.id)s.q='';turn=0}
   else if(a==='atAssign'){tab='assigned';Object.assign(pState.assigned,{id:x,page:Math.max(0,Math.floor(assignRefs.indexOf(x)/3)),offset:0})}
   else if(a==='atAlt'){const n=proof[s.id]?.evidence?.choices?.length||0;s.offset=Math.max(0,Math.min(n-2,(s.offset||0)+Number(x)))}
   else if(a==='atArticle'){flip=false;focus('parts','');pState.parts.q=x}
   else if(a==='atDots')dotsOn=!dotsOn;
   else if(a==='atFlip')flip=!flip;
   else if(a==='atCard'){flip=false;focus('parts',x)}
   else if(a==='atKit')focus('kits',x);
   else if(a==='atLink'){const key=mapRole[x];if(key&&byKey.has(key)){focus('glyphs',key);pState.glyphs.q=key}}
   else if(a==='atClear'){Object.assign(s,{q:'',page:0,second:'',group:'',shape:'',solo:false});pickOnly=false}
   else if(a==='atProfile'){profile=x;s.page=0;s.group='';lastPick=s.id;selectedPin=selectedNet='';pinOffset=0}
   else if(a==='atPos'||a==='atNeighbor'){
     if(a==='atPos'){const [pr,t]=x.split('|');profile=pr;focus('wiring',t);selectedPin=selectedNet='';pinOffset=0}
     else {
       const next=graph.get(profile).snapshot.peers[+x];
       if(next){focus('wiring',next[0]);selectedPin=next[1];selectedNet=next[2];pinOffset=Math.max(0,graph.get(profile).tags.get(next[0]).indexOf(next)-3)}
     }
   }else if(a==='atPin'||a==='atPins'){
     const {all}=graph.get(profile).snapshot;
     if(a==='atPins')pinOffset=Math.max(0,Math.min(all.length-11,pinOffset+11*Number(x)));
     const p=all[a==='atPin'?+x:pinOffset];selectedPin=p?.[1]||'';selectedNet=p?.[2]||''
   }else if(a==='atInspect')return;
   else if(a==='atShape'||a==='atGroup'||a==='atSecondary'||a==='atCompare'){
     if(a==='atShape')s.shape=x;else if(a==='atGroup')s.group=x;else s.second=x;
     if(a==='atCompare')s.group=x==='groups'?'GUIDED':'BREAKER';
     s.page=0;s.solo=false;flip=false;pinOffset=0;pickOnly=false;pickField='';pickValue=''
   }else if(a==='atMove'){s.page+=Number(x);if(tab==='assigned'){s.id=assignRefs[3*Math.max(0,Math.min(s.page,Math.ceil(assignRefs.length/3)-1))];s.offset=0}s.solo=false;flip=false;pinOffset=0;selectedPin=selectedNet=''}
   else if(a==='atOnly'){pickOnly=!pickOnly;s.page=0}
   else if(a==='atProperty'){pickField=x;pickValue='';s.page=0}
   else if(a==='atOp'){pickOp=x;s.page=0}
   else if(a==='atValue'){pickValue=Number.isFinite(Number(x.replace(',','.')))?x:'';s.page=0}
   else if(a.startsWith('atQuantity')){countNeeded[+a.slice(-1)]=Math.min(99,Math.max(0,Math.floor(+x||0)));s.page=0}
   else if(a==='atQuery'){s.q=x;s.page=0;s.solo=false;flip=false;pinOffset=0;selectedPin=selectedNet=''}
   else if(['atDevice','atLine','atLimit','atKitRow','atTrial','atRow','atCase'].includes(a)){
     s.id=x;flip=false;selectedPin=selectedNet='';pinOffset=0
   }
 }
 let delay;
 document.addEventListener('input',e=>{
   if(e.target.id!=='atlas-query')return;
   const it=e.target,cursor=it.selectionStart,value=it.value;clearTimeout(delay);
   delay=setTimeout(()=>{
     if(!it.isConnected)return;
     runUI('atQuery',value);
     const next=$('#atlas-query');if(next){next.focus({preventScroll:true});next.setSelectionRange(cursor,cursor)}
   },155)
 });
 document.addEventListener('keydown',e=>{
   if(e.key==='Enter'&&e.target.id==='atlas-value')e.target.blur()
 });
 function find(add){
   for(const g of geo)add('УГО','atSign',g.id,g.title,g.id+' · '+sourceLine(g));
   for(const c of cards)add('Прибор','atCard',c.id,c.article||c.key,joiner([maker(c),c.title,partLabel(c)]));
   for(const k of sets)add('Комплект','atKit',k.id,k.role,k.parts.map(c=>cardBy(c).article||c).join(' + '));
   if(local)for(const r of book.profiles[profile].items)add(profileName(profile),'atPos',profile+'|'+r.tag,r.tag,joiner([r.role,r.title,r.article]))
 }
 const links=(id,k)=>id==='glyphs'&&mapRole[k]?button('atLink',k,'Родственный знак →','link'):
      id==='parts'?button('go','parts','Карточки · '+cards.length):
      button('go','glyphs','Фонд · '+signs.counts.glyphs);
 function optionSign(k,kind){
   if(kind==='shape')return filters?.picture(k)||'';
   const g=kind==='family'?geo.find(s=>s.family===k&&s.draw?.length&&s.box):null;
   if(!g)return '';
   return '<svg class="cadMark" viewBox="-22 -18 44 36" data-mark="atlas" aria-hidden="true">'+
     glyph(g,0,0,36,28,{color:'currentColor'})+'</svg>'
 }
 return {has,keys,find,action,page,links,status:()=>local?'Локальный фонд':'Библиотека',glyph,optionSign}
})();

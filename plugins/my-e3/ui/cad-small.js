/* Project-sized and compact views share the selector, signs and inspector. */
const cadSmall=(()=>{
 const get=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:'';
 const kind={
   BREAKER:'breaker',CONTACTOR:'contactor',MCB:'breaker',MCCB:'breaker',INSERT:'fuse',FUSE:'fuse',FUSE_HOLDER:'holder',
   RELAY:'coil',RELAY_KIT:'coil',INTERFACE_RELAY:'coil',RELAY_SOCKET:'socketBase',TIMER:'timer',COIL:'coil',
   BASE:'mounting',RETAINER:'clamp',TERMINAL:'terminal',CLAMP:'terminal',BUS_CONNECTOR_SET:'busPart',FERRULE:'sleeve',
   BATTERY_MODULE:'battery',SELECTOR:'selector',TRANSFER:'link',MONITOR:'axis',MOTOR:'motor',LAMP:'lamp',
   SYNCHRONISM_MONITOR:'sync',SYNC:'sync',INSULATION_MONITOR:'imd',IMD:'imd',RESISTOR:'resistive',SUPPLY:'source',
   TRANSFORMER:'transformer',CONVERTER:'converter',PSU:'source',UVR:'minimum',PHASE_MONITOR:'phases',
   DISTRIBUTOR:'split',DISTRIBUTION:'split',TEMP:'axis',AUX_CONTACT:'pole',TRIP:'tap',SOCKET:'socketBase',ALARM:'flags'
 };
 const units={'А':'amp','мА':'amp','В':'volt','В DC':'volt','Вт':'watt','Гц':'frequency','мс':'width','Ом':'resistance'};
 const selectSigns={variant:'diff',row:'table',shot:'wave',endPoint:'high',startPoint:'low',anchor:'crosshair',
    from:'low',to:'high',cursor:'timer',axis:'axis',tradeFilter:'list',band:'axis',profile:'source',stampAt:'timer',stamp:'timer',
    old:'base',new:'diff',left:'base',right:'diff',peer:'diff',histL:'base',histR:'diff',corner:'bounds',atGroup:'stack',atShape:'stack',
    atSecondary:'list',atOp:'bounds',atProperty:'axis',point:'crosshair',dcRow:'table',dcKey:'crosshair',
    example:'inputPair',pairA:'low',pairB:'high',timer:'timer',symFamily:'model',unit:'panel',src:'formula',atProfile:'list'};
 const actionSigns={atDots:'terminal',atClear:'cross',atTurn:'rotate',atFlip:'transferPair',atInspect:'sheet',atOnly:'check',atBack:'prev',atReturnCard:'prev',
    atSolo:'zoom',atDetail:'sheet',atPin:'terminal',atOpen:'right',atReset:'cross',atClearPick:'cross',atItem:'panel',
    func:'formula',req:'sheet',el:'open',jump:'tree',frame:'open',deviceUnit:'panel',dcScheme:'open',rowDiagram:'open',matrix:'table',
    electrical:'amp',electric:'amp',timer:'timer',ui:'volt',events:'wave',startup:'source',transition:'mixed',peakPower:'high',
    peak:'high',order:'order',history:'order',versions:'order',filter:'diff',here:'crosshair',returnLeader:'base',
    backTime:'prev',all:'prev',locate:'crosshair',prev:'prev',next:'next',steady:'open',go:'right',atParts:'panel'};
 const modes={atCompare:{numeric:'axis',groups:'pole'},view:{line:'open',rack:'mounting'},
   symMode:{all:'stack',used:'check'},checkPage:{functions:'formula',gate:'bounds',attempts:'order',delta:'diff'},
   faultMode:{all:'list',changes:'flags',guard:'fail'},powerMode:{switch:'mixed',steady:'one'},
   show:{normal:'one',gap:'width',transfer:'transferPair'},senseView:{grid:'bounds',trace:'wave'},
   senseStart:{'0':'low','1':'high'},tableMode:{matrix:'table',timer:'timer'},
   mode:{normal:'one',gap:'width',stop:'emergency',tie:'inputPair'},compView:{options:'tree',history:'order'}};
 const tabMark={circuit:'open',apparatus:'panel',terminals:'terminal',links:'nets',contacts:'pole',review:'proof',logic:'formula',
   ledger:'sheet',parts:'stack',library:'coil',glyphs:'switch',symbols:'switch',scope:'wave',time:'timer',transfer:'transferPair',
   states:'table',power:'amp',pulse:'wave',trace:'order',search:'tree',overview:'model',comparison:'diff'};
 function resolve(t,k,label){
   if(!k)return t==='outputGroup'?'mixed':get(selectSigns,t)||'stack';
   if(t==='outputGroup'){
     // Frames use the key [output, level]. Only actual zero/one values are accepted.
     let value;try{value=JSON.parse(k)}catch{return 'mixed'}
     return value[1]===1?'one':value[1]===0?'zero':'mixed'
   }
   if(t==='atShape')return 'sample:'+k;
   if(t==='atGroup')return tab==='glyphs'?'atlas:'+k:get(kind,k)||'stack';
   if(t==='atOp')return get({le:'low',lt:'low',ge:'high',gt:'high',eq:'bounds'},k)||'bounds';
   if(t==='atSecondary')return get({ports:'terminal',lookup:'sheet',adapt:'edits',point:'crosshair',pins:'terminal',open:'gap'},k)||'list';
   if(t==='src')return k==='logic'?'formula':'open';
   if(t==='unit'||t==='atProperty')return get(units,k)||get(units,k.split(' · ').pop())||get(selectSigns,t);
   if(t==='axis')return get({coil_ma:'amp',housings:'mounting',contacts:'pole',width:'width'},k)||'axis';
   if(t==='symFamily')return get({'Коммутация':'breaker','Контакты':'open','Управление':'button','Питание':'source',
     'Аппараты':'coil','Соединения':'terminal','Измерение':'volt','Нагрузки':'resistive'},label.split(' · ')[0])||'model';
   return get(selectSigns,t)||'list'
 }
 const labelMap={prev:'Предыдущее событие',next:'Следующее событие'};
 function decorate(b){
   if(b.querySelector('svg')||b.closest('select'))return;
   const act=b.dataset.do||b.dataset.cmd,id=b.dataset.key||b.dataset.value||'';
   const group=get(modes,act),key=act==='go'?get(tabMark,id)||'right':get(group,id)||
     (act==='atMove'||act==='step'?id==='-1'?'prev':'next':get(actionSigns,act));
   if(!key)return;
   const markup=cadMarks.icon(key);if(!markup)return;
   const caption=b.textContent.trim();
   const hint=get(labelMap,act)||b.title||(act==='atMove'?(id==='-1'?'Предыдущая страница':'Следующая страница'):
     caption.replace(/^[←●○]\s*|\s*→$/g,''));
   if(!hint)return;
   b.title=hint;b.setAttribute('aria-label',hint);
   if(group||act==='atDots'||b.classList.contains('active'))b.setAttribute('aria-pressed',String(b.classList.contains('active')));
   // Keep comparisons, disambiguating labels and object names in the action row.
   const named=group||b.closest('#details')||['req','func','atReturnCard','atCompare','atOnly','returnLeader','here','backTime','filter','order'].includes(act)||
      (act==='go'&&/\d/.test(caption));
   b.classList.add(named?'cadNamed':'cadTool');
   if(!named)b.innerHTML=markup;
   else b.insertAdjacentHTML('afterbegin',markup)
 }
 function apply(root){
   for(const el of root.querySelectorAll('select')){
     const t=el.dataset.set||el.dataset.control;
     cadPicker(el,(code,label)=>resolve(t,code,label),(k,code)=>
       k.startsWith('sample:')?Atlas.optionSign?.(code,'shape'):k.startsWith('atlas:')?Atlas.optionSign?.(code,'family'):cadMarks.icon(k))
   }
   for(const b of root.querySelectorAll('.c-tools button, .c-detail button'))decorate(b);
   for(const b of root.querySelectorAll('.c-props button')){
     if(!b.querySelector('svg')){
       const k=get({'Свойства':'list','Выводы':'terminal','Данные':'sheet','События':'wave','Контакты':'pole',
         'УГО':'open','Основания':'sheet','Проверки':'trial','Формула':'formula','История':'order'},b.textContent.trim());
       if(k)b.insertAdjacentHTML('afterbegin',cadMarks.icon(k))
     }
   }
   if(root.id==='details')cadSheets.style(root)
 }
 function restore(root,focused){
   if(!focused||focused.isConnected||document.activeElement!==document.body)return;
   const key=focused.dataset.set||focused.dataset.control;
   if(key)Array.from(root.querySelectorAll('select')).find(n=>(n.dataset.set||n.dataset.control)===key)?.focus({preventScroll:true})
 }
 return {apply,restore}
})();

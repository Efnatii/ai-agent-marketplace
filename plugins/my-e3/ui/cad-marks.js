/* One symbol dictionary for section tabs, native pickers, worksheets and inspectors.
   Navigation marks describe an operation. Only project roles can identify equipment. */
const cadMarks=(()=>{
 const safe=typeof esc==='function'?esc:H;
 const paths={
   table:'M-15 -11H15V11H-15ZM-15 -4H15M-15 4H15M-5 -11V11M5 -11V11',
   stack:'M-16 -5L0 -13L16 -5L0 3ZM-16 2L0 10L16 2M-16 8L0 16L16 8',
   list:'M-14 -9H-10M-14 0H-10M-14 9H-10M-4 -9H15M-4 0H15M-4 9H15',
   panel:'M-12 13V-13H12V13ZM-12 -5H12M-12 4H12M-7 0H-3M-7 8H-3M-7 -9H-3',
   sheet:'M-10 -14H4L11 -7V14H-10ZM4 -14V-7H11M-5 -2H6M-5 4H6M-5 10H3',
   trial:'M-15 12V-12H-10M-9 9L-4 14L7 1M-10 1V-6H-2V-12H9V-5H15',
   check:'M-13 0L-4 10L14 -10',fail:'M-10 -10L10 10M10 -10L-10 10',
   gap:'M-15 -10H-11V10H-15M15 -10H11V10H15M-5 -4A5 5 0 1 1 1 1L0 5M0 10V11',
   fresh:'M-14 0A14 14 0 1 0 14 0A14 14 0 1 0 -14 0M0 -8V1L7 6',
   prev:'M6 -11L-6 0L6 11',next:'M-6 -11L6 0L-6 11',right:'M-16 0H14M6 -8L14 0L6 8',
   base:'M-10 14V-13L-2 -10L10 -13V2L-2 5L-10 2',cross:'M-10 -10L10 10M-10 10L10 -10',
   zoom:'M4 -3A9 9 0 1 0 -14 -3A9 9 0 1 0 4 -3M2 4L13 14M-10 -3H0M-5 -8V2',
   model:'M-16 -12H-5V-3H-16ZM-16 3H-5V12H-16ZM5 -5H16V5H5ZM-5 -7H0V7H-5M0 0H5',
   diff:'M-14 -14V14M-14 -8H-4L3 -13H14M-14 0H14M-14 8H-4L3 13H14',
   tree:'M-16 -4H-8V4H-16ZM7 -13H16V-5H7ZM7 5H16V13H7ZM-8 0H0M0 -9H7M0 -9V9H7',
   pivot:'M-16 -10H-3V-5H-16ZM3 5H16V10H3ZM-13 9H-4L4 -9H13',
   add:'M-11 0H11M0 -11V11',low:'M-16 9H16M0 -12V4M-7 -3L0 4L7 -3',
   high:'M-16 -9H16M0 12V-4M-7 3L0 -4L7 3',
   width:'M-15 -11V11M15 -11V11M-14 0H14M-7 -6L-14 0L-7 6M7 6L14 0L7 -6',
   bounds:'M-16 -10V10M16 -10V10M-16 0H16M-8 -6H5V6H-8Z',
   order:'M-15 -2H-10V-10H2V-2H15M-15 10H-1V2H10V10H15',
   mixed:'M-15 7H0V-7H15M-15 -7H-8M8 7H15',zero:'M-15 7H15',one:'M-15 -7H15',
   level0:'M-15 -15H15V15H-15ZM0 -9C-8 -9 -8 9 0 9S8 -9 0 -9Z',
   level1:'M-15 -15H15V15H-15ZM-5 -4L1 -9V9M-5 9H7',
   wave:'M-16 -2H-9V-11H5V-2H16M-16 11H1V2H13V11H16M-4 -14V14',
   axis:'M-14 -13V12H15M-10 7L-4 -4L3 1L11 -11M6 -11H11V-6',
   timer:'M-12 2A12 12 0 1 0 12 2A12 12 0 1 0 -12 2M-4 -14H4M0 -14V-10M0 -4V2L6 5',
   bus:'M-16 -9H16M-16 -5H16M-10 -5V10M0 -5V10M10 -5V10',
   rail:'M-16 0H-4M4 0H16M-4 0A4 4 0 1 0 4 0A4 4 0 1 0 -4 0M0 4V14',
   nets:'M-16 -10H16M-16 10H16M-10 -10V2L-7 6M-3 -10V6M5 -6V10M12 -6V10',
   link:'M-16 -6H13M7 -12L13 -6L7 0M16 6H-13M-7 0L-13 6L-7 12',
   in:'M-16 0H8M1 -7L8 0L1 7M14 -12V12',
   tap:'M-17 -6H16M9 -12L16 -6L9 0M-3 -6V13M-9 7L-3 13L3 7',
   through:'M-17 0H17M11 -6L17 0L11 6M-7 -12V-4M-7 4V12M7 -12V-4M7 4V12',
   pole:'M-16 -8H-8L5 -14M8 -8H16M-16 8H-8L5 2M8 8H16M-1 -11V-7M-1 -3V1M-1 5V8',
   split:'M-17 0H-7V-9H15M-7 0V9H15M9 -15L15 -9L9 -3M9 3L15 9L9 15',
   formula:'M-13 11H-6Q-2 11 0 0T7 -11H12M-9 -2H8M7 5L14 12M14 5L7 12',
   flags:'M-12 12V-13H10L4 -5L10 3H-12',
   ext:'M6 -11H14V11H6M-16 0H9M1 -7L9 0L1 7M-6 -12V-7M-6 7V12',
   phases:'M-16 -10H16M-16 0H16M-16 10H16M-12 -14L-16 -10L-12 -6M-12 -4L-16 0L-12 4M-12 6L-16 10L-12 14',
   mounting:'M-17 -7H17M-17 7H17M-12 -12H-3V12H-12ZM3 -12H12V12H3Z',
   proof:'M-12 -11H12V11H-12ZM-7 0L-2 5L7 -6',missingPath:'M-16 0H-9L-5 -4M5 4L9 0H16M-3 9L3 -9',
   terminal:'M-16 0H-8M-8 -9H8V9H-8ZM8 0H16M-8 0H8M0 -9V9',
   edits:'M-11 13L-8 4L8 -12L14 -6L-2 10ZM-8 4L-2 10M4 -8L10 -2M4 13H15',
   inputPair:'M-17 -7H1V0H16M-17 7H1V0M9 -6L16 0L9 6',
   source:'M-12 -11V11M-6 -5V5M-18 0H-12M-6 0H17M10 -7L17 0L10 7',
   earthFault:'M0 -14V3M-12 3H12M-8 8H8M-4 13H4M-14 -4H-8L-5 -10',
   crosshair:'M-16 0H16M0 -14V14M-10 0A10 10 0 1 0 10 0A10 10 0 1 0 -10 0',
   socketBase:'M-16 -12H16V12H-16ZM-10 -6H-8M-1 -6H1M8 -6H10M-10 6H-8M-1 6H1M8 6H10',
   clamp:'M-14 10V-10H14V10M-18 10H-10M10 10H18M-7 10V-3H7V10Z',
   holder:'M-16 -10V10H16V-10M-9 -6H-12V5H-9M9 -6H12V5H9',
   couple:'M-15 -9H-5V9H-15ZM5 -9H15V9H5ZM-5 0H5',
   busPart:'M-16 -8H6V-3H-16ZM-6 3H16V8H-6ZM-2 -3V3M2 -3V3',
   sleeve:'M-17 -9H-8L-3 -5H16V5H-3L-8 9H-17ZM-3 -5V5M-8 -9V9',
   cover:'M-15 -12H15V12H-15ZM-10 -7H10V7H-10Z',
   isolatedInput:'M-18 0H-12V-12H12V12H-12V0M12 0H18M-2 -10V10M2 -10V10M-10 4L-5 -4M5 4V-4H10',
   annunciator:'M-18 -12H18V12H-18ZM-6 -12V12M6 -12V12M-18 0H18M-15 -6H-9M9 6H15',
   rotate:'M14 2A14 14 0 1 0 -2 14M6 -2L14 3L18 -6',
   note:'M-12 -11H12V6H-3L-9 12V6H-12ZM-6 -5H6M-6 0H2'
 };
 const meterTitles={amp:'A',volt:'V',watt:'W',frequency:'Hz',resistance:'Ω'};
 const signs={
  control:'open',power:'breaker',flow:'model',progress:'trial',logic:'formula',parts:'panel',inputs:'link',
  'parts:bodies':'panel','parts:terminals':'transferPair','parts:stock':'stack','parts:symbols':'switch','parts:resources':'list','parts:power':'coil','parts:range':'switch','parts:matched':'relay','parts:loads':'amp','parts:stockroom':'bounds',
  state:'table',trace:'wave',schedule:'width',clock:'timer',memory:'memory',joins:'inputPair',ownership:'interlock',
  current:'amp',availability:'source',inrush:'limitInrush',operation:'axis',protect:'breaker',physical:'minimum',pickup:'feedback',
  battery:'storedPower',study:'diff',branch:'tree',decision:'pivot',balance:'phases',
  catalogue:'proof','catalogue:matrix':'proof','catalogue:basis':'sheet','catalogue:tests':'trial',sources:'stack',findings:'flags',journal:'edits',alarms:'alarm'
 };
 const routes={
  control:{ALL:'open',BUS:'bus',NETS:'nets',SET:'trigger',RESET:'reset',TRIGGER:'pulse',ENABLE:'signal'},
  power:{main:'bus',part:'split',all:'table'},logic:{all:'formula',signals:'in',cross:'model',cells:'memory',proof:'proof'},
  parts:{range:'switch',matched:'relay',loads:'amp',stockroom:'bounds'},
  progress:{release:'trial',chainDelta:'diff',priority:'model',all:'trial',modules:'model',gaps:'gap',support:'rail',response:'feedback',terms:'and',storage:'memory',pairs:'order'},
  state:{matrix:'table',timeline:'wave'},trace:{protocol:'feedback',bench:'wave',local:'pulse'},
  clock:{matrix:'bounds',each:'width',catalog:'timer',pulse:'pulse'},
  current:{overlap:'table',control:'amp',families:'stack',relief:'low',exchange:'feedback',warnings:'alarm',admission:'low',outlets:'terminal',matrix:'table',charge:'dc',limits:'watt'},
  decision:{logic:'formula',allocation:'relay',phases:'phases',options:'storedPower'},
  battery:{reserve:'charge',energy:'storedPower',cycles:'reset',blackout:'missingPath',agm:'storedPower',charge:'dc',logic:'and'},
  physical:{duties:'breaker',curves:'axis',residual:'rcd_sensor',pe:'protective',feeders:'bus',ac:'volt'},
  inputs:{points:'analog',terminals:'inputPair',channels:'through',returns:'feedback',all:'link',through:'through',tap:'tap',in:'in',out:'out',outside:'ext',unknown:'gap',flags:'flags',withdrawal:'missingPath',rest:'list'},
  sources:{registry:'sheet',risks:'proof',tasks:'list',evidence:'trial',parents:'tree'},
  alarms:{outages:'volt',issues:'flags',danger:'alarm',audit:'list'},balance:{phase:'pole',paths:'bus',loads:'watt',options:'phases'},
  catalogue:{matrix:'proof',routes:'list',roles:'proof',comparisons:'diff',sourcePorts:'link',experiments:'trial',criteria:'sheet',basis:'sheet',scope:'diff',tests:'trial',other:'list'},
  journal:{objectives:'trial',effort:'wave',decisions:'edits',reviews:'note',paths:'tree',grounds:'proof',fields:'diff',receipts:'trial',modules:'model'},branch:{plot:'tree',list:'list',constraints:'bounds',equipment:'relay',admission:'storedPower',policies:'interlock'},
  schedule:{strokes:'motor',missed:'alarm',ownership:'interlock',deviations:'alarm',restore:'reset',replies:'feedback',decisions:'trial',diagram:'wave',bounds:'bounds',order:'order',fit:'width',devices:'onDelay',starts:'trigger',candidates:'timer',ports:'reset',guards:'low',pulses:'pulse',matrix:'table',windows:'width'},
  operation:{base:'base',all:'diff'},joins:{all:'link',routes:'through',effects:'through',crossing:'inputPair',internal:'input',transfer:'order',contrast:'diff',feedback:'feedback',followup:'trial',gaps:'gap',paired:'check',coupled:'order',candidate:'trial',history:'memory'},
  ownership:{groupDelta:'diff',held:'diff',deferred:'gap',losses:'flags',unassigned:'open',paired:'interlock',feed:'amp',unbound:'missingPath',common:'inputPair',loss:'missingPath',inputs:'open',cascade:'relay',mount:'mounting',controls:'button',components:'stack'},
  memory:{overview:'memory',path:'wave',lifecycle:'memory',motion:'wave'},protect:{ladder:'pole',coordination:'interlock',thermal:'limitInrush',meters:'current_sensor',bonds:'protective',voltages:'analog',order:'alarm',bands:'axis',limits:'amp',ct:'current_sensor',inlets:'interlock',cuts:'open',pe:'protective',secondary:'isolation'},
  pickup:{wiring:'monitor',values:'analog',motion:'feedback'},availability:{levels:'dc',survival:'missingPath',pairs:'table',lost:'missingPath',feeds:'source'},
  inrush:{summary:'limitInrush',peaks:'wave',members:'coil',cases:'wave'},
  study:{comparison:'diff',principles:'pivot',retention:'memory',physical:'relay',checks:'trial',range:'bounds',table:'table',skipped:'gap'},
  findings:{all:'list',failed:'fail',points:'crosshair',fixed:'base',retry:'pivot',missing:'gap'}
 };
 const zones={results:'trial',functions:'formula',links:'model',contacts:'open',apparatus:'breaker',bodies:'panel',coils:'coil',pickups:'in',paths:'bus',feeds:'source',timing:'timer',operating:'wave',limits:'bounds'};
 const own=(d,k)=>d&&Object.hasOwn(d,k)?d[k]:null;
 function key(route,mode){
   const id=route.split(':')[0];return own(own(routes,id),mode)||own(signs,route)||own(signs,id)||'table'
 }
 const cache=new Map();
 function art(k){
   if(!k)return '';
   if(cache.has(k))return cache.get(k);
   const stroke=d=>'<path fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" d="'+d+'"/>';
   let body=own(paths,k)?stroke(paths[k]):'';
   if(own(meterTitles,k))body=stroke('M-18 0H-14M14 0H18M-14 0A14 14 0 1 0 14 0A14 14 0 1 0 -14 0')+
    '<text x="0" y="6" fill="currentColor" font-family="Segoe UI, sans-serif" text-anchor="middle" font-size="'+(k==='frequency'?16:19)+'">'+meterTitles[k]+'</text>';
   if(!body&&typeof schemaInk!=='undefined'&&typeof syms!=='undefined'&&syms)body=schemaInk.figure(k,0,0,1,'currentColor');
   if(!body&&typeof UGO!=='undefined'){
     const symbol=own({open:'no',closed:'nc',transferPair:'co',relay:'coil',isolation:'transformer',
       onDelay:'timer',button:'push_no',switch:'switch_no',minimum:'kv',protective:'earth'},k)||k;
     if(Object.hasOwn(UGO.meta,symbol))body=UGO.make(symbol,0,0,1.82,'currentColor',{w:2.05})
   }
   if(body)cache.set(k,body);
   return body
 }
 function icon(k,title='',extra=''){
   const g=art(k);
   if(!g)return '';
   return '<svg class="cadMark '+extra+'" viewBox="-22 -18 44 36" width="25" height="21" aria-hidden="true" focusable="false" data-mark="'+safe(k)+'">'+(title?'<title>'+safe(title)+'</title>':'')+g+'</svg>'
 }
 const defaults={seq:'wave',op:'relay',signal:'signal',memPath:'memory',boardPlane:'bus',boardRoute:'split',timeClass:'width',timeSignal:'timer',level:'mixed',duty:'split',start:'wave',ev:'trial',focusModule:'model',chainKind:'rail',probeCase:'feedback',embeddedSignal:'and',bodySource:'panel',netService:'split',netClass:'stack',hideView:'tap',linkedSigns:'switch',sample:'wave',boundsFilter:'bounds',candidateSignal:'timer',timerFilter:'timer',memShot:'wave',joinPick:'inputPair',mount:'mounting',family:'phases',supplyProfile:'source',rail:'bus',studyFilter:'diff',stageFilter:'tree',busKey:'bus',target:'tree',tree:'formula',limb:'split',center:'model'};
 const windows={all:'table',edges:'mixed',edge:'mixed',tight:'width',review:'flags',intermediate:'bounds',stable:'one',single:'crosshair'};
 const byKind={
   level:{0:'zero',1:'one','*':'mixed'},linkedSigns:{all:'stack',yes:'switch',pins:'terminal',peer:'diff',catalog:'sheet',groups:'pole',review:'flags',role:'model',no:'gap'},
   chainKind:{all:'rail',target:'motor',open:'gap',up:'missingPath',risk:'flags',effect:'feedback'},
   studyFilter:{all:'table',relevant:'crosshair',delta:'diff',negative:'fail',unknown:'gap'},
   timeClass:windows,boundsFilter:windows,bodySource:{network:'breaker',bodies:'coil'},hideView:{grid:'table',list:'inputPair'},
   stageFilter:{'*':'tree',formula:'formula',conductors:'open',time:'timer',hardware:'mounting',power:'breaker',topology:'model',phase:'phases',supply:'source'},
   supplyProfile:{normal:'source',only_A:'in',only_B:'in',dark:'missingPath',stored:'charge',battery:'storedPower',return_off:'open',
    backed:'dcBackup',start_locked:'interlock',start_key:'selector'},
   mount:{current:'panel'},family:{'*':'stack'}
 };
 // These marks describe what a test operates on. A successful trip test
 // can explicitly require a fault, so its symbol is not a pass indicator.
 const testObject={transfer:'transferPair',sync:'phaseCheck',fast_stuck:'contactor',
   cb_stuck:'breaker',both_stuck:'interlock',lost_watch:'timer',neutral:'nets',
   stop:'button',fire:'alarm',drive_loss:'motor',feedback:'feedback',measure_open:'monitor',
   measure_back:'monitor',sync_path:'phaseCheck',epo:'release',cold:'source',start:'button',
   off:'open',auto:'transferPair',blackout:'missingPath',blackout_stop:'button',
   blackout_cap:'charge',blackout_ups:'dcBackup'};
 function choice(type,value){
   if(type==='glyphFamily')return value==='*'?'stack':'atlas:'+value;
   if(type==='linkedSigns'&&['accessory','layout'].includes(value))return value==='layout'?'terminal':'mounting';
   if(type==='trackWindow')return value==='all'?'stack':'wave';
   if(type==='workMode')return key(routeOwner(tab,value),value);
   if(type==='zone')return own(zones,value);
   const known=own(own(byKind,type),value);if(known)return known;
   if(value==='*')return 'stack';
   if(type==='limb')return own(byKind.stageFilter,D.search_tree?.find(t=>t.id===value)?.stage)||'tree';
   if(type==='focusModule'){
     const unit=M.modules?.find(row=>row.id===value);
     const types=[...new Set((unit?.duties||[]).map(d=>schemaInk.duty(d.id)))];
     return types.length===1&&types[0]?types[0]:unit?.duties?.length?'nets':'model'
   }
   if(type==='busKey'){
     let id;try{[id]=JSON.parse(value)}catch{return 'bus'}
     return own(D.supply_map,id)?.domain?schemaInk.domain(D.supply_map[id].domain):'bus'
   }
   if(type==='boardPlane')return schemaInk.duty(value)||'bus';
   if(type==='target'&&own(DUTY,value))return schemaInk.duty(value)||'model';
   if(type==='ev'||type==='memShot'){
     const item=own(events,type==='ev'?value:value.split('~').slice(1).join('~'));
      if(item?.passed===false)return 'flags';
      if(own(testObject,item?.kind))return testObject[item.kind];
      const marks=new Set((item?.checked||[]).map(id=>schemaInk.signal(id)));
      if(marks.size===1)return [...marks][0]||'trial';
      return item?.checkpoints?'wave':'trial'
   }
    if(type==='probeCase'){
      const r=D.interventions?.[Number(value)];
      return r?.response?.valid===false?'flags':r?.input&&own(names,r.input)?schemaInk.signal(r.input):'feedback'
    }
   if(type==='pickTrial'||type.startsWith('col-'))return 'diff';
   if(type==='netClass'&&Object.hasOwn(defaults,type)&&value&&art(value))return value;
   if(['signal','op','tree','timeSignal','embeddedSignal','candidateSignal','timerFilter','joinPick','target','center','memPath'].includes(type)&&own(names,value))return schemaInk.signal(value);
   if(['duty','boardRoute','netService'].includes(type)&&own(DUTY,value))return schemaInk.duty(value)||'split';
   if(['rail','busKey'].includes(type)&&own(D.supply_map,value))return schemaInk.domain(D.supply_map[value]?.domain);
   return own(defaults,type)||'list'
 }
 return {key,icon,choice,art}
})();

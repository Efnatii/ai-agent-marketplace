const cadControls=(()=>{
 const {icon,key,choice}=cadMarks;
 function matrixPicker(menu,levels,rows){
   if(!rows.length)return;
   const status=value=>levels[Number(value)];
   const resolve=v=>status(v)==null?'gap':rows.length===1?'level'+status(v):'active:'+status(v);
   const describe=v=>rows.length===1?rows[0]+' = '+(status(v)??'?'):
     status(v)==null?'Не все уровни известны':'Активны '+status(v)+' из '+rows.length+' видимых сигналов';
   const paint=(k,v)=>{
     if(!k.startsWith('active:'))return icon(k);
     const n=32*status(v)/rows.length;
     return '<svg class="cadMark" data-mark="'+k+'" aria-hidden="true" viewBox="-22 -18 44 36">'+
       '<rect x="-19" y="-10" width="38" height="20" stroke-width="2" stroke="currentColor" fill="none"/>'+
       '<rect x="-16" y="-7" width="'+n+'" height="14" fill="currentColor"/></svg>'
   };
   cadPicker(menu,resolve,paint,describe)
 }
 function picker(menu){
   if(!menu)return;
   const mode=menu.dataset.select||menu.dataset.compare||menu.id;
   if(mode==='stockShape')return cadPicker(menu,k=>k,k=>stockShapes.picture(k));
   if(mode==='seq'){
     const signal=viewSignal(),i=D.frame_signals?.indexOf(signal)??-1;
     if(i>=0&&D.frames?.length){
       const levels=new Map(D.frames.map(f=>[String(f.seq),outputValue(f,i)]));
       if(tab==='control'&&circuit?.[signal]){
         const frame=cadObservation.point(circuit[signal]);
         levels.set('here',outputValue(frame,i));
         for(const f of cadObservation.source().runs.get(frame.scenario)||[])if(f.pos!=null)levels.set('r'+f.pos,outputValue(f,i))
       }
       return cadPicker(menu,code=>levels.get(code)==null?'gap':'level'+levels.get(code),
         k=>icon(k),code=>signal+' = '+(levels.get(code)??'?'))
     }
   }
   cadPicker(menu,code=>choice(mode,code),(k,code)=>k?.startsWith('atlas:')?cadLibrary.familyMark(code):icon(k))
 }
 const actions={stockBack:'prev',prev:'prev',next:'next',close:'cross',buildInfo:'sheet',plot:'wave',event:'trial',states:'table',
    quickCase:'trial',inspectTrigger:'trigger',centerFn:'model',searchFn:'tree',gotoTree:'formula',cadLine:'open',
    property:'proof',obligation:'flags',device:'panel',gotoPath:'rail',permitPath:'rail',duty:'bus',external:'ext',body:'coil',witness:'monitor',
    showFn:'trial',function:'formula',railTrace:'bus',lossPair:'missingPath',joinFn:'inputPair',studyOpen:'right',
    feedRow:'source',feedMatrix:'table',boardBack:'bus',powerParts:'panel',powerPath:'split',memPath:'memory',
    scenarioPeak:'axis',cadSample:'wave',cadInterval:'width',boundDetail:'bounds',compareInputs:'diff',
    fitDevices:'stack',jump:'right',source:'sheet',basis:'proof',named:'trial',route:'split',atProbe:'feedback',
    atTime:'timer',portEvent:'trigger',studyTest:'trial',studyDetail:'diff',railWide:'nets',adjacent:'pole',
    lossDetail:'missingPath',compareFunction:'diff',filterModule:'model',cutDetail:'open',contact:'transferPair',
    openPoint:'crosshair',openRisk:'flags',scopeSpan:'zoom',switch:'switch',triggerInfo:'trigger',timerInfo:'timer',controls:'button',
    cadCircuit:'open',decision:'pivot',openCriterion:'proof',showCandidate:'timer',busCycle:'bus',memReturn:'wave'};
 const labels={prev:'Предыдущая страница',next:'Следующая страница',close:'Закрыть'};
 const markFor=(act,v)=>act==='jump'?key(...String(v||'').split('|')):Object.hasOwn(actions,act)?actions[act]:'';
 function buttons(root){
   for(const b of root.querySelectorAll('button[data-a]:not(.cadAction,.resultCell,.cadLink,.cadOnly,.cmpTool)')){
     const {a:act,k}=b.dataset;
     if(b.children.length||!Object.hasOwn(actions,act))continue;
     const caption=b.textContent.trim(),title=labels[act]||b.title||caption;
     if(!title)continue;
     const step=act==='plot'&&['Мин','Макс'].includes(caption);
     const id=step?(caption==='Мин'?'low':'high'):act==='scopeSpan'&&k==='full'?'wave':markFor(act,k);
     const pic=icon(id);if(!pic)continue;
     const name=step?(caption==='Мин'?'Самый короткий интервал':'Самый длинный интервал')+' · '+k:title;
     if(!b.getAttribute('aria-label'))b.setAttribute('aria-label',name);
     b.title=name;
     if(labels[act]||step||(b.closest('#bar')&&!b.classList.contains('chip')&&!b.closest('.cmpSheet,.gradeBar,td')&&
       !['basis','source','function','named','openCriterion'].includes(act)&&!b.closest('#origin'))){
       b.classList.add('cadOnly');b.innerHTML=pic;
     }else{
       // Keep identifiers, values and distinctions between adjacent destinations.
       b.classList.add('cadLink');
       if(!b.closest('.namedMark')&&(!b.closest('td')||!b.classList.contains('chip')||['function','showFn'].includes(act))){
         const type=act==='function'||act==='showFn'?schemaInk.signal(k):id;
         b.insertAdjacentHTML('afterbegin',icon(type)||pic)
       }
     }
   }
 }
 function finish(root){
   for(const s of root.querySelectorAll('select'))picker(s);
   buttons(root);cadSheets.style(root)
 }
 function page(){
   picker($('pickTrial'));finish($('bar'));finish($('work'));
   const p=$('detail');if(p&&!p.hidden)finish(p)
 }
 return {finish,page,picker,markFor,matrixPicker}
})();

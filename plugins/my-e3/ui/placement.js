/* Front views of the actual planes in the compiler's installation stage.
   This module changes the camera and filters only. No placement is editable. */
const spaceBoard=(()=>{
 const views=()=>[['elevations','Поверхности'],['ductMap','Короба'],['apparatus','Аппараты'],
                  ['routing','Маршруты'],['spans','Переходы на двери'],['compare','Ряды и зазоры'],
                  ['widths','Ширина автоматов'],['seats','Места автоматов']];
 const types={existing:'Исходные рейки',reuse:'Со штатными коробами',expanded:'Новые рейки и короба'};
 const gaps={no_position:'Нет места подключения',boundary:'Граница модели',disconnected:'Раздельные короба',
    single_pin:'Один конец',separation:'Проверить разделение',domain:'Не задан род тока',over:'Не хватает сечения'};
 const reasons=r=>uniq([...(r.gaps||[]),...(r.limits||[])]).map(x=>gaps[x]||x).join(' · ')||'—';
 const state=()=>{
   const study=D.installation,all=study.spatial_variants,g=study.geometry;
   const v=all.find(s=>s.summary.variant===opts.spPlan)||all.at(-1);
   const faces=dict(g.faces),fill=dict(v.routing.fill),ducts=dict([...g.obstacles.filter(x=>x.kind==='duct'),...v.added]);
   const face=Object.hasOwn(faces,opts.spPlane)?opts.spPlane:'';
   const candidates=dict(v.harness?.routes||[],'net');
   const extra=sel.placement==='ductMap'&&opts.spRoute==='path'&&Object.keys(candidates).length>0;
   if(extra)Object.assign(ducts,dict(v.joints?.connections||[]));
   const links=v.routing.links,visible=extra?candidates:links;
   const link=Object.hasOwn(visible,opts.spNet)?visible[opts.spNet]:null;
   const chain=new Set(link?[...link.ends,...link.segments.flat()]:[]);
   return {all,g,v,faces,fill,ducts,face,links,chain,link,extra,visible}
 };
 const dims=r=>r.map(x=>num(x,1)).join(' × ');
 const label=f=>f?.title||f?.id||'—';
 const area=f=>[f.rect[2]-f.rect[0],f.rect[3]-f.rect[1]];
 function ortho(f,box){
   const u=f.axis.endsWith('x')?2:0,reverse=['+x','-z'].includes(f.axis);
   const [l,,r,hi]=f.rect;
   return [reverse?r-box[u+3]:box[u]-l,hi-box[4],box[u+3]-box[u],box[4]-box[1]]
 }
 function art(cls,box,t,k,name){
   const [x,y,w,h]=box;
   if(!(w>0&&h>0))return '';
   return '<rect class="'+cls+'" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"'+(t?a('sp:'+t,k):'')+'><title>'+esc(name)+'</title></rect>'
 }
 function text(x,y,size,s,cls=''){
    return '<text x="'+x+'" y="'+y+'" class="'+cls+'" style="font-size:'+size+'px">'+esc(s)+'</text>'
 }
 const hue=d=>/^DC/.test(d)?'dc':/^AC/.test(d)?'ac':'na';
 function drawing(s,k){
   const {v,g,fill,face,link,chain}=s,diagram=k==='ductMap';
   const planes=g.faces.filter(f=>!face||f.id===face),maxH=Math.max(...planes.map(f=>area(f)[1])),many=planes.length>1;
   const pad=many?92:36;
   const sorted=[...planes].sort((l,r)=>area(r)[1]-area(l)[1]);
   const columns=[];
   for(const f of sorted){
     const [w,h]=area(f);
     // Only stack compatible planes. Each retains its own origin and scale.
     const best=columns.find(c=>Math.abs(c.w-w)<.5&&c.h+h+pad*1.8<=maxH+pad*1.8&&c.axis===f.axis&&c.plane===f.plane);
     if(best){best.faces.push(f);best.h+=h+pad*1.8}
     else columns.push({w,h,axis:f.axis,plane:f.plane,faces:[f]});
   }
   let x=pad*.6,yMax=0,body='',index=0;
   for(const c of columns){
     let y=0;
     for(const f of c.faces){
       const [w,h]=area(f),z=Math.min(many?51:32,w/9),faceId=f.id;
       const pieces=v.placements.filter(m=>m.face===faceId);
       const dimsText=dims([w,h]);
       const title=label(f),fKey='plane'+index++,short=many?(title.length>w/(z*.49)?f.id:title):title;
       const height=2.7*z;
       body+='<g transform="translate('+x+' '+(y+height)+')" class="spFace">'+
         '<g '+a('sp:plane',faceId)+'role="button" tabindex="0" aria-label="'+esc(title)+'"><title>'+esc(title)+' · '+dimsText+' мм</title>'+
         text(0,-1.45*z,z,short,'spName')+text(0,-.45*z,.72*z,pieces.length+' шт. · '+dimsText,'spSize')+'</g>'+
         '<clipPath id="'+fKey+'"><rect width="'+w+'" height="'+h+'"/></clipPath>'+
         art('spFaceBox',[0,0,w,h],'plane',faceId,title)+'<g clip-path="url(#'+fKey+')">';
       if(!diagram&&opts.spLayer!=='bare'){
         const removed=new Set(v.recut);
         for(const o of g.obstacles){
           if(o.face!==faceId||o.kind==='duct')continue;
           const legacy=v.summary.displaced&&o.kind==='legacy';
           const changed=legacy||removed.has(o.id);
           if(changed&&opts.spLayer!=='source')continue;
           body+=art(changed?'spMove':opts.spLayer==='source'?'spFixed':'spGround',ortho(f,o.box),'obstacle',o.id,o.title+' · '+o.id)
         }
       }
       if(!diagram){
         for(const row of v.rows.filter(r=>r.face===faceId&&r.count)){
           const r=row.rail_extent||[row.start,row.stop],x0=r[0]-f.rect[0],x1=f.rect[2]-r[1];
           body+=art('spRail',[['+x','-z'].includes(f.axis)?x1:x0,f.rect[3]-row.center-17.5,r[1]-r[0],35],
              'row',row.id,row.id+' · '+num(row.used,1)+' / '+num(row.length,1)+' мм');
         }
       }
       for(const b of Object.values(s.ducts).filter(t=>t.face===faceId)){
          const r=fill[b.id],box=ortho(f,b.box);
          const condition=r?.over?'over':r?.mixed?'mixed':r?.count?'used':'empty';
          let cc='spDuct '+(b.kind==='duct'&&v.added.some(u=>u.id===b.id)?'spAdded ':'');
          if(diagram){
            cc+=link?(chain.has(b.id)?'trace':'dim'):condition;
          }
          body+=art(cc,box,'duct',b.id,[b.title,r?.count!=null?r.count+' жил':'',r?.ratio!=null?num(100*r.ratio,1)+'%':''].filter(Boolean).join(' · '));
          if(diagram&&!s.extra&&!many&&box[2]>90&&box[3]>16&&r&&(!link||chain.has(b.id)))
            body+=text(box[0]+5,box[1]+box[3]/2+5,14,r.count+' · '+num(r.ratio*100,1)+'%','spFill')
       }
       for(const m of pieces){
          const b=ortho(f,m.box),hit=match([m.id,m.article,m.driver,m.row,m.socket,m.domain]);
          const cls=diagram?'spGhost':!hit?'spFade':query?'spHit':opts.spLayer==='source'?'spFade':'spBody '+hue(m.domain);
          body+=art(cls,b,diagram?'':'unit',m.id,m.id+' · '+m.article+' · '+m.domain+' · '+m.driver);
       }
       if(diagram&&s.extra&&link){
          const seen=new Set();
          for(const p of (link.accessories||[]).filter(r=>r.face===faceId)){
             const fpt=D.installation.access.devices.find(r=>r.device===p.device)?.footprint;
             if(!fpt)continue;
             if(!seen.has(p.rectangle)){
                const b=ortho(f,[fpt.extent[0],fpt.level[0],0,fpt.extent[1],fpt.level[1],0]);
                body+=art('spCandidateBox',b,'device',p.device,p.position+' · '+p.device);
                body+='<text class="spTag" x="'+(b[0]+b[2]/2)+'" y="'+(b[1]+b[3]/2)+'" style="font-size:'+Math.min(b[2]/4,18)+'px">'+esc(p.position)+'</text>';
                seen.add(p.rectangle)
             }
             const x=f.axis==='-z'?f.rect[2]-p.x:p.x-f.rect[0];
             body+='<path class="spApproach" d="M'+x+' '+(f.rect[3]-p.y)+'V'+(f.rect[3]-p.end)+'"><title>'+
                   esc(p.position+' · '+p.owner+' · '+p.pin+' · '+num(p.gap_mm,1)+' мм')+'</title></path>'
          }
          for(const key of link.flex||[]){
             const bundle=v.harness?.anchors?.find(b=>b.id===key&&b.domain===link.domain);
             if(!bundle)continue;
             const point=bundle.face===faceId?bundle.start:bundle.to===faceId?bundle.end:null;
             if(!point)continue;
             const u=f.axis.endsWith('x')?2:0;
             const x=['+x','-z'].includes(f.axis)?f.rect[2]-point[u]:point[u]-f.rect[0],y=f.rect[3]-point[1];
             body+='<circle class="spLead" cx="'+x+'" cy="'+y+'" r="7" '+a('sp:span',key+'.'+link.domain)+'><title>'+esc(key+' · '+link.domain)+'</title></circle>'
          }
       }
       body+='</g></g>';y+=height+h+pad*.6;
     }
     yMax=Math.max(y,yMax);x+=c.w+pad;
   }
   const p=v.summary,r=v.routing;
   const msg=diagram&&s.extra?(link?opts.spNet+' · '+link.domain+' · пробный путь'+(link.flags.includes('mixed')?' · проверить разделение AC и DC':''):'Выберите расчётный путь'):
     diagram?(link?opts.spNet+' · '+reasons(link):'С трассой '+p.wire_runs+' из '+r.nets+' · без замечаний '+p.clear):
     'Размещено '+(face?v.placements.filter(q=>q.face===face).length:p.placed)+' из '+p.required+' · габаритная оценка, мм';
   draw(x-pad*.4,yMax,'<g class="spDrawing">'+body+'</g>',msg);
   viewLegend(diagram?(link?[['spTraceKey','Выбранная сеть']]:[['spUsedKey','Короб'],['spMixKey','AC и DC'],['spOverKey','Переполнение']]):
     opts.spLayer==='source'?[['spMixKey','Перенос'],['spOldKey','Исходные элементы']]:
     [['spAcKey','AC'],['spDcKey','DC'],['spAddKey','Новый короб']]);
 }
 function devicesView(s){
    const {g}=s,{devices,motors,rearrange}=D.installation.access;
    const v=s.all.find(x=>x.summary.variant==='expanded')||s.v;
    const options=(rearrange?.trials||[]).flatMap(t=>t.proposals.map(p=>({...p,face:t.face})));
    const proposal=options[+opts.spProposal-1],operated=dict(motors,'device');
    const use=proposal?[...proposal.positions,...(proposal.plate?[proposal.plate]:[])]:[];
    const replacements=dict(use,'device'),transfer=new Set(proposal?.withdraw||[]);
    const face=proposal?.face||(g.faces.find(x=>x.id===opts.spAnchor)?.id)||
       g.faces.find(x=>devices.some(q=>q.footprint?.surface===x.id))?.id;
    const choices=g.faces.filter(f=>devices.some(q=>q.footprint?.surface===f.id)).map(f=>[f.id,label(f)]);
    const f=s.faces[face];if(!f)return sheet(note('Нет привязки аппаратов к измеренным местам.'));
    const menu=combo('spProposal',[['0','Текущие места'],...options.map((p,i)=>[i+1,'Примерка '+(i+1)+' · '+label(s.faces[p.face])])],
           proposal?opts.spProposal:'0','Расположение');
    setbar(modeBar()+menu+(proposal?'':combo('spAnchor',choices,f.id,'Поверхность'))+spacer+
      chip('К размерам','visit','placement|widths'));
    const index=dict(g.obstacles);
    const shown=devices.filter(q=>q.footprint?.surface===f.id);
    const current=q=>{const e=q.footprint,base=index[e.id].box;
       return [e.extent[0],e.level[0],base[2],e.extent[1],e.level[1],base[5]]};
    const [w,h]=area(f),targets=shown.map(q=>ortho(f,replacements[q.device]?.box||current(q)));
    if(!targets.length)return sheet(note('В этом виде нет измеренных мест.'));
    const top=Math.max(0,Math.min(...targets.map(z=>z[1]))-120);
    const bottom=Math.min(h,Math.max(...targets.map(z=>z[1]+z[3]))+80);
    let body='<clipPath id="spWindow"><rect x="0" y="'+top+'" width="'+w+'" height="'+(bottom-top)+'"/></clipPath>'+
     '<g clip-path="url(#spWindow)">'+art('spFaceBox',[0,top,w,bottom-top]);
    for(const q of g.obstacles){
      if(q.face!==face||transfer.has(q.id))continue;
      body+=art(q.kind==='duct'?'spDuct':'spGround',ortho(f,q.box),null,'',q.title)
    }
    for(const p of v.added.filter(q=>q.face===face))body+=art('spDuct spAdded',ortho(f,p.box),null,'',p.title);
    for(const p of v.placements.filter(q=>q.face===face))body+=art('spGhost',ortho(f,p.box),null,'',p.title);
    if(proposal?.plate)body+=art('spKeep',ortho(f,proposal.plate.keepout),null,'','Зона обслуживания');
    for(let i=0;i<shown.length;i++){
      const q=shown[i],r=replacements[q.device],b=targets[i],m=operated[q.device],pos=q.position||q.device;
      const width=r?r.box[3]-r.box[0]:q.footprint.envelope_mm;
      const deficit=!r&&q.width_delta_mm>0,flag=deficit?'spTooWide':r?'spNewSeat':'spExistingSeat';
      const desc=pos+' · '+num(width,1)+' мм'+(deficit?' · не хватает '+num(q.width_delta_mm,1)+' мм':'');
      body+=art(flag,b,'device',q.device,desc);
      const size=Math.max(6,Math.min(18,b[2]/(pos.length*.76+1)));
      if(size*pos.length*.7<b[2])
        body+='<text class="spTag" x="'+(b[0]+b[2]/2)+'" y="'+(b[1]+b[3]*(m?.probe ? .86 : .67))+'" style="font-size:'+size+'px">'+esc(pos)+'</text>';
      if(deficit)body+='<text class="spTag spShort" text-anchor="middle" x="'+(b[0]+b[2]/2)+'" y="'+(b[1]+b[3]*.85)+'" style="font-size:'+Math.min(size,11)+'px">+'+esc(num(q.width_delta_mm,1))+'</text>';
      if(m?.probe)body+=art(m.conflicts?.length?'spProbe':'spKeep',ortho(f,m.probe),'device',q.device,
         pos+' · '+(m.conflicts||[]).map(z=>z.title).join(', '));
    }
    const legend=[['spMixKey','Проверить привод'],proposal?['spDcKey','Новые места']:['spOverKey','Не хватает ширины']];
    const noteText=proposal?'Примерка без изменения сборки':'Занятые места · '+label(f);
    draw(w+36,bottom-top+60,'<g class="spDrawing" transform="translate(18 '+(38-top)+')">'+
       text(0,top-14,16,noteText,'spName')+body+'</g></g>',noteText);
    viewLegend(legend)
 }
 function compareBreakers(s){
   const a=D.installation.access,drives=dict(a.motors,'device');
   const rows=a.devices.filter(q=>match([q.position,q.device,q.article,q.parts]));
   const size=width=>width==null?mono('—'):val(width,1);
   return sheet(stats([['Аппаратов',a.total],['Измерено',a.measurements],['Шире места',a.width_conflicts],
      ['Проверить привод',a.aperture_risks]])+
     page(rows,['Позиция','Исполнение','С блоками, мм','Место, мм','Не хватает, мм','Проверка ширины','Привод'],q=>{
       const r=drives[q.device];
       return tr([mono(q.position||q.device),mono(q.article),size(q.minimum_mm),size(q.footprint?.envelope_mm),
         q.width_delta_mm>0?val(q.width_delta_mm,1):mono('—'),q.width_delta_mm==null?pill('Нет размера'):
         q.width_delta_mm>0?pill('Шире места','bad'):pill('В пределах','good'),
         r?.conflicts?.length?pill('Проверить окно','alert'):mono('—')],'sp:device',q.device)
     })+note(a.scope),'Ширина по корпусу и известным дополнительным блокам')
 }
 function devicePanel(s,id){
   const a=D.installation.access,q=a.devices.find(v=>v.device===id);if(!q)return;
   const d=a.motors.find(x=>x.device===id);
   const title=q.position||id;
   const choices=(a.rearrange?.trials||[]).flatMap(t=>t.proposals);
   const proposals=choices.map((p,i)=>{
     const seat=p.positions.find(t=>t.device===id)||(p.plate?.device===id?p.plate:null);
     if(!seat)return '';
     const tag=p.audit?.outline_clear?'Габариты без пересечений':p.audit?'Есть пересечения':'Габариты не проверены';
     return div(chip('Примерка '+(i+1),'sp:proposal',String(i+1))+sub(tag))+format({'Установка':seat.rail?'Рейка '+seat.rail:'Панель',
        'Габарит, мм':dims(seat.box.slice(3).map((x,j)=>x-seat.box[j])),'От, мм':dims(seat.box.slice(0,3))})
   }).join('');
   const mm=v=>v==null?'—':num(v,1);
   return side(title,format({'Узел':id,'Исполнение':q.article,'С блоками, мм':mm(q.minimum_mm),
     'Место, мм':mm(q.footprint?.envelope_mm),'Разность, мм':mm(q.width_delta_mm)})+
     (q.footprint?.surface?chip('Исходное место','sp:seat',q.footprint.surface):'')+
     split('Дополнительные блоки',(q.parts||[]).map(t=>div(mono(t.article)+sep+sub(t.internal?'Внутри':mm(t.width_mm)+' мм'))).join(''))+
     (d?split('Привод '+(d.article||''),format({'Глубина, мм':mm(d.depth_mm),'Проверить':(d.conflicts||[]).map(z=>z.title).join(', ')||'Доступ'})):'')+
     split('Отдельный вариант',proposals)+(proposals?note('Перенос не применён. Проверьте крепление, нагрев и подход проводников.',true):'')+raw({device:q,motor:d},'Габаритная проверка'))
 }
 function list(s,k){
   const {g,v,all,faces,links}=s,b=v.summary;
   if(k==='compare')return sheet((b.measured?stats([['Активных рядов',b.measured.active+' из '+b.measured.offered],
      ['Корпуса, мм',num(b.measured.articles_mm,1)],['Зазоры, мм',num(b.measured.spacing_mm,1)],
      ['С зазорами, мм',num(b.measured.span_mm,1)],['С краями, мм',num(b.measured.extent_mm,1)]]):'')+
      table(['Вариант','На рейках','Корпуса, мм','С зазорами, мм','Все места, мм','Новые рейки',
      'Новые короба','Перенести','С трассой','Без замечаний'],all.map(({summary:r})=>tr([
      str(types[r.variant]||r.variant),mono(r.placed+' / '+r.required),val(r.occupied_mm,1),r.measured?val(r.measured.span_mm,1):mono('—'),val(r.available_mm,1),
      val(r.new_rails,0),val(r.new_ducts,0),val(r.displaced,0),val(r.wire_runs,0),val(r.clear,0)
      ],'sp:compare',r.variant)))+heading('Поверхности · '+types[b.variant],3)+table(['Основание','Габариты, мм','Рядов всего','Размещено','С зазорами, мм','Все места, мм'],v.faces.map(r=>tr([
      str(label(faces[r.id])),mono(dims(area(faces[r.id]))),val(r.rows,0),val(r.placed,0),val(r.used,1),val(r.usable,1)],'sp:plane',r.id)))+
      note('Показана аппаратура управления с катушками. Свободные участки в разных рядах нельзя складывать для установки одного аппарата.')+
      note(D.installation.spatial_summary.scope,true)+note(g.source),'Выберите вариант или поверхность');
   if(k==='spans'){
      const anchors=v.harness?.anchors||[];
      return sheet(anchors.length?page(anchors.filter(matchRow),
        ['Расчётный переход','Откуда','Куда','Цепи','Жил, мин.','Закрыто, мм','Открыто, мм','Ход, мм','При угле, °'],
        q=>tr([mono(q.id),str(label(faces[q.face])),str(label(faces[q.to])),mono(q.domain),val(q.wires_min,0),
           val(q.closed_mm,1),val(q.open_mm,1),val(q.travel_mm,1),val(q.at_deg,1)],'sp:span',q.id+'.'+q.domain))+
         note('Расстояние между точками крепления. Для длины жгута нужны радиус изгиба, запас и разделка.'):
         note('В этом варианте нет расчётных переходов.'),
         'Вариант трасс между поверхностями. Не входит в число проложенных сетей.')
   }
   if(k==='routing'&&opts.spShow==='option'&&v.harness?.routes?.length){
      const r=v.harness,options=r.routes.filter(q=>match([q.net,q.domain,q.ends,q.flex,q.accessories,q.segments]));
      const t=r.summary;
      const stat=stats([['На плоскостях',t.original],['Достроены в опыте',t.screened],['Из них без замечаний',t.clean],
          ['Через вспом. контакты',t.plate_screened??0],['С обходом',t.via_compatible??0],['Без пути',t.outside]]);
      return sheet(div(stat+page(options,['Сеть','Цепь','От аппарата','Шкаф','Дверь','Путь','Проверить'],
          q=>tr([mono(q.net),mono(q.domain),mono(uniq((q.accessories||[]).map(p=>p.position)).join(' · ')||'—'),
              val(uniq([...q.ends,...q.segments.flat()]).length,0),mono(q.flex.join(' · ')||'—'),
              str(q.via_compatible?'Обход':'По коробам'),q.flags.length?pill(q.flags.map(f=>({mixed:'AC и DC',domain:'Род тока',over:'Сечение'})[f]||f).join(' · '),'alert'):mono('—')],
          'sp:path',q.net),35),'spCandidateList'),
          'Выберите сеть для просмотра. Выход из корпуса рассчитан по габариту. Положение выводов и гибкие участки требуют проверки.')
   }
   if(k==='routing'){
     const lines=Object.entries(links).filter(([id,r])=>match([id,reasons(r),r])&&(
        opts.spShow==='unrouted'?!r.complete:opts.spShow==='hold'?r.complete&&r.limits.length:
        opts.spShow==='clear'?r.complete&&!r.limits.length:true));
     return sheet(page(lines,['Сеть','Концов','Без места','Коробов на пути','Путь','Что проверить'],
       ([id,r])=>tr([mono(id),val(r.ports,0),val(r.absent.length,0),val(uniq(r.segments.flat()).length,0),
         r.complete?pill('Есть',r.limits.length?'alert':'good'):pill('Неполный','alert'),str(reasons(r))],'sp:link',id)),
         'Сети со всеми участками '+b.wire_runs+' · без участка '+b.open_routes+' · требуется проверить разделение и совместимость')
   }
   const units=v.placements.filter(r=>(!s.face||r.face===s.face)&&match([r,label(faces[r.face])]));
   return sheet(page(units,['Аппарат','Функция','Исполнение','Основание','Поверхность','Ряд','Цепь','Ш × В × Г, мм'],
      q=>tr([mono(q.id),mono(q.driver),mono(q.article),mono(q.socket),str(label(faces[q.face])),mono(q.row),
        mono(q.domain),mono(dims([q.width,q.height,q.depth]))],'sp:unit',q.id))+
      (v.unplaced.length?split('Вне реек · '+v.unplaced.length,div(v.unplaced.filter(matchRow).map(x=>mono(x)).join(sep),'spMissing')):''),
      'Размеры по расчётной огибающей и монтажному основанию')
 }
 function matchRow(x){return match(x)}
 function show(){
   const s=state(),k=sel.placement,base='Сравнить размещение';
   if(k==='seats')return devicesView(s);
   if(k==='widths'){setbar(modeBar()+spacer+inp('Позиция или артикул'));return compareBreakers(s)}
   const planDrop=combo('spPlan',s.all.map(q=>[q.summary.variant,types[q.summary.variant]||q.summary.variant]),s.v.summary.variant,base);
   const surfaces=['elevations','ductMap','apparatus'].includes(k)
     ?combo('spPlane',[['','Все поверхности'],...s.g.faces.map(f=>[f.id,label(f)])],s.face,'Поверхность'):'';
   const layers=k==='elevations'?combo('spLayer',[['new','Со шкафом'],['bare','Только подбор'],['source','Что перенести']],opts.spLayer||'new','Состав'):
     k==='routing'?combo('spShow',[['all','Все сети'],['clear','Полный путь'],['unrouted','Нет пути'],['hold','С ограничениями'],...(s.v.harness?.routes?.length?[['option','Варианты достройки']]:[])],s.v.harness?.routes?.length||opts.spShow!=='option'?opts.spShow||'all':'all','Маршрут'):
     k==='ductMap'?(s.v.harness?.routes?.length?combo('spRoute',[['original','Исходные пути'],['path','Варианты достройки']],s.extra?'path':'original','Показать'):'')+
        combo('spNet',[['',s.extra?'Выберите сеть':'Все сети'],...Object.keys(s.visible).sort().map(n=>[n,n])],s.link?opts.spNet:'','Подсветить путь сети'):'';
   const search=!['compare','ductMap'].includes(k)?inp(k==='routing'?'Сеть, короб, причина':k==='spans'?'Переход или сеть':'Аппарат, артикул, ряд'):'';
   setbar(modeBar()+planDrop+surfaces+layers+spacer+search);
   if(['elevations','ductMap'].includes(k))return drawing(s,k);
   return list(s,k)
 }
 function act(t,k){
   const s=state(),{v,g,faces,links,ducts}=s;
   function open(mode,plane='',id=''){
      opts.spPlane=plane;opts.spNet=id;hide();jump('placement',mode)
   }
   if(t==='device')return devicePanel(s,k);
   if(t==='seat'){opts.spProposal='0';opts.spAnchor=k;return open('seats')}
   if(t==='proposal'){opts.spProposal=k;opts.spPlan='expanded';return open('seats')}
   if(t==='compare'){opts.spPlan=k;opts.spLayer='new';return open('elevations')}
   if(t==='plane'){
      if(sel.placement==='ductMap')return open('ductMap',k===s.face?'':k,s.link?opts.spNet:'');
      return open('elevations',k===s.face?'':k)
   }
   if(t==='path'){
      const route=v.harness?.routes?.find(q=>q.net===k);if(!route)return;
      const stock={...ducts,...dict(v.joints?.connections||[])};
      const plane=uniq([...route.ends,...route.segments.flat()].map(id=>stock[id]?.face).filter(Boolean));
      opts.spRoute='path';return open('ductMap',plane.length===1?plane[0]:'',k)
   }
   if(t==='mapNet'){
     opts.spRoute='original';
     const r=links[k],planes=uniq([...r.ends,...r.segments.flat()].map(id=>ducts[id]?.face).filter(Boolean));
     return open('ductMap',planes.length===1?planes[0]:'',k)
   }
   if(t==='link'){
      const b=links[k];if(!b)return;
      return side(k,format({'Присоединений':b.ports,'Путь':b.complete?'Проложен в модели':'Есть разрыв',
          'Ограничения':reasons(b)})+((b.ends.length||b.segments.length)?chip('На коробах','sp:mapNet',k):'')+
          split('Без места',b.absent.map(mono).join(' '))+
          split('Присоединения',b.ends.map(n=>chip(n,'sp:duct',n)).join(' '))+
          split('Ветви',b.segments.map(z=>div(z.map(n=>chip(n,'sp:duct',n)).join(' → '))).join(''))+raw(b))
   }
   if(t==='span'){
     const h=v.harness?.anchors?.find(q=>q.id+'.'+q.domain===k);if(!h)return;
     return side(k,format({'Дверь':label(faces[h.face]),'Неподвижная сторона':label(faces[h.to]),
        'Минимум, мм':num(h.min_mm,1),'Максимум, мм':num(h.max_mm,1),'Изменение, мм':num(h.travel_mm,1),
        'Мин. сечение жгута, мм²':num(h.area_min_mm2,1)})+
        chip(h.moving,'sp:duct',h.moving)+chip(h.fixed,'sp:duct',h.fixed)+
        split('Сети',h.nets.map(n=>Object.hasOwn(links,n)?chip(n,'sp:path',n):mono(n)).join(''))+raw(h))
   }
   if(t==='obstacle'){
     const b=g.obstacles.find(z=>z.id===k);if(!b)return;
     return side(b.title||b.id,format({'ID':k,'Поверхность':label(faces[b.face]),
        'Действие':v.recut.includes(k)?'Переразбивка рейки':b.kind==='legacy'&&v.summary.displaced?'Перенос':'Сохранить'})+raw(b))
   }
   if(t==='row'){
     const b=v.rows.find(x=>x.id===k);if(!b)return;
     const u=v.measured?.rows.find(r=>r.id===k);
     return side(k,format({'Поверхность':label(faces[b.face]),'Зона, мм':num(b.length,1),
        ...(u?{'Под аппаратами, мм':num(u.articles_mm,1),'Зазоры, мм':num(u.spacing_mm,1),'С краями, мм':num(u.extent_mm,1)}:{}),
        'Занято, мм':num(b.used,1),'Расположено':b.count,'Исполнение':b.rail?'Имеющаяся рейка':'Предложенная рейка'})+
        split('Короба',b.ducts.map(x=>chip(x,'sp:duct',x)).join(''))+
        split('Аппараты',v.placements.filter(x=>x.row===k).map(x=>chip(x.id,'sp:unit',x.id)).join(''))+raw(b))
   }
   if(t==='unit'){
     const b=v.placements.find(x=>x.id===k);if(!b)return;
     return side(k,format({'Исполнение':b.article,'Основание':b.socket,'Питание':b.domain,'Поверхность':label(faces[b.face]),
        'Ш × В × Г, мм':dims([b.width,b.height,b.depth]),'От, мм':dims(b.box.slice(0,3)),'До, мм':dims(b.box.slice(3))})+
        chip(b.row,'sp:row',b.row)+chip('На панели','sp:focus',k)+
        (Object.hasOwn(D.logic||{},b.driver)||Object.hasOwn(D.signals||{},b.driver)?chip(b.driver,'function',b.driver):mono(b.driver))+raw(b))
   }
   if(t==='focus'){
      const b=v.placements.find(x=>x.id===k);if(!b)return;
      opts.spPlane=b.face;opts.spLayer='new';sel.placement='elevations';pg=0;query=k;hide();render();return
   }
   if(t==='duct'){
      const b=ducts[k],c=s.fill[k];if(!b)return;
      const nets=Object.entries(s.visible).filter(([,r])=>r.ends.includes(k)||r.segments.some(z=>z.includes(k)));
      return side(b.title||k,format({'ID':k,'Поверхность':label(faces[b.face]),
        'Исполнение':v.joints?.connections?.some(z=>z.id===k)?'Переход':v.added.some(d=>d.id===k)?'Новый':'Исходный','Было жил':c?.count,
        ...(s.extra?{'Добавить жил':v.harness?.budgets?.extra?.[k]??0}:{}),'Занято, мм²':c?num(c.required_mm2,1):'—',
        'Допустимо, мм²':c?num(c.capacity_mm2,1):'—','Использовано от предела':c?.ratio!=null?num(100*c.ratio,1)+'%':'—',
        'Цепи':c?.types?.join(' · ')||'—'})+
        (c?.mixed?note('Проверить совместную прокладку AC и DC.',true):'')+
        split('Сети',nets.map(([id])=>chip(id,s.extra?'sp:path':'sp:link',id)).join(''))+raw({item:b,fill:c}))
   }
 }
 return {show,views,act}
})();

'use strict';
const $=id=>document.getElementById(id), $s=(s,e=document)=>[...e.querySelectorAll(s)], esc=v=>String(v??'—').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const num=(x,n=2)=>x==null?'—':Number(x).toLocaleString('ru-RU',{maximumFractionDigits:n}), pct=x=>num(x*100,1)+' %', pctx=(a,b)=>num(a,0)+' / '+num(b,0);
const dict=(v,k='id')=>Object.fromEntries((v||[]).map(x=>[x[k],x])),by=(v,k)=>Object.entries(v.reduce((o,x)=>{const z=typeof k==='function'?k(x):x[k];(o[z]??=[]).push(x);return o},Object.create(null)));
const uniq=v=>[...new Set(v)], json=x=>JSON.stringify(x,null,2), qstr=v=>String(v??'').toLowerCase().replace(/ё/g,'е'), match=(a,s=query)=>!s||qstr(typeof a==='string'?a:JSON.stringify(a)).includes(qstr(s));
let M,D,A,G,syms,DUTY,names,devices,contacts,bodies,coil,circuit,fn,sign,src,paths,events,modules,mem,extra,score,opts,drag=null,suppress=false,cam=null,tab='power',pg=0,query='',panels={},mode='main',focus='',lastSize=null;
const sel={power:'main',logic:'all',trace:'bench',clock:'matrix',inputs:'all',current:'control',decision:'logic',parts:'bodies',sources:'registry',alarms:'issues',state:'matrix',physical:'duties',battery:'reserve',control:'SET'};
const icons=['M3 4h18M7 4v5l-2 4m2 2v5M17 4v5l-2 4m2 2v5M7 17h10','M2 12h5m0-4v8m10-8v8m0-4h5M9 12l5-4','M4 4h16v16H4zM4 10h16M10 10v10','M3 3v18m0-9h4l3-7 4 14 3-7h4','M4 7h6l4-4m-4 4 4 4m-6 6h12m-4-4 4 4-4 4','M12 3a9 9 0 1 1-.01 0M12 7v5l3 2','M14 2 5 14h6l-1 8 9-12h-6z','M5 4v16M18 5H9v14h9M5 12h14','M3 7h16v11H3zM19 10h2v5h-2M7 12h4m-2-2v4m4-2h3','M4 4h7v7H4zM14 4h6v7h-6zM4 14h7v6H4zM14 14h6v6h-6z','M12 3 4 6v6q0 6 8 9 8-3 8-9V6zM8 12l3 3 5-6','M3 5h13l4 4-4 4M20 19H7l-4-4 4-4','M5 3h11l3 3v15H5zM8 9h8M8 13h8M8 17h5','M12 3 2 20h20zM12 9v4m0 3v1'];
const tabs=[['power','Щит'],['control','Цепи'],['logic','Функции'],['trace','Испытания'],['state','Состояния'],['clock','Время'],['current','Токи'],['decision','Варианты'],['battery','Резерв'],['parts','Приборы'],['physical','Защиты'],['inputs','Стыки'],['sources','Основания'],['alarms','Ограничения']];
const ic=i=>'<svg class="ico" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[i]+'"/></svg>';
const a=(type,key)=>' data-a="'+esc(type)+'" data-k="'+esc(key)+'" ',btn=(label,t,k,c='',title='')=>'<button '+a(t,k)+'class="'+c+'" title="'+esc(title||label)+'">'+esc(label)+'</button>',chip=(label,t,k=label)=>btn(label,t,k,'chip');
const pill=(x,c='plain')=>'<span class="pill '+c+'">'+esc(x)+'</span>',test=(b,x='Да',y='Нет')=>b==null?pill('Нет данных'):b?pill('✓ '+x,'good'):pill('× '+y,'bad');
const div=(str,c='pad')=>'<div class="'+c+'">'+str+'</div>',heading=(t,k=2)=>'<h'+k+'>'+esc(t)+'</h'+k+'>',mono=x=>'<span class="mono">'+esc(x)+'</span>',sub=x=>'<small>'+esc(x)+'</small>',note=(x,warn=false)=>div(esc(x),'note'+(warn?' warn':''));
const format=(o)=>'<dl>'+Object.entries(o).map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>',split=(t,h)=>h?heading(t,3)+h:'',stats=items=>div(items.map(([t,v,c])=>'<div>'+sub(t)+'<b class="'+(c||'')+'">'+esc(v)+'</b></div>').join(''),'bigvals');
const table=(hd,rs,cls='')=>div('<table><thead><tr>'+hd.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+(rs.length?rs.join(''):'<tr><td colspan="'+hd.length+'">Нет строк по этому условию</td></tr>')+'</tbody></table>','wide '+cls);
const tr=(cells,t,k)=>'<tr '+(t?a(t,k):'')+'>'+cells.map(z=>'<td>'+z+'</td>').join('')+'</tr>', val=(x,n=2)=>'<span class="num">'+num(x,n)+'</span>',str=x=>esc(x??'—'),sep=' <span class="muted">·</span> ';
function page(all,heads,fn,lim=90){
 const pages=Math.max(1,Math.ceil(all.length/lim));pg=Math.max(0,Math.min(pages-1,pg));const offset=pg*lim;
 let top=all.length?div('<span>'+num(Math.min(offset+1,all.length))+'–'+num(Math.min(offset+lim,all.length))+' из '+num(all.length)+'</span>'+(pages>1?btn('‹','prev','')+mono((pg+1)+' / '+pages)+btn('›','next',''):'') ,'pager'):'';
 return top+table(heads,all.slice(offset,offset+lim).map((x,i)=>fn(x,i+offset)),'scroll');
}
function combo(id,list,key,ttl='Выбор'){return '<select aria-label="'+esc(ttl)+'" data-select="'+id+'" id="sl_'+id+'">'+list.map(([k,n])=>'<option value="'+esc(k)+'"'+(String(k)===String(key)?' selected':'')+'>'+esc(n)+'</option>').join('')+'</select>'}
const inp=label=>'<input type="search" placeholder="'+esc(label||'Найти')+'" autocomplete="off" spellcheck="false">',spacer='<div class="grow"></div>';
function setbar(s){
 const b=$('bar'),left=b.dataset.source===tab?b.scrollLeft:0,host=$('viewSearch');
 b.innerHTML=s;
 dressTools(b);
 // Keep one live input outside the scrolling tabs. Updating results must preserve the caret.
 const field=b.querySelector('input[type=search]'),old=$('query');
 host.hidden=!field;
 if(field){
   const q=old||field;
   if(old){old.placeholder=field.placeholder;field.remove()}
   else{q.id='query';host.append(q)}
   if(q.value!==query)q.value=query;
   q.title=q.placeholder;
   q.setAttribute('aria-label','Поиск · '+q.placeholder)
 }else old?.remove();
 if(b.lastElementChild?.classList.contains('grow'))b.lastElementChild.remove();
 b.dataset.source=tab;b.scrollLeft=left;toolbarPosition()
}
function clearCriterion(){
 $s('#work tr[data-a=capacity][aria-current]').forEach(row=>row.removeAttribute('aria-current'));
 const d=$('detail');
 if(d.dataset.stock){
   $s('#work tr[data-a=stock][aria-current]').forEach(n=>n.removeAttribute('aria-current'));
   if(location.hash===d.dataset.stock)try{history.replaceState(null,'',d.dataset.stockBase)}catch{}
   delete d.dataset.stock;delete d.dataset.stockBase
 }
 if(d.dataset.functionAddress){
  $('work').querySelectorAll('tr[aria-current]').forEach(n=>n.removeAttribute('aria-current'));
  if(d.dataset.functionAddress===location.hash){
   try{history.replaceState(null,'','#progress/'+sel.progress)}catch{}
  }
  delete d.dataset.functionAddress
 }
 if(d.dataset.criterion)$('work').querySelectorAll('tr[aria-current],.resultCell[aria-current]').forEach(v=>v.removeAttribute('aria-current'));
 if(d.dataset.criterion&&d.dataset.criterion===location.hash&&tab==='catalogue'){
   const home='#catalogue/'+sel.catalogue+(sel.catalogue==='matrix'&&opts.grade&&opts.grade!=='all'?'/'+encodeURIComponent(opts.grade):'');
   try{history.replaceState(null,'',home)}catch{}
 }
 delete d.dataset.criterion
 delete d.dataset.testId
  if(d.dataset.trial&&location.hash===d.dataset.trial){
    try{history.replaceState(null,'','#study/'+sel.study)}catch{}
  }
  delete d.dataset.trial
  if(d.dataset.comparison){
    $('work').querySelectorAll('.cmpLineItem [aria-current]').forEach(v=>v.removeAttribute('aria-current'));
    if(location.hash===d.dataset.comparison)try{history.replaceState(null,'',d.dataset.comparisonReturn)}catch{}
    delete d.dataset.comparison; delete d.dataset.comparisonReturn;delete d.dataset.compareZone
  }
  if(d.dataset.issue){
    $('work').querySelectorAll('tr[aria-current]').forEach(v=>v.removeAttribute('aria-current'));
    if(location.hash===d.dataset.issue)try{history.replaceState(null,'','#findings/'+sel.findings)}catch{}
    delete d.dataset.issue
  }
}
function hide(){clearCriterion();$('detail').hidden=true;$('detail').innerHTML=''}
const cites=ids=>(ids||[]).map(k=>chip(k,'source',k)).join('');
function rows(title,items,fn){return items.length?split(title,items.map(fn).join('')):''}
function group(t,h,k,title){return '<g'+(t?a(t,k)+'tabindex="0" role="button"':'')+'>'+(title?'<title>'+esc(title)+'</title>':'')+h+'</g>'}
const ln=(x,y,z,w,c='wire')=>'<path d="M'+x+' '+y+'L'+z+' '+w+'" class="'+c+'"/>', path=(d,c='wire')=>'<path d="'+d+'" class="'+c+'"/>',rect=(x,y,w,h,c='unit',r=3)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" class="'+c+'"/>',dot=(x,y,r=3,c='var(--ink)')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"/>',txt=(x,y,s,c='',anchor='middle',px=14)=>'<text x="'+x+'" y="'+y+'" class="'+c+'" text-anchor="'+anchor+'" font-size="'+px+'">'+esc(s)+'</text>';
function caption(x,y,s,count=27,c='caption',anchor='middle',step=16){
 let lines=[''];for(const v of String(s).split(' ')){let t=lines.length-1;if(lines[t]&&lines[t].length+v.length>count)lines.push(v);else lines[t]+= (lines[t]?' ':'')+v}
 return lines.map((v,i)=>txt(x,y+(i-(lines.length-1)/2)*step,v,c,anchor)).join('')
}
function tri(...args){return schemaInk.tri(...args)}
const edge=(x,y,z,w,ty='wire',col='var(--ink)')=>ln(x,y,z,w,ty)+tri(z,w,Math.atan2(w-y,z-x)*180/Math.PI,col);
function updateCam(){
 if(!cam||!$('field'))return;let v=cam;let g=$('field');
 g.setAttribute('transform','translate('+v.x+' '+v.y+')scale('+v.scale+')');
 let grid=20*v.scale;while(grid<11)grid*=2;while(grid>35)grid/=2;
 const el=$('canvas');
 v.viewW=el.clientWidth;v.viewH=el.clientHeight;
 el.style.setProperty('--step',grid+'px');el.style.setProperty('--major-step',grid*5+'px');
 el.style.backgroundPosition=v.x+'px '+v.y+'px';$('mag').textContent=Math.round(v.scale*100)+'%'
}
function fit(){if(!cam||!$('canvas'))return;const e=$('canvas').getBoundingClientRect();if(!e.width||!e.height)return;
 cam.adjusted=false;cam.scale=Math.max(.035,Math.min(2.5,(e.width-34)/cam.w,(e.height-24)/cam.h));cam.x=(e.width-cam.w*cam.scale)*.5;cam.y=(e.height-cam.h*cam.scale)*.5;updateCam()}
function zoom(z,x,y){if(!cam||!$('canvas'))return;const r=$('canvas').getBoundingClientRect();x??=r.width/2;y??=r.height/2;let s=Math.max(.02,Math.min(12,cam.scale*z));cam.x=x-(x-cam.x)*s/cam.scale;cam.y=y-(y-cam.y)*s/cam.scale;cam.adjusted=true;cam.scale=s;updateCam()}
function draw(w,h,body,status){
 viewLegend();$('grid').hidden=false;
 $('work').className='drawing';$('work').innerHTML='<div id="canvas" class="canvas"><svg aria-label="'+esc(status)+'" xmlns="http://www.w3.org/2000/svg"><g id="field">'+body+'</g></svg></div>';cam={w,h};
 $('zoom').innerHTML=btn('−','zoom','0.8','','Отдалить')+'<button id="mag" data-a="actual" title="Масштаб 100%"></button>'+btn('+','zoom','1.25','','Приблизить')+'<button data-a="fit" aria-label="Вписать" title="Вписать · 0">'+toolIcon('fit')+'</button>';
 $('status').textContent=status;
 const b=$('canvas'); b.addEventListener('wheel',e=>{e.preventDefault();let r=b.getBoundingClientRect();zoom(Math.exp(-Math.sign(e.deltaY)*.17),e.clientX-r.left,e.clientY-r.top)},{passive:false});
 b.addEventListener('pointerdown',e=>{if(e.button>1)return;suppress=false;drag=[e.clientX,e.clientY,cam.x,cam.y,e.pointerId]});
 b.addEventListener('pointermove',e=>{if(!drag||drag[4]!==e.pointerId)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
 if(Math.abs(dx)+Math.abs(dy)>4||suppress){b.setPointerCapture(e.pointerId);suppress=true;cam.adjusted=true;cam.x=drag[2]+dx;cam.y=drag[3]+dy;updateCam()}});
 window.onpointerup=window.onpointercancel=()=>{drag=null;setTimeout(()=>{suppress=false},0)};b.ondblclick=fit;fit()
}
function sheet(html,status='Строка открывает исходные данные и результаты проверки'){
 viewLegend();$('grid').hidden=true;
 $('work').className='';$('work').innerHTML=div(html);$('status').textContent=status; $('zoom').innerHTML='';cam=null
}
async function unpack(id){
 const bytes=Uint8Array.from(atob($(id).textContent.trim()),c=>c.charCodeAt(0));const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
 return JSON.parse(await new Response(stream).text())
}
function fault(e){console.error(e);$('work').innerHTML=div(heading('Не удалось отобразить данные')+note(String(e.message||e),true));$('status').textContent='Ошибка отображения'}

function glyph(...args){return schemaInk.glyph(...args)}
function arcTable(id,service=true){
 let rows=D.network.arcs.filter(x=>service?x.service===id:x.device===id);
 return table(['От','До','Условие'],rows.map(x=>tr([mono(x.left),mono(x.right),esc(x.gate?x.gate+' = '+x.when:x.kind)],'device',x.device)))
}

const codeState=f=>Object.fromEntries(D.frame_signals.map((s,i)=>[s,parseInt(f.flags.slice(2*i,2*i+2),16)]));
function drawContact(q,st){
 const a=coil[q.owner],enabled=!!st[q.drive],engaged=a?!!st[a.supply]&&enabled!==!!a.invert:enabled!==!!q.released_input;
 return {closed:engaged===((q.mechanical||q.kind)==='no'),engaged}
}
const contactLabel=q=>((q.mechanical||q.kind)==='nc'?'НЗ':'НО')+
 ' · '+(q.pins?.length===2?q.pins.join('–'):'гр. '+(q.group_no??'?'));
function contactWidth(q){
 const ctx=contactWidth.context??=document.createElement('canvas').getContext('2d');
 const mono=getComputedStyle(document.documentElement).getPropertyValue('--mono').trim()||'monospace';
 ctx.font='600 13px '+mono;
 const drive=ctx.measureText(q.drive).width;
 ctx.font='12px '+mono;
 return Math.ceil(Math.max(92,drive,ctx.measureText(q.owner).width,ctx.measureText(contactLabel(q)).width))+22
}
function routeTree(edges,from,to){
 // Reduce physical branches, not paths. Expanding every path duplicates
 // contacts downstream of a shared node in (a || b) && (c || d).
 const index=(v,key)=>{
   const m=new Map();
   for(const e of v){const k=e[key];if(!m.has(k))m.set(k,[]);m.get(k).push(e)}
   return m
 };
 function reach(beg,key,next){
   const seen=new Set([beg]),at=index(edges,key);
   for(const v of seen)for(const e of at.get(v)||[])seen.add(e[next]);
   return seen
 }
 const fwd=reach(from,'left','right'),rev=reach(to,'right','left');
 const arr=edges.filter(e=>fwd.has(e.left)&&rev.has(e.right));
 if(new Set(arr.map(e=>e.id)).size!==arr.length)throw Error('Повтор физической группы');
 if(!arr.length&&from===to)return {root:{type:'s',children:[],w:0,h:0},arr};
 function bundle(type,v){
   const children=v.flatMap(q=>q.type===type?q.children:[q]);
   const sum=k=>children.reduce((s,a)=>s+a[k],0),max=k=>Math.max(...children.map(a=>a[k]));
   return {type,children,w:type==='s'?sum('w'):max('w')+38,h:type==='s'?max('h'):sum('h')}
 }
 let graph=arr.map((wire,i)=>({left:wire.left,right:wire.right,i,t:{type:'a',wire,w:contactWidth(wire),h:95}}));
 while(graph.length>1){
   const par=[];
   for(const [left,siblings]of index(graph,'left')){
     for(const [right,group]of index(siblings,'right')){
       if(group.length===1)par.push(group[0]);
       else par.push({left,right,i:group[0].i,t:bundle('p',group.map(q=>q.t))})
     }
   }
   graph=par.sort((a,b)=>a.i-b.i);
   if(graph.length===1)break;
   const inc=index(graph,'right'),out=index(graph,'left');
   const node=[...inc.keys()].find(x=>x!==from&&x!==to&&inc.get(x).length===1&&out.get(x)?.length===1);
   if(node===undefined)throw Error('Требуется представление графа по концам');
   const a=inc.get(node)[0],b=out.get(node)[0];
   if(a===b||a.left===b.right)throw Error('Возвратная ветвь');
   const joined={left:a.left,right:b.right,i:Math.min(a.i,b.i),t:bundle('s',[a.t,b.t])};
   graph=graph.filter(x=>x!==a&&x!==b);graph.push(joined);graph.sort((a,b)=>a.i-b.i)
 }
 if(graph.length!==1||graph[0].left!==from||graph[0].right!==to)throw Error('Не удалось проследить ветвь');
 return {root:graph[0].t,arr}
}
// A closed contact in a dead end can be at the same potential on both sides.
// Highlight a path only when its entire series chain conducts to the selected output.
function conductingBranches(tree,state,powered){
 function inspect(t){
   if(t.type==='a')t.connected=drawContact(t.wire,state).closed;
   else{
     t.children.forEach(inspect);
     t.connected=t.type==='s'?t.children.every(x=>x.connected):t.children.some(x=>x.connected)
   }
 }
 function mark(t,allow){
   t.live=!!allow&&t.connected;
   if(t.type!=='a')t.children.forEach(x=>mark(x,t.live))
 }
 inspect(tree);mark(tree,powered);
 return tree.live
}
function control(){
 if(!D.circuits?.length||!D.frames?.length)return sheet(note('Для показа цепи нужен вычисленный кадр испытания и назначенные контакты.'));
 let q=circuit[opts.signal]||D.circuits[0];opts.signal=q.signal;
 const br=Object.keys(pathLabels).filter(k=>Object.hasOwn(q.branches||{SET:1},k));
 if(!['ALL','BUS','NETS'].includes(sel.control)&&!br.includes(sel.control))sel.control='ALL';
 let kind=sel.control,items=D.frames,frame=items.find(x=>x.seq==opts.seq)||items[0],state=codeState(frame);
 if(opts.occurrence){
   const o=opts.occurrence;
   if(o.signal===q.signal&&o.id===frame.seq)frame={...frame,t:o.at,scenario:o.caseID};
   else delete opts.occurrence
 }
  const v=fn[q.signal]||names[q.signal]||q;
  setbar(commandTools(q,frame));
  if(kind==='NETS')return lineIndex(q,state,frame);
  if(kind==='BUS')return commonLine(q,state,frame);
 const source=!q.supply_unassigned&&(q.supply==='DRY'||!!state[q.supply]);
 let routes;
 try{routes=linkedRoutes(q,kind,state,source)}catch(e){
   const keys=kind==='ALL'?br:[kind];
   const ids=uniq(keys.flatMap(k=>q.group?q.points:q.branches?.[k]||[]));
   const cells=ids.map(id=>{const f=contacts[id];return f?tr([mono(f.left),mono(f.owner),mono(f.right),test(drawContact(f,state).closed,'Замкнут','Разомкнут')],'contact',f.id):tr(['—',mono(id),'—',pill('Нет данных','alert')])});
   return sheet(heading(q.signal+' · '+v.title)+note(e.message,true)+table(['От','Группа','До','Состояние'],cells),'Разветвлённый граф · электрические концы')
 }
 if(!routes.length)return sheet(note('Нет назначенных ветвей для этого сигнала.',true));
 const one=routes.length===1?routes[0]:null;
 if(one&&opts.pathAxis==='down')return renderContacts(q,one.all,one.key,state,frame,v);
 draftCommand(q,routes,state,frame,v,source);
 if(one&&one.all.arr.length>1)$('zoom').insertAdjacentHTML('beforeend',btn('↕','axisRoute','down','','Показать вертикально'))
}
// Test both layouts at the display's existing letter size. Contacts keep
// their original identifier, state and circuit order in either orientation.
function downRoute(tree){
 if(tree.type==='a')return {...tree,w:76,h:tree.w+42,offset:37};
 const children=tree.children.map(downRoute);
 if(tree.type==='s'){
   const offset=Math.max(0,...children.map(c=>c.offset));
   const right=Math.max(0,...children.map(c=>c.h-c.offset));
   return {...tree,children,w:children.reduce((s,c)=>s+c.w,0),h:offset+right,offset}
 }
 const first=children[0],last=children.at(-1),h=children.reduce((s,c)=>s+c.h,0);
 let offset=(first.offset+h-last.h+last.offset)/2,cursor=0;
 for(const c of children){
   const axis=cursor+c.offset;
   if(Math.abs(offset-axis)<14){offset=axis;break}
   cursor+=c.h
 }
 return {...tree,children,w:Math.max(...children.map(c=>c.w))+36,h,offset}
}
function renderContacts(q,all,kind,state,frame,v){
 const enabled=!q.supply_unassigned&&(q.supply==='DRY'||state[q.supply]);
 const active=conductingBranches(all.root,state,enabled),flat=all.root,down=downRoute(flat);
 const area=$('work').getBoundingClientRect();
 const score=(w,h)=>Math.min((area.width-34)/w,(area.height-24)/h);
 const dest=kind==='SET'?q.signal:kind==='TRIGGER'?'Фронт':'Отмена';
 const bodyWidth=Math.max(170,dest.length*8.5+24);
 const horiz=[Math.max(890,flat.w+bodyWidth+265),Math.max(flat.h+218,402)];
 const vert=[Math.max(842,down.h+66),down.w+350];
 const auto=flat.h>190&&score(...vert)>score(...horiz)*1.12;
 const vertical=opts.pathAxis?opts.pathAxis==='down':auto;
 const [width,height]=vertical?vert:horiz,tree=vertical?down:flat;
 const mx=vertical?(width-tree.h)/2+tree.offset:height/2+12;
 const left=vertical?132:(width-tree.w-bodyWidth)/2;
 let s=txt(30,34,q.signal,'zone','start')+txt(30,60,clipped(v.title,62),'title','start')+
    txt(width-29,33,'Кадр '+frame.seq+'   ·   '+num(frame.t)+' мс','tech','end')+txt(width-29,57,clipped(frame.scenario,32),'caption','end');
 const line=(x,y,z,w,c)=>vertical?ln(y,x,w,z,c):ln(x,y,z,w,c);
 const wire=(x,y,z,w,on)=>line(x,y,z,w,on?'wire live':'wire dead');
 const point=(x,y,r,color)=>vertical?dot(y,x,r,color):dot(x,y,r,color);
 function branch(t,x,y){
   let o='';
   if(t.type==='s'){for(const p of t.children){o+=branch(p,x,y);x+=p.w}return o}
   if(t.type==='p'){
     let py=y-(t.offset??t.h/2),a=null,b=null,lo=y,hi=y;
     const stops=[];
     for(const c of t.children){
       const cy=py+(c.offset??c.h/2),l=x+(t.w-c.w)/2,r=l+c.w;
       if(c.live){lo=Math.min(lo,cy);hi=Math.max(hi,cy)}
       a??=cy;b=cy;stops.push(cy);o+=wire(x+8,cy,l,cy,c.live)+branch(c,l,cy)+wire(r,cy,x+t.w-8,cy,c.live);py+=c.h
     }
     const bus=u=>wire(u,a,u,b,false)+(hi>lo?wire(u,lo,u,hi,true):'')+
        junctionYs(stops,y).map(z=>point(u,z,2.8,t.live&&z>=lo&&z<=hi?'var(--safe)':'var(--ghost)')).join('');
     return o+wire(x,y,x+8,y,t.live)+wire(x+t.w-8,y,x+t.w,y,t.live)+bus(x+8)+bus(x+t.w-8)
   }
   const c=t.wire,k=drawContact(c,state),cx=x+t.w/2,on=t.live;
   const color=on?'var(--safe)':k.closed?'var(--ink)':'var(--ghost)';
   const pinStyle=c.pins?.length===2?'small':'small warn';
   const hot=vertical?rect(y-14,x+3,t.h-8,t.w-6,'hotzone'):rect(x+5,y-40,t.w-10,82,'hotzone');
   const leads=wire(x,y,cx-19,y,on)+wire(cx+19,y,x+t.w,y,on);
   const ink=schemaInk.contact(c,0,0,19,k.closed,on,opts.normalSigns);
   const symbol=vertical?'<g transform="translate('+y+' '+cx+')rotate(90)">'+ink+'</g>':
       '<g transform="translate('+cx+' '+y+')">'+ink+'</g>';
   const labels=vertical?txt(y+17,cx-14,c.drive,'tech','start')+txt(y+17,cx+4,contactLabel(c),pinStyle,'start')+
        txt(y+17,cx+21,c.owner,'small','start'):
        txt(cx,y-16,c.drive,'tech')+txt(cx,y+22,contactLabel(c),pinStyle)+txt(cx,y+38,c.owner,'small');
   return group('contact',hot+leads+symbol+labels,c.id,c.id+' · '+c.left+' → '+c.right+
        (c.pins?.length===2?'':' · Номера выводов не подтверждены'))
 }
 const end=left+tree.w+(vertical?42:62),beg=vertical?91:30;
 const bx=vertical?mx-bodyWidth/2:end,by=vertical?end:mx-29;
 const src=q.supply_unassigned?'Питание ?':q.supply;
 const srcLabel=q.supply_unassigned?'Открыто':q.source;
 const srcStyle=q.supply_unassigned?'warn':'tech';
 if(vertical)s+=txt(mx-14,beg+5,src,srcStyle,'end')+txt(mx+14,beg+5,srcLabel,'small','start');
 else s+=txt(30,mx-22,src,srcStyle,'start')+txt(30,mx+25,srcLabel,'small','start');
 s+=wire(beg,mx,left,mx,active)+branch(tree,left,mx)+wire(left+tree.w,mx,end,mx,active);
 const mark=mem[q.signal],caption=q.supply_unassigned?'Только условие':!enabled?'Без питания':active?'Путь замкнут':'Путь разомкнут';
 const sign=Object.keys(q.branches||{SET:1}).length===1?schemaInk.signal(q.signal):schemaInk.port(kind);
 const signColor=active?'var(--safe)':'var(--ink)';
 const icon=schemaInk.figure(sign,0,0,1,signColor);
 const pos=vertical?'<g transform="translate('+mx+' '+(end+20)+')rotate(90)">'+icon+'</g>':
   '<g transform="translate('+(end+16)+' '+mx+')">'+icon+'</g>';
 const px=vertical?mx+36:bx+56,py=vertical?end+20:mx;
 s+=group('function',rect(bx,by,bodyWidth,58,'hotzone',0)+
    (vertical?wire(end,mx,end+4,mx,active):'')+pos+txt(px,py-4,dest,'tech','start')+
    txt(px,py+16,caption,'caption','start'),q.signal);
 const back=vertical?end+93:width-26;
 if(q.back&&Object.keys(q.branches||{SET:1}).length===1)s+=wire(end+(vertical?36:32),mx,back,mx,active)+
    (vertical?txt(mx+14,back+5,q.back,'small','start'):txt(width-26,mx+50,q.back,'small','end'));
 else s+=txt(mx,vertical?end+80:mx+63,q.supply_unassigned?'Источник не задан':routeTerminal(q,kind)||'Сухой выход','caption');
 s+=txt(30,height-47,'Функция '+q.signal+' = '+state[q.signal]+(mark?'   /   '+mark.implementation:''),'title','start')+
    txt(30,height-21,'НО и НЗ обозначают нормальное положение контакта.','caption','start');
 draw(width,height,s,q.supply_unassigned?'Показано условие срабатывания. Источник и обратный путь не назначены.':
    'Состояние контактов · '+all.arr.length+' элементов пути · результат команды учитывает питание, выдержку и сброс');
 if(all.arr.length>1)$('zoom').insertAdjacentHTML('beforeend',btn(vertical?'↔':'↕','axisRoute',vertical?'right':'down','','Изменить направление цепи')+
    (opts.pathAxis?btn('Авто','axisRoute','','','Подобрать по окну'):''))
}
function logic(){
 let p=sel.logic;setbar(modeBar()+spacer+inp('Имя, функция, основание'));
 let cov=D.coverage||{},top=stats([['Функции · проверены',pctx(cov.formal,cov.total)],['Собственное условие',pctx(cov.separate,cov.total)],['Входы · 0 и 1',pctx(cov.input_exercised,cov.inputs)],['Между модулями',pctx(cov.seen,cov.interfaces)]]);
 let res='';
 if(p==='all')res=page(D.function_map.filter(x=>match([x.signal,x.module,x.title,x.expr,x.refs,x.pre])),['Модуль','Сигнал','Назначение','Формула','0 и 1','Цепь','Условия'],x=>tr([mono(x.module),schemaInk.swatch(schemaInk.signal(x.signal),x.title)+mono(x.signal),str(x.title),mono(x.expr),test(x.on_off),test(x.wire),val(x.direct.length+x.conditions.length,0)],'function',x.signal));
 if(p==='signals')res=page(D.input_map.filter(x=>match(x)),['Сигнал','Что измеряет','Роль','Цепь','Состояния','Зависимостей'],x=>tr([schemaInk.swatch(schemaInk.signal(x.signal),x.title)+mono(x.signal),str(x.title),str(x.kind),mono(x.domain),test(x.exercised,'0 и 1','Один уровень'),num(x.uses.length)],'function',x.signal));
 if(p==='cross')res=page(D.joins.filter(x=>match(x)),['Откуда','Передатчик','Куда','Получатель','00','01','10','11'],x=>tr([mono(x.first),readings.signal(x.source,chip(x.source,'function')),mono(x.second),readings.signal(x.sink,chip(x.sink,'function')),...x.observed.map(n=>val(n,0))]));
 if(p==='proof')res=page(D.properties.filter(x=>match(x)),['Код','Что проверено','Итог'],x=>tr([readings.condition(x),str(x.title),test(x.passed,'Подтверждено','Конфликт')],'property',x.id));
 if(p==='cells')res=page(D.cell_plan.filter(x=>match(x)),['Сигнал','Реализация','Источник','Выдержка','Кандидат','Независимый тест'],x=>tr([schemaInk.swatch(schemaInk.signal(x.signal))+mono(x.signal),str(x.implementation),mono(x.supply),x.ms?num(x.ms)+' мс':'—',mono(x.device?.article||'Релейный узел'),test(D.cell_proof.find(v=>v.signal===x.signal)?.passed,'Пройден','Сбой')],'function',x.signal));
 sheet(top+res,'Выберите сигнал для перехода к его условию, проверкам и электрической цепи')
}

const words={transfer:'Перенос и возврат',sync:'Нет синхронизма',sync_path:'Нет измерения синхронизма',fast_stuck:'Отказ контактора',cb_stuck:'Отказ автомата',both_stuck:'Отказ пары',lost_watch:'Отказ пары и сторожа',neutral:'Сваривание N',stop:'STOP при пуске',fire:'Пожар при пуске',drive_loss:'Потеря привода',feedback:'Конфликт положений',measure_open:'Ошибка измерения',measure_back:'Возврат измерения',epo:'Аварийный останов',cold:'Холодный пуск',off:'Без вводов',start:'Пуск от II',auto:'Нет автопуска',blackout:'600 с от АКБ',blackout_stop:'Останов на АКБ',blackout_cap:'Потеря накопителя',blackout_ups:'Отказ ИБП'};
const tracksNames={A:'Секция I',B:'Секция II',K:'Контактор секции',Qa:'Ввод I замкнут',Qb:'Ввод II замкнут',Qc:'Секция замкнута',VEP:'Питание EPO',VDRV:'Питание приводов',VIT:'Питание АВР',V24:'Питание 24 В',LOAD:'Напряжение шины',Main:'Основной разрыв',Reserve:'Резервный разрыв',Qout:'Выходной автомат',PAR:'Параллель',CROSS:'Подпитка',M3_CLOSE:'Команда M3',M3_OPEN:'Отключение M3',FAST_RUN:'Команда KM3',STILL_LIVE:'Напряжение осталось',EM_STOP:'Аварийный останов',EPO_ARM:'Допуск EPO',YV_A:'Минимум I',YV_B:'Минимум II',YV_C:'Минимум секции'};
const eventList=()=>(sel.trace==='bench'?D.bench:D.scenarios)||[];
function trace(){
  if(opts.measurementLink){
    const v=restoreMeasurement(opts.measurementLink);delete opts.measurementLink;
    if(!v||!D.scenarios?.some(s=>s.id===v.cursor.id)){
      opts.cursor=null;rememberMeasurement(null);
      return sheet(note('В этой сборке нет запрошенного измерения.',true)+btn('К проверкам','jump','catalogue|tests'))
    }
    opts.cursor=v.cursor;opts.ev=v.cursor.id;opts.span='event';rememberMeasurement(v.row);
  }
  if(opts.eventLink){
    const r=(D.timer_port_events||[]).find(t=>eventRef(t)===opts.eventLink);
    opts.eventLink=null;
    if(!r){opts.cursor=null;return sheet(note('Этого события нет в выбранном варианте.',true)+btn('Проверки входов','jump','schedule|ports'))}
    opts.cursor=JSON.parse(portAnchor(r));opts.ev=r.case;opts.span='event';
  }
 if(!eventList().length)sel.trace=D.bench?.length?'bench':'local';
 const arr=eventList();if(!arr.length)return sheet(note('В этой сборке нет рассчитанных сценариев.'));
 let item=arr.find(x=>x.id===opts.ev)||arr[0]; opts.ev=item.id;
 const [select,mate]=trialSelect(arr,opts.ev);
 const cursor=sel.trace==='local'&&opts.cursor?.id===item.id?opts.cursor:null;
 const narrow=cursor&&opts.span!=='full';
 let trace=item.trace,changes={},sample=sel.trace==='bench',wide=1280,base=235,end=wide-66,w=end-base,y=111,duration=Math.max(1,item.duration);
 for(let e of trace)for(const [k,r]of Object.entries(e.delta))(changes[k]??=[]).push([e.t,r]);
 let lanes=uniq([...(sample?item.kind==='epo'?['EM_STOP','EPO_ARM','MAIN_OUT','Main','Reserve','Qout','LOAD','STILL_LIVE','REPO_CH1','REPO_CH2','VDRV','VIT']:['A','Qa','B','Qb','ARMED','M3_CLOSE','Qc','FAST_RUN','K','M1_CLOSE','M2_CLOSE','PAR','FAST_STOP','M3_OPEN','YV_C','LOAD']:item.checked||[]),...Object.keys(changes)]).filter(i=>changes[i]||i in (item.terminal||{}));
 if(!lanes.length)lanes=Object.keys(item.terminal||{});
  if(cursor){
    const q=D.logic?.[cursor.signal],runs=(D.timer_inputs||[]).filter(x=>x.signal===cursor.signal&&x.case===item.id);
    const terms=[q?.expr,q?.reset,q?.required].join(' ').match(/[A-Za-z_][A-Za-z0-9_.]*/g)||[];
    const lead=[q?.supply,cursor.channel,...terms].filter(x=>x&&x!=='SET'&&(lanes.includes(x)||names[x]));
    if(runs.length){
      changes['@SET']=runs.flatMap(x=>x.end==null?[[x.begin,true]]:[[x.begin,true],[x.end,false]]);
      lead.unshift('@SET')
    }
    lead.splice(runs.length?1:0,0,cursor.signal);
    lanes=uniq([...lead,...lanes]);
    if(narrow)lanes=uniq(lead).slice(0,12);
  }
 const measurement=cursor?.measurement?restoreMeasurement(cursor.measurement):null;
 if(measurement)y+=44;
 // Keep the time scale common to every slice. The full overview is always available.
 const rows=lanes.length,room=Math.max(300,$('work').clientHeight-24);
 const capacity=Math.max(12,Math.min(32,Math.floor((room/.91-y-57)/25)));
 const anchor=JSON.stringify([sel.trace,item.id,!!narrow,cursor?.signal]);
 if(opts.trackAnchor!==anchor){opts.trackAnchor=anchor;opts.trackWindow='0'}
 if(opts.linkedTrack){
   const index=lanes.indexOf(opts.linkedTrack);
   opts.trackWindow=opts.linkedTrack==='*'?'all':String(index<0?0:Math.floor(index/capacity)*capacity);
   delete opts.linkedTrack
 }
 let tracks='';
 if(rows>capacity){
   const windows=Array.from({length:Math.ceil(rows/capacity)},(_,i)=>[String(i*capacity),
     'Дорожки '+(i*capacity+1)+'–'+Math.min(rows,(i+1)*capacity)+' из '+rows]);
   windows.push(['all','Все дорожки · '+rows]);
   if(!windows.some(([v])=>v===opts.trackWindow))opts.trackWindow='0';
   tracks=combo('trackWindow',windows,opts.trackWindow,'Дорожки осциллограммы');
   opts.firstLane=opts.trackWindow==='all'?'*':lanes[+opts.trackWindow];
   if(opts.trackWindow!=='all')lanes=lanes.slice(+opts.trackWindow,+opts.trackWindow+capacity)
 }
 setbar(modeBar()+btn('‹','step','-1')+select+btn('›','step','1')+mate+tracks+btn('Критерии','event',item.id)+
  (cursor?btn(narrow?'Весь опыт':'К событию','scopeSpan',narrow?'full':'event')+
   btn(cursor.signal,D.timer_inputs?.some(r=>r.signal===cursor.signal)?'inspectTrigger':'showFn',cursor.signal):'')+spacer+btn('Состояния','states',item.id));
 const laneLabel=k=>measurement&&k===cursor.signal?k+' · логика':k==='@SET'?'Вход SET':tracksNames[k]||k;
 base=Math.max(base,...lanes.map(k=>70+draftTextWidth(laneLabel(k),'13px')));
 wide=Math.max(wide,base+1045);end=wide-66;w=end-base;
 const step=Math.max(25,Math.min(34,Math.floor((room/.95-y-57)/Math.max(1,lanes.length))));
 let h=y+step*lanes.length+57,danger=item.result==='выявлена потеря разрыва'||!item.passed;
 let s=txt(19,25,item.title,'title','start')+txt(19,51,item.id+'  /  '+(item.result||item.boundary||'').slice(0,93),danger?'r':'caption','start')+txt(wide-42,24,'Время · мс','tech','end');
 if(measurement)s+=measurementCaption(measurement,changes);
 const margin=narrow?Math.max(20,(cursor.time-(cursor.begin??cursor.time))*1.5):0;
 const left=narrow?Math.max(0,(cursor.begin??cursor.time)-margin):0,right=narrow?Math.min(duration,cursor.time+margin):duration;
 const x0=t=>base+w*(Math.max(left,Math.min(right,t))-left)/Math.max(1,right-left);
 for(let t=0;t<=10;t++){
  let tick=left+(right-left)*t/10,x=x0(tick);s+=ln(x,y-20,x,h-40,'thin')+txt(x,y-29,num(tick,2),'small')
 }
 for(let pp of item.parallel||[]){let x=x0(pp.begin);s+='<rect x="'+x+'" width="'+Math.max(1,x0(pp.end??duration)-x)+'" y="'+(y-17)+'" height="'+(h-y-29)+'" fill="var(--hot)" opacity=".13"/>';s+=txt(x,h-17,'Параллель '+num(pp.ms)+' мс','warn')}
  if(cursor&&cursor.time>=0&&cursor.time<=duration){
    const x=x0(cursor.time),show=Math.max(base+15,Math.min(end-15,x));
    const a=cursor.begin==null?x:Math.max(base,x0(cursor.begin));
    if(a<x)s+='<rect x="'+a+'" y="'+(y-17)+'" width="'+(x-a)+'" height="'+(h-y-24)+'" fill="var(--hot)" opacity=".11"/>';
    s+='<path d="M'+x+' '+(y-18)+'V'+(h-38)+'" stroke="var(--hot)" stroke-width="1.7" stroke-dasharray="5 3"/>'+txt(show,y-44,ms(cursor.time),'r',show<base+90?'start':show>end-90?'end':'middle');
  }
  for(const k of lanes){
    let arr0=changes[k]||[],on=0,start=0,g='';
    for(const [time,v]of [...arr0,[duration,null]]){
      let xa=x0(start),xb=x0(time),yy=on?y-9:y+8;
      if(on&&xb>xa)g+='<rect x="'+xa+'" y="'+(y-9)+'" width="'+Math.max(.6,xb-xa)+'" height="17" fill="'+((k==='PAR'||k==='STILL_LIVE'||k==='CROSS')?'var(--hot)':'var(--safe)')+'" opacity=".12"/>';
      if(xb>xa)g+=ln(xa,yy,xb,yy,on?'wire live':'wire dead');
      if(v!=null&&v!=on&&time>=left&&time<=right)g+=ln(xb,y+8,xb,y-9,'wire');
      on=v;start=time
    }
    let z=readings.lane(k,29,y)+txt(56,y+5,laneLabel(k),'tech','start')+g+rect(5,y-step/2+1,wide-10,step-2,'hotzone');
    s+=k==='@SET'?group('inspectTrigger',z,cursor.signal,'Пуски '+cursor.signal):group('lane',z,item.id+'|'+k,k+' · '+arr0.map(a=>a[0]+' мс → '+a[1]).join(' · '));y+=step
 }
 draw(wide,h,s,item.id+' · '+(narrow?'Фрагмент '+ms(left)+' – '+ms(right)+(changes['@SET']?' · Вход SET по контактам модели':''):'Проверок '+(item.checkpoints||item.checks).length)+' · выберите дорожку для точных моментов')
}
function stateTab(){
 if(!D.frames?.length)return sheet(note('Не получены состояния для матрицы.'));
 const ss=sel.state,sources=D.frame_signals;
 let kk=ss==='matrix'?sources.filter(x=>qstr(x+' '+(names[x]?.title||'')).includes(qstr(query))):[];
 if(ss==='timeline'){
  const trials=[...(D.bench||[]),...(D.scenarios||[])],e=events[opts.ev]||trials[0];
  if(!e){sel.state='matrix';return stateTab()}
  setbar(modeBar()+combo('ev',trials.map(x=>[x.id,x.id+' · '+x.title]),e.id,'Опыт')+btn('Осциллограмма','plot',e.id));
  return sheet(heading(e.title)+page(e.trace,['Время, мс','Появились','Сняты'],r=>tr([val(r.t,0),...[1,0].map(v=>Object.entries(r.delta).filter(([a,b])=>Number(b)===v).map(([k])=>readings.signal(k,chip(k,'lane',e.id+'|'+k))).join(' '))])),'Фронты и спады по расчётной шкале')
 }
 let span=25,win=Math.min(20,D.frames.length),limit=Math.max(0,kk.length-span),id=Math.min(limit,opts.startK||0);
 opts.startK=id;
 const list=kk.slice(id,id+span),offsets=list.map(k=>sources.indexOf(k));
 const levels=D.frames.map(f=>{
   let live=0;
   for(const j of offsets){const v=outputValue(f,j);if(v==null)return null;live+=v}
   return live
 });
 const entries=D.frames.map((r,i)=>[i,'#'+r.seq+' · '+r.scenario+' · '+ms(r.t)+
   (list.length>1?' · '+(levels[i]??'?')+'/'+list.length:'')]);
 setbar(modeBar()+btn('↑','sigStep','-1')+btn('↓','sigStep','1')+inp('Поиск сигнала')+spacer+btn('‹','roll','-1')+combo('start',entries,opts.start,'Первый кадр')+btn('›','roll','1'));
 cadControls.matrixPicker($('sl_start'),levels,list);
 const strip=D.frames.slice(opts.start,opts.start+win);
 if(!kk.length){sheet(note('Совпадений нет'));return}
 const xStart=Math.max(276,...list.map(k=>74+draftTextWidth(k,'13px')));let h=119+29*list.length,width=Math.max(555,xStart+41+win*47),s=txt(15,29,'Сигнал  /  Кадр модели','zone','start')+txt(width-32,29,'1 · активен        0 · снят','caption','end');
 strip.forEach((f,i)=>{const x=xStart+47*i;
   s+=group('frame',txt(x+21,69,'#'+f.seq,'tech'),f.seq,f.scenario+' · '+f.t+' мс');
   list.forEach((k,j)=>{
     const y=83+j*29,v=outputValue(f,offsets[j]);
     s+=group('square',rect(x,y,43,26,v===1?'block':'unit',2)+txt(x+21,y+18,String(v??'?'),v==null?'warn':v?'tech g':'caption'),f.seq+'|'+k,f.scenario+' · '+f.t+' мс · '+k)
   })
 });
 list.forEach((k,i)=>s+=group('function',readings.lane(k,27,96+i*29)+txt(54,101+i*29,k,'tech','start')+rect(10,83+i*29,xStart-19,26,'hotzone'),k,names[k]?.title));
 draw(width,h,s,'Сигналы '+(id+1)+'–'+(id+list.length)+' из '+kk.length+'  ·  '+D.frames.length+' различных состояний. Кадры могут принадлежать разным опытам.')
}
function timers(){
 const p=sel.clock,z=D.measured_windows||{};
 setbar(modeBar()+spacer+inp('Событие или сценарий'));
 const top=stats([['Профили аппаратов',z.profiles],['Измеренные интервалы',z.samples],['Вне окна',z.deviations,z.deviations?'badtext':'goodtext'],['Разрыв потерян',z.failures,'badtext']]);
 const timeRange=p==='matrix'?[0,Math.max(1,...D.time_matrix.map(t=>t.max||0))]:null;
 if(p==='matrix')return sheet(top+page(D.time_matrix.filter(a=>match([a,words[a.kind]])),['Опыт','Событие','Мин, мс','Макс, мс','Разброс, мс','Получено','Перейти к опыту'],t=>tr([str(words[t.kind]||t.kind),str(t.title),val(t.min),val(t.max),readings.span(null,null,t.min,t.max,'мс',false,timeRange),t.measured===t.samples?pill(pctx(t.measured,t.samples),'good'):pill(pctx(t.measured,t.samples),'bad'),(t.first?chip('Мин','plot',t.first):'')+(t.last?chip('Макс','plot',t.last):'')], 'window',t.kind+'|'+t.title)),z.criterion);
 if(p==='each')return sheet(top+page(D.time_checks.filter(q=>match(q)),['Сценарий','Событие','Начало','Конец','Δ, мс','От','До','Допуск и факт','Запас','Итог'],q=>tr([mono(q.id),str(q.title),val(q.begin),val(q.end),val(q.ms),val(q.minimum),val(q.maximum),readings.span(q.minimum,q.maximum,q.ms),val(q.margin),pill(q.state,q.state==='проверено'?'good':q.state==='измерено'?'plain':'bad')],'plot',q.id)));
 if(p==='catalog')return sheet(top+page((D.timer_choices||[]).filter(q=>match(q)),['Узел','Тип','Режим','Задание','Шаг','Нижняя','Верхняя','Уставка','Статус'],q=>tr([readings.signal(q.signal),mono(q.article),readings.signed(readings.timeMode(q.mode),str(timerName[q.mode]||q.mode)),val(q.nominal),val(q.step),val(q.lower,3),val(q.upper,3),readings.span(q.lower,q.upper,q.nominal,q.nominal,'мс',false),pill(q.chosen?'Кандидат':q.eligible?'Запасной':'Отсеян',q.chosen?'info':q.eligible?'plain':'alert')],'timer',q.signal+'|'+q.device)),'Границы учитывают заданную добавку на контактную цепь. Требуется проверка реальных аппаратов.')
 return sheet(heading('Привод · непрерывный импульс')+note('Пауза прекращает отсчёт. Интервалы по разные стороны разрыва не складываются.')+table(['Интервалы, мс','Импульсы','Сумма','Непрерывно','Строго больше','Допуск','Тест'],D.pulse_boundary.map(q=>tr([mono(q.pattern.join(' + ')),readings.pulseTrain(q.pattern,q.limit),val(q.total),val(q.longest),val(q.limit),test(q.qualifies,'Да','Нет'),test(q.passed,'Пройден','Ошибка')]))))
}

function heat(x,t){return readings.load(x,t)}
async function limitDetail(index){
 const mark=cycle,v=D.sized_limits[index];
 await dataStage('sized_dispatch','electrical_observations');
 if(mark!==cycle||!v)return;
 const same=x=>x.family===v.family&&x.mode===v.mode;
 const group=D.sized_electrical.map((x,i)=>({...x,i})).filter(x=>same(x)&&x.area===v.grid&&x.profile===v.load);
 const requests=(D.sized_dispatch||[]).filter(x=>same(x)&&x.grid===v.grid&&x.profile===v.load);
 const points=(D.electrical_observations||[]).filter(x=>x.source==='sized_electrical'&&group.some(g=>g.i===x.index));
 const zero=group.find(x=>x.unit===0);
 const verdict=!zero?'Нет расчёта при 0 А':!zero.passed?'Превышение остаётся при 0 А':
    v.total==null?'Нет допустимого задания':v.total===0?'Только при отключённом заряде':'Максимум по таблице '+num(v.total)+' А';
 const entries=group.map(x=>tr([val(2*x.unit),mono(x.line+' · '+x.pole),pill(num(x.delta,3),x.passed?'plain':'bad'),
   str(!x.allowed?'Вне задания':2*x.unit>(v.total??0)?'Исключён':x.passed?'Допустим':'Превышение')],'electric',x.i));
 const commands=requests.map(x=>tr([mono(x.permit.map(b=>b?'1':'0').join(' · ')),
   mono(x.request.map(n=>num(n)).join(' · ')),test(x.command_ok??x.passed,'Да','Нет'),
   x.power_ok==null?pill('Нет данных','alert'):pill(num(x.delta_a,3),x.power_ok?'good':'bad')],x.point==null?null:'electric',x.point));
 side(v.grid+' · '+v.mode+' · '+v.load,note(verdict,!zero?.passed)+
  table(['ЗУ, А','Участок','ΔI, А','Режим'],entries)+
  rows('Превышения',points,x=>chip('№ '+(x.index+1)+' · '+num(x.reading.unit*2)+' А','openPoint',pointKey(x)))+
  (commands.length?split('Команды двух устройств',table(['Допуск','ЗУ I и II, А','Логика','ΔI, А'],commands))+sub('Исправная связь, нет останова. Выберите строку для проверки нагрузки.'):'')+
  raw(v,'Лимит по источнику'))
}
function current(){
 let k=sel.current;
 if(gridReview.supports(k))return gridReview.board(k);
 const zones=D.sized_meta,subs=D.sized_summary;
 setbar(modeBar()+spacer+(['matrix','warnings','charge'].includes(k)?combo('family',[['*','Все варианты'],...subs.map(q=>[q.family,q.family])],opts.family,'Расчётный состав')+inp('Режим, линия'):''));
 const base=subs.find(q=>q.base),rows=D.sized_cases;
 const rating=i=>num(zones.limits[i])+' / '+num(zones.neutral?.[i])+' А';
 const top=stats([['Ввод I · Ir / IrN',rating(0)],['Ввод II · Ir / IrN',rating(1)],['Секция · Ir / IrN',rating(2)],['Сочетаний',num(D.sized_electrical.length)],['До ограничения ЗУ · '+base.family,base.with_policy,base.with_policy?'badtext':'']]);
 if(k==='outlets'&&D.outlet_limits){
  const e=D.outlet_limits;
  const row=q=>tr([...q.outlets.map(v=>val(v)),val(q.charge),heat(q.grid,zones.limits[4]),heat(q.tie,zones.limits[2]),mono(q.tie_pole),str(q.device+' · '+q.pole),val(q.voltage),pill(num(q.margin,3),q.fits?'good':'bad')]);
  return sheet(heading('Розетки · '+e.grid+' · '+e.mode+' · '+e.profile)+
   note('Изменяется потребление каждой розетки. В таблице приведены максимумы по напряжению и распределению питания резерва. Столбец U относится к точке минимального запаса.')+
   table([e.tags[0]+', А',e.tags[1]+', А','ЗУ, А','Сеть I, А','Секция, А','Полюс секции','Ограничивает','U, В','Запас, А'],e.rows.map(row))+
   heading('Граница при нулевом заряде')+table(['Изменять нагрузку','Вторая розетка','Допустимо в модели, А','Остаток при −0,01 А','Остаток при +0,01 А'],e.ranges.map(q=>tr([mono(q.varied),str(q.other+' · 0…'+num(q.other_max)+' А'),q.maximum===null?pill('Снижения недостаточно','bad'):val(q.maximum,4),val(q.below,4),val(q.above,4)])))+
   note(e.note,true)+cites(e.refs),'Нагрузки по исходным фазам · марка розетки открывается во вкладке «Щит»')
 }
 if(k==='admission'){
  const groupKey=(mode,grid,load)=>JSON.stringify([mode,grid,load]);
  const groups=new Map();
  for(const x of D.sized_electrical)if(x.family===base.family&&!x.spare&&x.allowed){
   const id=groupKey(x.mode,x.area,x.profile);
   if(!groups.has(id))groups.set(id,[]);
   groups.get(id).push(x)
  }
  const tasks=D.sized_limits.filter(v=>v.family===base.family&&groups.has(groupKey(v.mode,v.grid,v.load)));
  const baseScale=readings.maxAbs(tasks.map(t=>t.base_margin));
  let count=0,errors=0,initial=0,overCount=0,zero=0;
  const rows=tasks.flatMap(v=>{
   const group=groups.get(groupKey(v.mode,v.grid,v.load)),over=group.filter(x=>!x.passed);
   const live=group.filter(x=>2*x.unit<=(v.total??0)),left=live.filter(x=>!x.passed);
   const atZero=over.some(x=>x.unit===0);
   initial+=group.length;overCount+=over.length;count+=live.length;errors+=left.length;if(atZero)zero++;
   if(!over.length&&v.safe)return [];
   const residue=atZero?'Остаётся при 0 А':left.length?'Превышение':'Заряд ограничен';
   return [tr([str(v.grid),mono(v.mode),mono(v.load),str(v.key),readings.headroom(v.base_margin,baseScale,3),mono(over.map(x=>num(x.unit*2)).join(' · ')),v.total===null?pill('Нет запаса','bad'):val(v.total),pill(residue,atZero||left.length?'bad':'alert')],'limit',D.sized_limits.indexOf(v))]
  });
  const view=regime=>D.operating_limits?.find(x=>x.family===base.family&&x.regime===regime);
  const after=view('regulated'),before=view('permitted');
  const drift=after&&(count!==after.used||errors!==after.failed||after.missing_modes||after.uncovered_profiles.length)||
              before&&(initial!==before.used||overCount!==before.failed);
  return sheet(stats([['Режимов',tasks.length],['Превышений до',pctx(overCount,initial),overCount?'badtext':''],
    ['Заданий исключено',initial-count],['Превышений после',pctx(errors,count),errors?'badtext':''],['Осталось при 0 А',zero,zero?'badtext':'']])+
   (drift?note('Охват рабочих точек неполный. Сверьте исходную таблицу и расчёт режимов.',true):'')+
   heading('Что остаётся после ограничения заряда')+note('Одна строка объединяет режим сети, климата и нагрузки. Ноль в графе «Лимит» запрещает заряд. «Нет запаса» означает, что этого недостаточно.')+
   table(['Сеть','Режим','Нагрузка','Ограничивает','Запас при 0 А','Задания с превышением, А','Лимит, А','Итог'],rows)+
   heading('Назначения нагрузки')+table(['Код','Условия'],M.modules.flatMap(m=>(m.modes||[]).filter(q=>q.category==='panel').map(q=>tr([mono(q.values.CODE),str(q.title)]))))+
   note('Основной состав без резервных потребителей. Реакция зарядного устройства на задание требует подтверждения. Автоматического отключения нагрузки по этой таблице нет.',true),'Откройте строку для просмотра каждого уровня заряда и команд двум устройствам.')
 }
 let card=table(['Состав','Всего','С превышением','При нулевом заряде','До регулирования, без резерва'],subs.map(x=>tr([str(x.family)+(x.base?' '+pill('Основной','info'):''),val(x.total),val(x.over),val(x.no_charge),pill(x.with_policy,x.with_policy?'bad':'plain')],'modeFamily',x.family)));
 if(k==='control')return sheet(top+heading('Контрольные режимы · действующий ток, А')+note('В таблице приведены токи источника, связи секций и климатической нагрузки с выбранным резервом. Два ввода одной нагрузки не суммируются.')+
 table(['ИБП, Вт','Заряд, А','Розетки, А','L1','L2','L3','N','Ввод','Секция','Климат'],rows.map((x,i)=>tr([val(x.w),val(x.charge),val(x.socket),...x.line.map(v=>heat(v,zones.limits[x.source_index??4])),heat(x.source,zones.limits[x.source_index??4]),heat(x.tie,zones.limits[2]),heat(x.load,zones.limits[3])],'controlCase',i)))+
 heading('Исходная нагрузка и чувствительность')+card+note('Фильтр рабочего состава исключает резервные профили и задания заряда выше заданного предела. Наличие свободного тока проверяется отдельно для каждого режима.',true));
 if(k==='limits'){
  const zero=D.sized_recovery.find(x=>x.current===0),rated=zero?.rated??rows?.[2]?.w;
  const title=(zero?.source||'Источник')+' · предел нагрузки внешнего ИБП';
  return sheet(top+heading(title)+table(['Заряд, А','Ток, А','Фаза','U, о.е.','Предел выхода, Вт','Запас к '+num(rated)+' Вт','Требуемый КПД','Допуск'],
    D.sized_recovery.map(x=>tr([val(x.current),heat(x.grid,x.limit??zones.limits[4]),mono(x.pole),val(x.voltage_ratio,4),val(x.output_w),val(x.delta),x.eta_min==null?'Недостижим':pct(x.eta_min),!x.allowed?pill('Вне задания','alert'):test(x.possible,'Да','Нет')],'gridDetail',x.current)))+
    note('Предел рассчитан только по току действующего источника. Ограничения остальных ветвей проверяются отдельно.')+
    (zero&&zero.grid>(zero.limit??zones.limits[4])?note('При '+num(rated)+' Вт ток превышает предел даже при отключённом заряде.',true):''));
 }
 const filter=x=>(opts.family==='*'||x.family===opts.family)&&match([x.mode,x.profile,x.line,x.load,x.area,x.grid,x.key]);
 if(k==='charge'){
  const items=D.sized_limits.filter(filter),scale=readings.maxAbs(items.flatMap(x=>[x.base_margin,x.margin]));
  return sheet(top+page(items,['Состав','Режим','Сеть','Профиль','Ограничивает','При 0 А','Задание, А','Запас, А'],x=>tr([str(x.family),mono(x.mode),str(x.grid),mono(x.load),str(x.key),readings.headroom(x.base_margin,scale),x.total==null?pill('Нет запаса','bad'):val(x.total),readings.headroom(x.margin,scale)],'limit',D.sized_limits.indexOf(x))),'Заряд общий на два ЗУ. Условие вентиляции для каждой батареи проверяется отдельно.');
 }
 let list=D.sized_electrical.filter(x=>filter(x)&&(k==='matrix'||x.allowed&&!x.spare&&!x.passed));
 return sheet(top+page(list,['Состав','Режим','Сеть','Нагрузка','ЗУ, А',...zones.refs,'Запас, А'],v=>tr([str(v.family),mono(v.mode),str(v.area),mono(v.profile),str(2*v.unit),...v.peak.map((z,i)=>heat(z,zones.limits[i])),val(v.delta)],'electric',D.sized_electrical.indexOf(v)),80),'Максимум каждого полюса рассчитывается отдельно. Выберите режим для просмотра фаз и нейтрали.')
}
function tree(){
 const k=sel.decision,usable=D.circuits;
 if(k==='logic'&&!usable.some(q=>q.signal===opts.tree))opts.tree=usable[0]?.signal;
 const focused=k==='logic'&&opts.tree&&circuit[opts.tree]?.group&&circuit[opts.tree];
 const shared=focused&&!D.wire_choices.some(c=>c.function===opts.tree);
 const frame=shared&&(D.frames?.find(x=>x.seq===opts.seq)||D.frames?.[0]);
 if(frame)opts.seq=frame.seq;
 setbar(modeBar()+(k==='logic'&&usable.length?combo('tree',usable.map(q=>[q.signal,q.signal+' · '+(fn[q.signal]?.title||names[q.signal]?.title||q.signal)]),opts.tree,'Узел')+
    (frame?combo('seq',D.frames.map(f=>[f.seq,'#'+f.seq+'   '+f.scenario+'   '+num(f.t)+' мс']),frame.seq,'Кадр расчёта'):'')+
    crossLinks(opts.tree):k==='options'?'':inp('Поиск варианта')));
 if(shared){
   if(!frame)return sheet(heading(opts.tree)+note('Для положения контактов нужен кадр испытания.'));
   return commonLine(focused,codeState(frame),frame,true)
 }
 if(k==='phases'){
  let x=D.sized_phase_meta;
  const phaseScale=readings.maxAbs(D.sized_alternatives.flatMap(t=>t.margin));
  return sheet(stats([['Перебрано',num(D.sized_alternatives.length)+' / '+(x.total??x.candidates)],['Без превышений',x.fit],['С сохранением фаз',x.exact_only],['Число режимов',x.labels.length]])+note(x.text,true)+page(D.sized_alternatives.filter(o=>match(o)),['№','Переносы · оценка',...x.labels,'Нарушения'],q=>tr([mono(q.index),q.permitted?pill('Исходное','info'):str(Object.entries(q.changes).map(([k,x])=>k+' '+x.fixed+' → '+x.sensitivity).join(', ')),...q.margin.map(v=>readings.headroom(v,phaseScale)),val(q.violations)],'alt',q.index),70),'Середина шкалы — 0 А. Слева дефицит, справа запас. Выберите строку для просмотра ограничения.')
 }
 if(k==='allocation')return sheet(stats([['Катушки',D.allocation.repeaters],['Группы',D.allocation.groups],['Разводка · плечи',D.allocation.assigned],['Экономия на EPO',num(D.switches.reduce((s,y)=>s+(y.saving_ma||0),0))+' мА']])+
 page(D.switches.filter(v=>match([v.signal,v.chosen,v.supply,v.target])),['Функция','Цепь','Куда','Группы','Варианты','Выбрано','Корпуса'],q=>tr([readings.signal(q.signal),readings.supply(q.supply),mono(q.target),val(q.number),val(q.options.length),mono(q.chosen),val(q.copies)],'alloc',D.switches.indexOf(q))));
 if(k==='options')return sheet(heading('Резерв аварийного останова')+bankTable()+note('Условия одновременно проверяют энергию, напряжение, ток, источник и регулятор.'));
 let key=opts.tree,x=fn[key],choices0=D.wire_choices.filter(q=>q.function===key),grps=by(choices0,'branch'),pick=D.switches.filter(o=>o.signal===key);
 const selected=D.circuits.find(c=>c.signal===key);
 const project=br=>{
    const ids=selected?.branches?.[br]||[];
    if(!ids.length||!ids.every(v=>contacts[v]))return null;
    try{return previewBranch(routeTree(ids.map(v=>contacts[v]),selected.source,routeTerminal(selected,br)).root)}
    catch{return null}
 };
 const groups=grps.map(([br,list])=>({br,list,best:list.find(x=>x.selected),preview:project(br)}));
 const peak=Math.max(1,...choices0.map(t=>t.contacts));
 const pathW=Math.max(260,...groups.map(l=>l.preview?.w||0));
 const pathX=722,ownerX=pathX+pathW+69,wall=ownerX+245;
 groups.forEach(z=>z.h=Math.max(124,z.list.length*92,(z.preview?.h||0)+50));
 const depth=groups.reduce((t,u)=>t+u.h,0),ht=Math.max(380,116+depth,112+115*pick.length),yy=ht/2+20;
 let s=txt(20,29,'Команда','zone','start')+txt(258,29,'Действие','zone','start')+
    txt(428,29,'Варианты','zone','start')+txt(pathX,29,'Контакты выбранной цепи','zone','start')+
    txt(ownerX,29,'Исполнение','zone','start')+ln(20,46,wall-20,46,'thin');
 let top=yy-depth/2,bg='',fg='';
 const actionText=names[key]?.title||x?.title||'Выход';
 const segment=(x0,y0,x1,y1,live=false)=>{
    const pivot=(x0+x1)/2;
    return path('M'+x0+' '+y0+'H'+pivot+'V'+y1+'H'+x1,'inkLink'+(live?' on':''))+
      tri(x1,y1,0,live?'var(--safe)':'var(--muted)')
 };
 fg+=group('function',rect(13,yy-54,194,108,'hotzone',0)+
    schemaInk.figure(schemaInk.signal(key),109,yy-25,1.45,'var(--accent)')+
    txt(109,yy+15,key,'tech cadBlue')+txt(109,yy+36,clipped(actionText,29),'caption'),key,actionText);
 for(const {br,list,best,preview,h} of groups){
   const mid=top+h/2,label=pathLabels[br]||br;
   bg+=segment(205,yy,254,mid);
   fg+=schemaInk.figure(schemaInk.port(br),312,mid-9,1.13)+txt(312,mid+21,label,'tech');
   for(const [n,t]of list.entries()){
     const y=mid+(n-(list.length-1)/2)*92;
     bg+=segment(372,mid,416,y,t.selected);
     const cls=t.selected?'tech g':t.eligible?'tech':'tech r',col=t.selected?'var(--safe)':t.eligible?'var(--muted)':'var(--danger)';
     const bar='<path d="M428 '+y+'h203" stroke="var(--snap)" stroke-width="4"/>'+
       '<path d="M428 '+y+'h'+(203*t.contacts/peak)+'" stroke="'+col+'" stroke-width="4"/>';
     fg+=group('decision',rect(420,y-39,239,78,'hotzone',0)+bar+txt(428,y-12,t.method,cls,'start')+
        txt(648,y-12,t.contacts,cls,'end')+txt(428,y+22,'В серии до '+t.depth,'caption','start')+
        txt(648,y+22,t.selected?'Выбран':t.eligible?'Альтернатива':'Исключён',t.selected?'copper':'caption','end'),
        D.wire_choices.indexOf(t),t.method+' · '+t.contacts+' контактов');
     if(t.selected)bg+=segment(660,y,pathX+(pathW-(preview?.w||34))/2,mid,true)
   }
   if(best){
     const mx=pathX+pathW/2,info=best.contacts+' конт.';
     const art=preview?sparkBranch(preview,mx-preview.w/2,mid):schemaInk.figure('signal',mx,mid);
     fg+=group('gotoPath',rect(pathX,mid-h/2+5,pathW,h-10,'hotzone',0)+art+
       txt(mx,mid+(preview?.h||23)/2+14,info,'copper'),key+'|'+br,label+' · '+info+' · Открыть путь');
     if(pick.length)bg+=path('M'+(mx+(preview?.w||34)/2)+' '+mid+'H'+(ownerX-35)+'V'+yy,'inkLink')
   }else fg+=schemaInk.figure('alarm',pathX+76,mid,1,'var(--hot)')+txt(pathX+110,mid+4,'Нет выбора','cadOrange','start');
   top+=h
 }
 if(!grps.length)fg+=txt(304,yy,'Нет отдельных вариантов для этой функции','caption','start');
 pick.forEach((z,j)=>{
   const cy=yy-(pick.length-1)*56+j*112,copies=z.copies||0;
   bg+=path('M'+(ownerX-35)+' '+yy+'V'+cy+'H'+ownerX,'inkLink')+tri(ownerX,cy,0,'var(--muted)');
   const roles=['no','nc'].filter(k=>z.required?.[k]>0);
   const marks=roles.map((k,i)=>schemaInk.figure(k==='no'?'open':'closed',ownerX+106+i*62,cy-17,1)+
      txt(ownerX+106+i*62,cy+5,'×'+z.required[k],'inkTag')).join('');
   const sign=copies?'coil':'signal';
   fg+=group('alloc',rect(ownerX,cy-47,218,100,'hotzone',0)+schemaInk.figure(sign,ownerX+42,cy-17)+
     txt(ownerX+42,cy+5,copies?'×'+copies:'','inkTag')+marks+
     txt(ownerX+18,cy+26,z.target,'tech cadBlue','start')+
     txt(ownerX+18,cy+45,clipped(z.chosen||'Не выбран',27),'caption','start'),D.switches.indexOf(z))
 });
 if(!pick.length)fg+=txt(ownerX,yy,'Нет назначения','caption','start');
 const accepted=grps.map(([,a])=>a.find(t=>t.selected)).filter(Boolean);
 const raw=grps.map(([,a])=>a.find(t=>t.method==='Прямой')).filter(Boolean);
 const total=items=>items.reduce((n,t)=>n+t.contacts,0);
 const summary=accepted.length&&accepted.length===grps.length?'Выбрано контактов   '+total(accepted)+
   (raw.length===accepted.length?'     ·     При прямом построении   '+total(raw):''):'';
 draw(wall,ht+36,s+bg+fg+txt(20,ht+12,summary,'tech cadBlue','start'),'Построение цепей · глубина показывает число последовательных контактов');
 viewLegend([['energised','Выбранный путь'],['inactive','Другой вариант']])
}
function bankTable(){return table(['Вариант','Номинал, кДж','Доступно, кДж','Нужно, кДж','Доступно / нужно','Запас, кДж','Секунд','Итог'],D.reserve_options.map(v=>tr([readings.signed('charge',str(v.label)),val(v.nominal/1000),val(v.available/1000),val(v.need/1000),readings.ratio(v.available,v.need,'Дж','min'),val(v.margin/1000),val(v.seconds,1),pill(v.chosen?'Расчётный':v.eligible?'Подходит':'Недостаточно',v.chosen?'info':v.eligible?'good':'bad')],'bank',v.id)))}
function battery(){
 let k=sel.battery,b=D.battery_selection,t=D.battery;
 if(gridReview.supports(k))return gridReview.board(k);
 setbar(modeBar()+spacer+(['blackout','charge'].includes(k)?inp():''));
 let top=stats([['Накопитель · расчёт',b.article],['Требуется',num(b.kj)+' кДж'],['Доступно',num(b.actual_min)+' кДж'],['Запас при '+pct(b.fraction),num(b.actual_min-b.kj)+' кДж',b.actual_min>b.kj?'goodtext':'badtext']]);
 if(k==='reserve')return sheet(top+bankTable()+heading('Питание цепей отключения')+format({'Расчётная точка':num(b.V_DC)+' В','После развязки':num(b.ps_min)+'…'+num(b.ps_max)+' В','Ток катушек, верхняя оценка':num(b.all_ma)+' мА','Наибольший наблюдённый':num(b.peak_ma)+' мА','Расчётная мощность':num(b.max_w)+' Вт','Необходимая доля энергии':pct(b.limit_fraction)})+note(b.evidence,true)+btn('Проверить отключение','plot',D.bench.find(o=>o.kind==='epo').id));
 if(k==='blackout')return sheet(top+page(D.backup_traces.filter(x=>match(x.id)),['Опыт','Под напряжением, с','Расход, кДж','Пик, Вт','Запас, кДж','Время / 600 с','600 с'],x=>tr([mono(x.id),val(x.active),val(x.kj),val(x.peak),val(x.margin),readings.ratio(x.active,600,'с','min',x.lost?'inkSoft':''),x.lost?pill('Отказ накопителя','alert'):test(x.sufficient)],'plot',x.id)));
 if(k==='agm')return sheet(stats([['Расчётный ток',num(t.current)+' А'],['15 мин',num(t.discharge_15)+' А'],['30 мин',num(t.discharge_30)+' А'],['Напряжение',num(t.U)+' В']])+heading('Внешний ИБП · AGM')+readings.agm(t)+note('Доступность энергии батареи принята по расчётной характеристике. Состояние ячеек и фактическая автономия требуют проверки изготовителем.',true)+format({'Потребление DC':num(t.Pdc)+' Вт','Полная мощность':num(t.kva)+' кВА','Требуемый средний заряд после 30 мин':num(t.recharge_worst)+' А'})+raw(t,'Расчёт батареи')+btn('Перейти к восстановлению','switch','charge'));
 if(k==='charge')return sheet(heading('Восстановление до 90 % · расчёт за 8 часов')+page(D.recharge.filter(v=>match(v)),['Сеть','ЗУ','Ёмкость','Разряд, мин','Коэф.','Остаток, А·ч','Требуется, А','За 8 ч, А·ч','Цель, А·ч','Заряд / цель','Итог'],v=>tr([num(v.grids),num(v.units),pct(v.capacity),num(v.minutes),num(v.factor),val(v.after),val(v.need),val(v.ending),val(v.target),readings.ratio(v.ending,v.target,'А·ч','min'),test(v.passed)],'recharge',D.recharge.indexOf(v))));
 return permitView.render()
}

function glyphSample(k,width=160,height=88){
 let g=syms[k];if(!g?.box||!g.draw?.length)return sub('Нет геометрии');
 let [x,y,a,b]=g.box,s=Math.min((width-14)/Math.max(.01,a-x),(height-12)/Math.max(.01,b-y),9);
 return '<svg class="sample" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'">'+glyph(k,width/2-(x+a)*s/2,height/2+(y+b)*s/2,s,true)+'</svg>'
}
const stockOrigin=cadLibrary.stockOrigin;
let indexStock,stockCards,stockSymbols,stockShapes;
function stockZone(){return (opts.linkedSigns||'all')+(opts.stockShape?'~'+opts.stockShape:'')}
function stockVisual(q){
 if(A!==stockCards||syms!==stockSymbols||!indexStock){
   indexStock=cadLibrary.lookup(A,syms,schemaInk);stockCards=A;stockSymbols=syms
 }
 return indexStock(q)
}
function equipmentLibrary(hint){
 const rows=A.map(q=>({q,...stockVisual(q)}));
 const inMode=(v,m)=>m==='review'?Boolean(v.caution):m==='all'||v.mode===m;
 const count=m=>rows.filter(t=>inMode(t,m)).length;
 const mode=Object.hasOwn(stockOrigin,opts.linkedSigns)&&count(opts.linkedSigns)?opts.linkedSigns:'all';
 opts.linkedSigns=mode;
 const repeated=new Map();
 for(const {q} of rows)if(q.article)repeated.set(q.article,(repeated.get(q.article)||0)+1);
 const choices=[['all','Все · '+rows.length],...Object.entries(stockOrigin).filter(([k])=>count(k)).map(([k,title])=>[k,title+' · '+count(k)])];
 const available=rows.filter(v=>inMode(v,mode)).map(v=>v.q);
 stockShapes=cadLibrary.shapeIndex(available,stockVisual,syms,schemaInk,esc);
 if(!stockShapes.has(opts.stockShape))opts.stockShape='';
 const shapes=[['','Все знаки · '+available.length],...stockShapes.list];
 setbar(modeBar()+combo('linkedSigns',choices,mode,'Связь с УГО')+combo('stockShape',shapes,opts.stockShape,'Знак в карточке')+spacer+inp(hint));
 const items=rows.filter(({q,signs,mode:m,reason,product,caution})=>inMode({mode:m,caution},mode)&&
   stockShapes.includes(q,opts.stockShape)&&match([q.id,q.article,q.kind,q.maker,product?.maker,q.title,reason,caution,...signs,...signs.map(k=>syms[k].title)]));
 const here=opts.cardLink?items.findIndex(v=>v.q.id===opts.cardLink):-1;
 if(here>=0)pg=Math.floor(here/90);
 return sheet(page(items,['Знак','Основание','Изготовитель','Артикул','Название','Тип'],v=>{
   const {q,mode:m,reason}=v;
   const sample=cadLibrary.row(q,v,opts.stockShape);
   const shot='<span class="stockSign" data-sign-source="'+m+'" title="'+esc(v.caution||reason)+'">'+sample+(v.caution?cadMarks.icon('flags',v.caution,'stockWarning'):'')+'</span>';
   return tr([shot,'<span class="origin-'+m+'">'+esc(stockOrigin[m])+'</span>',str(q.maker||v.product?.maker),mono(q.article)+(repeated.get(q.article)>1?'<small class="stockKey">'+esc(q.id)+'</small>':''),esc(q.title),'<span title="'+esc(q.kind)+'">'+str(v.product?.role||v.role&&reason||(Object.hasOwn(cadClasses,q.kind)?cadClasses[q.kind]:q.kind))+'</span>'],'stock',q.id)
 }),items.length+' из '+rows.length+' · '+(mode==='all'?'Артикулов '+new Set(items.map(v=>v.q.article).filter(Boolean)).size+
   ' · Проверить выводы '+items.filter(v=>v.caution).length+' · Без знака '+items.filter(v=>v.mode==='no').length:stockOrigin[mode]))
}
function cardGroups(v){
 if(!v.lines?.length)return '';
 const pin=k=>k==null?'':mono(k);
 return table(['Группа','Общий','НЗ','НО'],v.lines.map(([c,nc,no])=>
   tr([cadMarks.icon(nc&&no?'transferPair':nc?'closed':'open'),pin(c),pin(nc),pin(no)])),'stockGroups')
}
function stockDetail(q){
 const v=stockVisual(q),{signs,mode,role,reason,peer,symbol}=v,groups=v.groups||q.groups||[];
 const art=signs.length?'<div class="stockSketch'+(v.product?' catalogGroup':'')+'">'+signs.map((k,i)=>{
   const g=mode==='pins'||v.groups?groups[i]:null;
   const suffix=g?' · '+g.filter(x=>x!=null).join('–'):'';
   return '<button '+a('glyph',k)+' data-stock="'+esc(q.id)+'" data-hit="'+(opts.stockShape==='g:'+k)+'" title="'+esc(syms[k].title||k)+'">'+
     glyphSample(k,114,68)+esc((v.captions?.[i]||syms[k].title||k)+suffix)+'</button>'
 }).join('')+'</div>':role||mode==='accessory'||mode==='catalog'?div((role?schemaInk.swatch(role):cadMarks.icon(symbol))+(v.product?'':esc(reason)),'stockRole'):'';
 const message=v.caution?div(cadMarks.icon('flags')+esc(v.caution),'contactLimit'):'';
 const extra=v.product?.extra||((q.data?.ports?.contact_groups||[]).some(g=>['SEMICONDUCTOR','1SC'].includes(g.kind))?'Полупроводниковый выход':'');
 side(q.title,heading(v.product?.role||stockOrigin[mode],3)+art+(extra?div(esc(extra),'stockRole'):'')+
   message+cadProducts.links(v.product,esc)+cardGroups(v)+(peer?btn(reason,'stock',peer):'')+
   format({'Изготовитель':q.maker||v.product?.maker,'Артикул':q.article,'Карточка':q.id,'Тип':Object.hasOwn(cadClasses,q.kind)?cadClasses[q.kind]:q.kind})+cadLibrary.pins(q)+
   raw(q.specs,'Характеристики')+raw(q,'Данные библиотеки'));
 if(tab!=='parts'||sel.parts!=='stock')return;
 const row=$s('#work tr[data-a=stock]').find(n=>n.dataset.k===q.id);
 if(!row)return;
 row.setAttribute('aria-current','true');row.scrollIntoView({block:'nearest',inline:'nearest'});
 const pane=$('detail'),origin=encodeURIComponent(stockZone());
 pane.dataset.stockBase='#parts/stock'+(origin==='all'?'':'/'+origin);
 pane.dataset.stock='#parts/stock/'+origin+'/'+encodeURIComponent(q.id);
 try{history.replaceState(null,'',pane.dataset.stock)}catch{}
}
function parts(){
 let p=sel.parts,b=D.allocation||{};
 if(['matched','range','loads','stockroom'].includes(p))return apparatusLedger.board(p);
 if(p==='bodies'&&D.network.devices.length&&opts.bodySource!=='bodies')return networkParts();
 const hints={terminals:'Группа, владелец или вывод',bodies:'Корпус, функция или артикул',stock:'Изготовитель, артикул или тип',
   symbols:'Название или код УГО',resources:'Условие, назначение или артикул',power:'Шина питания'};
 if(p==='stock')return equipmentLibrary(hints[p]);
 setbar(modeBar()+(p==='symbols'?cadLibrary.familyPicker():'')+(p==='bodies'&&D.network.devices.length?combo('bodySource',[['network','Силовые аппараты'],['bodies','Релейные группы']],'bodies','Состав'):'')+inp(hints[p]));
 let z=stats([['Силовые элементы',D.network.devices.length],['Катушки повторителей',b.repeaters],['Прямые группы · источники',b.raw_contacts],['Функции времени и памяти',b.memory]]);
 if(p==='symbols'){
  let all=G.filter(cadLibrary.visible);
  const n=28,max=Math.max(1,Math.ceil(all.length/n));pg=Math.min(pg,max-1);
  return sheet(div(num(all.length)+' УГО'+spacer+btn('‹','prev','')+mono((pg+1)+' / '+max)+btn('›','next',''),'row')+div(all.slice(pg*n,pg*n+n).map(r=>'<button '+a('glyph',r.id)+'>'+glyphSample(r.id)+heading(r.title||r.id,3)+sub([r.code,cadLibrary.familyName(r.family)].filter(Boolean).join(' · '))+'</button>').join(''),'boxes'),'Готовые векторные образцы · принадлежность и статус указаны в карточке')
 }
 if(p==='resources')return sheet(page(extra.filter(v=>match([v,v.category,v.require?.duty])),['Условие','Функция и выбор','Назначение','Исполнение','Основание'],v=>{
   const q=cadResources.describe(v);
   return tr([cadResources.mark(v,q),cadResources.meaning(q),esc(v.title),mono(v.article||'—'),esc(v.source)],'resource',v.id)
 }));
 if(p==='power')return sheet(z+table(['Шина','Катушки','В','Верхняя граница, мА','ВА','Наблюдалось, мА'],D.coil_power.filter(v=>match(v)).map(v=>tr([schemaInk.supply(v.source,v.domain)+mono(v.source),val(v.bodies),val(v.volt),val(v.ma),val(v.VA),val(D.observed_power.find(x=>x.source===v.source)?.maximum_ma)],'rail',v.source)))+note('Сумма относится только к выбранным катушкам. Дежурное питание приборов, преобразователи и пусковые режимы проверяются отдельно.'));
 if(p==='terminals')return sheet(z+page(D.wire_contacts.filter(x=>match(x)),['Группа','Владелец','Номер','Выводы','Норма','От','До'],v=>tr([schemaInk.swatch((v.mechanical||v.kind)==='no'?'open':'closed')+mono(v.id),mono(v.owner),str(v.group_no),mono(v.pins?.join('–')||'Проверить'),str((v.mechanical||v.kind)==='no'?'НО':'НЗ'),mono(v.left),mono(v.right)],'contact',v.id)));
 return sheet(z+page(D.bodies.filter(x=>match(x)),['Корпус или источник','Функция','Подбор','Цепь','Группы','Ток, мА','Статус'],v=>tr([schemaInk.swatch(coil[v.id]?'coil':schemaInk.signal(v.source))+mono(v.id),esc(v.source),mono(v.article),mono(v.supply),pctx(v.assigned,v.capacity),v.article?val(v.ma):'—',pill(v.article?'Кандидат':'Входная группа',v.article?'info':'plain')],'body',v.id)),'Учётная строка источника сигнала не равна отдельному реле в закупке')
}
function physical(){
 const k=sel.physical;
 setbar(modeBar()+spacer+inp());
 if(k==='duties')return sheet(heading('Номинал, уставка и местная защита')+page(D.protections.filter(z=>match(z)),['Обозначение','Зона','Фаза','Полюса','In, А','Граница, А','ΔI','Кандидат','Состав'],x=>tr([schemaInk.swatch(schemaInk.duty(x.id))+mono(x.label),str(x.area),mono(x.phase),val(x.poles),val(x.rating),val(x.limit),str(x.need==='NONE'?'—':x.need),mono(x.candidate),test(x.passed,'По модели','Проверить')],'duty',x.id)));
 if(k==='curves')return sheet(heading('Ступени защиты')+note('Даже при наличии зазора по Ir селективность требует проверки кривых аппаратов и фактических токов КЗ.',true)+table(['Путь','Сверху','Снизу','Ir верх','Ir низ','Запас, А','Согласование'],D.grading.map((q,i)=>tr([str(q.route),readings.byTag(q.upstream),readings.byTag(q.downstream),val(q.i_up),val(q.i_down),val(q.delta),pill(q.accepted?'Подтверждено':'Открыто',q.accepted?'good':'alert')],'grading',i)))+D.grading.map(q=>div(mono(q.downstream)+sep+esc(q.reason),'roww')).join(''));
 if(k==='residual')return sheet(heading('Местная защита · проверка разрыва своей ветви')+note('Испытаны заданные уровни тока в модели. Срабатывание конкретного устройства, форма тока и время размыкания требуют подтверждения.')+page(D.residual_test.filter(q=>match(q)),['Аппарат','Ветка','Порог, мА','Испытательный ток, мА','Оценка'],x=>tr([schemaInk.swatch('rcd_sensor')+mono(x.label||x.tag||x.id),str(x.service||x.branch),str(x.limit??x.rated),str(x.ma??x.current??x.applied),test(x.passed)],'rcd',D.residual_test.indexOf(x))));
 if(k==='pe')return sheet(heading('Раздельные изолированные контуры')+table(['Область','Напряжение, В','Порог, кОм','Связь с PE','Проверка'],D.insulated.map(t=>tr([mono(t.area),num(t.voltage),num(t.limit/1000),t.ground?'Есть':'Нет',test(t.passed)])))+heading('Защитные проводники')+table(['Назначение','Путь','Проверка'],D.earth.map((t,i)=>tr([schemaInk.swatch('protective')+mono(t.id||t.name||t.service),str(t.from_pin&&t.to_pin?t.from_pin+' → '+t.to_pin:t.title||t.role||t.target),test(t.passed)],'earth',i)))+raw(D.ct_budget,'Измерительные трансформаторы'));
 if(k==='feeders'){
  let t=D.short_limit;
  return sheet(stats([['Требуемый ток КЗ',num(t.required_ka)+' кА'],['Проверяемое время',num(t.seconds)+' с'],['Тепловая граница',num(t.thermal_ka)+' кА'],['Предел времени',num(t.max_seconds,4)+' с',t.limit_exceeded?'badtext':'goodtext']])+heading('Проверка питающего кабеля')+table(['Условия','Допустимо, А','Запас к 100 А','Запас к 200 А'],D.cables.map(q=>tr([str(q.title),num(q.ampacity),...[q.load,q.thermal].map(v=>readings.headroom(v,readings.maxAbs(D.cables.flatMap(r=>[r.load,r.thermal]))))])))+note(t.criterion,true)+raw(D.voltage_limits,'Допуски выбранного оборудования'))
 }
 if(k==='ac'){
  const windows=D.voltage_limits;
  const levels=windows.flatMap(x=>[x.lo,x.hi,x.catalog_min,x.catalog_max]).filter(Number.isFinite);
  const vScale=levels.length?[Math.min(...levels),Math.max(...levels)]:null;
  const range=(a,b)=>a==null||b==null?'—':num(a)+'…'+num(b);
  const tests=windows.filter(x=>match(x)).map(x=>tr([str(x.source),mono(x.id),str(x.title),str(range(x.lo,x.hi)),str(range(x.catalog_min,x.catalog_max)),readings.span(x.catalog_min,x.catalog_max,x.lo,x.hi,'В',x.passes_range!=null,vScale),str(x.ms==null?'Длительно':num(x.ms)+' мс'),x.passes_range===null?pill('Нет данных','alert'):test(x.passes_range,'В пределах','За пределами')],'inspectRow','voltage_limits|'+windows.indexOf(x)));
  return sheet(heading('Питание аппаратов · проверка диапазона')+table(['Режим','Профиль','Назначение','Расчёт, В','По паспорту, В','Диапазон','Длительность','Итог'],tests)+note('Штрихи показывают паспортные границы. Точки показывают расчётный диапазон. Масштаб един для всех строк.')+heading('Входные условия')+table(['Режим','Фаза, В','Линейное, В','Частота, Гц','Время, мс','U','f'],D.ac_boundaries.map(t=>tr([str(t.source),t.phase.map(n=>num(n)).join('…'),t.line.map(n=>num(n)).join('…'),t.hz.map(n=>num(n)).join('…'),val(t.ms),test(t.u_pass,'В окне','Вне'),test(t.f_pass,'В окне','Вне')]))))
 }
}
function inputs(){
 const k=sel.inputs,ex=D.external,open=ex.filter(x=>!x.confirmed);
 setbar(modeBar()+spacer+inp('Смежник, назначение'));
 sheet(stats([['Интерфейсы модели',ex.length],['Есть основание',ex.length-open.length,'goodtext'],['Требуют проверки',open.length,'badtext']])+page(ex.filter(x=>match(x)&&(k==='all'||k==='unknown'&&!x.confirmed||k===x.direction||k==='rest'&&!['in','out'].includes(x.direction))),['Код','Владелец','Смысл','Направление','Среда','Подтверждение'],x=>tr([mono(x.id),str(x.owner),str(x.title),str(({in:'В щит',out:'Из щита',both:'Обмен',through:'Транзит',transit:'Транзит',outside:'Внешнее'})[x.direction]||x.direction),str(x.medium),pill(x.confirmed?'Основание есть':'Открыто',x.confirmed?'good':'alert')],'external',x.id)),'Граница ответственности · наличие сигнала в модели не означает, что внешний шкаф его выдаёт')
}
function sources(){
 const p=sel.sources;
 setbar(modeBar()+spacer+inp('Строка, текст или ID'));
 if(p==='parents')return modulesBoard();
 if(p==='evidence')return sheet(heading('Проверки по направлениям')+page(D.audit_steps.filter(x=>match(x)),['Код','Критерий','Наблюдений','Ошибок','Открыто','Результат','Ограничение'],v=>tr([readings.domain(v.id,mono(v.id),v.label),esc(v.label),num(v.checked),num(v.wrong),num(v.unknown||0),v.assessment==='procedure'?pill('Сверка'):v.assessment==='ordering_only'?pill('Только уставки','alert'):test(v.passed),str(v.risk)],'audit',v.id)));
 if(p==='tasks')return sheet(heading('Условия приёмки')+page(D.obligations.filter(v=>match(v)),['Код','Результат','Ответственный','Остаток'],x=>tr([mono(x.id),str(x.title),str(x.owner),str(x.needs)],'obligation',x.id)));
 let all=(p==='registry'?M.records:M.criteria),n=all.filter(e=>M.proof[e.id]?.scope==='предметно').length;
 sheet(stats([['Записи',all.length],['Прямая привязка',n],['Групповая',all.length-n],['Тест с наблюдением',all.filter(e=>M.proof[e.id]?.tested).length]])+
 page(all.filter(x=>match([x.id,x.row,x.text,x.area,x.locator,x.reason])),['Лист / ID','Содержание','Привязка','Этап','Проверка'],x=>{
 let q=M.proof[x.id]||{};return tr([mono(x.row?'№ '+x.row:x.id)+(x.row?'<br>'+sub(x.id):''),esc(x.text.replace(/\\/g,'').slice(0,p==='registry'?198:285)+(x.text.length>(p==='registry'?198:285)?'…':'')),readings.signed(q.scope==='предметно'?'crosshair':'stack',pill(q.scope,q.scope==='предметно'?'info':'plain')),str(q.stage),q.tested?test(q.test_ok,'Модель','Отказ'):pill('Нет опыта','alert')],'source',x.id)
 },65),p==='registry'?M.source.sheet+' · '+M.source.edition+' · прямые и смежные основания':'Оригиналы комментариев доступны в карточках')
}
function alarms(){
 if(portMap.supports(tab,sel.alarms))return portMap.board(sel.alarms);
 setbar(modeBar()+spacer+inp());
 let top=note('Результат расчёта для технической проверки. Физическое исполнение и готовность к изготовлению не подтверждены.',true);
 if(sel.alarms==='danger')return sheet(top+page(D.known_hazards.filter(z=>match(z)),['Испытание','Путь','Отказ','Обнаружен','Напряжение'],q=>tr([mono(q.id),str(q.source),str(q.event),test(q.detected),q.live==null?pill('Нет данных','alert'):readings.signed(q.live?'one':'zero',pill(q.live?'Осталось':'Снято',q.live?'bad':'good'))],'plot',q.id)));
 if(sel.alarms==='audit')return sheet(top+page(D.audit_steps.filter(q=>q.risk&&match(q)),['Код','Функция','Что проверить'],q=>tr([readings.domain(q.id,mono(q.id),q.label),str(q.label),esc(q.risk)],'audit',q.id)));
 const rows=[];
 const add=(title,fact,tab,mode)=>{if(existsTab(tab)&&workModes(tab).some(([k])=>k===mode))rows.push([title,fact,tab,mode])};
 const zero=(D.sized_recovery||[]).find(x=>x.current===0);
 const limit=zero?.limit??D.sized_meta?.limits?.[4];
 if(zero?.grid!=null&&limit!=null)add('Ввод при нулевом заряде',num(zero.grid,3)+' А при пределе '+num(limit)+' А · '+[zero.mode,zero.pole].filter(Boolean).join(' · '),'current','limits');
 const ties=(D.sized_cases||[]).filter(q=>Number.isFinite(q.tie)).sort((a,b)=>b.tie-a.tie);
 const tieLimit=D.sized_meta?.limits?.[2];
 if(ties.length&&tieLimit!=null)add('Связь секций','Максимум в контрольных режимах '+num(ties[0].tie,3)+' А при уставке '+num(tieLimit)+' А','current','control');
 const base=(D.sized_summary||[]).find(q=>q.base);
 if(base?.with_policy!=null)add('Ток заряда','Превышений до регулирования без резерва · '+num(base.with_policy)+' · '+base.family,'current','admission');
 if(D.voltage_limits?.length)add('Напряжение привода','За пределами диапазона · '+D.voltage_limits.filter(q=>q.passes_range===false).length+'     Без оценки · '+D.voltage_limits.filter(q=>q.passes_range==null).length,'physical','ac');
 if(D.grading?.length)add('Селективность','Пар без подтверждения · '+pctx(D.grading.filter(x=>x.accepted!==true).length,D.grading.length),'physical','curves');
 const pr=D.short_limit;
 if(pr?.thermal_ka!=null)add('Термическая стойкость',num(pr.thermal_ka)+' кА за '+num(pr.seconds)+' с · требуется '+num(pr.required_ka)+' кА','physical','feeders');
 if(D.known_hazards?.length){
   const a=D.known_hazards;
   add('Разрыв питания','Напряжение осталось · '+pctx(a.filter(q=>q.live===true).length,a.length)+'     Без измерения · '+a.filter(q=>q.live==null).length,'alarms','danger')
 }
 if(D.battery_selection?.fraction!=null)add('Резерв энергии','Доля энергии в расчёте · '+pct(D.battery_selection.fraction),'battery','reserve');
 if(D.external?.length)add('Внешние сигналы','Без подтверждения · '+pctx(D.external.filter(x=>!x.confirmed).length,D.external.length),'inputs','unknown');
 const pending=D.audit_steps?.filter(z=>z.risk)||[];
 if(pending.length)add('Открытые условия',pctx(pending.length,D.audit_steps.length),'alarms','audit');
 sheet(heading('Результаты и ограничения')+table(['Проверка','Результат','Данные'],rows.filter(x=>match(x)).map(([n,v,t,k])=>
   tr([esc(n),esc(v),cadButton(n+' · открыть данные','jump',t+'|'+k,t)],'jump',t+'|'+k)))+top)

}

function profile(t,k){
 if(t==='gridDetail'){
   const v=D.sized_recovery.find(z=>z.current===+k);
   return side('Заряд · '+num(v.current)+' А',format({'Источник':v.source,'Профиль':v.profile,
    'Ограничивает':v.pole,'Задано, Вт':v.rated,'Предел источника, А':v.limit,'Ток, А':num(v.grid,5),
    'Доля напряжения':v.voltage_ratio,'Доля первого БП':v.share,'Предельная мощность, Вт':v.output_w})+raw(v))
 }
 if(t==='alt'){
   const v=D.sized_alternatives.find(z=>String(z.index)===k),z=v.worst;
   return side('Раскладка № '+k,(v.permitted?pill('Исходное назначение','info'):pill('Только чувствительность','alert'))+
    (z?split(z.case,format({'Аппарат':z.service,'Полюс':z.pole,'Ток, А':num(z.amp,5),'Предел, А':z.limit,
    'Доля напряжения':z.voltage_ratio,'Доля первого БП':z.share,'Запас, А':num(-z.excess,5)})):'')+
    (v.count?split('Различия',table(['Аппарат','Закреплено','В расчёте'],Object.entries(v.changes).map(([n,b])=>tr([mono(n),mono(b.fixed),mono(b.sensitivity)])))):'')+raw(v))
 }
 const more=(title,fields,refs,detail)=>side(title,format(fields)+(refs?.length?split('Основания',cites(refs)):'')+raw(detail));
 if(t==='duty'){
  let q=DUTY[k];if(!q)return;
  let rows=D.network.devices.filter(e=>e.service===k),links=(D.actions||[]).filter(a=>rows.some(d=>d.id===a.receiver)||a.receiver===k);
  return side(powerDutyCaption(q)+' · '+q.title,format({'Принадлежность':q.zone,'Питание':q.domain,'Фаза':q.phase,'Полюса':q.poles,'Номинал, А':q.amps,'Уставка, А':q.trip,'Защита':q.protection||q.rcd})+split('Аппараты и роли',rows.map(t=>chip(powerName(t),'device',t.id)).join(''))+div(btn('Ветвь и полюса','route',k),'row')+
   (links.length?split('Воздействия',links.map(l=>chip(l.sender,'function')).join('')):'')+split('Основания',cites(q.refs))+raw(q))
 }
 if(t==='device')return showNetworkDevice(k);
 if(t==='junction'){let v=D.network.arcs.filter(e=>e.left===k||e.right===k);return side(k,v.map(x=>chip(x.device,'device')).join('')+raw(v))}
 if(t==='function'){
   let f=fn[k],e=D.logic[k]||D.signals[k],x=f||sign[k],c=mem[k];
   if(!e)return side(k,note(tracksNames[k]||'Положение аппарата в опыте'));
   let result=heading(e.title)+format({'ID':k,'Модуль':f?.module||x?.kind,'Питание':e.supply||e.domain,'Основание':e.evidence||e.state||x?.role})+
    (f?'<pre>'+esc(e.expr)+'</pre>'+((e.required||e.reset)?format({'Условие':e.required,'Сброс':e.reset}):'')+
    (circuit[k]?(tab==='battery'&&sel.battery==='logic'?permitView.pathButton(k):btn('Открыть цепь','gotoPath',k+'|SET'))+' '+btn('Отбор',reduced?'searchFn':'gotoTree',k):note('Условие развёрнуто в цепи получателя.')):'')+
    (c?split('Узел памяти',format({'Режим':c.implementation,'Задание, мс':c.ms,'Кандидат':c.device?.article,'Цепь входа':c.start,'Выход':c.output})+sub(c.limit)+raw(c,'Условия реализации')):'')+
    rows('Получает',x?.pre||[],i=>chip(i,'function'))+rows('Передаёт',x?.successors||x?.uses||[],i=>chip(i,'function'))+
    rows('Внешние стыки',x?.external||[],i=>chip(i,'external'))+
    rows('Контроль результата',x?.direct||[],i=>chip(i,'plot'))+rows('Свойства',x?.conditions||[],i=>chip(i,'property'))+split('Основания',cites(e.refs))+raw(x||e);
   return side(k,result)
 }
 if(t==='contact'){
  if(tab==='rated'){
   const p=contacts[k];
   return side(p.id,format({'Корпус':p.owner,'Группа':p.group_no,'Выводы':p.pins?.join('–')||'Уточнить','Физический тип':(p.mechanical||p.kind)==='nc'?'Размыкающий':'Замыкающий','От':p.left,'До':p.right})+
     (bodies[p.owner]?chip(p.owner,'body',p.owner):'')+chip(p.drive,'function')+raw(p))
  }
  let x=contacts[k],b=bodies[x.owner],f=D.frames.find(y=>y.seq==opts.seq)||D.frames[0],actual=drawContact(x,codeState(f));
  return side(x.id,contactSample(x,actual)+cadObservation.coilDetail(x.owner,f)+(x.released_input?note(x.projected?'Архив. Показано исходное положение по карточке. Проверка механики требует новой сборки.':'Сигнал равен 1 при отпущенном механизме.'):'')+format({'Условие в формуле':x.kind==='nc'?'Отрицание':'Прямое','Корпус':b?.id||x.owner,'Группа':x.group_no,'Выводы':x.pins?.join('–')||'Уточнить','Физический тип':(x.mechanical||x.kind)==='nc'?'Размыкающий':'Замыкающий','От':x.left,'До':x.right,'Кадр':f.seq,'Состояние':actual.closed?'Замкнут':'Разомкнут'})+chip('Корпус','body',x.owner)+chip(x.drive,'function')+raw(x))
 }
 if(t==='body'){let x=bodies[k];return side(k,schemaInk.swatch(coil[x.id]?'coil':schemaInk.signal(x.source))+heading(x.source)+cadObservation.coilDetail(x.id,tab==='rated'?null:D.frames?.find(f=>f.seq===opts.seq)||D.frames?.[0])+format({'Исполнение':x.article,'Питание':x.supply,'Цепь':x.domain,'Занято':pctx(x.assigned,x.capacity),'Включение, мс':x.make,'Возврат, мс':x.release,'Ток, мА':x.ma})+chip(x.driver,'function')+split('Плечи',x.pins.map(p=>contacts[p]?chip(p,'contact'):mono(p)).join(''))+note(x.basis)+raw(x))}
 if(t==='source'){
  const x=src[k],p=M.proof[k]||{};if(!x)return side(k,note('Сведения в составе источника'));
  const linkList=Object.entries(p.links||{}).flatMap(([kind,ids])=>ids.map(id=>names[id]?chip(id,'function'):DUTY[id]?chip(id,'duty'):events[id]?chip(id,'plot'):kind==='obligations'?chip(id,'obligation'):extra.some(q=>q.id===id)?chip(id,'resource'):D.external.some(q=>q.id===id)?chip(id,'external'):mono(id)+' '));
  return side(k,sub(x.row?M.source.edition+' · строка '+x.row:x.source)+div(esc(x.text.replace(/\\/g,'')).replace(/\n/g,'<br>'),'note')+format({'Объём':p.scope,'Статус':p.stage,'Основание':x.locator||x.source,'Наблюдений':p.observations})+split('Связано с',linkList.join(''))+rows('Проверки',p.check||[],id=>chip(id,'audit'))+rows('Остаток',p.remaining||[],line=>note(line,true))+raw(x,'Исходная запись')+raw(p,'Проверка'))
 }
 if(t==='external'){
  let x=D.external.find(q=>q.id===k);
  return side(x.title,format({'Код':x.id,'Назначение':x.purpose,'Владелец':x.owner,'Граница':x.remote,'Линия':x.line,'Среда':x.medium,'Согласование':x.confirmed?'Есть основание':'Открыто'})+(x.exclusion?note(x.exclusion,true):'')+(x.expression?chip(x.expression,'function'):'')+split('Основания',cites(x.refs))+raw(x))
 }
 if(t==='event'){
  let q=events[k],checks=q.checkpoints||q.checks;
  return side(q.title,sub(k)+div(test(q.passed,'Критерий выполнен','Отказ')+sep+esc(q.result||''),'roww')+(q.result==='выявлена потеря разрыва'?note('Разрыв не произошёл. Проверка подтвердила обнаружение аварии.',true):'')+checks.map(x=>div(test(x.passed,'✓','Ошибка')+esc(x.criterion||x.t+' мс · '+x.expr),'roww')).join('')+cites(q.refs)+raw(q))
 }
 if(t==='lane'){
  let [id,s]=k.split('|'),q=events[id],l=q.trace.filter(t=>s in t.delta);
  return side(s,heading(names[s]?.title||tracksNames[s]||s)+sub(id)+table(['мс','Уровень'],l.map(x=>tr([val(x.t),mono(+x.delta[s])])))+(names[s]?chip('К функции','function',s):'')+chip('Критерии','event',id))
 }
 if(t==='square'||t==='frame'){
  const [id,s]=k.split('|'),f=D.frames.find(x=>x.seq==id);
  if(!f)return side('Кадр '+id,note('Кадр отсутствует в этой сборке.',true));
  const bits=codeState(f),ev=events[f.scenario];
  const timing=ev&&!ev.checkpoints&&s?chip('На диаграмме','atTime',timeAnchor(f.scenario,s,f.t,f.t)):'';
  const about=s&&names[s]?chip('Показать функцию','showFn',s):'';
  const link=s&&circuit[s]&&existsTab('control')?chip('Состояние цепи','focus',k):'';
  return side('Кадр '+id,sub(f.scenario+' · '+f.t+' мс')+
   (s?heading(s+' = '+(bits[s]??'—'))+about+link:'')+timing+
   (ev?chip('Опыт','plot',f.scenario):'')+
   split('Активны',Object.keys(bits).filter(n=>bits[n]).map(n=>names[n]?chip(n,'showFn',n):mono(n)).join(' '))+raw(f))
 }
 if(t==='electric'){
  let x=D.sized_electrical[k],t=D.sized_meta;
  return side('№ '+(+k+1)+' · '+x.mode+' · '+x.area,format({'Комплект':x.family,'Нагрузка':x.profile,'Ток ЗУ':2*x.unit+' А','Ограничение':x.line+' · '+x.pole,'Запас':num(x.delta,3)+' А','U / Uном':num(x.ratio,4)})+
   table(['Линия','L1','L2','L3','N'],x.phases.map((q,i)=>tr([mono(t.refs[i]),...q.map((y,j)=>j===3&&t.neutral?.[i]==null?val(y):heat(y,j===3?t.neutral[i]:t.limits[i]))])))+sub(t.label)+raw(x))
 }
 if(t==='window'){
  let [kind,s]=k.split('|'),list=D.time_checks.filter(x=>x.kind===kind&&x.title===s);
  return side(s,sub(words[kind]||kind)+note(list[0].source)+table(['Опыт','мс','Запас'],list.map(x=>tr([mono(x.id),val(x.ms),val(x.margin)],'plot',x.id))))
 }
 if(t==='timer'){
  let [sig,d]=k.split('|'),x=D.timer_choices.find(q=>q.signal===sig&&q.device===d);
  return side(x.article,format({'Задание':x.nominal+' мс','Собственная оценка':num(x.tolerance,4)+' мс','Цепь':x.additional+' мс','Минимум':num(x.lower,4)+' мс','Максимум':num(x.upper,4)+' мс','Шаг':x.step+' мс'})+chip(sig,'function')+chip('Основание','resource',d)+raw(x))
 }
 if(t==='glyph'){
  const q=$('detail').querySelector('.stockSketch button[data-stock]')?.dataset.stock;
  const back=q?btn('К карточке','stockBack',q):'';
  let v=syms[k];return side(v.title,back+glyphSample(k,264,145)+format({'Имя':k,'Код':v.code,'Документ':v.source,'Страница':v.page||v.ref_page,'Таблица':v.table,'Пункт':v.designation,'Статус':v.ref_status})+raw(v.pins,'Точки присоединения'))
 }
 if(t==='stock'||t==='stockBack'){const q=A.find(z=>z.id===k);return q&&stockDetail(q)}
 if(t==='audit'){let x=D.audit_steps.find(z=>z.id===k);return side(x.label,format({'Просмотрено':x.checked,'Ошибки':x.wrong,'Пробелы':x.unknown,'Протокол':x.stage,'Пояснение':x.text})+
    (x.mixed?note('Совмещение источников · '+num(x.mixed),true):'')+(x.partial_outputs?.length?split('Не задан источник',x.partial_outputs.map(s=>chip(s,'feedMatrix',s)).join('')):'')+(x.risk?note(x.risk,true):'')+raw(x))}
 if(t==='obligation'){let x=D.obligations.find(r=>r.id===k);return side(x.title,note(x.needs)+sub(x.owner)+rows('Проверки',x.check,id=>chip(id,'audit'))+split('Основания',cites(x.refs)))}
 if(t==='parent'){let x=M.parents.find(v=>v.name===k),v=M.modules.find(q=>q.id===k.split(' - ').at(-1))||M.modules[M.parents.indexOf(x)];
 return side(v.title,format({'Модуль':v.id,'Редакция':x.revision,'Отпечаток':x.fingerprint})+rows('Функции',Object.keys(v.logic||{}),k=>chip(k,'function'))+rows('Распределение',v.duties||[],z=>chip(z.id,'duty'))+raw(v,'Условия модуля'))}
 if(t==='property'){let x=D.properties.find(v=>v.id===k),z=M.modules.flatMap(q=>q.properties||[]).find(q=>q.id===k);return side(x.title,format({'Условие':z?.given,'Требуется':z?.must,'Достижимость':x.feasible,'Контрпример':x.broken})+cites(x.refs)+raw(x))}
 if(t==='alloc'){let v=D.switches[k];return side(v.signal,chip('К функции','function',v.signal)+format({'Цепь':v.supply,'Назначение':v.target,'Выбрано':v.chosen,'Экономия, мА':v.saving_ma})+note(v.reason)+table(['Тип','Шт.','Ток, мА','мм'],v.options.map(z=>tr([mono(z.code),num(z.count),num(z.ma),num(z.mm)])))+raw(v))}
 if(t==='resource'){const x=extra.find(q=>q.id===k);if(!x)return;return side(x.title,cadResources.detail(x)+note(x.source)+format({'Источник':x.url})+format(x.require||{})+format(x.limits||{})+cites(x.refs)+raw(x))}
 if(t==='bank'){let v=D.reserve_options.find(e=>e.id===k);return side(v.label,format({'Номинал, Дж':v.nominal,'Потребность, Дж':v.need,'Запас, Дж':v.margin,'Работа, с':v.seconds,'Заряд, А':v.charging,'На входе, В':v.min_u,'Минимум, В':v.required_min,'От БП, Вт':v.ps_w})+note(v.source)+raw(v))}
 const moredata={rail:D.supply_map?.[k],earth:D.earth?.[k],rcd:D.residual_test?.[k],grading:D.grading?.[k],controlCase:D.sized_cases?.[k],limit:D.sized_limits?.[k],alt:D.sized_alternatives?.find(q=>q.index==k),decision:D.wire_choices?.[k],recharge:D.recharge?.[k]};
 let q=moredata[t];if(q)return side(q.title||q.label||q.signal||q.mode||q.function||'Расчёт',format(Object.fromEntries(Object.entries(q).filter(([k,v])=>typeof v!=='object')))+raw(q))
}
function jump(t,k){if(k)sel[t]=k;if(t!==tab)hide();tab=t;query='';pg=0;render();$('work').scrollTop=0;let el=document.querySelector('#nav .on');el?.scrollIntoView({block:'nearest',inline:'nearest'})}
function fire(t,k,preferred){
 if(t.startsWith('sp:'))return spaceBoard.act(t.slice(3),k);
 if(t==='permitRow')return permitView.select(+k);
 if(t==='permitPath')return permitView.follow(k);
 if(t.startsWith('cmp:'))return comparisonBoard.action(t.slice(4),k);
 if(cadAction(t,k))return;
 if(t==='section')return visitSection(k);
 if(t==='workTab')return visitWork(k);
 if(t==='visit')return visitWork(...k.split('|'));
 if(t==='located')return;
 const prev=$('detail').dataset.testId;
 if(prev&&['showFn','centerFn','quickCase','inspectTrigger','memPath','timeFn','joinFn','searchFn'].includes(t))
   rememberMeasurement(D.contract_results?.find(row=>row.id===prev));
 if(t==='tab'||t==='variant')rememberMeasurement(null);
 if(t==='axisRoute'){opts.pathAxis=k;return render()}
 if(t==='pins'){opts.showPins=!opts.showPins;opts.pathAxis='';return render()}
 if(workspaceAction(t,k))return;
 if(t==='limit'){limitDetail(+k).catch(fault);return}
 if(t==='square'||t==='frame'){
   const mark=cycle;
   return materials('state').then(()=>{if(cycle===mark)profile(t,k)}).catch(fault)
 }
 if(t==='inspectRow'){const [key,n]=k.split('|');return side(key+' · '+n,raw(D[key][n],'Данные проверки'))}
 if(t==='tab'){
   const signal=viewSignal();
   if(signal&&k!==tab){
     if(k==='decision'&&Object.hasOwn(M.branch_keys||{},signal))opts.tree=signal;
     if(k==='control'&&tab==='schedule'&&sel.schedule==='diagram'&&Object.hasOwn(M.branch_keys||{},signal)){
        if(!followSample(signal))return
     }
     if(k==='flow'&&Object.hasOwn(D.logic||{},signal))chosen=opts.center=signal;
     if(k==='control'&&Object.hasOwn(circuit||{},signal)&&opts.signal!==signal){
       opts.signal=signal;sel.control='ALL';delete opts.occurrence;opts.pathAxis=''
     }
     if(k==='branch'&&appliesTo('choices',signal)&&opts.target!==signal){opts.target=signal;opts.limb=null;opts.twig=0}
     if(k==='schedule'&&appliesTo('samples',signal)){
       carryInterval(signal);
       if(!preferred||preferred==='diagram')sel.schedule='diagram'
     }
     if(k==='memory'&&appliesTo('memory',signal)){opts.memPath=signal;delete opts.memShot}
   }
   return jump(k,preferred)
 }
 if(t==='switch')return jump(tab,k);
 if(t==='jump'){let [a,b]=k.split('|');return jump(a,b)}
 if(t==='close')return hide();
 if(t==='route'){opts.duty=k;return jump('power','part')}
 if(t==='modeFamily'){opts.family=k;return jump('current','warnings')}
 if(t==='witness'){let [id,v]=k.split('|'),r=fn[id]?.witness?.[v];if(r){delete opts.occurrence;opts.seq=r.frame;render()}return}
 if(t==='gotoPath'){let [id,v]=k.split('|');opts.signal=id;hide();return jump('control',v)}
 if(t==='ratedLine'){opts.ratedLine=k;hide();return jump('rated','ratedGrid')}
 if(t==='ctSeries'){opts.ctMode='amps';opts.ctEntry=k;hide();return jump('rated','ratedCT')}
 if(t==='originPickup'){
   const [period,coil,at]=JSON.parse(k);
   opts.feedCase=period;opts.feedPick=coil+'@'+at;opts.feedFilter='trace';hide();return jump('rated','ratedEnergy')
 }
 if(t==='pickupView'){opts.feedPick=k;opts.feedFilter='trace';hide();return jump('rated','ratedEnergy')}
 if(t==='ratedSupply'){opts.ratedSupply=k;hide();return jump('rated','ratedCurrentSteps')}
 if(t==='gotoTree'){opts.tree=k;return jump('decision','logic')}
 if(t==='focus'){let [id,v]=k.split('|');opts.seq=+id;opts.signal=v;return jump('control','SET')}
 if(t==='plot'||t==='states'){
  opts.ev=k;let mode=events[k]?.checkpoints?'bench':'local';sel.trace=mode;hide();return t==='plot'?jump('trace',mode):jump('state','timeline')
 }
 if(t==='roll'){opts.start=Math.max(0,Math.min(D.frames.length-20,opts.start+(+k)*20));return render()}
 if(t==='sigStep'){opts.startK=Math.max(0,Math.min(D.frame_signals.length-25,opts.startK+(+k)*25));return render()}
 if(t==='step'){let l=eventList();return selectTrial(l[(l.findIndex(e=>e.id===opts.ev)+l.length+(+k))%l.length].id)}
 if(t==='next'||t==='prev'){if(tab==='parts'&&sel.parts==='stock')hide();pg+=t==='next'?1:-1;return render()}
 if(t==='zoom')return zoom(+k);if(t==='fit')return fit();
 if(t==='actual'&&cam)return zoom(1/cam.scale);
 profile(t,k)
}
let reduced=false;
function reducedView(){
 const series=[
  ['sections','Секционные полюса'],['sources','Питание'],['paths','Пути'],['feeders','Отходящие линии'],
  ['cuts','Отключение'],['local','Таблицы истинности'],['properties','Свойства'],['scenarios','Сценарии'],
  ['bench','Совместное испытание'],['states','Критерии времени'],['wire_proof','Проверка соединений']];
 const rows=series.flatMap(([k,label])=>(D[k]||[]).map((record,j)=>({label,record,key:k+'|'+j,slot:j+1})));
 if(tab==='power'){
  if(sel.power==='main'&&!D.ac_plan&&!D.network?.arcs?.length)sel.power='part';
  return power()
 }
 if(tab==='logic'){
  setbar(inp('Функция, условие, сигнал'));
  return sheet(page(Object.entries(D.logic||{}).filter(z=>match(z)),['Функция','Смысл','Формула','Ответ','Основания'],([k,q])=>tr([mono(k),str(q.title),mono(q.expr),str(q.behavior||'комбинация'),cites(q.refs)],'inspectRow','logic|'+k)))
 }
 if(tab==='trace'){
  setbar(inp('Проверка или результат'));
  return sheet(stats([['Проверки',rows.length],['Успешные',rows.filter(q=>q.record.passed===true).length],['Расхождения',rows.filter(q=>q.record.passed===false).length]])+page(rows.filter(q=>match(q)),['Тип','Запись','Критерий'],v=>tr([str(v.label),mono(v.record.id??v.record.signal??v.record.service??v.slot),v.record.passed==null?str('Измерение'):test(v.record.passed,'Выполнен','Отказ')],'inspectRow',v.key)))
 }
 if(tab==='decision'){
  setbar(inp('Назначение или способ'));
  return sheet(page((D.tree||[]).filter(v=>match(v)),['Назначение','Группа','Альтернатива','Оценка'],q=>tr([mono(q.service),str(q.category),mono(q.variant||q.chosen?.article||'—'),str(q.reason||q.open||q.check)],'inspectRow','tree|'+D.tree.indexOf(q))))
 }
 if(tab==='sources'){
  setbar(inp('Поиск по тексту и ID'));
  return sheet(heading(M.source.edition+' · '+M.source.sheet)+page([...M.records,...M.criteria].filter(z=>match(z)),['ID','Строка','Основание'],q=>tr([mono(q.id),str(q.row),str(q.text)],'source',q.id)))
 }
 setbar(sub('Редакция '+M.revision));
 return sheet(heading(M.name)+note(M.summary.scope)+note(M.summary.release.scope,true)+format({'Отпечаток':M.identity,'Ядро':M.engine,'Проверен материал':M.source.edition,'SHA-256':M.source.sha256})+heading('Источники сборки')+table(['Проект','Редакция','Отпечаток'],M.parents.map(m=>tr([str(m.name),val(m.revision),mono(m.fingerprint)])))+raw(M.summary,'Сводка расчёта'))
}
function originalView(){
 const views={power,control,logic,trace,state:stateTab,clock:timers,current,decision:tree,battery,parts,physical,inputs,sources,alarms};
 if(reduced&&!['parts','state','control','power'].includes(tab)&&!(tab==='trace'&&(D.scenarios?.length||D.bench?.length)))reducedView();else views[tab]();$('work').scrollTop=0
}
async function init(){
 await workspace();
 document.title=M.name+' · '+(M.draft?'Черновик':(M.current?'':'Архив · ')+(hosted?'':'Снимок · ')+'№ '+M.build)+' · MY E3';
 $('proj').innerHTML=esc(M.name)+' '+sub('Ред. '+M.revision+(M.draft?'  ·  Черновик':(hosted?'  ·  Сборка ':'  ·  Снимок ')+M.build));
 $('identity').textContent=M.identity.slice(0,14);$('identity').title=M.identity;
 if(M.project)$('proj').title='Проект '+M.project+' · на момент открытия, редакция '+M.latest_revision+
   (M.latest_build?' · сборка '+M.latest_build:' · нет сборки');
 $('valid').innerHTML=verdict();
 if(M.variants?.length)variantSelector();
 document.addEventListener('click',e=>{let el=e.target.closest('[data-a]');if(el&&!suppress){try{fire(el.dataset.a,el.dataset.k)}catch(ex){fault(ex)}}});
 document.addEventListener('change',e=>{
  if(cadSelection(e.target))return;
  if(e.target.id==='workMode'){hide();return jump(tab,e.target.value)}
  const k=e.target.dataset.select;if(!k)return;opts[k]=['start','seq'].includes(k)?+e.target.value:e.target.value;if(k==='target'||k==='limb')opts.twig=0;pg=0;hide();render()});
 let deb=null;
 document.addEventListener('input',e=>{
   if(e.target.id!=='query')return;
   if(tab==='parts'&&sel.parts==='stock')hide();
   query=e.target.value;pg=0;opts.startK=0;clearTimeout(deb);deb=setTimeout(render,120)
 });
 document.addEventListener('keydown',e=>{if(e.key==='Escape')hide();if(e.target.matches('input,select,textarea'))return;
 if(e.key==='Enter'&&e.target.matches('g[data-a]'))fire(e.target.dataset.a,e.target.dataset.k);
 if(e.key==='0')fit();if(e.key==='+')zoom(1.25);if(e.key==='-')zoom(.8)});
 draftingSetup();navigationSetup();
 $('help').onclick=()=>side('Как читать схему',
   split('Управление',format({'Масштаб':'Поверните колесо мыши.','Перемещение':'Перетащите полотно.','Вписать':'Нажмите 0.','Все виды':'Нажмите / или Ctrl+K. Введите название либо ID.', 'Вкладки':'Наведите указатель на вкладки. Поверните колесо мыши.','Свойства':'Выберите обозначение или строку.','Закрыть панель':'Нажмите Esc.'}))+
   split('Состояние цепи','<p>Зелёная линия показывает замкнутый путь. Серая линия находится вне этого пути.</p><p>Положение контакта показано для выбранного кадра. НО и НЗ указывают нормальное положение.</p><p>Цифра справа от ветви показывает результат проверки пути. Выход функции учитывает выдержку и сброс.</p>')+
   split('Результат проверки',format({'✓ Совпало':'Модель выполнила условие проверки.','× Расхождение':'Результат модели отличается от ожидаемого.','? Нет данных':'Для вывода не хватает данных.'}))+
   note('Расчёт и моделирование не подтверждают работу изготовленного щита.',true)+
   btn('Сведения о сборке','buildInfo',''));
 const readLink=first=>{
   const [name,mode,encoded]=location.hash.slice(1).split('/');
   let zone='';if(encoded)try{zone=decodeURIComponent(encoded)}catch{}
   if(name==='power'&&mode==='part'&&Object.hasOwn(DUTY,zone))opts.duty=zone;
   if(name==='power'&&mode==='main')opts.boardPlane=zone;
   if(name==='parts'&&mode==='bodies'&&zone){opts.bodySource=zone==='bodies'?'bodies':'network';opts.netService=zone==='network'?'':zone;opts.netClass=''}
   if(name==='parts'&&mode==='stock'){
     const [origin,shape]=zone.split('~');
     opts.linkedSigns=Object.hasOwn(stockOrigin,origin)?origin:'all';
     opts.stockShape=shape||'';
     if(!first)hide();
     delete opts.cardLink;query='';pg=0;
     const key=location.hash.split('/')[3];if(key)try{opts.cardLink=decodeURIComponent(key)}catch{}
   }
   if((name==='trace'&&['bench','local'].includes(mode))||(name==='state'&&['timeline','matrix'].includes(mode))){
     delete opts.eventLink;delete opts.measurementLink;delete opts.trialAddress;delete opts.linkedTrack;
     const track=location.hash.split('/')[3];
     if(name==='trace'&&zone&&track)try{opts.linkedTrack=decodeURIComponent(track)}catch{}
     opts.trackWindow='0';
     opts.span='full';opts.cursor=null;
     if(zone)opts.trialAddress={view:name,mode,id:zone};
     if(!first)hide()
   }
   if(name==='trace'&&mode==='port'&&zone){sel.trace='local';opts.eventLink=zone}
   if(name==='trace'&&mode==='check'&&zone){sel.trace='local';opts.measurementLink=zone}
   if(name==='flow'&&mode==='output'&&Object.hasOwn(D.logic||{},zone))chosen=opts.center=zone;
   if(name==='decision'&&mode==='logic'){
     const [signal,seq]=zone.split('~');
     if(Object.hasOwn(M.branch_keys||{},signal)){
       opts.tree=signal;
       if(/^\d+$/.test(seq))opts.seq=+seq
     }
   }
   if(name==='branch'&&['plot','list'].includes(mode)){
    sel.branch=mode;opts.target=zone;opts.limb=null;opts.twig=0;
    try{opts.limb=decodeURIComponent(location.hash.split('/')[3]||'')}catch{}
   }
   if(name==='inputs'&&['all','through','tap','in','out','outside','unknown','flags','withdrawal'].includes(mode))sel.inputs=mode;
    if(name==='memory'&&['overview','path','lifecycle'].includes(mode)){
      const [signal,...shot]=zone.split('~');
      sel.memory=mode;opts.memDirect=!!signal;opts.memPath=signal;opts.memShot=shot.join('~')
    }
   if(name==='availability'&&['levels','pairs','lost','feeds'].includes(mode))sel.availability=mode;
   if(name==='joins'&&['all','gaps','paired','coupled','candidate','history','internal','crossing','routes','feedback','followup','transfer','contrast'].includes(mode)){
     sel.joins=mode;opts.joinPick=zone||'*'
   }
   if(name==='balance'&&['phase','options','paths','loads'].includes(mode)){
     sel.balance=mode;opts.acCase=zone||'all'
   }
   if(name==='progress'&&['modules','all','gaps','storage','pairs','support','response','terms'].includes(mode)){
     if(!first)hide();
     if(['all','gaps'].includes(mode)&&zone&&Object.hasOwn(rowsByKey,zone)){
      opts.focusModule='*';opts.functionLink=zone
     }else delete opts.functionLink;
     sel.progress=mode;if(mode==='response')opts.probeCase=zone
     if(mode==='terms')opts.embeddedSignal=zone||'*'
   }
    if(name==='study'&&['comparison','table','skipped','range','checks','retention','principles','physical'].includes(mode)){
      if(!first)hide();
      sel.study=mode;
      if(mode==='comparison')comparisonBoard.read(zone);
      if(mode==='checks')opts.studyFilter=['relevant','delta','negative','unknown','all'].includes(zone)?zone:'relevant';
      if(zone&&['table','skipped','retention','principles'].includes(mode))opts.trialLink=zone
    }
    if(name==='schedule'&&['diagram','matrix','windows','order','fit','guards','pulses','devices','starts','ports','bounds','candidates','ownership','deviations','replies','strokes','missed','restore','decisions'].includes(mode)){
      if(mode==='diagram'){
        const [id,time]=zone.split('~');
        opts.intervalIndex=/^\d+$/.test(id)?Number(id):null;
        opts.timeClass='all';delete opts.intervalSignal;delete opts.cursorMs;
        if(opts.intervalIndex!=null&&/^\d+$/.test(time)){opts.cursorFor=opts.intervalIndex;opts.cursorMs=Number(time)}
      }
      if(mode==='candidates')opts.candidateSignal=zone||'*';
      sel.schedule=mode;if(mode==='bounds')opts.boundsFilter=zone||'all'
    }
    if(name==='protect'&&['ladder','order','bands','limits','ct','cuts','pe','secondary','inlets'].includes(mode))sel.protect=mode;
   if(name==='current'&&['control','warnings','admission','outlets','matrix','charge','limits'].includes(mode))sel.current=mode;
    if(name==='ownership'&&['common','loss','inputs','controls','components','cascade','mount'].includes(mode)){
      if(mode==='mount')opts.mount=zone;
      sel.ownership=mode;if(zone&&['controls','cascade'].includes(mode))opts.op=zone
    }
   if(!tabs.some(x=>x[0]===name))return;
   if(name==='findings'&&['all','failed','points','fixed','retry','missing'].includes(mode)){
     if(!first)hide();
     sel.findings=mode;opts.issueLink=zone
   }
   if(name==='control'&&['ALL','BUS','NETS','SET','RESET','TRIGGER'].includes(mode)&&zone){
     const [signal,seq,...source]=zone.split('~');
     if(signal&&/^\d+$/.test(seq))opts.pathLink={signal,seq:+seq,branch:mode,source:source.join('~')}
   }
   if(name==='catalogue'&&['criteria','basis','scope','tests','matrix','other','roles','routes','experiments','comparisons','sourcePorts'].includes(mode)){
     if(!first)hide();
     if(['criteria','basis','tests'].includes(mode)&&zone)opts.criterionLink={mode,key:zone};
     if(mode==='matrix'){
      const allowed=['all',...Object.keys(statusKey),'concurrent','audit_only','in_review'];
      opts.grade=allowed.includes(zone)?zone:'all';
      if(encoded&&location.hash.split('/')[3]){
       let id='';try{id=decodeURIComponent(location.hash.split('/')[3])}catch{}
       if(M.criteria.some(c=>c.id===id))opts.criterionLink={mode:'criteria',key:id}
      }
     }
     if(mode!=='matrix'||M.criteria.length&&hasSection('contract_results'))sel.catalogue=mode;
     if(mode==='scope'){
       opts.scopeFilter='gap';
       opts.coverageArea=['internal','interface','external','construction','document','acceptance','unspecified','mixed'].includes(zone)?zone:'all';
     }
   }
   if(mode&&workModes(name).some(([k])=>k===mode))sel[name]=mode;
   if(first)tab=name;else jump(name);
 };
 readLink(true);
 window.addEventListener('hashchange',()=>readLink(false));
 await render();$('nav').querySelector('.on')?.scrollIntoView({block:'nearest',inline:'nearest'});document.body.dataset.ready=M.identity
}

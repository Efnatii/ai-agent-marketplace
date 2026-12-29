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
const div=(str,c='pad')=>'<div class="'+c+'">'+str+'</div>',heading=(t,k=2)=>'<h'+k+'>'+esc(t)+'</h'+k+'>',mono=x=>'<span class="mono">'+esc(x)+'</span>',sub=x=>'<small>'+esc(x)+'</small>',note=(x,warn=false)=>div(esc(x),'note'+(warn?' warn':'')),raw=(x,label='Данные расчёта')=>'<details><summary>'+esc(label)+'</summary><pre>'+esc(json(x))+'</pre></details>';
const format=(o)=>'<dl>'+Object.entries(o).map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>',split=(t,h)=>heading(t,3)+h,stats=items=>div(items.map(([t,v,c])=>'<div>'+sub(t)+'<b class="'+(c||'')+'">'+esc(v)+'</b></div>').join(''),'bigvals');
const table=(hd,rs,cls='')=>div('<table><thead><tr>'+hd.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+(rs.length?rs.join(''):'<tr><td colspan="'+hd.length+'">Нет строк по этому условию</td></tr>')+'</tbody></table>','wide '+cls);
const tr=(cells,t,k)=>'<tr '+(t?a(t,k):'')+'>'+cells.map(z=>'<td>'+z+'</td>').join('')+'</tr>', val=(x,n=2)=>'<span class="num">'+num(x,n)+'</span>',str=x=>esc(x??'—'),sep=' <span class="muted">·</span> ';
function page(all,heads,fn,lim=90){
 const pages=Math.max(1,Math.ceil(all.length/lim));pg=Math.max(0,Math.min(pages-1,pg));const offset=pg*lim;
 let top=div('<span>'+num(Math.min(offset+1,all.length))+'–'+num(Math.min(offset+lim,all.length))+' из '+num(all.length)+'</span>'+(pages>1?btn('‹','prev','')+mono((pg+1)+' / '+pages)+btn('›','next',''):'') ,'pager');
 return top+table(heads,all.slice(offset,offset+lim).map((x,i)=>fn(x,i+offset)),'scroll');
}
function combo(id,list,key,ttl='Выбор'){return '<select aria-label="'+esc(ttl)+'" data-select="'+id+'" id="sl_'+id+'">'+list.map(([k,n])=>'<option value="'+esc(k)+'"'+(String(k)===String(key)?' selected':'')+'>'+esc(n)+'</option>').join('')+'</select>'}
const inp=label=>'<input type="search" id="query" value="'+esc(query)+'" placeholder="'+esc(label||'Найти')+'" aria-label="Поиск">',spacer='<div class="grow"></div>';
function choices(x){return x.map(([k,n])=>btn(n,'switch',k,sel[tab]===k?'on':'')).join('')}
function setbar(s){$('bar').innerHTML=s}
function side(name,h){$('detail').hidden=false;$('detail').innerHTML='<header>'+heading(name)+spacer+btn('×','close','','','Закрыть')+'</header>'+h;$('detail').scrollTop=0}
function hide(){ $('detail').hidden=true; $('detail').innerHTML='' }
const cites=ids=>(ids||[]).map(k=>chip(k,'source',k)).join('');
function rows(title,items,fn){return items.length?split(title,items.map(fn).join('')):''}
function group(t,h,k,title){return '<g'+(t?a(t,k)+'tabindex="0" role="button"':'')+'>'+(title?'<title>'+esc(title)+'</title>':'')+h+'</g>'}
const ln=(x,y,z,w,c='wire')=>'<path d="M'+x+' '+y+'L'+z+' '+w+'" class="'+c+'"/>', path=(d,c='wire')=>'<path d="'+d+'" class="'+c+'"/>',rect=(x,y,w,h,c='unit',r=3)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" class="'+c+'"/>',dot=(x,y,r=3,c='var(--ink)')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"/>',txt=(x,y,s,c='',anchor='middle',px=14)=>'<text x="'+x+'" y="'+y+'" class="'+c+'" text-anchor="'+anchor+'" font-size="'+px+'">'+esc(s)+'</text>';
function caption(x,y,s,count=27,c='caption',anchor='middle',step=16){
 let lines=[''];for(const v of String(s).split(' ')){let t=lines.length-1;if(lines[t]&&lines[t].length+v.length>count)lines.push(v);else lines[t]+= (lines[t]?' ':'')+v}
 return lines.map((v,i)=>txt(x,y+(i-(lines.length-1)/2)*step,v,c,anchor)).join('')
}
function tri(x,y,ang=0,c='var(--ink)'){return '<path d="M0 0L-9 -4V4Z" transform="translate('+x+' '+y+')rotate('+ang+')" fill="'+c+'"/>'}
const edge=(x,y,z,w,ty='wire',col='var(--ink)')=>ln(x,y,z,w,ty)+tri(z,w,Math.atan2(w-y,z-x)*180/Math.PI,col);
function updateCam(){
 if(!cam||!$('field'))return;let v=cam;let g=$('field');
 g.setAttribute('transform','translate('+v.x+' '+v.y+')scale('+v.scale+')');
 let grid=20*v.scale;while(grid<11)grid*=2;while(grid>35)grid/=2;
 $('canvas').style.backgroundSize=grid+'px '+grid+'px';$('canvas').style.backgroundPosition=(v.x-grid/2)+'px '+(v.y-grid/2)+'px';$('mag').textContent=Math.round(v.scale*100)+' %'
}
function fit(){if(!cam||!$('canvas'))return;const e=$('canvas').getBoundingClientRect();if(!e.width||!e.height)return;
 cam.scale=Math.max(.035,Math.min(2.5,(e.width-34)/cam.w,(e.height-24)/cam.h));cam.x=(e.width-cam.w*cam.scale)*.5;cam.y=(e.height-cam.h*cam.scale)*.5;updateCam()}
function zoom(z,x,y){if(!cam||!$('canvas'))return;const r=$('canvas').getBoundingClientRect();x??=r.width/2;y??=r.height/2;let s=Math.max(.02,Math.min(12,cam.scale*z));cam.x=x-(x-cam.x)*s/cam.scale;cam.y=y-(y-cam.y)*s/cam.scale;cam.scale=s;updateCam()}
function draw(w,h,body,status){
 $('work').className='drawing';$('work').innerHTML='<div id="canvas" class="canvas"><svg aria-label="'+esc(status)+'" xmlns="http://www.w3.org/2000/svg"><g id="field">'+body+'</g></svg></div>';cam={w,h};
 $('zoom').innerHTML=btn('−','zoom','0.8')+'<span id="mag"></span>'+btn('+','zoom','1.25')+btn('Вписать','fit','');
 $('status').textContent=status;
 const b=$('canvas'); b.addEventListener('wheel',e=>{e.preventDefault();let r=b.getBoundingClientRect();zoom(Math.exp(-Math.sign(e.deltaY)*.17),e.clientX-r.left,e.clientY-r.top)},{passive:false});
 b.addEventListener('pointerdown',e=>{if(e.button>1)return;suppress=false;drag=[e.clientX,e.clientY,cam.x,cam.y,e.pointerId]});
 b.addEventListener('pointermove',e=>{if(!drag||drag[4]!==e.pointerId)return;const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
 if(Math.abs(dx)+Math.abs(dy)>4||suppress){b.setPointerCapture(e.pointerId);suppress=true;cam.x=drag[2]+dx;cam.y=drag[3]+dy;updateCam()}});
 window.onpointerup=window.onpointercancel=()=>{drag=null;setTimeout(()=>{suppress=false},0)};b.ondblclick=fit;fit()
}
function sheet(html,status='Строка открывает исходные данные и результаты проверки'){
 $('work').className='';$('work').innerHTML=div(html);$('status').textContent=status; $('zoom').innerHTML='';cam=null
}
async function unpack(id){
 const bytes=Uint8Array.from(atob($(id).textContent.trim()),c=>c.charCodeAt(0));const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
 return JSON.parse(await new Response(stream).text())
}
function fault(e){console.error(e);$('work').innerHTML=div(heading('Не удалось отобразить данные')+note(String(e.message||e),true));$('status').textContent='Ошибка отображения'}

function glyph(k,x,y,scale=2,vertical=false,col='var(--ink)'){
 const g=syms[k]; if(!g)return '';
 let yy='<g transform="translate('+x+' '+y+') scale('+scale+') '+(vertical?'scale(1 -1)':'matrix(0 1 -1 0 0 0)')+'" fill="none" stroke="'+col+'" stroke-width="'+1.65/scale+'" stroke-linecap="round" stroke-linejoin="round">';
 for(let q of g.draw){
 if(q[0]==='L')yy+='<polyline points="'+q[2].map(v=>v.join(',')).join(' ')+'"/>';
 if(q[0]==='C')yy+='<circle cx="'+q[1]+'" cy="'+q[2]+'" r="'+q[3]+'"/>'}
 return yy+'</g>'
}
function power(){
 let tabMode=sel.power;
 setbar(choices([['main','Однолинейная'],['part','Ветвь'],['all','Все назначения']])+(tabMode==='part'?combo('duty',Object.values(DUTY).map(x=>[x.id,(x.tag||x.id)+' · '+x.title]),opts.duty,'Потребитель'):tabMode==='all'?inp('Назначение, автомат, фаза'):spacer+sub('415/240 В · '+(DUTY.IN1?.frequency||'—')+' Гц')+btn('Показать ограничения','tab','alarms')));
 if(tabMode==='part')return routeView();if(tabMode==='all')return sheet(stats([['Силовые назначения',Object.keys(DUTY).length],['Элементы модели',D.network.devices.length],['Участки проводимости',D.network.arcs.length],['Граничные точки',D.network.ports.length]])+
  page(Object.values(DUTY).filter(x=>match(x)),['Марка','Назначение','Узел','Фаза','Напряжение','Полюса','In / Ir, А','Диф.'],q=>tr([mono(q.tag||q.id),str(q.title),str(q.zone),str(q.phase),str(q.domain),str(q.poles),str(q.amps)+(q.trip?' / '+q.trip:''),str(q.rcd==='NONE'?'—':q.rcd)],'duty',q.id)));
 if(!DUTY.IN1||!DUTY.IN2||!DUTY.UPS_SEND||!DUTY.UPS_LOAD||!DUTY.BUSLINK){sel.power='all';return power()}
 let w=1330,h=767,c=w/2,s='';
 const labels={LIGHT:'Рабочий свет · две группы',REPAIR:'Ремонтный свет · 12 В',SPZ_BACKUP:'СПЗ · резерв',SPZ_MAIN:'СПЗ · основное',IO_BACKUP:'Ввод-вывод · резерв',IO_MAIN:'Ввод-вывод · основное'};
 let t=DUTY.BUSLINK;
 function block(x,y,ww,a1,a2,style='unit'){return rect(x-ww/2,y-24,ww,48,style)+txt(x,y-3,a1,'title')+txt(x,y+15,a2,'caption')}
 for(const [side,k]of [[-1,'IN1'],[1,'IN2']]){
  let x=c+side*290,dd=DUTY[k],inward=-side,ang=side<0?180:0;
  s+=group('duty',ln(x,40,x,67)+tri(x,53,90)+glyph('breaker',x,83,2,true)+ln(x,99,x,164)+txt(x,22,dd.title,'title')+txt(x+side*28,80,dd.tag+'  ·  '+dd.poles+'P','tech',side<0?'end':'start')+txt(x+side*28,99,'In '+dd.amps+'   Ir = IrN '+dd.trip+' А','caption',side<0?'end':'start')+rect(x-14,67,28,32,'hotzone'),k,dd.title);
  s+=txt(x+side*32,151,'СЕКЦИЯ '+(side<0?'I':'II'),'zone',side<0?'end':'start')+ln(x,163,x,483,'wire bus')+dot(x,168,4);
  s+=edge(c+side*116,79,x+inward*13,79,'control','var(--violet)');
  const rows=Object.values(DUTY).filter(d=>d.zone===dd.zone&&['feeder','spare','test_light'].includes(d.class)).sort((a,b)=>Number(a.tag.slice(2))-Number(b.tag.slice(2)));
  rows.forEach((q,i)=>{
   let y=206+50*i,j=x+side*81,last=x+side*146;
   let p=dot(x,y)+ln(x,y,j-side*16,y)+glyph('breaker',j,y)+edge(j+side*16,y,last,y)+txt(j,y-12,q.tag,'tech')+txt(j,y+18,q.phase+' · '+q.amps+' А','caption');
   const z=last+side*11,d=side<0?'end':'start',title=labels[q.id]||q.title;
   p+=txt(z,y-1,title,'',d,14)+txt(z,y+15,(q.rcd&&q.rcd!=='NONE'?'ΔI · '+q.rcd[0]+' '+q.rcd.slice(1)+' мА':'')+(q.id==='CLIMATE'?'    3L + N':''),'caption',d);
   p+=rect(Math.min(x,x+side*362),y-20,355,41,'hotzone');s+=group('duty',p,q.id,q.title);
  });
 }
 s+=group('function',block(c,79,232,'Релейный АВР','Перенос · ручной возврат','here'),'ARMED');
 s+=group('duty',ln(c-290,168,c-96,168)+glyph('breaker',c-80,168)+ln(c-64,168,c+64,168)+glyph('contact_no',c+80,168)+ln(c+96,168,c+290,168)+txt(c-100,149,t.tag+' · '+t.amps+' А · Ir '+t.trip+' А','tech')+txt(c+80,149,'Контактор · 4P','tech')+txt(c-80,192,'Резервный разрыв','caption')+txt(c+80,192,'Быстрый разрыв','caption')+rect(c-158,132,316,65,'hotzone'),t.id,t.title);
 s+=edge(c,103,c,152,'control','var(--violet)');
 s+=group('function',block(c,261,224,'Аварийный останов','Команда · резерв 24 В','unit'),'EPO_ARM');
 s+=group('duty',edge(c-290,261,c-112,261)+dot(c-290,261)+txt(c-201,249,(DUTY.EP_A?.tag||'')+' · БП I','tech'),'EP_A');
 s+=group('duty',edge(c+290,261,c+112,261)+dot(c+290,261)+txt(c+201,249,(DUTY.EP_B?.tag||'')+' · БП II','tech'),'EP_B');
 s+=group('function',txt(c,323,'Выбор пути','zone')+txt(c,342,'Два привода · через 0','caption'),'PATH_ARM');
 let x=c-290,y=430;
 s+=group('duty',dot(x,y)+ln(x,y,x+48,y)+glyph('breaker',x+64,y)+ln(x+80,y,x+120,y)+txt(x+61,y-14,DUTY.UPS_SEND.tag,'tech'),'UPS_SEND');
 for(const k of [-1,1]){
  let px=c+k*170;const key=k<0?'UPS_SEND':'UPS_LOAD';
  s+=group('duty',dot(px,430,3)+dot(px-27*k,390,2.6)+dot(px-27*k,470,2.6)+ln(px,430,px-22*k,397)+ln(px-27*k,390,c+k*80,390)+ln(px-27*k,470,c,470)+txt(px+k*19,384,'I','tech')+txt(px+k*19,471,'II','tech')+txt(px,448,'I–0–II','caption')+rect(px-43,370,86,116,'hotzone'),key);
 }
 s+=group('duty',rect(c-80,366,160,48,'unit')+txt(c,388,'ИБП','title')+txt(c,405,'Внешняя система','caption'),'UPS_SEND');
 s+=txt(c,456,'Ремонтный обход','caption');
 s+=group('duty',path('M'+(c+170)+' 430h53v109H'+(c+164))+
 glyph('breaker',c+148,539)+txt(c+148,523,DUTY.UPS_LOAD.tag,'tech')+ln(c+132,539,c+32,539)+glyph('contact_no',c+16,539)+txt(c+16,523,'Рабочий','tech')+ln(c,539,c-97,539)+glyph('contact_no',c-113,539)+txt(c-113,523,'Резервный','tech')+path('M'+(c-129)+' 539H'+(c-217)+'V604')+rect(c-221,507,450,58,'hotzone'),'UPS_LOAD');
 s+=path('M'+(c-82)+' 285H'+(c-238)+'V497H'+(c+148),'control')+edge(c+148,497,c+148,510,'control','var(--violet)')+edge(c+16,497,c+16,510,'control','var(--violet)')+edge(c-113,497,c-113,510,'control','var(--violet)');
 s+=txt(c,590,'Защищённая шина · 240 В','zone')+ln(130,604,w-130,604,'wire bus')+dot(c-217,604,4);
 let leg=Object.values(DUTY).filter(x=>x.zone==='U');
 leg.forEach((x,i)=>{let z=130+i*(w-260)/Math.max(1,leg.length-1);s+=group('duty',dot(z,604)+ln(z,604,z,625)+glyph(x.class==='isolated'?'fuse':'breaker',z,641,2,true)+edge(z,657,z,679)+txt(z+24,645,x.tag,'tech','start')+
 caption(z,702,labels[x.id]||({REGULAR:'Питание приводов',PROTECTED:'Автоматика · GS-U'})[x.id]||x.title,25,'title')+rect(z-81,613,162,110,'hotzone'),x.id,x.title)});
 s+=txt(18,751,'Главные потоки энергии   /   Выберите ветвь для просмотра полюсов, условий и проводников','caption','start')+txt(w-18,751,'Положение УГО условное','caption','end');
 draw(w,h,s,'Укрупнённый вид · все '+Object.keys(DUTY).length+' назначений доступны на вкладке «Все назначения»')
}
function routeView(){
 const k=opts.duty,x=DUTY[k],arcs=D.network.arcs.filter(q=>q.service===k);
 if(!arcs.length)return sheet(heading((x.tag||k)+' · '+x.title)+note(x.reference||'Нет отдельных участков проводимости')+(x.service&&DUTY[x.service]?btn('Перейти к узлу · '+DUTY[x.service].title,'duty',x.service):'')+note('Самостоятельная ветвь отсутствует в графе. Условия показаны в составе связанного аппарата.'));
 const outgoing=new Map(by(arcs,z=>z.left)),incoming=new Map(by(arcs,z=>z.right));
 const joint=n=>outgoing.get(n)?.length!==1||incoming.get(n)?.length!==1;
 const rows=[],seen=new Set();
 for(let t of [...arcs.filter(e=>joint(e.left)),...arcs]){
  if(seen.has(t.id))continue;
  const row=[];while(t&&!seen.has(t.id)){seen.add(t.id);row.push(t);t=joint(t.right)?null:outgoing.get(t.right)[0]}
  rows.push(row)
 }
 const longest=Math.max(...rows.map(r=>r.length)),dx=Math.max(433,Math.round(870/longest)),w=dx*longest+304,h=154+rows.length*106;
 const kinds={fuse:'Предохранитель',return:'Возврат',neutral:'Нейтраль',protective:'Защитный проводник',diode:'Диод',transfer:'Перевод',rcd:'Дифзащита',breaker:'Автомат',current_sensor:'Измерение',contactor:'Контактор',limiter:'Ограничитель',switch:'Коммутация',shunt:'Расцепитель'};
 let s=txt(30,36,(x.tag||k)+'  ·  '+x.title,'title','start')+txt(30,61,x.domain+'   /   '+x.phase+'   /   '+arcs.length+' уч.','caption','start')+txt(w-30,61,'Одинаковая марка обозначает одну сеть','caption','end');
 rows.forEach((row,i)=>{
  const step=(w-304)/row.length,y=135+i*106;
  const port=(cx,n)=>group('junction',rect(cx-112,y-17,224,34,'panel')+txt(cx,y+4,n,'tech'),n,n);
  s+=port(152,row[0].left);
  row.forEach((q,j)=>{
   const a=152+step*j,z=a+step,m=(a+z)/2,dev=devices[q.device],lab=dev?.label||q.device;
   const cond=q.gate?q.gate+' = '+(q.when===true?'1':q.when===false?'0':String(q.when??'—')):kinds[q.kind]||q.kind;
   s+='<g data-arc="'+esc(q.id)+'">'+ln(a+112,y,m-82,y)+ln(m+82,y,z-112,y)+
    group('device',rect(m-82,y-20,164,40,'unit')+txt(m,y+4,q.device,'tech')+txt(m,y-30,lab,'caption')+txt(m,y+39,cond,'small'),q.device,lab+' · '+q.left+' → '+q.right)+'</g>'+port(z,q.right)
  });
 });
 draw(w,h,s,'Проводимость · независимые пути в отдельных строках · щелчок по сети показывает все примыкания')
}
function arcTable(id,service=true){
 let rows=D.network.arcs.filter(x=>service?x.service===id:x.device===id);
 return table(['От','До','Условие'],rows.map(x=>tr([mono(x.left),mono(x.right),esc(x.gate?x.gate+' = '+x.when:x.kind)],'device',x.device)))
}

const codeState=f=>Object.fromEntries(D.frame_signals.map((s,i)=>[s,parseInt(f.flags.slice(2*i,2*i+2),16)]));
function drawContact(q,st){
 const a=coil[q.owner],enabled=!!st[q.drive],engaged=a?!!st[a.supply]&&enabled!==!!a.invert:enabled;
 return {closed:engaged===((q.mechanical||q.kind)==='no'),engaged}
}
function routeTree(edges,from,to){
 let byStart=new Map,reverse=new Set([to]),arr=edges.slice();
 for(let i=0;i<arr.length+1;i++)for(let t of arr)if(reverse.has(t.right))reverse.add(t.left);
 arr=arr.filter(e=>reverse.has(e.right));for(let e of arr){if(!byStart.has(e.left))byStart.set(e.left,[]);byStart.get(e.left).push(e)}
 function downstream(n,stop){let seen=new Map([[n,0]]),q=[n];for(let k of q){if(k===stop)continue;for(let t of byStart.get(k)||[])if(!seen.has(t.right)){q.push(t.right);seen.set(t.right,seen.get(k)+1)}}return seen}
 function series(v){return{type:'s',children:v,w:v.reduce((s,q)=>s+q.w,0),h:Math.max(0,...v.map(x=>x.h))}}
 function atom(q){return{type:'a',wire:q,w:Math.max(112,Math.max(q.drive.length*8,(q.owner+' '+(q.pins||[]).join('–')).length*6.6)+18),h:95}}
 let lim=0;
 function part(n,z){if(++lim>arr.length*3+5)throw Error('Не удалось разложить ветвь '+n);
  if(n===z)return series([]);const out=byStart.get(n);if(!out?.length)throw Error('Обрыв '+n);
  if(out.length===1)return series([atom(out[0]),part(out[0].right,z)]);
  let maps=out.map(e=>downstream(e.right,z));
  let shared=[...maps[0].keys()].filter(k=>maps.every(t=>t.has(k))).sort((aa,bb)=>maps.reduce((p,t)=>p+t.get(aa)-t.get(bb),0));
  if(!shared.length)throw Error('Нет общей точки у ветвей');
  let joint=shared[0],sub=out.map(q=>series([atom(q),part(q.right,joint)]));
  return series([{type:'p',children:sub,w:Math.max(...sub.map(z=>z.w))+38,h:sub.reduce((s,t)=>s+t.h,0)},part(joint,z)])
 }
 let root=part(from,to);return{root,arr}
}
function control(){
 let q=circuit[opts.signal]||D.circuits[0];opts.signal=q.signal;
 let br=Object.keys(q.branches||{SET:1});if(!br.includes(sel.control))sel.control=br[0];
 let kind=sel.control,items=D.frames,frame=items.find(x=>x.seq==opts.seq)||items[0],state=codeState(frame);
 let v=fn[q.signal];let opts1=D.circuits.map(x=>[x.signal,x.signal+' · '+(fn[x.signal]?.title||'')]);
 let list=items.map(x=>[x.seq,'#'+x.seq+'   '+x.scenario+'   '+num(x.t)+' мс']);
 setbar(combo('signal',opts1,q.signal,'Функция')+choices(br.map(k=>[k,{SET:'Включить',RESET:'Снять',TRIGGER:'Взвод'}[k]||k]))+combo('seq',list,frame.seq,'Состояние')+btn('Формула','function',q.signal)+btn('Найти 1','witness',q.signal+'|on')+btn('Найти 0','witness',q.signal+'|off'));
 const target=kind==='SET'?q.request:kind==='RESET'?q.reset:q.trigger;
 let edges=(q.group?q.points:q.branches?.[kind]||[]).map(k=>contacts[k]),all;
 try{all=routeTree(edges,q.source,target)}catch(e){
 return sheet(heading(q.signal+' · '+v.title)+table(['От','Группа','До','Состояние'],edges.map(f=>tr([mono(f.left),mono(f.owner),mono(f.right),test(drawContact(f,state).closed,'Замкнут','Разомкнут')],'contact',f.id))),'Разветвлённый граф · электрические концы')}
 let tree=all.root,live=new Set(),reverse=new Set([target]);
 if(q.supply==='DRY'||state[q.supply])live.add(q.source);
 for(let i=0;i<=all.arr.length;i++)for(let t of all.arr)if(drawContact(t,state).closed){
    if(live.has(t.left))live.add(t.right);if(live.has(t.right))live.add(t.left);
    if(reverse.has(t.right))reverse.add(t.left)
 }
 let active=live.has(target),width=Math.max(880,tree.w+424),height=Math.max(tree.h+218,402),mx=height/2+12,left=(width-tree.w-165)/2;
 let s=txt(30,34,q.signal,'zone','start')+txt(30,60,v.title,'title','start')+txt(width-29,33,'Кадр '+frame.seq+'   ·   '+num(frame.t)+' мс','tech','end')+txt(width-29,57,frame.scenario,'caption','end');
 const wire=(x,y,z,w,on)=>ln(x,y,z,w,on?'wire live':'wire dead');
 function branch(t,x,y){
  let o='';
  if(t.type==='s'){for(let p of t.children){o+=branch(p,x,y);x+=p.w}return o}
  if(t.type==='p'){
    let py=y-t.h/2,a=null,b=null;
    for(let q0 of t.children){
      let cy=py+q0.h/2,l=x+(t.w-q0.w)/2,r=l+q0.w;
      a??=cy;b=cy;o+=ln(x+8,cy,l,cy)+branch(q0,l,cy)+ln(r,cy,x+t.w-8,cy);py+=q0.h
    }
    return o+ln(x+8,a,x+8,b)+ln(x+t.w-8,a,x+t.w-8,b)+ln(x,y,x+8,y)+ln(x+t.w-8,y,x+t.w,y)+dot(x+8,y)+dot(x+t.w-8,y)
  }
  let q0=t.wire,k=drawContact(q0,state),cx=x+t.w/2,on=live.has(q0.left)&&k.closed&&reverse.has(q0.right),color=on?'var(--safe)':k.closed?'var(--ink)':'var(--ghost)';
  let z=rect(x+5,y-40,t.w-10,82,'hotzone')+wire(x,y,cx-19,y,on)+wire(cx+19,y,x+t.w,y,on)+
     (k.closed?ln(cx-19,y,cx+19,y,on?'wire live':'wire')+dot(cx-7,y,3,color)+dot(cx+7,y,3,color):glyph('contact_no',cx,y,2.375,false,color))+
     txt(cx,y-16,q0.drive,'tech')+txt(cx,y+22,(q0.mechanical||q0.kind)==='nc'?'НЗ':'НО','caption')+
     txt(cx,y+38,q0.owner+(q0.pins?.length?' · '+q0.pins.join('–'):' · '+q0.group_no),'small');
  return group('contact',z,q0.id,q0.id+' · '+q0.left+' → '+q0.right)
 }
 let end=left+tree.w+62;let dest=kind==='SET'?q.signal:kind==='TRIGGER'?'Фронт':'Отмена';
 s+=txt(30,mx-22,q.supply,'tech','start')+txt(30,mx+25,q.source,'small','start')+wire(30,mx,left,mx,active)+dot(30,mx)+branch(tree,left,mx)+wire(left+tree.w,mx,end,mx,active);
 let mark=mem[q.signal];let out=(active?'block':'unit');
 s+=group('function',rect(end,mx-29,163,58,out)+txt(end+81,mx-6,dest,'tech')+txt(end+81,mx+15,active?'Путь замкнут':'Путь разомкнут','caption'),q.signal);
 if(q.back)s+=wire(end+163,mx,width-26,mx,active)+dot(width-26,mx)+txt(width-26,mx+50,q.back,'small','end');
 else s+=txt(end+81,mx+50,'Сухой выход','caption');
 s+=txt(30,height-47,'Функция '+q.signal+' = '+state[q.signal]+(mark?'   /   '+mark.implementation:''),'title','start')+
 txt(30,height-21,'Зелёный · проводящий путь     /     Серый · разрыв     /     НО и НЗ определяют нормальное положение','caption','start');
 draw(width,height,s,'Состояние контактов · '+all.arr.length+' элементов пути · результат команды учитывает питание, выдержку и сброс')
}
function logic(){
 let p=sel.logic;setbar(choices([['all','Функции'],['signals','Входы'],['cross','Зависимости'],['cells','Память и время'],['proof','Свойства']])+spacer+inp('Имя, функция, основание'));
 let cov=D.coverage||{},top=stats([['Функции · проверены',pctx(cov.formal,cov.total)],['Собственное условие',pctx(cov.separate,cov.total)],['Входы · 0 и 1',pctx(cov.input_exercised,cov.inputs)],['Между модулями',pctx(cov.seen,cov.interfaces)]]);
 let res='';
 if(p==='all')res=page(D.function_map.filter(x=>match([x.signal,x.module,x.title,x.expr,x.refs,x.pre])),['Модуль','Сигнал','Назначение','Формула','0 и 1','Цепь','Условия'],x=>tr([mono(x.module),mono(x.signal),str(x.title),mono(x.expr),test(x.on_off),test(x.wire),val(x.direct.length+x.conditions.length,0)],'function',x.signal));
 if(p==='signals')res=page(D.input_map.filter(x=>match(x)),['Сигнал','Что измеряет','Роль','Цепь','Состояния','Зависимостей'],x=>tr([mono(x.signal),str(x.title),str(x.kind),mono(x.domain),test(x.exercised,'0 и 1','Один уровень'),num(x.uses.length)],'function',x.signal));
 if(p==='cross')res=page(D.joins.filter(x=>match(x)),['Откуда','Передатчик','Куда','Получатель','00','01','10','11'],x=>tr([mono(x.first),chip(x.source,'function'),mono(x.second),chip(x.sink,'function'),...x.observed.map(n=>val(n,0))]));
 if(p==='proof')res=page(D.properties.filter(x=>match(x)),['Код','Что проверено','Итог'],x=>tr([mono(x.id),str(x.title),test(x.passed,'Подтверждено','Конфликт')],'property',x.id));
 if(p==='cells')res=page(D.cell_plan.filter(x=>match(x)),['Сигнал','Реализация','Источник','Выдержка','Кандидат','Независимый тест'],x=>tr([mono(x.signal),str(x.implementation),mono(x.supply),x.ms?num(x.ms)+' мс':'—',mono(x.device?.article||'Релейный узел'),test(D.cell_proof.find(v=>v.signal===x.signal)?.passed,'Пройден','Сбой')],'function',x.signal));
 sheet(top+res,'Выберите сигнал для перехода к его условию, проверкам и электрической цепи')
}

const words={transfer:'Перенос и возврат',sync:'Нет синхронизма',sync_path:'Нет измерения синхронизма',fast_stuck:'Отказ контактора',cb_stuck:'Отказ автомата',both_stuck:'Отказ пары',lost_watch:'Отказ пары и сторожа',neutral:'Сваривание N',stop:'STOP при пуске',fire:'Пожар при пуске',drive_loss:'Потеря привода',feedback:'Конфликт положений',measure_open:'Ошибка измерения',measure_back:'Возврат измерения',epo:'Аварийный останов',cold:'Холодный пуск',off:'Без вводов',start:'Пуск от II',auto:'Нет автопуска',blackout:'600 с от АКБ',blackout_stop:'Останов на АКБ',blackout_cap:'Потеря накопителя',blackout_ups:'Отказ ИБП'};
const tracksNames={A:'Секция I',B:'Секция II',K:'Контактор секции',Qa:'Ввод I замкнут',Qb:'Ввод II замкнут',Qc:'Секция замкнута',VEP:'Питание EPO',VDRV:'Питание приводов',VIT:'Питание АВР',V24:'Питание 24 В',LOAD:'Напряжение шины',Main:'Основной разрыв',Reserve:'Резервный разрыв',Qout:'Выходной автомат',PAR:'Параллель',CROSS:'Подпитка',M3_CLOSE:'Команда M3',M3_OPEN:'Отключение M3',FAST_RUN:'Команда KM3',STILL_LIVE:'Напряжение осталось',EM_STOP:'Аварийный останов',EPO_ARM:'Допуск EPO',YV_A:'Минимум I',YV_B:'Минимум II',YV_C:'Минимум секции'};
const eventList=()=>sel.trace==='bench'?D.bench:D.scenarios;
function trace(){
 const arr=eventList();let item=arr.find(x=>x.id===opts.ev)||arr[0]; opts.ev=item.id;
 const select=combo('ev',arr.map(x=>[x.id,x.title+(x.profile?' · '+x.profile:'')]),opts.ev,'Сценарий');
 setbar(choices([['bench','Общий стенд'],['local','Логика']])+btn('‹','step','-1')+select+btn('›','step','1')+btn('Критерии','event',item.id)+spacer+btn('Состояния','states',item.id));
 let trace=item.trace,changes={},sample=sel.trace==='bench',wide=1280,base=235,end=wide-66,w=end-base,y=111,duration=Math.max(1,item.duration);
 for(let e of trace)for(const [k,r]of Object.entries(e.delta))(changes[k]??=[]).push([e.t,r]);
 let lanes=uniq([...(sample?item.kind==='epo'?['EM_STOP','EPO_ARM','MAIN_OUT','Main','Reserve','Qout','LOAD','STILL_LIVE','REPO_CH1','REPO_CH2','VDRV','VIT']:['A','Qa','B','Qb','ARMED','M3_CLOSE','Qc','FAST_RUN','K','M1_CLOSE','M2_CLOSE','PAR','FAST_STOP','M3_OPEN','YV_C','LOAD']:item.checked||[]),...Object.keys(changes)]).filter(i=>changes[i]||i in (item.terminal||{}));
 if(!lanes.length)lanes=Object.keys(item.terminal||{});
 let step=34,h=y+step*lanes.length+57, danger=item.result==='выявлена потеря разрыва'||!item.passed;
 let s=txt(19,25,item.title,'title','start')+txt(19,51,item.id+'  /  '+(item.result||item.boundary||'').slice(0,93),danger?'r':'caption','start')+txt(wide-42,24,'Время · мс','tech','end');
 const x0=t=>base+w*t/duration;
 for(let t=0;t<=10;t++){
  let x=x0(duration*t/10);s+=ln(x,y-20,x,h-40,'thin')+txt(x,y-29,num(duration*t/10,1),'small')
 }
 for(let pp of item.parallel||[]){let x=x0(pp.begin);s+='<rect x="'+x+'" width="'+Math.max(1,x0(pp.end??duration)-x)+'" y="'+(y-17)+'" height="'+(h-y-29)+'" fill="var(--hot)" opacity=".13"/>';s+=txt(x,h-17,'Параллель '+num(pp.ms)+' мс','warn')}
 for(const k of lanes){
    let arr0=changes[k]||[],on=0,start=0,g='';
    for(const [time,v]of [...arr0,[duration,null]]){
      let xa=x0(start),xb=x0(time),yy=on?y-9:y+8;
      if(on)g+='<rect x="'+xa+'" y="'+(y-9)+'" width="'+Math.max(.6,xb-xa)+'" height="17" fill="'+((k==='PAR'||k==='STILL_LIVE'||k==='CROSS')?'var(--hot)':'var(--safe)')+'" opacity=".12"/>';
      g+=ln(xa,yy,xb,yy,on?'wire live':'wire dead')+(v!=null&&v!=on?ln(xb,y+8,xb,y-9,'wire'):'');
      on=v;start=time
    }
    let label=tracksNames[k]||k;
    let z=txt(19,y+5,label,'tech','start')+g+rect(5,y-15,wide-10,30,'hotzone');
    s+=group('lane',z,item.id+'|'+k,k+' · '+arr0.map(a=>a[0]+' мс → '+a[1]).join(' · '));y+=step
 }
 draw(wide,h,s,item.id+' · '+(item.checkpoints||item.checks).length+' проверок · выберите дорожку для точных моментов')
}
function stateTab(){
 let ss=sel.state,ff=opts.filt||'',sources=D.frame_signals,frame=D.frames[opts.start||0]||D.frames[0];
 let kk=ss==='matrix'?sources.filter(x=>qstr(x+' '+(names[x]?.title||'')).includes(qstr(query))):[];
 if(ss==='timeline'){
  const e=events[opts.ev]||D.bench[0];setbar(choices([['matrix','Матрица'],['timeline','Изменения']])+combo('ev',[...D.bench,...D.scenarios].map(x=>[x.id,x.id+' · '+x.title]),e.id,'Опыт')+btn('Осциллограмма','plot',e.id));
  return sheet(heading(e.title)+page(e.trace,['Время, мс','Появились','Сняты'],r=>tr([val(r.t,0),...[1,0].map(v=>Object.entries(r.delta).filter(([a,b])=>Number(b)===v).map(([k])=>chip(k,'lane',e.id+'|'+k)).join(' '))])),'Фронты и спады по расчётной шкале')
 }
 let span=25,win=20,limit=Math.max(0,kk.length-span),id=Math.min(limit,opts.startK||0);
 setbar(choices([['matrix','Матрица'],['timeline','Изменения']])+btn('↑','sigStep','-1')+btn('↓','sigStep','1')+inp('Поиск сигнала')+spacer+btn('‹','roll','-1')+combo('start',D.frames.map((r,i)=>[i,'#'+r.seq+' · '+r.scenario]),opts.start,'Первый кадр')+btn('›','roll','1'));
 const strip=D.frames.slice(opts.start,opts.start+win);
 if(!kk.length){sheet(note('Совпадений нет'));return}
 let list=kk.slice(id,id+span),h=119+29*list.length,width=316+win*47,s=txt(15,29,'Сигнал  /  Кадр модели','zone','start')+txt(width-32,29,'1 · активен        0 · снят','caption','end');
 strip.forEach((f,i)=>{let x=275+47*i,c=codeState(f);
   s+=group('frame',txt(x+21,69,'#'+f.seq,'tech'),f.seq,f.scenario+' · '+f.t+' мс');
   list.forEach((k,j)=>{let y=83+j*29; s+=group('square',rect(x,y,43,26,c[k]?'block':'unit',2)+txt(x+21,y+18,c[k]?'1':'0',c[k]?'tech g':'caption'),f.seq+'|'+k,f.scenario+' · '+f.t+' мс · '+k)})
 });
 list.forEach((k,i)=>s+=group('function',txt(17,101+i*29,k,'tech','start')+rect(10,83+i*29,255,26,'hotzone'),k,names[k]?.title));
 draw(width,h,s,'Сигналы '+(id+1)+'–'+(id+list.length)+' из '+kk.length+'  ·  '+D.frames.length+' различных состояний. Кадры могут принадлежать разным опытам.')
}
function timers(){
 const p=sel.clock,z=D.measured_windows||{};
 setbar(choices([['matrix','Диапазоны'],['each','Все интервалы'],['catalog','Выбор выдержек'],['pulse','Граница импульса']])+spacer+inp('Событие или сценарий'));
 const top=stats([['Профили аппаратов',z.profiles],['Измеренные интервалы',z.samples],['Вне окна',z.deviations,z.deviations?'badtext':'goodtext'],['Разрыв потерян',z.failures,'badtext']]);
 if(p==='matrix')return sheet(top+page(D.time_matrix.filter(a=>match([a,words[a.kind]])),['Опыт','Событие','Мин, мс','Макс, мс','Получено','Перейти к опыту'],t=>tr([str(words[t.kind]||t.kind),str(t.title),val(t.min),val(t.max),t.measured===t.samples?pill(pctx(t.measured,t.samples),'good'):pill(pctx(t.measured,t.samples),'bad'),(t.first?chip('Мин','plot',t.first):'')+(t.last?chip('Макс','plot',t.last):'')], 'window',t.kind+'|'+t.title)),z.criterion);
 if(p==='each')return sheet(top+page(D.time_checks.filter(q=>match(q)),['Сценарий','Событие','Начало','Конец','Δ, мс','От','До','Запас','Итог'],q=>tr([mono(q.id),str(q.title),val(q.begin),val(q.end),val(q.ms),val(q.minimum),val(q.maximum),val(q.margin),pill(q.state,q.state==='проверено'?'good':q.state==='измерено'?'plain':'bad')],'plot',q.id)));
 if(p==='catalog')return sheet(top+page((D.timer_choices||[]).filter(q=>match(q)),['Узел','Тип','Режим','Задание','Шаг','Нижняя','Верхняя','Статус'],q=>tr([mono(q.signal),mono(q.article),str(q.mode),val(q.nominal),val(q.step),val(q.lower,3),val(q.upper,3),pill(q.chosen?'Кандидат':q.eligible?'Запасной':'Отсеян',q.chosen?'info':q.eligible?'plain':'alert')],'timer',q.signal+'|'+q.device)),'Границы учитывают заданную добавку на контактную цепь. Требуется проверка реальных аппаратов.')
 return sheet(heading('Привод · непрерывный импульс')+note('Пауза прекращает отсчёт. Интервалы по разные стороны разрыва не складываются.')+table(['Интервалы, мс','Сумма','Непрерывно','Строго больше','Допуск','Тест'],D.pulse_boundary.map(q=>tr([mono(q.pattern.join(' + ')),val(q.total),val(q.longest),val(q.limit),test(q.qualifies,'Да','Нет'),test(q.passed,'Пройден','Ошибка')]))))
}

function heat(x,t){return '<span class="pill mono '+(x>t?'bad':x>.95*t?'alert':x===0?'plain':'good')+'">'+num(x)+'</span>'}
function current(){
 let k=sel.current;
 const zones=D.sized_meta,subs=D.sized_summary;
 setbar(choices([['control','Контрольные режимы'],['warnings','Превышения'],['admission','Остаток'],...(D.outlet_limits?[['outlets','Розетки']]:[]),['matrix','Все сочетания'],['charge','Разрешение ЗУ'],['limits','Предел ИБП']])+spacer+(['matrix','warnings','charge'].includes(k)?combo('family',[['*','Все варианты'],...subs.map(q=>[q.family,q.family])],opts.family,'Расчётный состав')+inp('Режим, линия'):''));
 const base=subs.find(q=>q.base),rows=D.sized_cases;let top=stats([['Вводы · Ir / IrN',zones.limits[0]+' А'],['Секция · Ir / IrN',zones.limits[2]+' А'],['Сочетаний',num(D.sized_electrical.length)],['Превышения до ограничения ЗУ',base.with_policy,'badtext']]);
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
  let count=0,errors=0;
  const tasks=D.sized_limits.filter(v=>v.family===base.family&&v.load!=='ЗП');
  const rows=tasks.flatMap(v=>{
   const group=D.sized_electrical.filter(z=>z.family===v.family&&z.mode===v.mode&&z.area===v.grid&&z.profile===v.load&&z.allowed);
   const over=group.filter(x=>!x.passed);
   const live=group.filter(x=>v.total!==null&&2*x.unit<=v.total);
   count+=live.length;errors+=live.filter(x=>!x.passed).length;
   if(!over.length&&v.safe)return [];
   const residue=live.some(x=>!x.passed)?'Превышение':v.safe?'Заряд ограничен':'Остаётся при 0 А';
   return [tr([str(v.grid),mono(v.mode),mono(v.load),str(v.key),val(v.base_margin,3),mono(over.map(x=>num(x.unit*2)).join(' · ')),v.total===null?pill('Нет запаса','bad'):val(v.total),pill(residue,!v.safe||live.some(x=>!x.passed)?'bad':'alert')],'limit',D.sized_limits.indexOf(v))]
  });
  return sheet(stats([['Рабочие режимы',tasks.length],['Нельзя при 0 А',tasks.filter(v=>!v.safe).length,'badtext'],['Проверено с лимитом ЗУ',count],['Из них превышений',errors,errors?'badtext':'goodtext']])+
   heading('Что остаётся после ограничения заряда')+note('Каждая строка объединяет один режим сети, климата и нагрузки. Показаны только случаи с дефицитом тока. Ноль в графе «Лимит» запрещает заряд. «Нет запаса» означает, что этого недостаточно.')+
   table(['Сеть','Режим','Нагрузка','Ограничивает','Запас при 0 А','Задания с превышением, А','Лимит, А','Итог'],rows)+
   heading('Назначения нагрузки')+table(['Код','Условия'],M.modules.flatMap(m=>(m.modes||[]).filter(q=>q.category==='panel').map(q=>tr([mono(q.values.CODE),str(q.title)]))))+
   note('Проверен основной состав без резервных потребителей. Фактический канал регулирования ЗУ требует подтверждения. Автоматического отключения нагрузки по этой таблице нет.',true),'Оценка на заданных уровнях заряда · дополнительные случаи на вкладке «Все сочетания»')
 }
 let card=table(['Состав','Всего','С превышением','При нулевом заряде','Без резерва и с лимитом ЗУ'],subs.map(x=>tr([str(x.family)+(x.base?' '+pill('Основной','info'):''),val(x.total),val(x.over),val(x.no_charge),pill(x.with_policy,'bad')],'modeFamily',x.family)));
 if(k==='control')return sheet(top+heading('Сечение режимов · RMS, А')+note('Ниже — расчёт с выбранным резервом. Последняя графа показывает наиболее нагруженный полюс секционного аппарата. Два ввода одной нагрузки не суммируются.')+
 table(['ИБП, Вт','Заряд, А','Розетки, А','L1','L2','L3','N','Ввод','Секция','Климат'],rows.map((x,i)=>tr([val(x.w),val(x.charge),val(x.socket),...x.line.map(v=>heat(v,zones.limits[0])),heat(x.source,zones.limits[0]),heat(x.tie,zones.limits[2]),heat(x.load,zones.limits[3])],'controlCase',i)))+
 heading('Исходная нагрузка и чувствительность')+card+note('Фильтр рабочего состава исключает резервный профиль ЗП и задания заряда выше заданного предела. Наличие свободного тока проверяется отдельно для каждого режима.',true));
 if(k==='limits')return sheet(top+heading('Исчезновение ввода II · предел нагрузки внешнего ИБП')+table(['Заряд, А','Ток, А','Предел выхода, Вт','Запас к 5 кВт, Вт','Требуемый КПД','Допуск'],D.sized_recovery.map(x=>tr([val(x.current),heat(x.grid,zones.limits[0]),val(x.output_w),val(x.delta),x.eta_min==null?'Недостижим':pct(x.eta_min),test(x.possible,'Да','Нет')])))+note('Предел определяется по фазе и входной мощности. Полный запрет заряда сам по себе не устраняет перегрузку при 5 кВт.',true));
 const filter=x=>(opts.family==='*'||x.family===opts.family)&&match([x.mode,x.profile,x.line,x.load,x.area,x.grid,x.key]);
 if(k==='charge')return sheet(top+page(D.sized_limits.filter(filter),['Состав','Режим','Сеть','Профиль','Ограничивает','При 0 А','Задание, А','Запас, А'],x=>tr([str(x.family),mono(x.mode),str(x.grid),mono(x.load),str(x.key),val(x.base_margin),x.total==null?pill('Нет запаса','bad'):val(x.total),val(x.margin)],'limit',D.sized_limits.indexOf(x))),'Заряд общий на два ЗУ. Условие вентиляции для каждой батареи проверяется отдельно.');
 let list=D.sized_electrical.filter(x=>filter(x)&&(k==='matrix'||x.allowed&&x.profile!=='ЗП'&&!x.passed));
 return sheet(top+page(list,['Состав','Режим','Сеть','Нагрузка','ЗУ, А',...zones.refs,'Запас, А'],v=>tr([str(v.family),mono(v.mode),str(v.area),mono(v.profile),str(2*v.unit),...v.peak.map((z,i)=>heat(z,zones.limits[i])),val(v.delta)],'electric',D.sized_electrical.indexOf(v)),80),'Максимум каждого полюса рассчитывается отдельно. Выберите режим для просмотра фаз и нейтрали.')
}
function tree(){
 const k=sel.decision;
 setbar(choices([['logic','Выражения'],['allocation','Реле'],['phases','Фазы'],['options','Источники']])+spacer+
 (k==='logic'?combo('tree',D.circuits.filter(k=>!k.group).map(q=>[q.signal,q.signal+' · '+fn[q.signal].title]),opts.tree,'Узел'):k==='options'?'':inp('Поиск варианта')));
 if(k==='phases'){
  let x=D.sized_phase_meta;
  return sheet(stats([['Перебрано',D.sized_alternatives.length],['Укладываются',x.fit,'badtext'],['Число контрольных режимов',x.labels.length]])+note(x.text,true)+page(D.sized_alternatives.filter(o=>match(o)),['№','Переносы · оценка',...x.labels,'Нарушения'],q=>tr([mono(q.index),str(Object.entries(q.changes).map(([k,x])=>k+' '+x.fixed+' → '+x.sensitivity).join(', ')||'Исходное'),...q.margin.map(v=>pill(num(v),v<0?'bad':'good')),val(q.violations)],'alt',q.index),70),'Запас в амперах. Менять присоединения вне компилятора нельзя.')
 }
 if(k==='allocation')return sheet(stats([['Катушки',D.allocation.repeaters],['Группы',D.allocation.groups],['Разводка · плечи',D.allocation.assigned],['Экономия на EPO',num(D.switches.reduce((s,y)=>s+(y.saving_ma||0),0))+' мА']])+
 page(D.switches.filter(v=>match([v.signal,v.chosen,v.supply,v.target])),['Функция','Цепь','Куда','Группы','Варианты','Выбрано','Корпуса'],q=>tr([mono(q.signal),mono(q.supply),mono(q.target),val(q.number),val(q.options.length),mono(q.chosen),val(q.copies)],'alloc',D.switches.indexOf(q))));
 if(k==='options')return sheet(heading('Резерв аварийного останова')+bankTable()+note('Условия одновременно проверяют энергию, напряжение, ток, источник и регулятор.'));
 let key=opts.tree,x=fn[key],choices0=D.wire_choices.filter(q=>q.function===key),grps=by(choices0,'branch'),pick=D.switches.filter(o=>o.signal===key);
 const na=grps.reduce((n,[k,a])=>n+a.length,0),ht=Math.max(430,155+110*(na-1)+38*Math.max(0,grps.length-1),132*pick.length+90),wall=1290;
 let s=txt(26,25,'ВХОДНОЕ УСЛОВИЕ','zone','start')+txt(325,25,'ПОСТРОЕНИЕ','zone','start')+txt(562,25,'ОЦЕНКА','zone','start')+txt(837,25,'ПРИНЯТО','zone','start')+txt(1055,25,'ОБОРУДОВАНИЕ','zone','start');
 const node=(x,y,w,a1,a2,cc='unit')=>rect(x,y-34,w,68,cc)+txt(x+w/2,y-5,a1,'tech')+txt(x+w/2,y+16,a2,'caption');
 let yy=ht/2,top=90,bg='',fg='';
 fg+=group('function',node(18,yy,217,key,'Показать условие','here'),key);
 for(const [br,options] of grps){
   let mid=top+55*(options.length-1),label=({SET:'Включить',RESET:'Снять',TRIGGER:'Взвод'})[br]||br;
   bg+=path('M235 '+yy+'H273V'+mid+'H323','wire');fg+=node(323,mid,146,label,options.length+' вариант.');
   let best=options.find(y=>y.selected);
   for(let q of options){
      bg+=path('M469 '+mid+'H511V'+top+'H562','wire');
      fg+=group('decision',node(562,top,187,q.method,q.contacts+' конт. · глубина '+q.depth,q.selected?'block':q.eligible?'unit':'failure'),D.wire_choices.indexOf(q));
      if(q.selected)bg+=path('M749 '+top+'H793V'+mid+'H833','wire live');
      top+=110
   }
   fg+=group('gotoPath',node(833,mid,151,key,(best?.contacts||0)+' конт.','block'),key+'|'+br);
   bg+=path('M984 '+mid+'H1017V'+yy,'wire');top+=38
 }
 if(!grps.length)fg+=txt(345,yy,'Прямое питание или единая группа · отдельного отбора нет','caption','start');
 pick.forEach((z,j)=>{let cy=yy-(pick.length-1)*56+j*112;bg+=path('M1017 '+yy+'V'+cy+'H1055','wire');fg+=group('alloc',node(1055,cy,215,z.target+' · '+z.copies+' шт.',(z.chosen||'Не выбран').slice(0,27),'here'),D.switches.indexOf(z))});
 if(!pick.length)fg+=txt(1095,yy,'Исполнитель','tech','start');
 draw(wall,ht,bg+fg,'Сохранённые альтернативы · зелёный путь выбран · щелчок открывает критерий')
}
function bankTable(){return table(['Вариант','Номинал, кДж','Доступно, кДж','Нужно, кДж','Запас, кДж','Секунд','Итог'],D.reserve_options.map(v=>tr([str(v.label),val(v.nominal/1000),val(v.available/1000),val(v.need/1000),val(v.margin/1000),val(v.seconds,1),pill(v.chosen?'Расчётный':v.eligible?'Подходит':'Недостаточно',v.chosen?'info':v.eligible?'good':'bad')],'bank',v.id)))}
function battery(){
 let k=sel.battery,b=D.battery_selection,t=D.battery;
 setbar(choices([['reserve','Останов · 24 В'],['blackout','Потеря вводов'],['agm','АКБ ИБП'],['charge','Заряд'],['logic','Разрешения']])+spacer+(['blackout','charge'].includes(k)?inp():''));
 let top=stats([['Накопитель · расчёт',b.article],['Требуется',num(b.kj)+' кДж'],['Доступно',num(b.actual_min)+' кДж'],['Запас при '+pct(b.fraction),num(b.actual_min-b.kj)+' кДж',b.actual_min>b.kj?'goodtext':'badtext']]);
 if(k==='reserve')return sheet(top+bankTable()+heading('Питание цепей отключения')+format({'Расчётная точка':num(b.V_DC)+' В','После развязки':num(b.ps_min)+'…'+num(b.ps_max)+' В','Ток катушек, верхняя оценка':num(b.all_ma)+' мА','Наибольший наблюдённый':num(b.peak_ma)+' мА','Расчётная мощность':num(b.max_w)+' Вт','Необходимая доля энергии':pct(b.limit_fraction)})+note(b.evidence,true)+btn('Проверить отключение','plot',D.bench.find(o=>o.kind==='epo').id));
 if(k==='blackout')return sheet(top+page(D.backup_traces.filter(x=>match(x.id)),['Опыт','Под напряжением, с','Расход, кДж','Пик, Вт','Запас, кДж','600 с'],x=>tr([mono(x.id),val(x.active),val(x.kj),val(x.peak),val(x.margin),x.lost?pill('Отказ накопителя','alert'):test(x.sufficient)],'plot',x.id)));
 if(k==='agm')return sheet(stats([['Расчётный ток',num(t.current)+' А'],['15 мин',num(t.discharge_15)+' А'],['30 мин',num(t.discharge_30)+' А'],['Напряжение',num(t.U)+' В']])+heading('Внешний ИБП · AGM')+note('Доступность энергии батареи принята по расчётной характеристике. Состояние ячеек и фактическая автономия требуют проверки изготовителем.',true)+format({'Потребление DC':num(t.Pdc)+' Вт','Полная мощность':num(t.kva)+' кВА','Требуемый средний заряд после 30 мин':num(t.recharge_worst)+' А'})+raw(t,'Расчёт батареи')+btn('Перейти к восстановлению','switch','charge'));
 if(k==='charge')return sheet(heading('Восстановление до 90 % · расчёт за 8 часов')+page(D.recharge.filter(v=>match(v)),['Сеть','ЗУ','Ёмкость','Разряд, мин','Коэф.','Остаток, А·ч','Требуется, А','За 8 ч, А·ч','Цель, А·ч','Итог'],v=>tr([num(v.grids),num(v.units),pct(v.capacity),num(v.minutes),num(v.factor),val(v.after),val(v.need),val(v.ending),val(v.target),test(v.passed)],'recharge',D.recharge.indexOf(v))));
 return sheet(heading('Раздельное разрешение двух групп')+note('Каждая группа использует свой сигнал вентиляции. Общий запрет снимает оба разрешения. Исполнение сигналов на границе отдельно от логики.')+table(['Связь','Стоп','Запас','Первая','Вторая','Ожидается','Результат','Тест'],D.sized_dispatch_permit.map(t=>tr([t.comm,t.stop,t.headroom,t.first,t.second].map(v=>mono(+v)).concat([mono(t.expected.map(Number).join('  ')),mono(t.actual.map(Number).join('  ')),test(t.passed)]))),'scroll'),'Выходы · разрешение I / разрешение II / запрет ускоренного заряда')
}

function glyphSample(k,width=160,height=88){
 let g=syms[k];if(!g?.box)return '';
 let [x,y,a,b]=g.box,s=Math.min((width-14)/Math.max(.01,b-y),(height-12)/Math.max(.01,a-x),9);
 return '<svg class="sample" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'">'+glyph(k,width/2+(y+b)*s/2,height/2-(x+a)*s/2,s)+'</svg>'
}
function parts(){
 let p=sel.parts,b=D.allocation;
 setbar(choices([['bodies','Назначены'],['symbols','УГО'],['stock','Каталог'],['resources','Подбор'],['terminals','Группы'],['power','По питанию']])+spacer+inp('Позиция, артикул или УГО'));
 let z=stats([['Силовые элементы',D.network.devices.length],['Катушки повторителей',b.repeaters],['Прямые группы · источники',b.raw_contacts],['Функции времени и памяти',b.memory]]);
 if(p==='symbols'){
  let all=G.filter(x=>match([x.id,x.code,x.title,x.family,x.source]));
  const n=28,max=Math.max(1,Math.ceil(all.length/n));pg=Math.min(pg,max-1);
  return sheet(div(num(all.length)+' УГО'+spacer+btn('‹','prev','')+mono((pg+1)+' / '+max)+btn('›','next',''),'row')+div(all.slice(pg*n,pg*n+n).map(r=>'<button '+a('glyph',r.id)+'>'+glyphSample(r.id)+heading(r.title||r.id,3)+sub([r.code,r.family].filter(Boolean).join(' · '))+'</button>').join(''),'boxes'),'Готовые векторные образцы · принадлежность и статус указаны в карточке')
 }
 if(p==='stock')return sheet(heading('Библиотека MY E3 · '+A.length+' карточек')+page(A.filter(x=>match([x.id,x.article,x.kind,x.maker,x.title])),['Изготовитель','Артикул','Название','Тип'],x=>tr([str(x.maker),mono(x.article),esc(x.title),str(x.kind)],'stock',x.id)));
 if(p==='resources')return sheet(heading('Кандидаты из технических условий проекта')+page(extra.filter(v=>match(v)),['Условие','Назначение','Исполнение','Источник и ограничение'],v=>tr([mono(v.id),esc(v.title),mono(v.article),esc(v.source)],'resource',v.id)));
 if(p==='power')return sheet(z+table(['Шина','Катушки','В','Верхняя граница, мА','ВА','Наблюдалось, мА'],D.coil_power.filter(v=>match(v)).map(v=>tr([mono(v.source),val(v.bodies),val(v.volt),val(v.ma),val(v.VA),val(D.observed_power.find(x=>x.source===v.source)?.maximum_ma)],'rail',v.source)))+note('Сумма относится только к выбранным катушкам. Дежурное питание приборов, преобразователи и пусковые режимы проверяются отдельно.'));
 if(p==='terminals')return sheet(z+page(D.wire_contacts.filter(x=>match(x)),['Группа','Владелец','Номер','Выводы','Норма','От','До'],v=>tr([mono(v.id),mono(v.owner),str(v.group_no),mono(v.pins?.join('–')||'Проверить'),str((v.mechanical||v.kind)==='no'?'НО':'НЗ'),mono(v.left),mono(v.right)],'contact',v.id)));
 return sheet(z+page(D.bodies.filter(x=>match(x)),['Корпус или источник','Функция','Подбор','Цепь','Группы','Ток, мА','Статус'],v=>tr([mono(v.id),esc(v.source),mono(v.article),mono(v.supply),pctx(v.assigned,v.capacity),v.article?val(v.ma):'—',pill(v.article?'Кандидат':'Входная группа',v.article?'info':'plain')],'body',v.id)),'Учётная строка источника сигнала не равна отдельному реле в закупке')
}
function physical(){
 const k=sel.physical;
 setbar(choices([['duties','Уставки'],['curves','Селективность'],['residual','Дифзащита'],['pe','PE и IT'],['feeders','Вводы и КЗ'],['ac','Напряжение']])+spacer+inp());
 if(k==='duties')return sheet(heading('Номинал, уставка и местная защита')+page(D.protections.filter(z=>match(z)),['Обозначение','Зона','Фаза','Полюса','In, А','Граница, А','ΔI','Кандидат','Состав'],x=>tr([mono(x.label),str(x.area),mono(x.phase),val(x.poles),val(x.rating),val(x.limit),str(x.need==='NONE'?'—':x.need),mono(x.candidate),test(x.passed,'По модели','Проверить')],'duty',x.id)));
 if(k==='curves')return sheet(heading('Ступени защиты')+note('Даже при наличии зазора по Ir селективность требует проверки кривых аппаратов и фактических токов КЗ.',true)+table(['Путь','Сверху','Снизу','Ir верх','Ir низ','Запас, А','Согласование'],D.grading.map((q,i)=>tr([str(q.route),mono(q.upstream),mono(q.downstream),val(q.i_up),val(q.i_down),val(q.delta),pill(q.accepted?'Подтверждено':'Открыто',q.accepted?'good':'alert')],'grading',i)))+D.grading.map(q=>div(mono(q.downstream)+sep+esc(q.reason),'roww')).join(''));
 if(k==='residual')return sheet(heading('Местная защита · проверка разрыва своей ветви')+note('Испытаны заданные уровни тока в модели. Срабатывание конкретного устройства, форма тока и время размыкания требуют подтверждения.')+page(D.residual_test.filter(q=>match(q)),['Аппарат','Ветка','Порог, мА','Испытательный ток, мА','Оценка'],x=>tr([mono(x.label||x.tag||x.id),str(x.service||x.branch),str(x.limit??x.rated),str(x.ma??x.current??x.applied),test(x.passed)],'rcd',D.residual_test.indexOf(x))));
 if(k==='pe')return sheet(heading('Раздельные изолированные контуры')+table(['Область','Напряжение, В','Порог, кОм','Связь с PE','Проверка'],D.insulated.map(t=>tr([mono(t.area),num(t.voltage),num(t.limit/1000),t.ground?'Есть':'Нет',test(t.passed)])))+heading('Защитные проводники')+table(['Назначение','Путь','Проверка'],D.earth.map((t,i)=>tr([mono(t.id||t.name||t.service),str(t.from_pin&&t.to_pin?t.from_pin+' → '+t.to_pin:t.title||t.role||t.target),test(t.passed)],'earth',i)))+raw(D.ct_budget,'Измерительные трансформаторы'));
 if(k==='feeders'){
  let t=D.short_limit;
  return sheet(stats([['Требуемый ток КЗ',num(t.required_ka)+' кА'],['Проверяемое время',num(t.seconds)+' с'],['Тепловая граница',num(t.thermal_ka)+' кА'],['Предел времени',num(t.max_seconds,4)+' с',t.limit_exceeded?'badtext':'goodtext']])+heading('Проверка питающего кабеля')+table(['Условия','Допустимо, А','Запас к 100 А','Запас к 200 А'],D.cables.map(q=>tr([str(q.title),num(q.ampacity),num(q.load),pill(num(q.thermal),q.thermal>=0?'good':'bad')])))+note(t.criterion,true)+raw(D.voltage_limits,'Допуски выбранного оборудования'))
 }
 if(k==='ac'){
  const windows=D.voltage_limits;
  const range=(a,b)=>a==null||b==null?'—':num(a)+'…'+num(b);
  const tests=windows.filter(x=>match(x)).map(x=>tr([str(x.source),mono(x.id),str(x.title),str(range(x.lo,x.hi)),str(range(x.catalog_min,x.catalog_max)),str(x.ms==null?'Длительно':num(x.ms)+' мс'),x.passes_range===null?pill('Нет данных','alert'):test(x.passes_range,'В пределах','За пределами')],'inspectRow','voltage_limits|'+windows.indexOf(x)));
  return sheet(heading('Питание аппаратов · проверка диапазона')+table(['Режим','Профиль','Назначение','Расчёт, В','По паспорту, В','Длительность','Итог'],tests)+note('Для наличия превышения достаточно выхода за любую границу. Отсутствие паспортного диапазона оставляет результат открытым.',true)+heading('Входные условия')+table(['Режим','Фаза, В','Линейное, В','Частота, Гц','Время, мс','U','f'],D.ac_boundaries.map(t=>tr([str(t.source),t.phase.map(n=>num(n)).join('…'),t.line.map(n=>num(n)).join('…'),t.hz.map(n=>num(n)).join('…'),val(t.ms),test(t.u_pass,'В окне','Вне'),test(t.f_pass,'В окне','Вне')]))))
 }
}
function inputs(){
 const k=sel.inputs,ex=D.external,open=ex.filter(x=>!x.confirmed);
 setbar(choices([['all','Все'],['unknown','Не подтверждены'],['in','Входы'],['out','Выходы'],['rest','Другие']])+spacer+inp('Смежник, назначение'));
 sheet(stats([['Интерфейсы модели',ex.length],['Есть основание',ex.length-open.length,'goodtext'],['Требуют проверки',open.length,'badtext']])+page(ex.filter(x=>match(x)&&(k==='all'||k==='unknown'&&!x.confirmed||k===x.direction||k==='rest'&&!['in','out'].includes(x.direction))),['Код','Владелец','Смысл','Направление','Среда','Подтверждение'],x=>tr([mono(x.id),str(x.owner),str(x.title),str(({in:'В щит',out:'Из щита',both:'Обмен',through:'Транзит',transit:'Транзит',outside:'Внешнее'})[x.direction]||x.direction),str(x.medium),pill(x.confirmed?'Основание есть':'Открыто',x.confirmed?'good':'alert')],'external',x.id)),'Граница ответственности · наличие сигнала в модели не означает, что внешний шкаф его выдаёт')
}
function sources(){
 const p=sel.sources;
 setbar(choices([['registry',M.source.edition],['risks','Критерии · '+M.criteria.length],['tasks','Группы'],['evidence','Проверки'],['parents','Наследование']])+spacer+inp('Строка, текст или ID'));
 if(p==='parents')return sheet(heading('Общая сборка · '+M.modules.length+' модулей')+note('Каждый модуль закреплён за конкретной редакцией. Изменение одного из родителей требует новой проверки.')+page(M.parents.filter(v=>match(v)),['Проект','Редакция','Отпечаток'],q=>tr([esc(q.name),str(q.revision),mono(q.fingerprint.slice(0,22))],'parent',q.name))+raw(M.settings,'Параметры поиска')+raw(M.source,'Версия источника'));
 if(p==='evidence')return sheet(heading('Проверки по направлениям')+page(D.audit_steps.filter(x=>match(x)),['Код','Критерий','Наблюдений','Ошибок','Результат','Ограничение'],v=>tr([mono(v.id),esc(v.label),num(v.checked),num(v.wrong),test(v.passed),str(v.risk)],'audit',v.id)));
 if(p==='tasks')return sheet(heading('Условия приёмки')+page(D.obligations.filter(v=>match(v)),['Код','Результат','Ответственный','Остаток'],x=>tr([mono(x.id),str(x.title),str(x.owner),str(x.needs)],'obligation',x.id)));
 let all=(p==='registry'?M.records:M.criteria),n=all.filter(e=>M.proof[e.id]?.scope==='предметно').length;
 sheet(stats([['Записи',all.length],['Прямая привязка',n],['Групповая',all.length-n],['Тест с наблюдением',all.filter(e=>M.proof[e.id]?.tested).length]])+
 page(all.filter(x=>match([x.id,x.row,x.text,x.area,x.locator,x.reason])),['Лист / ID','Содержание','Привязка','Этап','Проверка'],x=>{
 let q=M.proof[x.id]||{};return tr([mono(x.row?'№ '+x.row:x.id)+(x.row?'<br>'+sub(x.id):''),esc(x.text.replace(/\\/g,'').slice(0,p==='registry'?198:285)+(x.text.length>(p==='registry'?198:285)?'…':'')),pill(q.scope,q.scope==='предметно'?'info':'plain'),str(q.stage),q.tested?test(q.test_ok,'Модель','Отказ'):pill('Нет опыта','alert')],'source',x.id)
 },65),p==='registry'?M.source.sheet+' · '+M.source.edition+' · прямые и смежные основания':'Оригиналы комментариев доступны в карточках')
}
function alarms(){
 setbar(choices([['issues','Ограничения'],['danger','Отказы разрыва'],['audit','Остатки проверок'],['meta','Сборка']])+spacer+inp());
 let top=note('Результат расчёта для технической проверки. Физическое исполнение и готовность к изготовлению не подтверждены.',true);
 if(sel.alarms==='danger')return sheet(top+page(D.known_hazards.filter(z=>match(z)),['Испытание','Путь','Отказ','Обнаружен','Напряжение'],q=>tr([mono(q.id),str(q.source),str(q.event),test(q.detected),pill(q.live?'Осталось':'Снято',q.live?'bad':'good')],'plot',q.id)));
 if(sel.alarms==='meta')return sheet(heading('MY E3 · '+M.name)+format({'Сборка':M.build,'Редакция':M.revision,'Сформировано':M.at,'Результат':M.identity,'Ядро':M.engine,'Актуальность при экспорте':M.current?'Родители соответствуют':'Пересобрать','Приёмка шкафа':'Нет'})+raw(M.summary,'Все показатели сборки')+raw(M.drift,'Изменения родителей'));
 if(sel.alarms==='audit')return sheet(top+page(D.audit_steps.filter(q=>q.risk&&match(q)),['Код','Функция','Что проверить'],q=>tr([mono(q.id),str(q.label),esc(q.risk)],'audit',q.id)));
 let rr=D.sized_summary.find(q=>q.base),xx=D.sized_recovery[0],pr=D.short_limit;
 let list=[['Ток ввода','При 5 кВт и заряде 0 А расчёт даёт '+num(xx.grid)+' А. Предел входа '+num(D.sized_meta.limits[4])+' А.','current','limits'],['Ток связи секций','Сценарий с розетками даёт '+num(D.sized_cases.at(-1).tie)+' А при уставке '+num(D.sized_meta.limits[2])+' А.','current',D.outlet_limits?'outlets':'control'],
 ['Лимит заряда','Сочетаний с превышением до регулирования ЗУ — '+rr.with_policy+'. Режимы с дефицитом при нулевом заряде показаны отдельно.','current','admission'],
 ['Питание приводов','За пределами диапазона — '+D.voltage_limits.filter(q=>q.passes_range===false).length+'. Не хватает данных — '+D.voltage_limits.filter(q=>q.passes_range==null).length+'.','physical','ac'],
 ['Селективность','Для '+D.grading.filter(x=>!x.accepted).length+' пар нужны токи КЗ и характеристики отключения.','physical','curves'],
 ['Стойкость ввода',num(pr.thermal_ka)+' кА за 1 с при проверяемых '+num(pr.required_ka)+' кА. Требуется интеграл отключения.','physical','feeders'],
 ['Разрыв после EPO',D.known_hazards.length+' опытов с одновременным отказом трёх аппаратов. Нагрузка осталась под напряжением.','alarms','danger'],
 ['Питание EPO','Расчёт по '+pct(D.battery_selection.fraction)+' энергии. Нужны фактические условия и время восстановления.','battery','reserve'],
 ['Внешние сигналы',D.external.filter(x=>!x.confirmed).length+' записей требуют проверки на границе.','inputs','unknown'],
 ['Время и контактная реализация','Измерить импульс у привода, реакцию цепей сброса, минимальный вход и размыкание контакторов.','clock','catalog'],
 ['Элементная база','Выбор повторителей по числу и типу контактов, напряжению и току катушки. Остаются категории нагрузок, исполнение и компоновка.','parts','resources']];
 sheet(top+heading('Что мешает принять шкаф')+table(['Проверка','Наблюдение','К данным'],list.filter(x=>match(x)).map(([n,v,t,k])=>tr([esc(n),esc(v),chip('Открыть →','jump',t+'|'+k)],'jump',t+'|'+k)))+btn('Показать остальные условия','switch','audit'))
}

function profile(t,k){
 const more=(title,fields,refs,detail)=>side(title,format(fields)+(refs?.length?split('Основания',cites(refs)):'')+raw(detail));
 if(t==='duty'){
  let q=DUTY[k];if(!q)return;
  let rows=D.network.devices.filter(e=>e.service===k),links=(D.actions||[]).filter(a=>rows.some(d=>d.id===a.receiver)||a.receiver===k);
  return side((q.tag||q.id)+' · '+q.title,format({'Принадлежность':q.zone,'Питание':q.domain,'Фаза':q.phase,'Полюса':q.poles,'Номинал, А':q.amps,'Уставка, А':q.trip,'Защита':q.protection||q.rcd})+split('Аппараты и роли',rows.map(t=>chip(t.label,'device',t.id)).join(''))+div(btn('Ветвь и полюса','route',k),'row')+
   (links.length?split('Воздействия',links.map(l=>chip(l.sender,'function')).join('')):'')+split('Основания',cites(q.refs))+raw(q))
 }
 if(t==='device'){let q=devices[k];return side(q.label,format({'Элемент':q.id,'Исполнение':q.candidate,'Тип':q.kind,'Роль':q.role,'Назначение':q.service})+chip('К назначению','duty',q.service)+arcTable(k,false)+cites(q.refs)+raw(q))}
 if(t==='junction'){let v=D.network.arcs.filter(e=>e.left===k||e.right===k);return side(k,v.map(x=>chip(x.device,'device')).join('')+raw(v))}
 if(t==='function'){
   let f=fn[k],e=D.logic[k]||D.signals[k],x=f||sign[k],c=mem[k];
   if(!e)return side(k,note(tracksNames[k]||'Положение аппарата в опыте'));
   let result=heading(e.title)+format({'ID':k,'Модуль':f?.module||x?.kind,'Питание':e.supply||e.domain,'Основание':e.evidence||e.state||x?.role})+
    (f?'<pre>'+esc(e.expr)+'</pre>'+((e.required||e.reset)?format({'Условие':e.required,'Сброс':e.reset}):'')+
    (circuit[k]?btn('Открыть цепь','gotoPath',k+'|SET')+' '+btn('Отбор','gotoTree',k):note('Условие развёрнуто в цепи получателя.')):'')+
    (c?split('Узел памяти',format({'Режим':c.implementation,'Задание, мс':c.ms,'Кандидат':c.device?.article,'Цепь входа':c.start,'Выход':c.output})+sub(c.limit)+raw(c,'Условия реализации')):'')+
    rows('Получает',x?.pre||[],i=>chip(i,'function'))+rows('Передаёт',x?.successors||x?.uses||[],i=>chip(i,'function'))+
    rows('Внешние стыки',x?.external||[],i=>chip(i,'external'))+
    rows('Контроль результата',x?.direct||[],i=>chip(i,'plot'))+rows('Свойства',x?.conditions||[],i=>chip(i,'property'))+split('Основания',cites(e.refs))+raw(x||e);
   return side(k,result)
 }
 if(t==='contact'){
  let x=contacts[k],b=bodies[x.owner],f=D.frames.find(y=>y.seq==opts.seq)||D.frames[0],actual=drawContact(x,codeState(f));
  return side(x.id,format({'Корпус':b.id,'Группа':x.group_no,'Выводы':x.pins?.join('–')||'Уточнить','Физический тип':(x.mechanical||x.kind)==='nc'?'Размыкающий':'Замыкающий','От':x.left,'До':x.right,'Кадр':f.seq,'Состояние':actual.closed?'Замкнут':'Разомкнут'})+chip('Корпус','body',x.owner)+chip(x.drive,'function')+raw(x))
 }
 if(t==='body'){let x=bodies[k];return side(k,heading(x.source)+format({'Исполнение':x.article,'Питание':x.supply,'Цепь':x.domain,'Занято':pctx(x.assigned,x.capacity),'Включение, мс':x.make,'Возврат, мс':x.release,'Ток, мА':x.ma})+chip(x.driver,'function')+split('Плечи',x.pins.map(p=>contacts[p]?chip(p,'contact'):mono(p)).join(''))+note(x.basis)+raw(x))}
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
  let [id,s]=k.split('|'),f=D.frames.find(x=>x.seq==id),bits=codeState(f);
  return side('Кадр '+id,sub(f.scenario+' · '+f.t+' мс')+(s?heading(s+' = '+bits[s])+chip('Показать функцию','function',s)+(circuit[s]?chip('Состояние цепи','focus',k):''):'')+(events[f.scenario]?chip('Опыт','plot',f.scenario):'')+split('Активны',Object.keys(bits).filter(k=>bits[k]).map(n=>chip(n,'function')).join(''))+raw(f))
 }
 if(t==='electric'){
  let x=D.sized_electrical[k],t=D.sized_meta;
  return side(x.mode+' · '+x.area,format({'Комплект':x.family,'Нагрузка':x.profile,'Ток ЗУ':2*x.unit+' А','Ограничение':x.line+' · '+x.pole,'Запас':num(x.delta,3)+' А','U / Uном':num(x.ratio,4)})+table(['Линия','L1','L2','L3','N'],x.phases.map((q,i)=>tr([mono(t.refs[i]),...q.map(y=>heat(y,t.limits[i]))])))+sub(t.label)+raw(x))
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
  let v=syms[k];return side(v.title,glyphSample(k,264,145)+format({'Имя':k,'Код':v.code,'Документ':v.source,'Страница':v.page,'Статус':v.ref_status})+raw(v.pins,'Точки присоединения'))
 }
 if(t==='stock'){let q=A.find(z=>z.id===k);return side(q.title,format({'Изготовитель':q.maker,'Артикул':q.article,'Тип':q.kind})+raw(q.specs,'Характеристики')+raw(q,'Данные библиотеки'))}
 if(t==='audit'){let x=D.audit_steps.find(z=>z.id===k);return side(x.label,format({'Просмотрено':x.checked,'Ошибки':x.wrong,'Протокол':x.stage,'Пояснение':x.text})+(x.risk?note(x.risk,true):'')+raw(x))}
 if(t==='obligation'){let x=D.obligations.find(r=>r.id===k);return side(x.title,note(x.needs)+sub(x.owner)+rows('Проверки',x.check,id=>chip(id,'audit'))+split('Основания',cites(x.refs)))}
 if(t==='parent'){let x=M.parents.find(v=>v.name===k),v=M.modules.find(q=>q.id===k.split(' - ').at(-1))||M.modules[M.parents.indexOf(x)];
 return side(v.title,format({'Модуль':v.id,'Редакция':x.revision,'Отпечаток':x.fingerprint})+rows('Функции',Object.keys(v.logic||{}),k=>chip(k,'function'))+rows('Распределение',v.duties||[],z=>chip(z.id,'duty'))+raw(v,'Условия модуля'))}
 if(t==='property'){let x=D.properties.find(v=>v.id===k),z=M.modules.flatMap(q=>q.properties||[]).find(q=>q.id===k);return side(x.title,format({'Условие':z?.given,'Требуется':z?.must,'Достижимость':x.feasible,'Контрпример':x.broken})+cites(x.refs)+raw(x))}
 if(t==='alloc'){let v=D.switches[k];return side(v.signal,chip('К функции','function',v.signal)+format({'Цепь':v.supply,'Назначение':v.target,'Выбрано':v.chosen,'Экономия, мА':v.saving_ma})+note(v.reason)+table(['Тип','Шт.','Ток, мА','мм'],v.options.map(z=>tr([mono(z.code),num(z.count),num(z.ma),num(z.mm)])))+raw(v))}
 if(t==='resource'){let x=extra.find(q=>q.id===k);return side(x.title,note(x.source)+format({'Исполнение':x.article,'Источник':x.url})+format(x.limits||x.require||{})+cites(x.refs)+raw(x))}
 if(t==='bank'){let v=D.reserve_options.find(e=>e.id===k);return side(v.label,format({'Номинал, Дж':v.nominal,'Потребность, Дж':v.need,'Запас, Дж':v.margin,'Работа, с':v.seconds,'Заряд, А':v.charging,'На входе, В':v.min_u,'Минимум, В':v.required_min,'От БП, Вт':v.ps_w})+note(v.source)+raw(v))}
 const moredata={rail:D.supply_map[k],earth:D.earth[k],rcd:D.residual_test[k],grading:D.grading[k],controlCase:D.sized_cases[k],limit:D.sized_limits[k],alt:D.sized_alternatives.find(q=>q.index==k),decision:D.wire_choices[k],recharge:D.recharge[k]};
 let q=moredata[t];if(q)return side(q.title||q.label||q.signal||q.mode||q.function||'Расчёт',format(Object.fromEntries(Object.entries(q).filter(([k,v])=>typeof v!=='object')))+raw(q))
}
function jump(t,k){if(k)sel[t]=k;if(t!==tab)hide();tab=t;query='';pg=0;render();$('work').scrollTop=0;let el=document.querySelector('#nav .on');el?.scrollIntoView({block:'nearest',inline:'nearest'})}
function fire(t,k){
 if(t==='inspectRow'){const [key,n]=k.split('|');return side(key+' · '+n,raw(D[key][n],'Данные проверки'))}
 if(t==='tab')return jump(k);
 if(t==='switch')return jump(tab,k);
 if(t==='jump'){let [a,b]=k.split('|');return jump(a,b)}
 if(t==='close')return hide();
 if(t==='route'){opts.duty=k;return jump('power','part')}
 if(t==='modeFamily'){opts.family=k;return jump('current','warnings')}
 if(t==='witness'){let [id,v]=k.split('|'),r=fn[id]?.witness?.[v];if(r){opts.seq=r.frame;render()}return}
 if(t==='gotoPath'){let [id,v]=k.split('|');opts.signal=id;hide();return jump('control',v)}
 if(t==='gotoTree'){opts.tree=k;return jump('decision','logic')}
 if(t==='focus'){let [id,v]=k.split('|');opts.seq=+id;opts.signal=v;return jump('control','SET')}
 if(t==='plot'||t==='states'){
  opts.ev=k;let mode=events[k]?.checkpoints?'bench':'local';sel.trace=mode;hide();return t==='plot'?jump('trace',mode):jump('state','timeline')
 }
 if(t==='roll'){opts.start=Math.min(D.frames.length-1,Math.max(0,opts.start+(+k)*20));return render()}
 if(t==='sigStep'){opts.startK=Math.min(D.frame_signals.length-1,Math.max(0,opts.startK+(+k)*25));return render()}
 if(t==='step'){let l=eventList();opts.ev=l[(l.findIndex(e=>e.id===opts.ev)+l.length+(+k))%l.length].id;return render()}
 if(t==='next'||t==='prev'){pg+=t==='next'?1:-1;return render()}
 if(t==='zoom')return zoom(+k);if(t==='fit')return fit();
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
  if(sel.power==='main')sel.power='part';
  return power()
 }
 if(tab==='logic'){
  setbar(inp('Функция, условие, сигнал'));
  return sheet(page(Object.entries(D.logic||{}).filter(z=>match(z)),['Функция','Смысл','Формула','Ответ','Основания'],([k,q])=>tr([mono(k),str(q.title),mono(q.expr),str(q.behavior||'комбинация'),cites(q.refs)],'inspectRow','logic|'+k)))
 }
 if(tab==='trace'){
  setbar(inp('Отбор по проверке или строке результата'));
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
function render(){
 $('nav').innerHTML=tabs.map(([k,n],i)=>'<button '+a('tab',k)+'class="'+(k===tab?'on':'')+'" aria-current="'+(k===tab?'true':'false')+'">'+ic(i)+n+'</button>').join('');
 const views={power,control,logic,trace,state:stateTab,clock:timers,current,decision:tree,battery,parts,physical,inputs,sources,alarms};
 if(reduced)reducedView();else views[tab]();$('work').scrollTop=0
}
async function init(){
 [M,A,G]=await Promise.all([unpack('model'),unpack('parts'),unpack('glyphs')]);
 D=M.data;
 reduced=!(D.bench?.length&&D.circuits?.length&&D.frames?.length&&D.function_map?.length&&D.sized_summary?.length&&D.coverage&&D.cell_plan&&D.sized_alternatives);
 if(reduced){
  const allow=['power','trace','decision','sources','alarms'];
  if(Object.keys(D.logic||{}).length)allow.push('logic');
  tabs.splice(0,tabs.length,...tabs.filter(([k])=>allow.includes(k)));
  if(!M.modules.some(x=>x.duties?.length)){tabs.splice(0,1);tab=tabs[0][0]}
  sel.power='part';
 }
 syms=dict(G);DUTY=dict(M.modules.flatMap(x=>x.duties||[]));devices=dict(D.network.devices);contacts=dict(D.wire_contacts);bodies=dict(D.bodies);coil=dict(D.coils);fn=dict(D.function_map,'signal');sign=dict(D.input_map,'signal');names={...D.logic,...D.signals};circuit=dict(D.circuits,'signal');src=dict([...M.records,...M.criteria]);events=dict([...(D.bench||[]),...(D.scenarios||[])]);mem=dict(D.cell_plan||[],'signal');extra=M.modules.flatMap(m=>m.resources||[]);
 if(reduced)opts={duty:Object.keys(DUTY)[0],start:0,startK:0};
 else{
  const primary=circuit.M3_CLOSE?'M3_CLOSE':D.circuits[0].signal;
  opts={signal:primary,tree:primary,duty:DUTY.UPS_LOAD?'UPS_LOAD':Object.keys(DUTY)[0],ev:D.bench[0]?.id,seq:fn[primary].witness.on?.frame||D.frames[0].seq,start:0,startK:0,family:D.sized_summary.find(t=>t.base)?.family||'*'};
 }
 document.title=M.name+' · MY E3';
 $('proj').innerHTML=esc(M.name)+' '+sub('Ред. '+M.revision+'  ·  Сборка '+M.build);
 $('identity').textContent=M.identity.slice(0,14);$('identity').title=M.identity;
 $('valid').innerHTML=btn(!M.current?'Архивная сборка':!M.summary.passed?'Сбой модели':'Расчёт · есть ограничения','tab','alarms','pill '+(!M.current||!M.summary.passed?'bad':'alert'));
 document.addEventListener('click',e=>{let el=e.target.closest('[data-a]');if(el&&!suppress){try{fire(el.dataset.a,el.dataset.k)}catch(ex){fault(ex)}}});
 document.addEventListener('change',e=>{const k=e.target.dataset.select;if(!k)return;opts[k]=['start','seq'].includes(k)?+e.target.value:e.target.value;pg=0;hide();render()});
 let deb=null;
 document.addEventListener('input',e=>{if(e.target.id!=='query')return;query=e.target.value;pg=0;opts.startK=0;clearTimeout(deb);deb=setTimeout(()=>{let v=$('query')===document.activeElement;render();if(v&&$('query')){$('query').focus();$('query').setSelectionRange(query.length,query.length)}},120)});
 document.addEventListener('keydown',e=>{if(e.key==='Escape')hide();if(e.target.matches('input,select,textarea'))return;
 if(e.key==='Enter'&&e.target.matches('g[data-a]'))fire(e.target.dataset.a,e.target.dataset.k);
 if(e.key==='0')fit();if(e.key==='+')zoom(1.25);if(e.key==='-')zoom(.8)});
 $('nav').addEventListener('wheel',e=>{if(Math.abs(e.deltaY)>Math.abs(e.deltaX))$('nav').scrollLeft+=e.deltaY},{passive:true});
 $('theme').onclick=()=>document.documentElement.classList.toggle('dark');
 $('help').onclick=()=>side('Как читать',heading(M.name)+'<p>Колесо меняет масштаб. Перетаскивание перемещает полотно. Двойной щелчок или 0 вписывает весь вид.</p><p>Выберите аппарат, контакт или строку. Справа откроется источник, условие или фактическое измерение. Временная диаграмма раскрывает моменты смены сигнала.</p><p>Зелёный — состояние или выполненный критерий. Янтарный — условие и граница применимости. Красный — превышение или опасное состояние.</p>'+note('Пройденный тест отказа подтверждает, что проверка его обнаружила. Это не подтверждает безопасность шкафа.',true)+btn('Сборка и версии','jump','alarms|meta'));
 new ResizeObserver(()=>{if(cam)fit()}).observe($('work'));
 if(location.hash&&tabs.some(x=>x[0]===location.hash.slice(1)))tab=location.hash.slice(1);
 window.addEventListener('hashchange',()=>{if(tabs.some(x=>x[0]===location.hash.slice(1)))jump(location.hash.slice(1))});
 render();document.body.dataset.ready=M.identity
}
init().catch(fault);

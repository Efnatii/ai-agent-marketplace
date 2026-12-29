// Vector outlines in millimetres, positive Y down. No embedded drawing images.
// Original geometry, item ranges [start,end) and anchors used for the tested symbols:
// 03.2 @162,338 [8,11), 04.2 @100,314 [15,20), 19.1 @367,249 [64,69),
// 04.1 @140,365 [5,13), 03.2 @122,338 [2,7), 03.2 @245,338 [17,26).
const UGO=(()=>{
 const primitives={
  coil:[[-3,6,3,6],[3,6,3,-6],[3,-6,-3,-6],[-3,-6,-3,6],[-3,-1,3,1]],
  breaker:[[-6.477,0,-2.5,0],[6.477,0,2.5,0],[2.5,0,-2.5,2.8867513],[-3.05,0.55,-1.95,-0.55],[-1.95,0.55,-3.05,-0.55],[-0.8660254,1.9433757,-0.3660254,2.8094011],[-0.3660254,2.8094011,1.3660254,1.8094011],[1.3660254,1.8094011,0.8660254,0.9433757]],
  fuse:[[-3,1.2,3,1.2],[3,1.2,3,-1.2],[3,-1.2,-3,-1.2],[-3,-1.2,-3,1.2],[-3,0,3,0]],
  no:[[-6,0,-2.5,0],[-2.5,0,2.5,-2.8867513],[2.5,0,6,0]],
  nc:[[-6,0,-2.5,0],[-2.5,0,3.5,3.4641016],[2.5,0,2.5,2.8867513],[2.5,2.8867513,1.2,2.8867513],[2.5,0,6,0]],
  converter:[[-7,7,7,7],[7,7,7,-7],[7,-7,-7,-7],[-7,-7,-7,7],[-7,7,7,-7],[-0.714,3.44988,5.866,3.44988],[-0.714,4.95012,0.8652,4.95012],[1.7864,4.95012,3.3656,4.95012],[4.2868,4.95012,5.866,4.95012]]
 };
 const meta={
  no:['Контакт НО','Контакты','2.755-87','Замыкающий. Подвижная часть слева.'],
  nc:['Контакт НЗ','Контакты','2.755-87','Размыкающий. Упор у неподвижной части.'],
  co:['Переключающий','Контакты','2.755-87','Одна подвижная часть. Общий вывод, НЗ и НО.'],
  contactor:['Контактор','Коммутация','2.755-87','Главный замыкающий контакт. Признак у неподвижной части.'],
  breaker:['Автомат','Коммутация','2.755-87','Коммутация и автоматическое срабатывание.'],
  fuse:['Предохранитель','Коммутация','2.747-68','Плавкая вставка.'],
  push_no:['Кнопка НО','Управление','2.755-87','Толкатель связан с подвижным контактом.'],
  push_nc:['Кнопка НЗ','Управление','2.755-87','Нажатие размыкает контакт.'],
  switch_no:['Выключатель НО','Управление','2.755-87','Ручной привод. Замыкание.'],
  switch_nc:['Выключатель НЗ','Управление','2.755-87','Ручной привод. Размыкание.'],
  emergency:['Грибовидная кнопка','Управление','2.721-74','Привод и размыкающий контакт.'],
  selector:['Переключатель','Управление','2.755-87','Один общий подвижный контакт. Выбор положения.'],
  rotary:['Выбор положения','Управление','2.755-87, табл. 4','Один подвижный контакт. Поле выходов по числу положений.'],
  coil:['Катушка','Аппараты','2.756-76','Выводы перпендикулярны длинным сторонам.'],
  window:['Временно́е окно','Функции','','Проверка длительности импульса. Интервал задаёт критерий, без назначения аппарата.'],
  timer:['Реле времени','Аппараты','2.756-76','Функция времени. Знак обмотки с указателем времени.'],
  lamp:['Лампа','Аппараты','2.732-68','Световая индикация или освещение.'],
  motor:['Электродвигатель','Аппараты','2.722-68','Обозначение двигателя.'],
  converter:['Выпрямитель','Питание','Р МЭК 60617 · S00894','Переменное напряжение на входе, постоянное на выходе.'],
  dcdc:['Преобразователь','Питание','Р МЭК 60617 · S00893','Постоянное напряжение на входе и на выходе.'],
  transformer:['Трансформатор','Питание','2.723-68','Две обмотки.'],
  battery:['Батарея','Питание','2.768-90','Электрохимический источник.'],
  volt:['Вольтметр','Измерение','2.729-68','Показывающий прибор. Напряжение.'],
  amp:['Амперметр','Измерение','2.729-68','Показывающий прибор. Ток.'],
  kv:['Реле напряжения','Измерение','2.767-89','Орган минимального напряжения.'],
  kf:['Реле частоты','Измерение','2.767-89','Орган максимальной частоты.'],
  sync:['Синхронизм','Измерение','2.767-89','Сравнение источников.'],
  imd:['Контроль изоляции','Измерение','2.767-89','Орган минимального сопротивления.'],
  terminal:['Зажим','Соединения','2.755-87','Место подключения к цепи.'],
  earth:['Заземление','Соединения','2.721-74','Обозначение заземления.'],
  resistive:['Резистивная нагрузка','Нагрузки','2.728-74','Эквивалент нагрузки расчёта постоянного тока.'],
  receiver:['Приёмник','Нагрузки','','Обобщённый вход внешнего устройства.'],
  source:['Источник 24 В','Питание','','Функция питания постоянного тока, без указания способа преобразования.'],
  sensor:['Пороговый канал','Измерение','','Две границы и память состояния.']
 };
 const title=k=>meta[k]?.[0]||k;
 const group=(k,x,y,s,c,z,w=1.65,attrs='')=>`<g data-ugo="${k}" transform="translate(${x} ${y}) scale(${s})" fill="none" stroke="${c}" stroke-width="${w/s}" stroke-linejoin="miter" ${attrs}>${z}</g>`;
 const segs=ls=>'<path d="'+ls.map(([a,b,x,y])=>'M'+a+' '+b+'L'+x+' '+y).join('')+'"/>';
 const stem=(a,b)=>`<path d="M-10 0H${-a}M${b??a} 0H10"/>`;
 const ring=(r,x=0,y=0,fill='var(--canvas)')=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}"/>`;
 const block=(a,b,fill='var(--canvas)')=>`<rect x="${-a}" y="${-b}" width="${2*a}" height="${2*b}" fill="${fill}"/>`;
 const label=(s,size=4)=>`<text x="0" y="${size*.335}" stroke="none" fill="currentColor" text-anchor="middle" style="font-size:${size}px;fill:currentColor;font-weight:600">${H(s)}</text>`;
 const detail=points=>'<path d="'+points+'"/>';
 const mech=(y,h)=>`<path d="M0 ${y}V${h}" stroke-dasharray="1.75 0.85" stroke-width=".40" data-link="mechanical"/>`;
 // In the reference position the source primitives stay intact. In animation only the moving arm rotates.
 function contact(k,x,y,s,c,closed=null,w=1.65){
   const nc=k==='nc'||k.endsWith('_nc')||k==='emergency';
   const base=nc?'nc':'no',ref=primitives[base],rest=closed==null||!!closed===nc;
   const arm=rest?ref[1]:nc?[-2.5,0,3.5,-3.4641016]:[-2.5,0,2.5,0];
   const p=(arm[3]*2.5)/(arm[2]+2.5);
   let art=segs([ref[0],arm,...ref.slice(2)]);
   if(!nc&&closed===true)art+='<g data-animation="closed">'+ring(.71,-2.5)+ring(.71,2.5)+'</g>';
   if(k==='contactor')art+=detail('M2.5 0A1 1 0 0 1 4.5 0');
   if(k.startsWith('push_'))art+=mech(p,-7)+detail('M-2 -5.6V-7H2V-5.6');
   if(k.startsWith('switch_'))art+=mech(p,-7.5)+detail('M-2.5 -7.5H0V-9H2.5');
   if(k==='emergency')art+=mech(p,-7)+detail('M-2.5 -7H2.5A2.5 2.5 0 0 0 -2.5 -7');
   return group(k,x,y,s,c,art,w,'data-rest="'+base+'" data-state="'+(closed==null?'reference':closed?'closed':'open')+'"')
 }
 // Pitch and lengths follow the existing rotary contact symbol, turned toward the branches.
 function rotary(x,y,s,c,n,index,w,off){
   const d=1.72,r=(n-1)*d/2,root=Math.max(4,r+1.6),p=(index-(n-1)/2)*d;
   const fixed=Array.from({length:n},(_,i)=>[1,i*d-r,3,i*d-r]);
   const pick=segs([[-1.8,-root,-1.8,p],[-1.8,p,1.65,p]]);
   const hand='<path d="M-.13 '+p+'V'+(r+3.9)+'" stroke-dasharray="1.75 .85" stroke-width=".40" data-link="mechanical"/>'+
     detail('M-.13 '+(r+3.9)+'v1.9h1.53v1.9');
   const points=fixed.map((a,i)=>'<g data-position="'+i+'" stroke="'+(i===index?c:off||c)+'">'+segs([a])+'</g>').join('');
   return group('rotary',x,y,s,c,points+pick+hand,w,'data-count="'+n+'" data-pick="'+index+'"')
 }
 function make(k,x,y,s=3,c=dark,o={}){
   if(k==='rotary')return rotary(x,y,s,c,o.count||4,o.index??0,o.w,o.offColor);
   if(['no','nc','contactor','push_no','push_nc','switch_no','switch_nc','emergency'].includes(k))
     return contact(k,x,y,s,c,o.closed,o.w);
   let z='',fill=o.on?'var(--lit)':'var(--canvas)';
   if(k==='co'||k==='selector'){
     const y=o.on?0:3.4641016;
     z=detail('M-9 0H-2.5L'+(o.on?2.5:3.5)+' '+y+'M2.5 0H9M2.5 2.8867513H1.2M2.5 2.8867513V5H9');
     if(o.offColor)z+='<path d="'+(o.on?'M2.5 2.8867513H1.2M2.5 2.8867513V5H9':'M2.5 0H9')+'" stroke="'+o.offColor+'"/>';
     if(o.hot)z+='<path d="'+(o.hot==='no'?'M-9 0H9':'M-9 0H-2.5L3.5 3.4641016M2.5 2.8867513V5H9')+'" stroke="var(--current)" stroke-width=".5"/>';
     if(o.on)z+=ring(.65,-2.5)+ring(.65,2.5);
     if(k==='selector')z+=mech(o.on?0:1.44337565,-7)+detail('M-2.5 -7H0V-8.5H2.5');
   }else if(k==='coil')z=stem(3)+detail('M-3 6H3V-6H-3Z').replace('<path','<path fill="'+fill+'"')+segs([primitives.coil[4]]);
   else if(k==='window')z=detail('M-7 3H-4V-3H4V3H7M-4 5V6M4 5V6M-4 5.5H4');
   else if(k==='timer')z=stem(2.5)+block(2.5,5,fill)+detail('M-2.5 -5V-10H2.5V-5M-2.5 -5L2.5 -10M-2.5 -10L2.5 -5');
   else if(k==='lamp')z=stem(3.175)+ring(3.175,0,0,fill)+detail('M-2.245064 -2.245064L2.245064 2.245064M-2.245064 2.245064L2.245064 -2.245064');
   else if(k==='motor'||k==='amp'||k==='volt')z=stem(5.25)+ring(5.25)+label(({motor:'M',amp:'A',volt:'V'})[k],5);
   else if(k==='breaker'){
     const a=primitives.breaker;
     // The movable blade and its marker turn together about the fixed pivot.
     z=segs([a[0],a[1],a[3],a[4]])+'<g transform="rotate('+(o.closed?30:0)+' 2.5 0)">'+segs([a[2],...a.slice(5)])+'</g>';
   }
   else if(k==='fuse')z=stem(3)+segs(primitives.fuse);
   else if(k==='transformer')z=stem(8.6)+ring(5.35,-3.25)+ring(5.35,3.25,0,'none');
   else if(k==='converter')z=stem(7)+segs(primitives.converter)+detail('M-5.656 -3.345Q-4.116 -5.12 -2.576 -3.345T0.504 -3.345');
   else if(k==='dcdc')z=stem(6)+block(6,6)+detail('M-6 6L6 -6M-4.8 -3.6H-.4M-4.8 -2.4H-3M-2.2 -2.4H-.4M.4 2.4H4.8M.4 3.6H2.2M3 3.6H4.8');
   else if(k==='battery')z=stem(4,4)+detail('M-2.4 -4.4V4.4M.8 -4.4V4.4M4 -4.4V4.4')+'<path stroke-width=".7" d="M-4 -2.65V2.65M-.8 -2.65V2.65M2.4 -2.65V2.65"/>';
   else if(k==='terminal')z=stem(1)+ring(1);
   else if(k==='earth')z=detail('M0 -7V0M-3.4 0H3.4M-2.4 1.15H2.4M-1.4 2.3H1.4');
   else if(k==='resistive')z=stem(4)+block(4,1.6,fill);
   else if(k==='source')z=block(6,5,fill)+detail('M-3 -1H3M-3 1H-1.5M-.75 1H.75M1.5 1H3M6 -2.5H10M6 2.5H10');
   else if(k==='sensor')z=stem(6)+block(6,4,fill)+detail('M-4 2H1V-2H4M4 -2H-1V2');
   else if(k==='receiver')z=stem(6)+block(6,3.5,fill)+label('IN',3.4);
   else if(['kf','kv','sync','imd'].includes(k))z=stem(6)+block(6,3.5)+label(({kf:'f>',kv:'U<',sync:'Syn',imd:'R<'})[k],3.65);
   else throw Error('Нет УГО для '+k);
   return group(k,x,y,s,c,z,o.w,'style="color:'+c+'"')
 }
 return {primitives,contact,make,meta,title}
})();

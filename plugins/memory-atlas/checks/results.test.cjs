'use strict';
// node --test checks/results.test.cjs
// Только синтетические снимки и опубликованный код клиента. Без сети, профиля и модели.
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const code=name=>readFileSync(join(__dirname,'../settings/canvas',name),'utf8');
const common=code('nodes/common.fn');
function block(start,end){
  const a=common.indexOf('function '+start+'('),b=common.indexOf('function '+end+'(',a);
  assert.ok(a>=0&&b>a);return common.slice(a,b);
}
const {fromNet,print,data,snapshot,places,badge,sheet}=runInNewContext([
  block('answerGraph','valuePattern'),block('fromNet','webMemo'),code('ui/motion.js'),code('ui/overview.js'),
  '({fromNet,print:AtlasPrint,data:window.AtlasResultData,snapshot:window.AtlasResultSnapshot,',
  'places:window.AtlasSourcePlaces,badge:window.AtlasSourceBadge,sheet:window.AtlasSheetPath})'
].join('\n'),{window:{matchMedia:()=>({matches:true})},URL});
const row=i=>({url:'https://site'+(i===6?2:i)+'.example/topic?id='+i,title:'Материал '+i,snippet:''});
const group=(n=6)=>({provider:'test',query:'Вопрос',excluded:0,rows:Array.from({length:n},(_,i)=>row(i+1))});
const net=(n=6)=>fromNet([group(n)]);
const local=(card,role='hit')=>({id:'s'+card,card,title:'Документ '+card,kind:'note',role,name:card+'.md'});
test('Шесть ссылок с пяти сайтов не превращаются в три образца или в сводку из заголовка',()=>{
  const packet=net(),before=JSON.stringify(packet),r=data(packet);
  assert.equal(packet.lead,packet.web[0].rows[0].title);
  assert.ok(r.only&&r.plain);assert.equal(r.summaries.length,0);
  assert.equal(r.entries.length,6);assert.equal(r.sites,5);
  assert.equal(new Set(r.entries.map(x=>x.href)).size,6);
  for(const [i,x] of r.entries.entries()){
    assert.equal(x.href,row(i+1).url);assert.equal(x.num,i+1);
    assert.equal(x.target,'web'+i);assert.equal(x.excerpt,'');
    assert.ok(packet.graph.edges.some(e=>e.from===r.root&&e.to===x.target&&e.kind===x.edge));
  }
  assert.equal(JSON.stringify(packet),before);
});
test('Пустая выдача и ошибка не создают ни материала, ни сводки',()=>{
  for(const p of [null,net(0),fromNet([{...group(0),summary:'Непроверенный текст',error:'Нет ответа'}])]){
    const r=data(p);assert.equal(r.entries.length,0);assert.equal(r.summaries.length,0);
    if(p?.web[0].error)assert.equal(r.warnings[0],p.web[0].error);
  }
});
test('Одинаковый адрес у разных провайдеров сохраняет происхождение каждой строки',()=>{
  const p=fromNet([group(1),{...group(1),provider:'other',summary:'Есть сводка'}]);
  const r=data(p);assert.equal(r.web,2);assert.equal(r.sites,1);
  assert.equal(r.entries[1].group.provider,'other');assert.notEqual(r.entries[0].target,r.entries[1].target);
  assert.equal(r.summaries.length,1);assert.equal(r.summaries[0].summary,'Есть сводка');assert.equal(r.plain,false);
});
test('Смешанная выдача связывает страницу без номера карточки по URL и не выдумывает связи',()=>{
  const p=net(2);p.webOnly=false;p.sources=[local(51)];p.summary={documents:1};
  p.graph.nodes.push(local(51));p.graph.edges=p.graph.edges.filter(e=>e.to!=='web1');
  const r=data(p);assert.equal(r.web,2);assert.equal(r.local,1);assert.equal(r.only,false);
  assert.equal(r.entries[0].edge,undefined);assert.equal(r.entries[1].target,'web0');
  assert.equal(r.entries[1].card,undefined);assert.equal(r.entries[1].num,2);
  assert.equal(r.entries[2].edge,undefined);assert.equal(r.entries[2].via.length,0);
  assert.equal(data({...p,graph:null}).entries.some(x=>x.edge||x.via.length),false);
});
test('Сноски берут номер из порядка выдачи и опираются на выбранный проход',()=>{
  const p=net();p.ai={valid:true,evidence:[{refs:[{card:6}]}]};
  const r=data(p);assert.equal(r.plain,false);assert.equal(r.byCard.get(6).cited,true);assert.equal(r.byCard.get(2).cited,false);
  assert.equal(data({...p,ai:{valid:false,text:'[2]'}}).byCard.get(2).cited,false);
  const old=data({...p,ai:{valid:true,text:'Версия [2]'}});
  assert.equal(old.byCard.get(2).cited,true);assert.equal(old.byCard.get(6).cited,false);
});
test('Один документ виден из двух частей вопроса. Сосед без пути остаётся без прямой дуги',()=>{
  const first=local(10),both=local(33),side=local(9,'related'),sources=[first,both,side];
  const nodes=[{id:'answer',role:'answer'},...['q1','q2'].map(id=>({id,role:'part',title:id})),...sources];
  const edges=[['answer','q1'],['answer','q2'],['q1','s10'],['q1','s33'],['q2','s33'],['s33','s9']].map(([from,to])=>({from,to,kind:'путь'}));
  const r=data({sources,graph:{nodes,edges},leadParts:[{card:33,line:8}]});
  assert.equal(r.steps.length,2);assert.equal(r.byCard.get(33).num,2);assert.equal(r.byCard.get(33).part.line,8);
  assert.deepEqual(Array.from(r.byCard.get(33).via,x=>x.step.id),['q1','q2']);
  assert.equal(r.byCard.get(10).via.length,1);assert.equal(r.byCard.get(9).via.length,0);
  assert.equal(r.byCard.get(9).edge,undefined);
});
test('Полный граф расширяет короткий список без потери рангов, повторов или изменения исходного пакета',()=>{
  const nodes=Array.from({length:247},(_,i)=>local(i+1));
  const short={sourceCount:247,sources:[...nodes.slice(0,180)].reverse(),graph:null};
  const result=snapshot(short,{nodes:[{id:'section',role:'section'},...nodes,nodes[0]],edges:[]});
  assert.equal(short.sources.length,180);assert.equal(short.graph,null);assert.equal(result.sources.length,247);
  const r=data(result);assert.equal(r.byCard.get(180).num,1);assert.equal(r.byCard.get(247).num,247);
  assert.equal(r.byCard.size,247);
});
test('Домен не выдается за формат файла. Активны только полные HTTP(S) адреса без учётных данных',()=>{
  assert.equal(print.format({kind:'web',role:'hit',title:'example.com',name:'example.com'}),'');
  assert.equal(print.symbol({kind:'web',role:'hit'}),'world');
  assert.equal(print.hostname('https://www.example.com/path?q=1'),'example.com');
  for(const url of ['javascript:void(0)','http://name:pass@example.org/','data:text/html,1','file:///example','//example.com']){
    const r=data(fromNet([{...group(0),rows:[{url,title:'Нет ссылки'}]}]));
    assert.equal(r.entries[0].href,undefined);
  }
  assert.equal(typeof print.orbit,'function');
});

test('В каждой композиции помещается от одного до шести материалов с различимыми точками связи',()=>{
  for(let n=1;n<=6;n++){
    const sky=places(0,n),desk=places(2,n);
    assert.equal(places(1,n).length,0); // Набор примечаний выполняет браузер.
    for(const items of [sky,desk]){
      assert.equal(items.length,n);
      assert.equal(new Set(items.map(p=>p.x+','+p.y)).size,n);
      for(const p of items){
        assert.ok(p.x>0&&p.x<100&&p.y>0&&p.y<100);
        assert.equal(p.west,p.x<50);
      }
    }
    for(const p of desk){
      assert.ok(p.w>0&&p.h>0&&p.x-p.w/2>=0&&p.x+p.w/2<=100&&p.y-p.h/2>=0&&p.y+p.h/2<=100);
      assert.ok(Math.abs(p.angle)>0&&Math.abs(p.angle)<10);
    }
    assert.equal(new Set(sky.map(p=>p.x)).size,n);
  }
  for(const mode of [0,1,2])assert.equal(places(mode,0).length,0);
});

test('Плашка сайта отличает адрес видео от одноимённого поддомена и не запрашивает внешние обложки',()=>{
  const stamp=host=>badge({web:true,host,href:'https://'+host+'/view',src:{cover:'260101-010101-abcd1234'}});
  assert.equal(stamp('ru.wikipedia.org').initial,'W');
  assert.equal(stamp('youtube.com').video,true);
  assert.equal(stamp('m.youtube.com').video,true);
  assert.equal(stamp('youtu.be').video,true);
  assert.equal(stamp('youtube.com.example').video,false);
  assert.equal(stamp('notyoutube.com').video,false);
  assert.equal(stamp('example.org').token,null);
  assert.equal(stamp('example.org').ext,'');
  assert.equal(stamp('example.org').tint,stamp('example.org').tint);
  const local=badge({web:false,src:{title:'Документ.pdf',sample:{cover:'260101-010101-abcd1234'}}});
  assert.equal(local.ext,'PDF');
  assert.equal(local.token,'260101-010101-abcd1234');
});

test('Связь огибает соседний лист, начинается на ответе и заканчивается в точке выбранного источника',()=>{
  const field={x:0,y:0,w:600,h:520},obstacle={x:240,y:45,w:256,h:215};
  const path=blocks=>sheet(666,260,195,120,field,blocks);
  assert.equal(path([]).split(' C').length,2);
  const pieces=path([obstacle]).split(' C');
  assert.equal(pieces.shift(),'M666 260');
  assert.equal(pieces.length,3);
  let x=666,y=260;
  for(const s of pieces){
    const [u,v,w,h,a,b]=s.split(' ').map(Number);
    for(let j=0;j<=80;j++){
      const t=j/80,k=1-t;
      const cubic=(x1,x2,x3,x4)=>k*k*k*x1+3*t*k*k*x2+3*t*t*k*x3+t*t*t*x4;
      const px=cubic(x,u,w,a),py=cubic(y,v,h,b);
      assert.ok(Number.isFinite(px)&&Number.isFinite(py));
      assert.ok(px<obstacle.x||px>obstacle.x+obstacle.w||py<obstacle.y||py>obstacle.y+obstacle.h);
    }
    x=a;y=b;
  }
  assert.equal(x,195);assert.equal(y,120);
});

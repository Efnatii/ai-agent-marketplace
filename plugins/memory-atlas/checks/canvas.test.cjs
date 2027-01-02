'use strict';
// node --test checks/canvas.test.cjs
// Весь тест в памяти. Не читает профиль, документы и ключи, не запускает поисковик или модель.
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const crypto=require('node:crypto');
const code=name=>readFileSync(join(__dirname,'../settings/canvas',name),'utf8');
const {AtlasPrint,icons,AtlasBoard}=runInNewContext(code('ui/motion.js')+'\n'+code('ui/board.js')+'\n;({AtlasPrint,icons,AtlasBoard})',{
  window:{matchMedia:()=>({matches:true})},URL
});
test('Верхняя панель и меню добавления ссылаются на действующие обработчики',()=>{
  const html=code('ui/index.html'),js=code('ui/canvas.js');
  const buttons=new Set([...html.matchAll(/data-key="([^"]+)"/g)].map(m=>m[1]));
  const additions=new Set([...html.matchAll(/data-add="([^"]+)"/g)].map(m=>m[1]));
  assert.ok(buttons.has('settings')&&buttons.has('bridge')&&buttons.has('journal'));
  assert.ok(additions.has('queue')&&!additions.has('settings'));
  const from=js.indexOf('async function go(key)');
  const end=js.indexOf("view.addEventListener('click'",from);
  assert.ok(from>=0&&end>from);
  const go=js.slice(from,end);
  const option=js.slice(js.indexOf('async function option(key)'),js.indexOf('async function go(key)'));
  for(const k of buttons)assert.ok(go.includes("case '"+k+"':"),k);
  for(const k of additions)assert.ok(option.includes("key==='"+k+"'"),k);
  assert.ok(!/<a\b[^>]*href=["'](?:#|javascript:)/i.test(html));
});
test('Тип документа, роль и значок не зависят от номера карточки',()=>{
  for(const [ext,symbol] of Object.entries({pdf:'leafPDF',xls:'cellGrid',xlsx:'cellGrid',ts:'code',cpp:'code',
    docx:'document',pptx:'slides',cdw:'bezier',mp4:'media',png:'photo',svg:'bezier',zip:'archive',newtype:'document'})){
    const x={title:'Оригинал.'+ext.toUpperCase(),role:'hit',name:'Вложения/Текст.md',kind:'evidence'};
    assert.equal(AtlasPrint.symbol(x),symbol);
    assert.equal(AtlasPrint.describe(x).symbol,symbol);
    assert.ok(icons[symbol]);
  }
  for(const role of ['query','answer','gap','section','part','change','tag','attachment','edition','archived','knowledge','web','related','unknown']){
    const x={role,excerpt:'## Фрагмент **исходника**',title:'Тема',name:'Тема.md'};
    const y=AtlasBoard.prototype.nodeData(x);
    assert.ok(icons[y.glyph],role);
    assert.equal(AtlasPrint.describe(y).info,'Фрагмент исходника');
  }
  assert.equal(AtlasPrint.symbol({role:'answer',catalogue:true}),'catalog');
  assert.equal(AtlasPrint.symbol({role:'change',op:'delete'}),'trash');
  assert.equal(AtlasPrint.symbol({role:'part',sample:{ext:'pdf'}}),'split');
  assert.equal(AtlasPrint.describe({role:'part',sample:{cover:'test'}}).token,'test');
  assert.equal(AtlasPrint.symbol({role:'hit',ext:'pdf',kind:'receipt'}),'history');
  assert.equal(AtlasPrint.symbol({kind:'__proto__'}),'document');
});
test('У раздела выбранного среза приоритет перед одноимённым разделом другой даты',()=>{
  const earlier={id:'s1',request:'old'},later={id:'s2',request:'new'};
  const f=AtlasBoard.prototype.headingFor;
  for(const key of ['request','activity']){
    const b={active:'q',cy:{getElementById:()=>({data:k=>k===key?'old':null})}};
    assert.equal(f.call(b,{heads:[later,earlier]}),earlier);
    assert.equal(f.call(b,{heads:[earlier,later]}),earlier);
    assert.equal(f.call(b,{heads:[later]}),later);
  }
});
function series(){
  const job={batch:'a',recordChoice(){}},next={batch:'a'},other={batch:'b'};
  const jobs=new Map([['one',job],['two',next],['three',other]]);
  const A={jobs,runner:{resolveModel:async x=>x}};
  const timers=new Set();
  const service=runInNewContext(code('nodes/engines.fn')+'\n;({approvePacket,packet:async function(msg){\n'+code('nodes/api.fn')+'\n}})',{
    A,crypto,uid:()=>crypto.randomUUID(),logAction(){},getJob:()=>({stage:'consent',batchSize:2,batchPosition:1}),
    expect:(condition,message,status)=>{if(!condition)throw {public:message,status};},
    setTimeout:(fn,delay)=>{assert.equal(delay,1200000);timers.add(fn);return fn;},clearTimeout:fn=>timers.delete(fn)
  });
  const result=service.approvePacket(job,{digest:'first',task:'engine',purpose:'Тест'});
  const packet=async (args={},agent=false)=>{
    const req={params:{verb:'packet'},headers:agent?{'x-atlas-output':'agent'}:{}};
    const [msg]=await service.packet({req,payload:{id:'one',...args}});
    return msg;
  };
  return {job,next,other,packet,result,timers};
}
test('Отказ разрешает продолжение только своей серии',async()=>{
  const {packet,result,job,next,other,timers}=series();
  const {digest,expires}=job.offer;assert.ok(expires>Date.now());
  const response=await packet({digest,action:'declineSeries'});
  assert.equal(response.payload.accepted,false);assert.equal(await result,false);
  assert.ok(next.noMoreGPT&&job.noMoreGPT);assert.ok(!other.noMoreGPT);
  assert.equal(timers.size,0);assert.equal(job.aborts.size,0);
});
test('На границе ожидания автоотправки нет, другая серия не меняется',async()=>{
  const {job,next,other,result,timers}=series();
  [...timers][0]();
  assert.equal(await result,false);assert.equal(job.offer,undefined);
  assert.ok(next.noMoreGPT);assert.ok(!other.noMoreGPT);
});
test('Выбор модели требует нового подтверждения, старое и повторное решения не действуют',async()=>{
  const {packet,result,job,next}=series();
  const digest=job.offer.digest,choice={model:'test-model',effort:'medium'};
  assert.equal((await packet({action:'accept',digest},true)).statusCode,403);
  const changed=await packet({action:'choose',digest,choice});
  assert.notEqual(changed.payload.digest,digest);
  assert.equal((await packet({action:'accept',digest})).statusCode,409);
  assert.ok(job.offer);assert.ok(!next.noMoreGPT);
  const decision={action:'decline',digest:changed.payload.digest};
  assert.equal((await packet(decision)).payload.accepted,false);assert.equal(await result,false);
  assert.ok(!next.noMoreGPT);assert.equal((await packet(decision)).statusCode,409);
});

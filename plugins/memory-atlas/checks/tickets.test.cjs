'use strict';
// Проверки реальных функций Node-RED на данных в памяти без доступа к профилю.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const load=f=>fs.readFileSync(join(__dirname,'../settings/canvas',f),'utf8');
const code=load('nodes/projects.fn');
function client(profile){
  const src=code.slice(code.indexOf('const ticketLevels='),code.indexOf('function manifest('))
    +code.slice(code.indexOf('function intakeIssue('),code.indexOf('\n}',code.indexOf('function intakeIssue('))+2);
  return runInNewContext(src+'\n;({ticketPlan,ticketProfile,intakeIssue})',{
    A:{catalog:'local'},join,exists:()=>profile!==null,read:()=>profile,integer:Number,
    expect:(ok,msg,status=400)=>{if(!ok)throw Error(status+' '+msg)}
  });
}
const ready={v:1,enabled:true,allowUrgent:true,interruptModels:true,maxFiles:128,maxBytes:268435456,items:[]};
test('Схема агента принимает одинаковые четыре приоритета для пометок и правок',()=>{
  const {paths}=JSON.parse(load('openapi.json'));
  for(const op of ['/api/change','/api/queue']){
    const schema=paths[op].post.requestBody.content['application/json'].schema;
    assert.deepEqual(schema.properties.priority.enum,['background','normal','high','urgent']);
    assert.ok(!schema.required?.includes('priority'));
  }
});
test('Выгрузка старого узла допускает только обычную передачу. Неполный профиль требует дождаться обновления',()=>{
  const plain=client(null);
  assert.equal(plain.ticketPlan({}).transport,'legacy');
  assert.throws(()=>plain.ticketPlan({priority:'high'}),/^Error: 409 /);
  assert.throws(()=>client({v:1}).ticketPlan({}),/^Error: 503 /);
});
test('Учитываются настройки оператора. У закрытой передачи нет открытого приоритета',()=>{
  const c=client(ready);
  assert.equal(c.ticketPlan({}).priority,'normal');
  for(const priority of ['background','normal','high','urgent']){
    const v=c.ticketPlan({priority});assert.equal(v.transport,'ticket');assert.equal(v.priority,priority);
  }
  assert.throws(()=>c.ticketPlan({priority:'maximum'}),/^Error: 400 /);
  assert.throws(()=>client({...ready,allowUrgent:false}).ticketPlan({priority:'urgent'}),/^Error: 409 /);
  assert.equal(c.ticketPlan({},true).transport,'age');
  assert.throws(()=>c.ticketPlan({priority:'urgent'},true),/^Error: 409 /);
});
test('Одинаковые байты и метки у двух адресатов сохраняют разные квитанции',()=>{
  const f=client(ready),c={id:'id1',transport:'ticket',sha:'sha',label:'label'};
  const events={intakes:new Map([['sha|label',[{token:1,original:'x__v'},{token:2,original:'y__v'}]]]),tickets:new Map()};
  assert.equal(f.intakeIssue(c,events).stage,'waiting');
  events.tickets.set('id1',{stamp:'x',stage:'done'});
  assert.equal(f.intakeIssue(c,events).publication.token,1);
  events.tickets.set('id1',{stage:'invalid'});
  assert.equal(f.intakeIssue(c,events).stage,'review');
  assert.equal(f.intakeIssue({...c,sealed:true},events).publication,null);
});
test('Сводка службы отфильтрована. Счётчик ожидающих не зависит от завершённых заявок',()=>{
  const profile={...ready,items:[{stage:'done'},{stage:'paused'},{stage:'running'},{stage:'review'}],
    publication:{utc:'2026-05-05T04:00:00Z',indexed:3,review:-1,diagnostics:'private'}};
  const result=client(profile).ticketProfile();
  assert.equal(result.pending,2);assert.equal(result.items,undefined);
  assert.equal(result.publication.indexed,3);
  assert.equal(result.publication.review,undefined);assert.equal(result.publication.diagnostics,undefined);
});

'use strict';
// node --test checks/search.test.cjs
// Настоящие SQL и функции Node-RED на искусственных данных. Интернет, ключи и профиль не нужны.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {tmpdir}=require('node:os');
const {join}=require('node:path');
const crypto=require('node:crypto');
const {runInNewContext}=require('node:vm');
const {DatabaseSync}=require('node:sqlite');
const load=name=>fs.readFileSync(join(__dirname,'../settings',name),'utf8');
const search=load('query/search.sql'),rank=load('query/rank.sql').split('.once coverage.json')[0].replace(/^\.bail on\s*/m,'');
const [questions,schema,,terms,select]=search.split(/^-- atlas:(?:cards|files|terms|query)\r?\n/m);
const vocabulary=questions.slice(questions.indexOf('CREATE VIRTUAL TABLE q '));
const testRoot=t=>{
  const dir=fs.mkdtempSync(join(tmpdir(),'atlas-client-test-'));
  t.after(()=>{
    // Временная директория создаётся только этим тестом. Не следуем по ссылкам.
    assert.ok(!fs.lstatSync(dir).isSymbolicLink());
    for(const name of fs.readdirSync(dir)){
      const path=join(dir,name);
      assert.ok(fs.lstatSync(path).isFile());
      fs.unlinkSync(path);
    }
    fs.rmdirSync(dir);
  });
  return dir;
};
function run(t,input,docs,signals='',options={}){
  const db=new DatabaseSync(':memory:');
  t.after(()=>db.close());
  db.function('readfile',f=>f==='options.json'?JSON.stringify(options):'[]');
  db.exec("CREATE TEMP TABLE library AS SELECT 'hints.json' prefs;CREATE TABLE questions(id INTEGER PRIMARY KEY,subject TEXT,body TEXT);"+schema);
  const q=db.prepare("INSERT INTO questions(subject,body) VALUES('',?)"),doc=db.prepare('INSERT INTO cards(name,body) VALUES(?,?)');
  for(const text of input)q.run(text);
  for(const [i,body] of docs.entries())doc.run('Запись '+(i+1)+'.md',body);
  db.exec(terms+vocabulary+select+signals+rank+'COMMIT;');
  return {all:sql=>db.prepare(sql).all(),one:sql=>db.prepare(sql).get(),hits:db.prepare('SELECT * FROM ranked ORDER BY id,position').all()};
}
test('Отсутствующий точный номер нельзя заменить сходством',t=>{
  const q=run(t,['Нужен артикул 012345'],['Похожий артикул 012346'],
    "INSERT INTO semantic VALUES(1,1,0.9,'Похожий артикул');");
  assert.equal(q.hits.length,0);
  assert.equal(q.one('SELECT * FROM identifiers').present,0);
  assert.equal(q.one('SELECT * FROM coverage').missed,1);
});
test('3D в описании не означает артикул. Явный код остаётся обязательным',t=>{
  const q=run(t,['Проверка 3D модели','Артикул 3D'],['Проверка модели']);
  assert.deepEqual(q.all('SELECT id FROM identifiers').map(v=>v.id),[2]);
  assert.deepEqual(q.hits.map(h=>h.id),[1]);
});
test('Смысл без общих слов можно включить или оставить для проверки',t=>{
  const args=[['Рациональное использование бумаги'],['Печать с двух сторон'],
    "INSERT INTO semantic VALUES(1,1,0.81,'Печать с двух сторон');"];
  const q=run(t,...args);
  assert.equal(q.hits[0].by_text,null);
  assert.equal(q.hits[0].by_meaning,1);
  const limited=run(t,...args,{semanticSources:false});
  assert.equal(limited.hits.length,0);
  assert.equal(limited.one('SELECT reason FROM nearby').reason,'meaning');
});
test('Взаимное ранжирование сохраняет текст, косинус, глубину и повторы вопросов',t=>{
  const q=run(t,['проверить чертёж','проверить чертёж'],Array(8).fill('проверить чертёж'),
    "INSERT INTO semantic VALUES(1,6,0.85,'чертёж');",{depth:3});
  assert.equal(q.hits.length,6);
  assert.equal(q.hits[0].card,6);
  assert.equal(q.hits[0].by_meaning,1);
  assert.ok(q.hits[0].bm25<0);
  assert.deepEqual(q.hits.slice(0,3).map(h=>h.card),q.hits.slice(3).map(h=>h.card));
  assert.equal(q.one('SELECT * FROM coverage').documents,3);
});
test('Случайное общее слово не превращается в подтверждённый ответ',t=>{
  const q=run(t,['История происхождения названий созвездий'],['История проекта']);
  assert.equal(q.hits.length,0);
  assert.equal(q.one('SELECT reason FROM nearby').reason,'words');
});
test('Ограничение MPNet применяется только к сигналу второй модели',t=>{
  const args=[['регламент публикации'],['проверка перед выдачей'],
    "CREATE TABLE context_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT);INSERT INTO context_hits VALUES(1,1,0.53,'проверка');"];
  assert.equal(run(t,...args).hits.length,1);
  assert.equal(run(t,...args,{reranker:'mpnet'}).hits.length,0);
});
test('Придаточные предложения, явные вопросы, Markdown и перечисления',async()=>{
  const plan=runInNewContext(load('canvas/nodes/collect.fn')+'\n'+load('canvas/nodes/attachments.fn')+'\nplanSections',
    {A:{now:Date.now},setTimeout,join,expect:assert.ok,save:()=>{}});
  const parts=async text=>Array.from(await plan(text,'.'),p=>p.text.trim());
  const question='Что делать, когда формат отличается от привычного?';
  assert.deepEqual(await parts(question),[question]);
  assert.deepEqual(await parts('Как проверить, что файл готов, и где сохранить копию?'),['Как проверить, что файл готов','где сохранить копию?']);
  assert.equal((await parts('Когда выпуск и где отчёт?')).length,2);
  assert.equal((await parts('Цена артикулов АБ-122 и АБ-134?')).length,2);
  assert.equal((await parts('Как открыть [А и Б](exact:match) и где искать?')).length,1);
});
test('Снимок FTS5 не содержит прежнего запроса и обновляется при тех же размере и дате',async t=>{
  const dir=testRoot(t),name='Проба.md',path=join(dir,name);
  const src=load('canvas/nodes/process.fn').split('async function textIndex')[0];
  const A={DatabaseSync,index:{},catalog:dir,now:Date.now};
  const index=runInNewContext(src+'\nreuseIndex',{A,crypto,fs,Buffer,setTimeout,join});
  const seed=(n,params={})=>index(join(dir,n),search,{paths:[name],filters:[],...params},{});
  const put=body=>{fs.writeFileSync(path,body);fs.utimesSync(path,1720000000,1720000000);};
  put('alpha');
  assert.equal((await seed('first.db')).reuse,false);
  const db=new DatabaseSync(join(dir,'first.db'));
  try{db.exec("CREATE TABLE questions AS SELECT 'secret' body;");}finally{db.close();}
  assert.equal((await seed('second.db')).reuse,true);
  const check=new DatabaseSync(join(dir,'second.db'),{readOnly:true});
  try{assert.equal(check.prepare("SELECT count(*) n FROM sqlite_schema WHERE name='questions'").get().n,0);}finally{check.close();}
  put('bravo');
  assert.equal((await seed('third.db')).reuse,false);
  const fresh=new DatabaseSync(join(dir,'third.db'),{readOnly:true});
  try{assert.equal(fresh.prepare("SELECT body FROM cards WHERE cards MATCH 'bravo'").get().body,'bravo');}finally{fresh.close();}
  assert.equal(await seed('limited.db',{filters:['other']}),null);
  assert.equal(await seed('edition.db',{end:'2026-12-20'}),null);
});
test('Лимит полос изменяется без потери ожидающих задач. Отмена освобождает очередь',async t=>{
  const box={exports:{}},safeFs={existsSync:()=>false,mkdirSync:()=>{},lstatSync:()=>({isSymbolicLink:()=>false})};
  runInNewContext(load('canvas/adapters.cjs'),{module:box,process:{env:{}},require:k=>k==='node:fs'?safeFs:require(k)});
  const engine=box.exports({userDir:'.',prefs:{parallel:2}}),seen=[];
  assert.throws(()=>engine.tune({...engine.workload().limits,read:7}));
  const slots=[];
  const job=()=>engine.limited('summary',{},()=>new Promise(done=>{seen.push(1);slots.push(done);}));
  const a=job(),b=job(),cancel={};
  const c=engine.limited('summary',cancel,()=>assert.fail('отменённая операция запущена'));
  assert.equal(engine.workload().lanes.summary.pending,2);
  for(const abort of cancel.aborts)abort();
  await assert.rejects(c,/cancelled/);
  engine.tune({...engine.workload().limits,summary:2});
  await new Promise(r=>setImmediate(r));
  assert.equal(seen.length,2);
  assert.equal(engine.workload().lanes.summary.pending,0);
  for(const finish of slots)finish();
  await Promise.all([a,b]);
});

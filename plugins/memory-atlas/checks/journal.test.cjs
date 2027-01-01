'use strict';
// node --test checks/journal.test.cjs — без профиля, модели, сети или доступа к библиотеке.
const test=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const source=readFileSync(join(__dirname,'../settings/canvas/ui/journal-worker.js'),'utf8');
const dict={
  kinds:{query:'Запрос',transfer:'Передача',version:'Редакция'},ops:{},providers:{a:'Веб-источник'},
  stages:{ready:'Готово',error:'Ошибка',waiting:'В очереди',search:'Поиск',accepted:'Принято'},engines:{}
};
const iso=(day,min=0)=>new Date(2027,0,day,0,min).toISOString();
function run(items){
  let out;
  const self={postMessage(v){out=JSON.parse(JSON.stringify(v));}};
  runInNewContext(source,{self},{filename:'journal-worker.js',timeout:2000});
  self.onmessage({data:{dict,projects:[{id:'a',title:'Образцы 11'},{id:'b',title:'Образцы 3'}],init:items}});
  assert.equal(out.ready,true);
  return (p={},offset=0,size=40)=>{
    self.onmessage({data:{seq:1,filters:{q:'',asc:false,sort:'at',...p},offset,size}});
    return out;
  };
}
const a={title:'Схема 11',key:'q1',kind:'query',stage:'ready',id:'qq',at:iso(2),ms:4,project:'a',steps:[
  {at:iso(1,1439),stage:'waiting',note:'Постановка'},
  {at:iso(2),stage:'search',note:'Уточнение источника',ms:0},{at:iso(2),stage:'ready',note:'Готово',ms:4}
]};
const b={title:'Схема 3',key:'q2',kind:'query',stage:'error',id:'bb',at:iso(3),ms:17,project:'b',providers:[{name:'a'}]};
const c={title:'Файлы [a].*',key:'f',kind:'transfer',stage:'accepted',token:'version-42',versioned:true,project:'b',at:iso(1)};
const ids=d=>d.page.map(v=>v.key);
test('Литералы, русский регистр, регулярное выражение и восстановление после ошибки',()=>{
  const load=run([a,b,c]);
  assert.deepEqual(ids(load({q:'[a].*'})),['f']);
  assert.deepEqual(ids(load({q:'сХеМа'})),['q2','q1']);
  assert.equal(load({q:'сХеМа',sensitive:true}).count,0);
  assert.match(load({q:'[',regex:true}).error,/выражении/);
  assert.deepEqual(ids(load({q:'(?<=схема )11$',regex:true})),['q1']);
  assert.deepEqual(load({q:'11'}).page[0].hit.range,[6,8]);
});
test('Этапы сортируются во времени и не дублируют строку операции',()=>{
  const load=run([a,b,c]);
  assert.equal(load().count,3);
  assert.equal(load({events:true}).count,5);
  assert.deepEqual(ids(load({events:true,project:'a'})),['q1:2','q1:1','q1:0']);
  assert.deepEqual(ids(load({events:true,project:'a',asc:true})),['q1:0','q1:1','q1:2']);
  assert.deepEqual(ids(load({events:true,q:'Уточнение'})),['q1:1']);
  assert.deepEqual(ids(load({q:'Уточнение'})),['q1']);
  const same=run([{...a,steps:Array.from({length:12},()=>a.steps[1])}]);
  assert.deepEqual(ids(same({events:true})),Array.from({length:12},(_,i)=>'q1:'+(11-i)));
});
test('Фильтры совмещаются и учитывают связанные публикации и веб-поиск',()=>{
  const load=run([a,b,c]);
  assert.deepEqual(ids(load({project:'b',kind:'web',status:'error',q:'веб-источник'})),['q2']);
  assert.deepEqual(ids(load({kind:'version',status:'done',q:'version-42'})),['f']);
  assert.deepEqual(ids(load({project:'a',kind:'version'})),[]);
  assert.deepEqual(ids(load({project:'b',kind:'transfer',status:'error'})),[]);
});
test('Границы местных дат применяются к конкретному событию',()=>{
  const load=run([a,b,c]);
  const both={from:'2027-01-01',to:'2027-01-01'};
  assert.deepEqual(ids(load(both)),['f']);
  assert.deepEqual(ids(load({...both,events:true})),['q1:0','f']);
  assert.match(load({...both,from:'2027-01-03'}).error,/дата/);
});
test('Шесть полей, оба направления. Пустая длительность всегда в конце',()=>{
  const load=run([a,b,c]);
  const orders={at:['f','q1','q2'],title:['q2','q1','f'],kind:['q2','q1','f'],project:['q2','f','q1'],stage:['q1','q2','f'],ms:['q1','q2','f']};
  const reverse={at:['q2','q1','f'],title:['f','q1','q2'],kind:['f','q2','q1'],project:['q1','q2','f'],stage:['f','q2','q1'],ms:['q2','q1','f']};
  for(const sort of Object.keys(orders)){
    assert.deepEqual(ids(load({sort,asc:true})),orders[sort],sort);
    assert.deepEqual(ids(load({sort})),reverse[sort],sort);
  }
});
test('Фильтрация до разбиения на страницы, полный и пустой журнал',()=>{
  const list=Array.from({length:241},(_,i)=>({...a,key:'k'+i,title:'Раздел '+(i+1)}));
  const load=run(list),p={sort:'title',asc:true};
  const all=Array.from({length:7},(_,n)=>ids(load(p,40*n))).flat();
  assert.deepEqual(all,list.map(x=>x.key));
  assert.deepEqual(ids(load({...p,q:'241'})),['k240']);
  assert.deepEqual(ids(run([])()),[]);
});

test('Завершённые этапы не создают ложных активных заявок и запросов подтверждения',()=>{
  const ended={...a,steps:[...a.steps.slice(0,-1),{stage:'consent',at:iso(2)},a.steps.at(-1)]};
  const active={...a,key:'q3',stage:'search',done:false,steps:a.steps.slice(0,-1)};
  const waiting={...c,key:'s',stage:'waiting',steps:[{stage:'sent',at:iso(2)}]};
  const current={...a,key:'p',stage:'consent',done:false,steps:[{stage:'consent',at:iso(2)}]};
  const load=run([ended,active,waiting,current]),select=status=>ids(load({events:true,status}));
  assert.deepEqual(select('working'),['q3:1']);
  assert.deepEqual(select('review'),['p:0']);
  assert.deepEqual(select('waiting'),['s:0']);
  assert.deepEqual(select('done'),['q1:3']);
  assert.equal(select('past').length,4);
  assert.equal(load({events:true,q:'Постановка'}).count,2);
  assert.equal(load({events:true}).count,8);
  assert.equal(load({events:false}).count,4);
});

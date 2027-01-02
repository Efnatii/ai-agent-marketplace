'use strict';
// Контракт транспорта. Тест не использует ключи, браузер и внешнюю сеть.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const crypto=require('node:crypto');
const {join}=require('node:path');
const {runInNewContext}=require('node:vm');
const web=fs.readFileSync(join(__dirname,'../settings/canvas/nodes/web.fn'),'utf8');

function client(){
  const calls=[],replies=[],rules=new Map(),aliases=new Map(),map={rules,aliases,area:'rules',invalid:0};
  const A={URL,AbortSignal,env:{},webAccounts:new Map([['brave',{key:'demo-key'}]]),
    webRoutes:{brave:{service:'brave'},'wikipedia-new':{kind:'strict'}},
    html:{parseDocument:s=>s,DomUtils:{textContent:node=>node}},
    fetch:async(url,options)=>{
      calls.push({url:new URL(url),options});
      const reply=replies.shift();
      if(!reply)throw Error('Неожиданное повторное обращение');
      return {ok:!reply.http,status:reply.http||200,json:async()=>reply};
    }};
  const fail=(msg,code)=>{throw Object.assign(Error(msg),{status:code});};
  const api=runInNewContext(web+'\n;({providerFilter,providerRows,normalizeUrl})',
    {A,Buffer,fs,join,crypto,exists:()=>false,fail,expect:(v,...rest)=>{if(!v)fail(...rest);}});
  const plan=(k,q='SQLite')=>api.providerFilter(k,q,map);
  const ask=async(k,p,q='SQLite')=>{
    const group={};
    const rows=await api.providerRows(k,q,map,'.',{controller:new AbortController()},()=>{},group,p.digest);
    return {group,rows};
  };
  return {calls,replies,rules,map,aliases,ask,plan,normalize:api.normalizeUrl};
}

test('Brave получает полный POST с 300 правилами ровно из подтверждённого списка',async()=>{
  const {calls,replies,rules,plan,ask}=client();
  for(let i=0;i<300;i++)rules.set('https://example.org/path/'+i,i%2?'block':'skip');
  rules.set('https://example.net/news','revisit');
  const p=plan('brave');
  assert.equal(p.count,300);assert.ok(p.bytes>3000);
  replies.push({web:{results:[{url:'https://example.org/other',title:'A'}]}});
  const {group,rows}=await ask('brave',p);
  assert.equal(rows.length,1);assert.equal(group.filter.conflicts,0);
  assert.equal(calls.length,1);
  const {options,url}=calls[0],payload=JSON.parse(options.body);
  assert.equal(options.method,'POST');assert.equal(options.redirect,'error');
  assert.equal(url.search,'');assert.equal(payload.goggles,p.payload);assert.ok(!options.body.includes('demo-key'));
  assert.equal(payload.goggles.split('\n').length,300);assert.doesNotMatch(options.body,/example\.net/);
  assert.match(payload.goggles,/\|https:\/\/example.org\/path\/299\|\$discard/);
});

test('Смена исключений, адреса без однозначного правила и незнакомое подтверждение останавливают отправку',async()=>{
  const {rules,calls,ask,plan,map}=client();
  rules.set('https://example.org/a','block');const p=plan('brave');
  await assert.rejects(ask('brave',p,'Иной текст'),/Изменился/);
  rules.set('https://example.org/b','block');
  await assert.rejects(ask('brave',p),/Изменился/);
  rules.set('https://example.org/*','skip');
  assert.throws(()=>plan('brave'),/Goggles/);
  map.invalid=1;assert.throws(()=>plan('wikipedia-new'),/нечитаемые/);
  assert.equal(calls.length,0);
});

test('Не принимать старую ссылку с рекламным параметром, её псевдоним и выдачу без фильтра',async()=>{
  const {rules,aliases,calls,replies,ask,plan,normalize}=client();
  const url='https://example.org/a',alias='https://example.org/other';
  rules.set(url,'skip');aliases.set(alias,url);
  assert.equal(normalize(url+'?utm_source=ads#headline'),url);
  const p=plan('brave');
  for(const value of [alias,url+'?utm_campaign=sale#q']){
    replies.push({web:{results:[{url:value}]}});
    await assert.rejects(ask('brave',p),/отклонена/);
  }
  replies.push({http:422});
  await assert.rejects(ask('brave',p),/HTTP 422/);
  assert.equal(calls.length,3);assert.ok(calls.every(x=>JSON.parse(x.options.body).goggles));
});

test('Учитываются номера, мобильные URL, перенаправления и язык Википедии',async()=>{
  const {rules,calls,replies,ask,plan}=client();
  rules.set('https://en.m.wikipedia.org/?curid=0032','skip');
  rules.set('https://en.wikipedia.org/wiki/Some_article','block');
  rules.set('https://ru.wikipedia.org/?curid=99','skip');
  const p=plan('wikipedia-new');assert.equal(p.count,2);
  replies.push({query:{normalized:[{from:'Some_article',to:'Some article'}],
    redirects:[{from:'Some article',to:'Another page'}],pages:{5:{pageid:5,title:'Another page'}}}});
  replies.push({query:{search:[{pageid:105,title:'SQLite'}]}});
  const {rows,group}=await ask('wikipedia-new',p);
  assert.equal(rows[0].url,'https://en.wikipedia.org/?curid=105');
  assert.equal(group.filter.count,2);assert.equal(calls[1].url.searchParams.get('srsearch'),'SQLite -pageid:32|5');
  assert.equal(plan('wikipedia-new','Устройство').count,1);
});

test('Неполное разрешение имён и повтор страницы приводят к отказу без запроса с ослабленными ограничениями',async()=>{
  const {rules,calls,replies,ask,plan}=client();
  rules.set('https://en.wikipedia.org/wiki/Page','block');
  replies.push({query:{pages:{}}});
  await assert.rejects(ask('wikipedia-new',plan('wikipedia-new')),/не определён/i);
  assert.equal(calls.length,1);
  rules.clear();rules.set('https://en.wikipedia.org/?curid=56','block');
  replies.push({query:{search:[{pageid:56}]}});await assert.rejects(ask('wikipedia-new',plan('wikipedia-new')),/отклонена/);
  replies.push({query:{search:[]},warnings:{search:'terms'}});await assert.rejects(ask('wikipedia-new',plan('wikipedia-new')),/целиком/);
  assert.equal(calls.length,3);
});

// No server, model or local program is started by a lookup.
import {readFile,readdir} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const plugin=resolve(process.argv[2]||join(import.meta.dirname,'../plugins/native-code-mode'));
const [id,...others]=await readdir(join(plugin,'native-releases'));
assert(id&&!others.length);
const dir=join(plugin,'native-releases',id);
const {version}=JSON.parse(await readFile(join(plugin,'plugin.json'),'utf8'));
const {workbench}=await import(pathToFileURL(join(dir,'native-workbench.mjs')));
const {recommend}=await import(pathToFileURL(join(dir,'native-operation-help.mjs')));
const deny=new Proxy({}, {get(){throw Error('Unexpected access to user state')}});
async function ask(inputs){
 const {result:r}=await workbench({op:'help',inputs,title:'Выбрать действие',output_format:'raw'},
  {session:deny,activity:deny,auth:deny});
 assert(!r.isError);
 assert.equal(r.structuredContent.version,version);
 assert.deepEqual(JSON.parse(r.content[0].text),r.structuredContent);
 return r.structuredContent.operations;
}
const topics=await ask({});
assert(Array.isArray(topics));
assert.equal(new Set(topics).size,topics.length);
const names=new Set();
for(const topic of topics){
 const group=await ask({topic});
 assert(Object.keys(group).length);
 for(const [name,desc] of Object.entries(group)){
  assert.equal(name.split('.')[0],topic);
  assert(!names.has(name)&&desc.trim());
  names.add(name);
  assert.deepEqual(await ask({action:name}),{[name]:desc});
  assert.deepEqual(await ask({query:name,topic}),{[name]:desc});
  assert.deepEqual(await ask({query:name}),{[name]:desc});
 }
}
const blocked=new Proxy({},{ownKeys(){throw Error('Unnecessary scan of the action list')}});
const direct=[['field','Запусти готовый файл app.ps1 без переписывания'],
 ['hostTool','Исправь скрипт app.ps1 без запуска'],
 ['route','Запроси параллельно два сервиса и передай результат в третий MCP']];
for(const [kind,query]of direct)assert(recommend(blocked,{query})[kind]);
for(const query of [false,0,{},null,'  ','x'.repeat(257)])assert.throws(()=>recommend(blocked,{query}),/256/);
assert.throws(()=>recommend(blocked,{query:direct[0][1],action:'kit'}),/action/);
process.stdout.write(JSON.stringify({version,topics,actions:[...names].sort(),early:direct.length,rejected:7}));

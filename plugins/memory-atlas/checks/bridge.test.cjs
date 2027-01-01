'use strict';
// node --test checks/bridge.test.cjs
// Штатные функции клиента. Данные профиля синтетические, установку проверяет отдельный процесс Node без записи.
const test=require('node:test');
const assert=require('node:assert/strict');
const {execFile}=require('node:child_process');
const {promisify}=require('node:util');
const {readFileSync}=require('node:fs');
const {tmpdir}=require('node:os');
const {randomUUID}=require('node:crypto');
const path=require('node:path');
const {join}=path;
const {runInNewContext}=require('node:vm');
const web=readFileSync(join(__dirname,'../settings/canvas/nodes/web.fn'),'utf8');

function client({occupied=false,linked=false}={}){
  const home=join(tmpdir(),'Профиль теста '+randomUUID(),'.codex');
  const target=join(home,'search-bridge'),dir=join(target,'extension'),calls=[];
  const A={node:process.execPath,root:join(home,'client'),env:{CODEX_HOME:home},webSetup:{},
    prefs:{web:['google-browser'],webPluginVersion:'1.13.0'},webRoutes:{'google-browser':{kind:'browser'}}};
  let installed=false,connected=false;
  const exists=file=>file.startsWith(join(home,'plugins')+path.sep)||file===dir&&(occupied||installed)||
    installed&&file.startsWith(dir+path.sep);
  const fail=(message,status=400)=>{throw Object.assign(new Error(message),{public:message,status});};
  const run=async(file,args)=>{
    const op=args.at(-1);
    calls.push({op,args:Array.from(args)});
    if(op==='--install'){installed=true;return {};}
    if(op==='--connect')connected=true;
    return {stdout:JSON.stringify({status:connected?'ready':'extension_disconnected',version:'1.8.0',count:connected?1:0,reader:'1.8.0'})};
  };
  const configure=runInNewContext(web+'\n;configureSearch',{
    A,path,join,exists,read:()=>({version:'1.8.0'}),run,expect:(ok,...rest)=>{if(!ok)fail(...rest);},fail,
    fs:{lstatSync:()=>linked?{isDirectory:()=>false}:undefined}
  });
  return {home,target,calls,request:async action=>(await configure({action})).bridge};
}

test('Чтение статуса не создаёт папку и не запускает мост',async()=>{
  const {request,calls}=client();
  const status=await request('status');
  assert.equal(status.prepared,false);
  assert.deepEqual(calls.map(row=>row.op),['--status']);
  assert.ok(!calls[0].args.some(a=>a.startsWith('--allow-fs-write')));
});
test('Установщику разрешена запись в новый каталог моста и его подкаталоги',async()=>{
  const {request,calls,home,target}=client();
  const bridge=await request('prepare');
  assert.equal(bridge.folder,join(target,'extension'));
  const setup=calls.find(row=>row.op==='--install');
  assert.equal(path.basename(setup.args.at(-2)),'setup.mjs');
  const flags=setup.args.slice(0,-2);
  assert.deepEqual(flags,['--allow-fs-write='+target,'--allow-fs-write='+join(target,'*')]);
  const paths=[target,join(target,'.install-lock'),join(target,'extension','manifest.json'),home,
    join(home,'config.toml'),join(home,'search-bridge-other','extension'),join(home,'plugins','cache')];
  const check="console.log(JSON.stringify(process.argv.slice(1).map(f=>process.permission.has('fs.write',f))))";
  const {stdout}=await promisify(execFile)(process.execPath,['--permission',...flags,'-e',check,...paths],{shell:false,windowsHide:true});
  assert.deepEqual(JSON.parse(stdout),[true,true,true,false,false,false,false]);
  assert.ok(calls.filter(r=>r.op!=='--install').every(r=>r.args.every(a=>!a.startsWith('--allow-fs-write'))));
});
test('Два нажатия готовят один комплект, одновременный запуск возвращает свой результат',async()=>{
  const {request,calls}=client();
  const [one,two,connected]=await Promise.all([request('prepare'),request('prepare'),request('connect')]);
  assert.ok(one.prepared&&two.prepared);
  assert.equal(one.state,'extension_disconnected');
  assert.equal(connected.state,'ready');
  await request('prepare');
  assert.equal(calls.filter(r=>r.op==='--install').length,1);
  assert.equal(calls.filter(r=>r.op==='--connect').length,1);
});
test('Пользовательская папка и ссылки не передаются установщику',async()=>{
  for(const opts of [{occupied:true},{linked:true}]){
    const {request,calls}=client(opts);
    await assert.rejects(request('prepare'),e=>e.status===409&&e.public.includes('search-bridge'));
    assert.equal(calls.filter(r=>r.op==='--install').length,0);
  }
});

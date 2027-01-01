'use strict';
// Локальные исполнители. Адреса исполняемых файлов и опции задаёт установка, не запрос.
const {spawn,execFile}=require('node:child_process');
const {createInterface}=require('node:readline');
const {existsSync, mkdirSync, lstatSync}=require('node:fs');
const {join,isAbsolute}=require('node:path');
const {promisify}=require('node:util');
const cli=promisify(execFile);

module.exports=function adapters({userDir,models,prefs}) {
  const work=join(userDir,'inference'),tasks=new Map();
  mkdirSync(work,{recursive:true,mode:0o700});
  if(lstatSync(work).isSymbolicLink())throw Error('Unexpected link in inference folder');

  const stock=Object.freeze({
    read:Math.min(6,Math.max(1,Math.floor(Number(prefs.parallel)||1))),vectors:1,
    summary:Math.min(2,Math.max(1,Math.floor(Number(prefs.parallelModels)||1))),gpt:2,web:4
  });
  const maximum=Object.freeze({read:6,vectors:1,summary:2,gpt:2,web:4});
  const valid=s=>!!s&&Object.keys(maximum).every(k=>Number.isInteger(s[k])&&s[k]>=1&&s[k]<=maximum[k]);
  let limits={...stock},revision=0,warning=false;
  const settingsPath=join(userDir,'workload.json');
  if(existsSync(settingsPath)){
    try{
      if(!lstatSync(settingsPath).isFile()||lstatSync(settingsPath).size>4096)throw Error('config');
      const stored=JSON.parse(require('node:fs').readFileSync(settingsPath,'utf8'));
      if(!valid(stored))throw Error('bounds');
      for(const k of Object.keys(stock))limits[k]=stored[k];
    }catch{warning=true;}
  }
  function workload(){
    const lanes=Object.fromEntries([...tasks].map(([name,lane])=>[name,{active:lane.count,pending:lane.queue.length}]));
    return {revision,warning,lanes,limits:{...limits},stock,maximum};
  }
  function tune(values){
    if(!valid(values))throw Error('limits');
    limits={...values};revision++;warning=false;
    for(const [k,lane] of tasks){lane.capacity=limits[k];pump(lane);}
  }

  function pump(lane){
    while(lane.queue.length&&lane.count<lane.capacity){
      const item=lane.queue.shift();
      item.job.aborts?.delete(item.abort);
      item.job.position=null;
      if(item.job.cancelled){item.reject(Error('cancelled'));continue;}
      lane.count++;
      Promise.resolve().then(item.operation).then(item.resolve,item.reject).finally(()=>{lane.count--;pump(lane);});
    }
  }

  // Лимит относится к тяжёлому этапу. Пока занята модель, подбор по тексту остаётся доступен.
  function limited(name,job,operation,waiting){
    let lane=tasks.get(name);
    if(!lane){
      const capacity=Object.hasOwn(limits,name)&&limits[name];
      if(!capacity)throw Error('unknown stage');
      lane={capacity,count:0,queue:[]};tasks.set(name,lane);
    }
    return new Promise((resolve,reject)=>{
      if(job.cancelled)return reject(Error('cancelled'));
      const item={job,resolve,reject,operation};
      item.abort=()=>{
        const n=lane.queue.indexOf(item);
        if(n>=0){lane.queue.splice(n,1);reject(Error('cancelled'));}
      };
      if(lane.count>=lane.capacity)waiting?.(lane.queue.length+1);
      (job.aborts??=new Set()).add(item.abort);
      job.position=()=>lane.queue.indexOf(item)+1;
      lane.queue.push(item);
      pump(lane);
    });
  }

  let worker=null,current=null,idle=0;
  function embed(id,env,job,onProgress){
    if(!/^[a-f0-9]{32}$/.test(id)||current)throw Error('vector worker unavailable');
    clearTimeout(idle);
    if(!worker){
      const bin=join(env.USERPROFILE,'.local','bin','uvx.exe');
      const child=spawn(bin,['--no-config','--offline','--python','3.12','--with','fastembed==0.10.1',
        '--with','sqlite-vec==0.1.9','--with','onnxruntime==1.32.0','--from','basic-memory==1.1.0',
        'python','-B','-u',join(__dirname,'vectors.py')],{windowsHide:true,cwd:work,shell:false,
        env:{...env,FASTEMBED_CACHE_PATH:models,BASIC_MEMORY_HOME:join(work,'unassigned'),
          BASIC_MEMORY_CONFIG_DIR:join(work,'intent'),BASIC_MEMORY_LOGFIRE_ENABLED:'false',
          BASIC_MEMORY_AUTO_UPDATE:'false',BASIC_MEMORY_READ_ONLY:'true'}});
      worker=child;
      const died=()=>{if(worker===child){worker=null;current?.finish(Error('worker stopped'));}};
      child.on('exit',died).on('error',died);
      child.stdin.on('error',died);
      child.stderr.resume();
      createInterface({input:child.stdout,crlfDelay:Infinity}).on('line',line=>{
        if(worker!==child||!current)return;
        let message;
        try{message=JSON.parse(line);}catch{return;}
        if(message.id!==current.id)return;
        if(message.phase==='ready')current.finish(null,message);
        else if(message.phase==='failed')current.finish(Error('FastEmbed '+message.reason));
        else {current.reset();current.progress(message);}
      });
    }
    return new Promise((resolve,reject)=>{
      let timer;
      const child=worker;
      const finish=(error,report)=>{
        if(!current||current.id!==id)return;
        clearTimeout(timer);job.aborts?.delete(cancel);current=null;
        if(error)reject(error);else resolve(report);
        if(worker===child){
          idle=setTimeout(()=>{if(worker===child&&!current){worker=null;child.stdin.end();}},600000);
          idle.unref();
        }
      };
      const cancel=()=>{
        if(worker===child){worker=null;child.stdin.end();child.kill();}
        finish(Error('vector worker cancelled'));
      };
      const reset=()=>{clearTimeout(timer);timer=setTimeout(cancel,95000);};
      const progress=msg=>{try{onProgress(msg);}catch{cancel();}};
      current={id,finish,progress,reset};
      (job.aborts??=new Set()).add(cancel);reset();
      if(job.cancelled)cancel();else child.stdin.write(id+'\n');
    });
  }

  // Вход и обновление токенов целиком принадлежат Codex CLI. API-ключи процессу не передаются.
  const codex=process.env.ATLAS_CODEX_EXE;
  const env={};
  for(const [k,v] of Object.entries(process.env)){
    if(/^(PATH|SYSTEMROOT|USERPROFILE|LOCALAPPDATA|APPDATA|PROGRAMFILES(?:\(X86\))?|PROGRAMDATA|HOMEDRIVE|HOMEPATH|WINDIR|COMSPEC|PATHEXT|TEMP|TMP|NUMBER_OF_PROCESSORS|LANG|HTTPS_PROXY|HTTP_PROXY|ALL_PROXY|NO_PROXY|NODE_EXTRA_CA_CERTS|SSL_CERT_FILE)$/i.test(k))env[k]=v;
  }
  env.CODEX_HOME=join(env.USERPROFILE||require('node:os').homedir(),'.codex');
  const opts={cwd:work,env,windowsHide:true,shell:false};
  let cached=null,checked=0;
  async function account(force=false){
    if(!force&&cached&&Date.now()-checked<45000)return cached;
    if(!codex||!isAbsolute(codex)||!existsSync(codex))return {ok:false,note:'Codex CLI не найден на этом устройстве.'};
    try{
      const result=await cli(codex,['login','status'],{...opts,timeout:7500});
      const ok=/logged in (?:with|via|using) ChatGPT/i.test(result.stdout+' '+result.stderr);
      cached={ok,note:ok?'Вход через ChatGPT':'В Codex CLI нужен вход через ChatGPT.'};
    }catch{cached={ok:false,note:'Не удалось подтвердить вход через ChatGPT в Codex CLI.'};}
    checked=Date.now();return cached;
  }

  // Каталог учётной записи. Только initialize и model/list, без создания потока или запуска генерации.
  let listing=null,modelsAt=0,available=[];
  const idSafe=s=>typeof s==='string'&&/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,100}$/.test(s);
  const unavailable=()=>Object.assign(Error('model/list'),{public:'Не удалось получить список моделей Codex. Обновите список в настройках клиента.'});
  async function modelsForAccount(refresh=false){
    if(!refresh&&available.length&&Date.now()-modelsAt<90000)return available;
    if(listing)return listing;
    const login=await account(refresh);
    if(!login.ok)throw Object.assign(Error('account'),{public:login.note});
    if(listing)return listing;
    listing=new Promise((resolve,reject)=>{
      const child=spawn(codex,['app-server','--listen','stdio://'],{...opts,stdio:['pipe','pipe','ignore']});
      const result=[],seen=new Set();
      let seq=1,finished=false;
      const done=ok=>{
        if(finished)return;
        finished=true;clearTimeout(timer);child.stdin.end();
        const grace=setTimeout(()=>{if(child.exitCode===null&&!child.killed)child.kill();},2300);
        grace.unref?.();child.once('exit',()=>clearTimeout(grace));
        if(!ok||!result.length){reject(unavailable());return;}
        modelsAt=Date.now();available=result;resolve(result);
      };
      const timer=setTimeout(()=>done(false),17000);
      const send=(method,params,id)=>child.stdin.write(JSON.stringify({jsonrpc:'2.0',method,params,id})+'\n');
      const more=cursor=>send('model/list',{includeHidden:false,limit:100,...(cursor?{cursor}:{})},++seq);
      child.once('error',()=>done(false));child.stdin.on('error',()=>done(false));child.once('close',()=>done(false));
      createInterface({input:child.stdout,crlfDelay:Infinity}).on('line',line=>{
        let reply;try{reply=JSON.parse(line);}catch{return;}
        if(finished||reply.id!==seq||reply.method)return;
        if(reply.error||!reply.result)return done(false);
        if(seq===1){send('initialized',{});return more();}
        const rows=reply.result.data;
        if(!Array.isArray(rows))return done(false);
        for(const x of rows){
          if(!x||x.hidden||!idSafe(x.model)||result.some(v=>v.model===x.model))continue;
          const efforts=Array.isArray(x.supportedReasoningEfforts)?x.supportedReasoningEfforts.map(e=>e?.reasoningEffort).filter(idSafe):[];
          result.push({model:x.model,name:String(x.displayName||x.model).slice(0,95),primary:!!x.isDefault,
            images:!!x.inputModalities?.includes?.('image'),efforts,normal:efforts.includes(x.defaultReasoningEffort)?x.defaultReasoningEffort:efforts[0]});
        }
        const cursor=reply.result.nextCursor;
        if(!cursor)return done(true);
        if(typeof cursor!=='string'||seen.has(cursor)||seen.size>30)return done(false);
        seen.add(cursor);more(cursor);
      });
      send('initialize',{clientInfo:{name:'atlas_model_catalog',version:'0.6.10'},capabilities:{experimentalApi:true}},1);
    }).finally(()=>{listing=null;});
    return listing;
  }
  async function resolveModel(choice,task){
    const options=(await modelsForAccount()).filter(x=>task!=='vision'||x.images);
    const model=choice?.model?options.find(x=>x.model===choice.model):options.find(x=>x.primary)||options[0];
    if(!model)throw Object.assign(Error('model'),{public:'Эта модель недоступна для задачи. Откройте «Модели клиента» и выберите другую.'});
    const effort=choice?.effort||model.normal;
    if(effort&&!model.efforts.includes(effort))throw Object.assign(Error('effort'),{public:'Выбранный уровень рассуждения не поддерживается моделью.'});
    return {model:model.model,name:model.name,effort};
  }
  function generationFlags(choice,web,image){
    if(!choice||!idSafe(choice.model)||choice.effort&&!idSafe(choice.effort))throw unavailable();
    const flags=['-a','never','exec','--skip-git-repo-check','--ephemeral','--ignore-user-config','--ignore-rules',
      '--no-read-memories','--no-subagents','--disable','hooks','--disable','plugins','--disable','apps',
      '--disable','shell_tool','--disable','unified_exec','--disable','goals','--sandbox','read-only',
      '--web-search',web?'live':'disabled','-c','project_doc_max_bytes=0','--json','--color','never','-'];
    flags.splice(3,0,'--model',choice.model,...(choice.effort?['--effort',choice.effort]:[]));
    if(image){
      if(web||!isAbsolute(image)||!/[/\\]attachment-\d+[/\\]source\.(?:png|jpe?g|webp)$/.test(image)||image.includes(','))throw Error('image');
      flags.splice(flags.indexOf('--json'),0,'--image',image);
    }
    return flags;
  }
  async function generate(prompt,web,job,onEvent,image=null,requested){
    const login=await account(true);
    if(!login.ok)throw Object.assign(Error('account'),{public:login.note});
    if(!requested?.model)throw unavailable();
    const choice=await resolveModel(requested,image?'vision':web?'webRoute':'engine');
    const flags=generationFlags(choice,web,image);
    if(job.cancelled)throw Error('cancelled');
    return new Promise((resolve,reject)=>{
      const child=spawn(codex,flags,opts);
      let last='',failure='',complete=false,seen=0,settled=false,reason='';
      const visited=new Set();
      const stop=()=>{if(!settled)child.kill();};
      const timer=setTimeout(()=>{reason='Время ожидания ChatGPT истекло.';stop();},({persistent:3600000,ultra:1800000,max:1200000,xhigh:900000,high:540000})[choice.effort]||(web?280000:240000));
      function finish(error){
        if(settled)return;settled=true;clearTimeout(timer);job.aborts?.delete(stop);
        if(error)reject(Object.assign(Error('codex exec'),{public:error}));
        else resolve({choice,text:last.trim(),visited:[...visited],searches:seen});
      }
      (job.aborts??=new Set()).add(stop);
      function explain(s){
        if(/usage.limit|rate.limit|quota|limit.reached|429/i.test(s))return 'Исчерпан лимит Codex для этого аккаунта.';
        if(/model.+(?:not.found|unavailable|unsupported|not.supported)|invalid.+effort/i.test(s))return 'Выбранная модель или уровень недоступны. Проверьте «Модели клиента».';
        if(/unauthorized|login|sign.in|authenticat|401/i.test(s))return 'Проверьте вход через ChatGPT в Codex CLI.';
        if(/network|connection|stream disconnected|proxy|timeout/i.test(s))return 'Прервалось подключение Codex к ChatGPT.';
        return 'Codex CLI не завершил ответ. Проверьте вход и версию CLI.';
      }
      child.on('error',()=>finish('Не удалось запустить Codex CLI.'));
      child.stdin.on('error',()=>{});
      child.stderr.on('data',b=>{failure=(failure+b.toString('utf8')).slice(-1500);});
      function update(note){
        try{onEvent?.(note);}catch{stop();}
      }
      createInterface({input:child.stdout,crlfDelay:Infinity}).on('line',line=>{
        let r;try{r=JSON.parse(line);}catch{return;}
        if(r.type==='turn.completed'){complete=true;return;}
        if(r.type==='turn.failed')reason=explain(r.error?.message||'');
        if(r.type==='turn.started')update(web?'GPT проверяет открытые источники':'GPT сопоставляет переданные фрагменты');
        const x=r.item;
        if(!x)return;
        if(['command_execution','mcp_tool_call','file_change','collab_tool_call'].includes(x.type)||!web&&x.type==='web_search'){
          reason='Проход остановлен из-за неожиданного инструмента.';stop();return;
        }
        if(r.type!=='item.completed')return;
        if(x.type==='agent_message')last=String(x.text||'').slice(0,120000);
        if(web&&x.type==='web_search'){
          ++seen;
          if(x.action?.url)visited.add(x.action.url);
          update('GPT проверяет источники · '+seen);
        }
      });
      child.once('close',code=>finish(reason||(code===0&&complete&&last.trim()?'':explain(failure))));
      child.stdin.end(prompt,'utf8');
    });
  }
  return {limited,embed,account,generate,modelsForAccount,resolveModel,workload,tune,valid,settingsPath,readLimit:()=>limits.read};
};

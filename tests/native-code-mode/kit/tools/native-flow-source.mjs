// This pure factory is the portable client for Code Mode. It imports
// nothing, never asks for permissions and never evaluates a recipe or MCP data.
// Host tools, their schemas and the persistence adapter are provided by the caller.
export function createFlow(tools, host={}) {
  const entries=()=> Array.from(typeof host.catalog==='function'?host.catalog():host.catalog||[]);
  const now=host.now||(()=>typeof performance==='object'?performance.now():Date.now());
  const tick=()=>Math.max(0,now()-origin);
  const origin=now(),known=new Map(),requests=new Map(),counts=new Map(),seen=new Map();
  const timeline=[],schemaCache=new Map(),issues=[],registry=new Map();
  // Usage is cumulative. Diagnostics keep a bounded window, never the full
  // stream of tool replies. A cell can request just totals with {limit:0}.
  const revisions=new Map();
  let sent=0,received=0,events=0,warnings=0;
  const record=e=>{events++;if(timeline.length>=256)timeline.shift();timeline.push(e)};
  const note=e=>{warnings++;if(issues.length>=64)issues.shift();issues.push(e)};
  const versioned=v=>v!==null&&v!==undefined&&(typeof v!=='string'||v.trim().length>0);
  let generation=0,serial=0;
  const revision=name=>revisions.get(name)??generation;
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  const enc=x=>JSON.stringify(x,(_,v)=>typeof v==='bigint'?{$bigint:String(v)}:v);
  const bytes=s=>{
    if(typeof Buffer!=='undefined')return Buffer.byteLength(s);
    let n=0;for(let i=0;i<s.length;i++){const k=s.charCodeAt(i);
      if(k<128)n++;else if(k<2048)n+=2;else if(k>=55296&&k<56320&&s.charCodeAt(i+1)>=56320&&s.charCodeAt(i+1)<=57343){i++;n+=4}else n+=3}
    return n;
  };
  const size=x=>{try{return bytes(enc(x)??'')}catch{return null}};
  const canonical=v=>{
    if(v===null||['string','boolean'].includes(typeof v))return enc(v);
    if(typeof v==='number'&&Number.isFinite(v))return Object.is(v,-0)?'-0':enc(v);
    if(Array.isArray(v)&&Object.keys(v).length===v.length)return '['+Array.from(v,canonical).join(',')+']';
    if(v&&typeof v==='object'&&[null,Object.prototype].includes(Object.getPrototypeOf(v)))
      return '{'+Object.keys(v).sort().map(k=>enc(k)+':'+canonical(v[k])).join(',')+'}';
    throw Error('Для повторного использования нужны полные конечные данные JSON.');
  };
  const inc=key=>counts.set(key,(counts.get(key)||0)+1);
  const limit=(n,lo,hi,label)=>{if(!Number.isInteger(n)||n<lo||n>hi)throw Error(label+' '+lo+'…'+hi);return n};
  const asText=r=>r?.content?.filter(b=>b.type==='text').map(b=>b.text).join('\n')||'';
  function failure(message,reply){
    const e=Error(message);if(reply!==undefined)e.reply=reply;return e;
  }
  function rejected(kind,name,r,detail){
    const e=failure(name+' · '+String(detail||'Ошибка').slice(0,512),r);
    e.kind=kind;throw e;
  }
  function check(r,name='MCP',strict=false){
    if(!r||typeof r!=='object')throw failure(name+' не вернул результат',r);
    const s=r.structuredContent;
    const detail=()=>s?.stderr?.text||s?.error?.message||s?.error||r.error?.message||asText(r)||s?.state;
    if(s?.state==='interrupted')rejected('transport',name,r,detail());
    if(s?.state!=='running'&&typeof s?.exit_code==='number'&&s.exit_code!==0)
      rejected('process',name,r,detail()||'Код завершения '+s.exit_code);
    if(r.isError||r.error||['failed','error','timeout','timed_out','canceled','cancelled'].includes(s?.state))
      rejected('tool',name,r,detail());
    if(strict&&s){
      // Traverse declared envelopes, not arbitrary document rows or log text.
      const queue=[s],visited=new Set();
      for(let i=0;i<queue.length;i++){
        const x=queue[i];
        if(!x||typeof x!=='object'||visited.has(x))continue;
        visited.add(x);
        if(x.ok===false||x.success===false||x.fail===true||x.failed===true||x.isError===true||
          /^(fail|failed|error|invalid|cancelled|canceled|timeout)$/i.test(x.status??x.state)||
          (typeof x.exit_code==='number'&&x.exit_code!==0)||x.errors?.length>0||
          (x.errors&&typeof x.errors==='object'&&Object.keys(x.errors).length>0)||
          (typeof x.errors==='number'&&x.errors>0)||x.error)
          rejected('application',name,r,x.error?.message||x.message||'Прикладная ошибка в результате');
        if(x.complete===false||x.partial===true||x.status==='partial'||x.review_required===true)
          rejected('incomplete',name,r,'Результат неполный');
        const children=Array.isArray(x)?x:['result','results','branches','steps','payload','data','structuredContent','validation','jobs'].map(k=>x[k]).filter(v=>v&&typeof v==='object');
        if(queue.length+children.length>4096)rejected('incomplete',name,r,'Для большого набора нужна предметная проверка');
        for(const child of children)if(child&&typeof child==='object')queue.push(child);
      }
    }
    return r;
  }
  function map(query='',full=false) {
    const q=query.toLowerCase().split(/\s+/u).filter(Boolean);
    const current=new Map(entries().filter(e=>e?.name).map(e=>[e.name,e]));
    for(const [n,e] of schemaCache)if(!current.has(n))current.set(n,e);
    return [...current.values()].filter(e=>q.every(t=>(e.name+' '+(e.description||'')).toLowerCase().includes(t)))
      .map(e=>({name:e.name,status:known.get(e.name)||'listed',...(full&&{description:e.description,inputSchema:e.inputSchema})}));
  }
  async function discover(name,refresh=false){
    if(typeof name!=='string'||!name)throw Error('Нужно точное имя инструмента.');
    if(!refresh&&schemaCache.has(name))return schemaCache.get(name);
    if(refresh){
      schemaCache.delete(name);
      known.delete(name);
      revisions.set(name,++serial);
      if(name===nativeName)picks=new WeakMap();
      const prefix='['+enc(name)+',';
      for(const key of seen.keys())if(key.startsWith(prefix))seen.delete(key);
    }
    const rev=revision(name);
    const listed=entries().find(x=>x.name===name);
    let spec;
    if(!refresh&&name===nativeName&&listed&&typeof tools[name]==='function')spec=listed;
    else if(typeof tools.tool_search==='function' && (name.startsWith('mcp__')||typeof tools[name]!=='function')){
      const started=tick();
      const query=name===nativeName?'native_js js language code script_path':name.split('__').at(-1);
      let response=await tools.tool_search({query,limit:8});
      if(rev!==revision(name))throw Error('Схема изменилась во время поиска '+name);
      if(!response?.tools?.some(s=>s.name===name)){
        inc('discovery');response=await tools.tool_search({query:name===nativeName?'native_js js node python powershell bun':name.replace(/^mcp__/,'').replaceAll('__',' '),limit:16});
      }
      if(rev!==revision(name))throw Error('Схема изменилась во время поиска '+name);
      spec=response?.tools?.find(x=>x.name===name);
      inc('discovery');record({type:'discovery',name,ms:tick()-started,start:started,bytes:size(response),ok:!!spec});
      if(!spec) {known.set(name,'unavailable');throw failure('В этом подключении нет '+name,response)}
    }else if(typeof tools[name]==='function'&&(listed||own(tools,name)))spec=listed||{name};
    if(!spec||typeof tools[name]!=='function'){known.set(name,'unavailable');throw Error('Инструмент недоступен '+name)}
    if(rev!==revision(name))throw Error('Схема изменилась во время поиска '+name);
    known.set(name,'available');schemaCache.set(name,spec);return spec;
  }
  function once(key,fn){
    if(requests.has(key)){inc('coalesced');return requests.get(key)}
    const p=Promise.resolve().then(fn);
    requests.set(key,p);p.then(()=>requests.delete(key),()=>requests.delete(key));return p;
  }
  // Codex reads the title from arguments before invoking a tool. Never copy source,
  // query text, absolute directories or user data into a fallback caption.
  function caption(a) {
    const t=typeof a.title==='string'?a.title.trim().replace(/\s+/g,' '):'';
    const short=s=>s.slice(0,80).replace(/[\uD800-\uDBFF]$/,'');
    if(t&&!/^(native(\s+(js|python|powershell|bun))?|js|javascript|node(\.?js)?|python|powershell|bun)$/i.test(t))return short(t);
    if(a.job_id||a.job_ids)return a.stream?'Дочитать '+(a.stream==='stderr'?'ошибки':'результат')+' с байта '+(Number.isSafeInteger(a.offset)?a.offset:0)
      :a.wait_ms===0?'Проверить состояние запуска':a.job_ids?'Дождаться группы запусков':'Дождаться завершения запуска';
    if(a.catalog)return 'Найти библиотеки в каталоге';
    if(a.show_error)return 'Прочитать причину сбоя';
    const label=(key,choices,other)=>typeof key==='string'&&own(choices,key)?choices[key]:other;
    if(a.values)return label(a.values,{list:'Показать сохранённые значения',put:'Сохранить данные',read:'Прочитать сохранённые данные',drop:'Удалить сохранённые данные',capture:'Сохранить переменную'},'Проверить обмен данными');
    if(a.edit)return label(a.edit.action,{apply:'Исправить строки кода',rerun:'Повторить запуск кода',history:'Открыть историю правок',diff:'Сравнить версии кода',fork:'Создать версию кода',rollback:'Восстановить версию кода'},'Открыть версию кода');
    if(a.op)return label(a.op,{help:'Подобрать действие',doctor:'Проверить среды',profile:'Проверить время и расход',kit:'Загрузить библиотеку Code Mode','document.read':'Прочитать документ','document.diff':'Сравнить документы','table.page':'Прочитать страницу таблицы','table.diff':'Сравнить таблицы','table.check':'Проверить строки таблицы'},/^[a-z][a-z0-9._-]{0,48}$/i.test(a.op)?'Выполнить операцию '+a.op:'Обработать данные');
    if(typeof a.script_path==='string'){
      const f=a.script_path.split(/[\\/]/).pop();
      return f&&!/[\p{C}?&#]/u.test(f)?short('Запустить '+f):'Запустить сценарий из файла';
    }
    const l=['js','javascript'].includes(a.language)?'node':a.language||'node';
    const names={node:'Node.js',python:'Python',powershell:'PowerShell',bun:a.source_type==='typescript'?'TypeScript в Bun':'JavaScript в Bun'};
    return l==='bun'?'Выполнить '+names.bun:'Выполнить код в '+(own(names,l)?names[l]:/^[a-z]{1,14}$/.test(l)?l:'выбранной среде');
  }
  // A claimed pure step may call a versioned reader. It cannot make the outcome
  // of an arbitrary program, a mutation or an observation into a cache entry.
  function reusable(name,a){
    if(['apply_patch','exec_command','write_stdin'].includes(name))return false;
    if(typeof name!=='string'||!name.startsWith('mcp__native_js__'))return true;
    if(name!==nativeName)return name==='mcp__native_js__js_read_report';
    if(!a||typeof a!=='object'||['job_id','job_ids','edit','save_as','save_source','show_error','values','code','script_path'].some(k=>own(a,k)))return false;
    if(a.inputs?.save||a.inputs?.into_session)return false;
    return /^(?:help|api|kit|query|catalog|table\.(?:page|check|diff)|calc\.(?:total|page)|object\.(?:list|info|read|page|trace)|snapshot\.load|document\.(?:read|diff|verify)|index\.(?:search|impact|source)|engineering\.check|recipe\.(?:search|impact|plan|parameters)|checkpoint\.get)$/u.test(a.op);
  }
  async function call(name,args={},opts={}){
    if((opts.readOnly===true||opts.pure===true)&&!reusable(name,args))
      throw failure('Для изменения данных или проверки текущего состояния отключите readOnly и pure');
    if(name===nativeName&&args&&typeof args==='object'&&!Array.isArray(args))args={...args,title:caption(args)};
    const rev=revision(name);
    if(opts.readOnly===true&&opts.version!==undefined&&!versioned(opts.version))
      throw failure('Укажите версию для кэша или опустите её для одного параллельного чтения.');
    const epoch=generation;
    const key=opts.readOnly===true?canonical([name,rev,args,opts.version??null]):null;
    if(key!==null&&opts.version!==undefined&&seen.has(key)){inc('reused');return JSON.parse(seen.get(key))}
    const doCall=async()=>{
      if(rev!==revision(name))throw Error('Обновите выбор инструмента '+name);
      if(!schemaCache.has(name))await once('schema:'+rev+':'+name,()=>discover(name));
      if(rev!==revision(name))throw Error('Схема изменилась до вызова '+name);
      const evt={type:'tool',name,start:tick(),node:opts.node,request_bytes:size(args),ok:false};
      record(evt);inc('tools');sent+=evt.request_bytes||0;
      if(key&&key.length<=12000&&registry.size<256){const count=registry.get(key)||0;registry.set(key,count+1);if(count)note({kind:'repeated-read',name,count:count+1})}
      try{
        const response=await tools[name](args);
        if(rev===revision(name))known.set(name,'answered');evt.response_bytes=size(response);
        if(epoch===generation)received+=evt.response_bytes||0;
        if(name===nativeName && !args.show_error && response?.isError===true &&
            (response._meta?.['native-execution/show-error']===true || response.structuredContent?.native_view?.show_error===true) &&
            opts.showError!==false &&
            rev===revision(name) && !opts.signal?.aborted){
          // One observation, never another execution. A failed read cannot
          // replace the original error or cause a retry of the original call.
          try{
            await call(name,{title:'Показать причину ошибки',show_error:true},{showError:false});
            inc('errorViews');
          }catch{note({kind:'error-view-unavailable',node:opts.node})}
        }
        const cancelled=name===nativeName&&args.action==='cancel'&&args.job_id&&args.job_id===response?.structuredContent?.job_id&&
          response.structuredContent.state==='cancelled'&&!response.isError&&!response.error;
        const r=cancelled?response:check(response,name);evt.ok=true;if(rev===revision(name))known.set(name,'verified');
        if(key&&rev===revision(name)&&key.length<=32768&&opts.version!==undefined&&r.structuredContent?.state!=='running'&&evt.response_bytes!=null&&evt.response_bytes<262144&&seen.size<64){
          try{seen.set(key,canonical(r))}catch{}
        }
        return r;
      }catch(e){if(rev===revision(name))known.set(name,e.reply?'operation-error':'transport-error');throw e}
      finally{evt.ms=tick()-evt.start}
    };
    if(!key)return doCall();
    const active='call:'+key;
    if(!requests.has(active))return once(active,doCall);
    // Only the joining reader pays for isolation. The original scheduler
    // still performs a single I/O. Code Mode also works without structuredClone.
    const shared=await once(active,doCall);
    if(typeof structuredClone==='function')return structuredClone(shared);
    return JSON.parse(canonical(shared));
  }
  const nativeName='mcp__native_js__js';
  let broken=false,probe;
  const disconnected=e=>e?.kind==='transport'||(!e?.reply?.structuredContent&&/transport (?:is )?closed|connection (?:is )?closed|disconnected from server/i.test(e?.message||''));
  async function health(options={}){
    const stage=options.synthetic===true?'synthetic':options.synthetic===false?'working':'unspecified';
    const receipt={stage,tool:nativeName,rules:options.rules||null,available:false};
    try{
      if(!schemaCache.has(nativeName))await once('schema:'+revision(nativeName)+':'+nativeName,()=>discover(nativeName));
    }catch{return {...receipt,status:'unavailable'}}
    if(!probe){
      const rev=revision(nativeName);
      const pending=call(nativeName,{op:'profile',title:'Проверить подключение Native',output_format:'raw'}).then(r=>{
        const s=r.structuredContent;
        if(!s?.version||rev!==revision(nativeName))throw failure('Нет подтверждения версии сервера',r);
        broken=false;
        return {available:true,status:'verified',version:s.version,engine:s.release,channel:s.connection?.transport?.id};
      }).catch(error=>({status:disconnected(error)?'disconnected':'unverified'}));
      probe=pending;
      pending.finally(()=>{if(probe===pending)probe=undefined});
    }
    return {...receipt,...await probe};
  }
  function preflight(args){
    if(!args||typeof args!=='object'||Array.isArray(args))throw failure('Нужны аргументы Native');
    if(own(args,'yield_after_ms'))limit(args.yield_after_ms,0,15000,'yield_after_ms');
    if(own(args,'code')&&own(args,'script_path')||args.edit&&(own(args,'code')||own(args,'script_path')))
      throw failure('Выберите одно из code, script_path, edit');
    if(args.project&&args.cwd)throw failure('Для проекта укажите project без cwd');
    if(args.job_id&&args.job_ids)throw failure('Выберите job_id или job_ids');
    if(args.job_ids&&(!Array.isArray(args.job_ids)||!args.job_ids.length||args.job_ids.length>32||
      args.job_ids.some(x=>typeof x!=='string'||!x.trim())||new Set(args.job_ids).size!==args.job_ids.length))
      throw failure('Нужны 1…32 различных job_ids');
    if(own(args,'wait_for')&&(!args.job_ids||!['any','all'].includes(args.wait_for)))throw failure('Для job_ids укажите wait_for any или all');
    const short=own(args,'wait_ms'),long=own(args,'wait_total_ms');
    if(short&&long)throw failure('Выберите один срок ожидания');
    if((short||long)&&!args.job_id&&!Array.isArray(args.job_ids))throw failure('Для ожидания нужен job_id или job_ids');
    if(short)limit(args.wait_ms,0,15000,'wait_ms');
    if(long)limit(args.wait_total_ms,1,300000,'wait_total_ms');
    if(own(args,'action') && (args.action!=='cancel'||!args.job_id||
       Object.keys(args).some(k=>!['action','job_id','title','wait_ms','output_format','result_language'].includes(k))))
      throw failure('Для отмены укажите один job_id, action:"cancel" и при необходимости wait_ms без кода и чтения');
  }
  async function native(args,opt={}){
    preflight(args);
    if(opt.verify!=null&&typeof opt.verify!=='function')throw failure('Нужна функция verify');
    if(opt.signal?.aborted)rejected('aborted',nativeName,null,'Операция отменена до отправки');
    if(broken&&!(await health()).available)rejected('transport',nativeName,null,'Канал закрыт. Код не отправлялся');
    try{
      const reply=await dispatch(args,opt);
      const s=reply.structuredContent;
      if(s?.state!=='running'){
        if(args.save_as&&args.output_format!=='report'&&args.output_format!=='raw_view'&&
          (s?.transfer?.saved?.name!==args.save_as||!Number.isSafeInteger(s.transfer.saved.version)))
          rejected('transfer',nativeName,reply,'Нет подтверждения transfer.saved. Проверьте эффект запуска до повтора');
        const confirmedCancel=args.action==='cancel'&&args.job_id&&args.job_id===s?.job_id&&s.state==='cancelled'&&!reply.isError&&!reply.error;
        if(opt.strict&&!confirmedCancel){
          check(reply,nativeName,true);
          // Older completed jobs have no compact verdict. Only decode known
          // check contracts. Program output and table rows are arbitrary data.
          if(['table.check','document.diff','engineering.check','recipe.test','recipe.run','recipe.resume'].includes(args.op)||
             args.op==='table.diff'&&args.inputs?.audit===true){
            let verdict=s?.validation??s?.result??s;
            if(verdict?.op&&verdict.op!==args.op)rejected('incomplete',args.op,reply,'Не совпадает операция проверки');
            if(typeof verdict?.ok!=='boolean'){
              const out=s?.stdout??s?.streams?.stdout;
              if(!out?.truncated&&typeof out?.text==='string'&&out.text.length<=262146){
                try{const body=JSON.parse(out.text);verdict=body?.result??body}catch{}
              }
            }
            if(verdict?.ok===false)rejected('application',args.op,reply,'Проверка вернула ok=false');
            if(verdict?.ok!==true||verdict.complete===false||verdict.review_required===true)
              rejected('incomplete',args.op,reply,'Для подтверждения проверки нужен полный результат');
          }
        }
        if(opt.verify&&await opt.verify(reply)!==true)rejected('application',nativeName,reply,'Не выполнено условие verify');
      }
      return reply;
    }catch(e){
      if(disconnected(e)&&e.kind!=='aborted'){
        broken=true;note({kind:'transport-closed',replayed:false});
        const prefix='['+enc(nativeName)+',';
        for(const key of seen.keys())if(key.startsWith(prefix))seen.delete(key);
        picks=new WeakMap();
        e.kind='transport';e.replayed=false;
      }
      throw e;
    }
  }
  async function dispatch(args,opt){
    const short=own(args,'wait_ms'),long=own(args,'wait_total_ms');
    // Launch awaits by default. A bounded observation is a single request.
    const follow=opt.wait??!(args.job_id&&(short||long||args.stream));
    const budget=follow?limit(opt.timeout??120000,1,86400000,'Срок ожидания, мс'):0;
    const epoch=revision(nativeName);
    const send=a=>call(nativeName,{output_format:'raw',...a},opt);
    let r=await send(args),s=r.structuredContent;
    const started=now(),id=s?.job_id,ticket=s?.source_revision;
    if(s?.state==='running'&&!Array.isArray(args.job_ids)&&!(typeof id==='string'&&id.trim()))
      throw failure('Нет идентификатора незавершённого запуска',r);
    if(args.job_id&&id&&String(args.job_id).toLowerCase()!==String(id).toLowerCase())
      throw failure('Ответ относится к другому запуску',r);
    if(follow&&id&&s?.state==='running'){
      let n=0;
      // The client is portable across older servers. Choose one event-based
      // wait only when the connected tool declares it, never on a timeout retry.
      const schema=schemaCache.get(nativeName);
      const extended=schema?.inputSchema?.properties?.wait_total_ms?.maximum===300000||
        /\bwait_total_ms\b/u.test(schema?.description??'');
      const signal=opt.signal;
      let cancel;
      const abort=()=>{
        if(!cancel&&opt.cancelOnAbort===true&&epoch===revision(nativeName))
          cancel=call(nativeName,{title:'Отменить запуск по запросу',job_id:id,action:'cancel',output_format:'raw'}).then(x=>x,e=>e.reply);
      };
      signal?.addEventListener?.('abort',abort,{once:true});
      try{
      while(s?.state==='running'){
        if(signal?.aborted){
          abort();const outcome=await cancel;
          rejected('aborted',nativeName,outcome||r,outcome?.structuredContent?.state==='cancelled'?'Запуск отменён':'Ожидание прервано. Проверьте job_id '+id);
        }
        if(epoch!==revision(nativeName))throw failure('Сменилось подключение. Сначала проверьте исход запуска.',r);
        const left=Math.floor(budget-(now()-started));
        if(left<1||n>=256)throw failure('Ожидание завершено, проверьте job_id '+id,r);
        if(++n===4)note({kind:'long-wait',job:id});
        inc('waits');
        const span=signal&&!opt.cancelOnAbort?{wait_ms:Math.min(left,1500)}:
          extended&&left>15000?{wait_total_ms:Math.min(left,300000)}:{wait_ms:Math.min(left,15000)};
        let refused;
        try {
          r=await call(nativeName,{title:opt.waitTitle||'Дождаться результата · '+caption(args),job_id:id,...span,output_format:'raw'},{node:opt.node});
        } catch (error) {
          if(!error.reply?.structuredContent?.job_id)throw error;
          refused=error;r=error.reply;
        }
        s=r.structuredContent;
        if(epoch!==revision(nativeName))throw failure('Сменилось подключение во время ожидания. Проверьте исход запуска.');
        if(s?.job_id!==id)throw failure('Изменился идентификатор запуска');
        if(ticket?.ref&&s.source_revision?.ref&&ticket.ref!==s.source_revision.ref)
          throw failure('Ожидание вернуло другую ревизию исходника');
        if(refused){
          if(ticket?.ref&&!s.source_revision)refused.reply={...r,structuredContent:{...s,source_revision:ticket}};
          throw refused;
        }
        if(!['running','completed'].includes(s.state))throw failure('Нет подтверждения состояния запуска '+id,r);
      }
      }finally{signal?.removeEventListener?.('abort',abort)}
    }
    if(ticket?.ref&&s&&!s.source_revision&&s.job_id===id&&epoch===revision(nativeName))
      r={...r,structuredContent:{...s,source_revision:ticket}};
    if(epoch===revision(nativeName)&&typeof args.code==='string'&&args.code&&args.code.length<=12000){
      const k='source:'+enc([args.language??'node',args.session_id??'main',args.project,args.interpreter,args.mode,args.cwd,args.source_type,args.code]);
      if(registry.has(k))note({kind:'repeated-source',chars:args.code.length});
      if(registry.size<256&&k.length<=16384)registry.set(k,1);
    }
    return r;
  }
  // Keep request order in the result and use onSettled for completion order.
  // Invalid items never enter the worker pool. The diagnostic is shared.
  async function batch(items,opt={}){
    if(!Array.isArray(items))throw failure('Для пакета нужен список');
    const count=limit(items.length,1,1024,'Число вызовов');
    const width=limit(opt.limit??4,1,32,'Параллелизм');
    for(const k of ['onSettled','verify'])if(opt[k]!=null&&typeof opt[k]!=='function')throw failure('Нужна функция '+k);
    if(opt.timeout!=null)limit(opt.timeout,1,86400000,'Срок ожидания, мс');
    const results=Array(count),issues=[],byMessage=new Map(),queue=[];
    const reject=(index,error,kind=error.kind||'operation')=>{
      const message=String(error.message||error),key=kind+'\n'+message;
      if(!byMessage.has(key)){
        byMessage.set(key,issues.length);
        issues.push({kind,message,indices:[]});
      }
      const issue=byMessage.get(key);
      issues[issue].indices.push(index);
      results[index]={ok:false,issue,...(error.reply&&{reply:error.reply})};
    };
    let baseError;
    if(opt.base)try{preflight(opt.base)}catch(e){baseError=e}
    for(let i=0;i<count;i++){
      try{
        if(!items[i]||typeof items[i]!=='object'||Array.isArray(items[i]))throw failure('Нужен объект аргументов');
        if(baseError&&!Object.keys(opt.base).some(k=>own(items[i],k)))throw baseError;
        const a={...opt.base,...items[i]};
        preflight(a);queue.push([i,a]);
      }catch(error){reject(i,error,'preflight')}
    }
    let next=0,stop=false;
    async function worker(){
      while(next<queue.length){
        const [i,a]=queue[next++];
        if(stop){reject(i,Error('Отправка остановлена до восстановления канала'),'skipped');continue}
        try{
          const value=await native(a,{strict:opt.strict??true,timeout:opt.timeout,signal:opt.signal,
            cancelOnAbort:opt.cancelOnAbort,node:i,verify:opt.verify?(r=>opt.verify(r,i)):undefined});
          results[i]={ok:true,value};
        }catch(error){
          reject(i,error);
          if(error.kind==='transport')stop=true;
        }
        if(opt.onSettled)try{await opt.onSettled(results[i],i)}catch(e){
          issues.push({kind:'callback',message:e.message,indices:[i]});
        }
      }
    }
    await Promise.all(Array.from({length:Math.min(width,queue.length)},worker));
    return {ok:!issues.length,results,issues};
  }
  function saved(reply){
    const x=check(reply).structuredContent?.transfer?.saved;
    if(!x?.name||!Number.isSafeInteger(x.version)||x.version<1)throw failure('Нет transfer.saved',reply);
    return {load_versions:{[x.name]:x.version}};
  }
  // A checkpoint deliberately omits the source, instructions, code values,
  // credentials and full results. Restoring never starts a process.
  function handoff(task,environment){
    if(!versioned(environment)||!host.scope||typeof environment!=='string'||environment.length>256)throw failure('Укажите scope и версию среды');
    const store=checkpoint(task),key=canonical([host.scope,environment]);
    const validate=x=>{
      if(!x||typeof x!=='object'||Array.isArray(x)||!x.next||!x.language)throw failure('Укажите language и next');
      const value={};
      for(const [k,v] of Object.entries(x)){
        if(!['ref','job_id','session_id','language','next','sha256','project_id','engine'].includes(k)||
          typeof v!=='string'||!/^[\p{L}\p{N}_.-]{1,80}$/u.test(v))throw failure('Нужно краткое имя без кода и путей · '+k);
        if(k==='ref')ref(v);
        if(k==='sha256'&&!/^[a-f0-9]{64}$/.test(v))throw failure('Нужна версия SHA-256');
        value[k]=v;
      }
      return value;
    };
    return {
      async save(x){const value=validate(x);await store.put('state',key,enc(value));return value},
      async load(){const v=await store.get('state',key);return v===undefined?null:validate(JSON.parse(v))}
    };
  }
  // Persist only the immutable revision handle between Code Mode cells.
  // Neither the source, an executable helper, nor a job identifier is needed.
  function ref(value){
    const r=value?.reply??value,s=r?.structuredContent;
    if(s?.state==='running')throw failure('Сначала дождитесь результата по job_id',r);
    const k=typeof value==='string'?value:s?.source_revision?.ref;
    if(typeof k!=='string'||!/^[A-Za-zА-Яа-яЁё0-9_][A-Za-zА-Яа-яЁё0-9_.-]{0,63}$/u.test(k)||
        /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/iu.test(k))
      throw failure('Нужна ссылка code_ref или source_revision.ref. Для поиска используйте edit.action history');
    return k;
  }
  async function edit(value,change,fields={},options={}){
    const action=typeof change==='string'?{action:change}:Array.isArray(change)?{changes:change}:change;
    if(!action||typeof action!=='object'||own(action,'ref')||!fields||typeof fields!=='object'||Array.isArray(fields)||
       ['code','script_path','op','values','edit','catalog','job_id','job_ids','project','interpreter','cwd','source_type'].some(k=>own(fields,k)))
      throw failure('Укажите одну правку или действие с версией, без кода и смены среды');
    const key=ref(value);
    if(!fields.title)fields={...fields,title:({rerun:'Повторить расчёт',export:'Сохранить исходник',show:'Прочитать исходник',
      diff:'Сравнить версии',find:'Найти строки',fork:'Создать ветку',rollback:'Восстановить версию'})[action.action]||'Исправить ячейку'};
    return native({...fields,edit:{...action,ref:key}},options);
  }
  async function pages(get,{first=null,next=x=>x.next_cursor,rows=x=>x.rows,expected,key,max=2048,checkPage,onPage,keep=true}={}){
    limit(max,1,100000,'Число страниц');
    if(expected!==undefined)limit(expected,0,Number.MAX_SAFE_INTEGER,'Число строк');
    if([get,next,rows].some(fn=>typeof fn!=='function')||
       [checkPage,key,onPage].some(fn=>fn!=null&&typeof fn!=='function'))
      throw Error('Для обработки страниц нужны функции.');
    let cursor=first,items=0;
    const result=[],originals=[],cursors=new Set(),ids=new Set();
    for(let n=0;n<max;n++){
      const encoded=canonical(cursor);
      if(cursors.has(encoded))throw Error('Зацикленный курсор страницы '+(n+1));
      cursors.add(encoded);
      const raw=await get(cursor,n);
      const mcp=raw&&(own(raw,'structuredContent')||Array.isArray(raw.content)||raw.isError);
      const data=mcp?(check(raw).structuredContent??raw):raw;
      const part=rows(data);
      if(!Array.isArray(part))throw failure('Нет строк на странице '+(n+1),raw);
      if(checkPage&&!(await checkPage(data,n)))throw failure('Пропуск или повреждение страницы '+(n+1),raw);
      if(key)for(const row of part){
        const k=canonical(key(row));if(ids.has(k))throw failure('Повтор строки на странице '+(n+1),raw);ids.add(k);
      }
      // Measure the source before giving the consumer a page to aggregate.
      items+=part.length;
      cursor=next(data,n);
      if(cursor===undefined)throw failure('Нет признака конца или курсора страницы '+(n+1),raw);
      if(cursor!==null&&cursors.has(canonical(cursor)))throw failure('Зацикленный курсор страницы '+(n+1),raw);
      if(expected!==undefined&&(items>expected||cursor===null&&items!==expected))
        throw failure('Получено '+items+' из '+expected,raw);
      if(cursor!==null&&n+1===max)throw failure('Превышен предел страниц. Полнота не подтверждена.',raw);
      if(keep){originals.push(raw);for(const x of part)result.push(x)}
      if(onPage)await onPage(keep?part.slice():part,raw,n);
      if(cursor===null)return {rows:result,originals,count:items,pages:n+1,complete:true};
    }
    throw Error('Превышен предел страниц. Полнота не подтверждена.');
  }
  const b64=s=>{
    if(typeof s!=='string'||s.length%4!==0||!/^[A-Za-z0-9+/]*={0,2}$/.test(s))throw Error('Повреждена кодировка потока');
    return Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(Buffer.from(s,'base64'));
  };
  const utf8=b=>typeof TextDecoder==='function'?new TextDecoder('utf-8',{fatal:true}).decode(b):
    decodeURIComponent(b.toHex().replace(/../g,'%$&'));
  // Only for an explicit request for the original. Never re-execute the cell.
  async function report(reply,opts={}){
    const cap=limit(opts.maxBytes??8388608,1,67108864,'Бюджет байтов');
    const max=limit(opts.maxPages??512,1,4096,'Число страниц');
    const unpack=link=>{
      const prefix='data:application/json;base64,';
      if(!link?.uri?.startsWith(prefix)||link.uri.length>1048576)throw Error('Повреждена ссылка отчёта.');
      return JSON.parse(utf8(b64(link.uri.slice(prefix.length))));
    };
    const find=(r,n)=>r?.content?.find(x=>x.type==='resource_link'&&x.name==='native-js-'+n+'.json');
    const ref=find(reply,'report-reference')||find(reply,'original-reference');
    if(!ref){
      const embedded=find(reply,'original');
      if(!embedded)throw Error('Нет ссылки на исходный отчёт Node.js.');
      const {texts}=unpack(embedded);
      if(!Array.isArray(texts)||texts.some(t=>typeof t!=='string'))throw Error('Неверный текст отчёта.');
      const total=texts.reduce((n,s)=>n+bytes(s),0);
      if(total>cap)throw Error('Превышен бюджет отчёта.');
      return {texts,bytes:total,pages:0};
    }
    const m=unpack(ref),full=m.format==='native-result-json-v1';
    if(!/^report-[a-f0-9]{32}$/.test(m?.report_id)||m.block!==0||m.offset!==0||
       full!==(ref.name==='native-js-report-reference.json')||(!full&&m.format!=null)||full&&(!Number.isSafeInteger(m.bytes)||m.bytes<1||m.bytes>cap||
       !/^[a-f0-9]{64}$/i.test(m.sha256)))throw Error('Неверная ссылка или превышен бюджет отчёта.');
    let n=0,total=0,blocks=full?1:null;const texts=[];
    do{
      const block=texts.length,chunks=[];
      let offset=0;
      do{
        if(++n>max)throw Error('Превышен предел страниц отчёта.');
        const r=await call('mcp__native_js__js_read_report',{title:opts.title||'Дочитать исходный вывод Node.js',
          report_id:m.report_id,block,offset,output_format:'raw',delivery:'link',preview:false},{node:opts.node});
        const p=unpack(find(r,'report-page'));
        blocks??=p.blocks;
        if(!Number.isSafeInteger(blocks)||blocks<1||blocks>max||p.blocks!==blocks||p.block!==block||
           p.offset!==offset||typeof p.text!=='string'||p.next_offset!==null&&
           (!Number.isSafeInteger(p.next_offset)||p.next_offset<=offset||!p.text.length))
          throw Error('Нарушен порядок страниц отчёта.');
        total+=bytes(p.text);
        if(total>cap||full&&(p.format!==m.format||p.sha256!==m.sha256||p.total!==m.bytes||
           total>m.bytes||p.next_offset!==(total===m.bytes?null:total)))
          throw Error('Неполный или изменённый отчёт либо превышен бюджет.');
        chunks.push(p.text);offset=p.next_offset;
      }while(offset!==null);
      texts.push(chunks.join(''));
    }while(texts.length<blocks);
    if(!full)return {texts,bytes:total,pages:n};
    const result=JSON.parse(texts[0]);
    if(!Array.isArray(result?.content))throw Error('Нет исходных блоков MCP.');
    return {result,bytes:total,pages:n,sha256:m.sha256};
  }
  async function stream(job_id,stream='stdout',opts={}){
    if(typeof job_id!=='string'||!job_id.trim()||!['stdout','stderr'].includes(stream)||
        opts.onPart!=null&&typeof opts.onPart!=='function')throw Error('Укажите запуск, поток и функцию для обработки частей.');
    const tail=opts.tailBytes!=null?limit(opts.tailBytes,1,32768,'tailBytes'):0;
    if(tail&&(opts.offset!=null||opts.length!=null))throw Error('Для хвоста не задавайте другой диапазон');
    let start=limit(opts.offset??0,0,Number.MAX_SAFE_INTEGER,'offset');
    let offset=start,total,digest,n=0,end;const parts=[];
    const cap=limit(opts.maxBytes??16777216,1,1073741824,'Бюджет байтов');
    const length=opts.length==null?null:limit(opts.length,1,cap,'length');
    if(tail>cap||length&&!Number.isSafeInteger(offset+length))throw Error('Нарушен бюджет или диапазон');
    if(opts.expectedSha256!=null&&!/^[a-f0-9]{64}$/i.test(opts.expectedSha256))throw Error('Нужен SHA-256 потока');
    if(opts.verifyDigest!=null&&(typeof opts.verifyDigest!=='function'||opts.onPart||tail||start||length))throw Error('Проверка всего содержимого требует полный поток');
    do{
      const slice=tail?{tail_bytes:tail}:{offset,...(length&&{limit_bytes:Math.min(32768,start+length-offset)})};
      const response=await native({title:opts.title,job_id,stream,...slice,preview:false},{wait:false,node:opts.node});
      const link=response.content?.find(x=>x.type==='resource_link'&&x.name===stream);
      if(!link?.uri?.startsWith('data:application/json;base64,'))throw failure('Нет исходного потока '+stream,response);
      const p=JSON.parse(utf8(b64(link.uri.split(',')[1]))),buf=b64(p.base64);
      if(!n){
        total=p.bytes;digest=p.sha256;
        if(tail)start=offset=Math.max(0,total-tail);
        end=length?Math.min(start+length,total):total;
      }
      if(!Number.isSafeInteger(total)||total<start||end-start>cap||p.bytes!==total||p.offset!==offset||
        typeof digest!=='string'||!/^[a-f0-9]{64}$/iu.test(digest)||p.sha256!==digest||offset+buf.length>end||(!buf.length&&offset<end)||
        (opts.expectedSha256&&digest.toLowerCase()!==opts.expectedSha256.toLowerCase())||tail&&offset+buf.length!==total||
        p.next_offset!==(offset+buf.length===total?null:offset+buf.length))
        throw failure('Нарушен диапазон или лимит исходника, байт '+offset,response);
      if(opts.onPart)await opts.onPart(buf,p);else parts.push(buf);
      offset+=buf.length;n++;
    }while(offset<end);
    const info={bytes:offset-start,sha256:digest,pages:n,...((tail||length||start)&&{offset:start,total,complete:start===0&&offset===total,next_offset:offset<total?offset:null})};
    if(opts.onPart)return info;
    const data=new Uint8Array(info.bytes);let pos=0;for(const b of parts){data.set(b,pos);pos+=b.length}
    if(opts.verifyDigest&&(await opts.verifyDigest(data))!==digest)throw failure('Не совпал SHA-256 содержимого');
    return {data,...info};
  }
  // A versioned checkpoint is opt-in for deterministic, read-only steps.
  // Cache keys include the actual implementation, declared external inputs,
  // dependency values, connection scope and the explicit environment revision.
  const memo=new Map();
  let memoBytes=0;
  function capacity(res={}){
    for(const field of ['cpus','freeMB','diskBusy','workerMB','diskFreeMB','diskProbeMs'])if(res[field]!=null&&(!Number.isFinite(res[field])||res[field]<0))throw Error('Неверный ресурс '+field);
    const cpu=Math.max(1,Math.floor(res.cpus||4)),free=Math.floor(res.freeMB??2048);
    const io=(res.diskBusy>=0.8||res.diskFreeMB<1024||res.diskProbeMs>=80)?1:
      (res.diskBusy>=0.55||res.diskFreeMB<4096||res.diskProbeMs>=20)?2:8;
    const reserve=free<512?1:Math.max(1,Math.floor((free-256)/(res.workerMB||224)));
    return {workers:Math.max(1,Math.min(16,cpu*2,reserve)),disk:Math.min(reserve,io),cpu:Math.min(cpu,reserve)};
  }
  async function run(steps,opt={}){
    if(!steps||typeof steps!=='object'||Array.isArray(steps))throw Error('Нужен словарь шагов.');
    const ids=Object.keys(steps);limit(ids.length,1,1024,'Число шагов');
    const dag=Object.create(null),marked=new Set(),visited=new Set();
    for(const id of ids){
      const x=steps[id],step=typeof x==='function'?{run:x}:x;
      const deps=step?.deps??[];
      if(!/^[\p{L}\p{N}_-]{1,64}$/u.test(id)||typeof step?.run!=='function'||!Array.isArray(deps)||
        deps.some(d=>typeof d!=='string'||!own(steps,d))||new Set(deps).size!==deps.length)throw Error('Неверный шаг или ссылка '+id);
      if(step.verify!=null&&typeof step.verify!=='function')throw Error('Неверная проверка шага '+id);
      if(step.pure===true&&!versioned(step.version))throw Error('Нет версии входов чистого шага '+id);
      if(step.pure===true&&(step.write||step.sideEffect))throw Error('Нельзя повторно использовать запись '+id);
      if(step.limit!=null)limit(step.limit,1,64,'Лимит ресурса '+id);
      dag[id]={...step,deps:[...deps],resource:step.resource||'general'};
    }
    function visit(id){
      if(marked.has(id))throw Error('Цикл зависимостей '+id);
      if(visited.has(id))return;
      marked.add(id);dag[id].deps.forEach(visit);marked.delete(id);visited.add(id);
    }
    ids.forEach(visit);
    const scope=opt.scope||host.scope;
    const store=opt.checkpoint;
    if(store&&(typeof store.get!=='function'||typeof store.put!=='function'))throw Error('Контрольной точке нужны методы get и put.');
    const runGeneration=generation;
    if(store&&(!scope||!opt.environment))throw Error('Для продолжения укажите область и версию среды.');
    const cap=limit(opt.limit??8,1,64,'Параллелизм');
    const budgets=Object.create(null);
    for(const [key,n]of Object.entries(opt.limits||{}))budgets[key]=limit(n,1,64,'Лимит '+key);
    const caps=Object.create(null);
    for(const step of Object.values(dag)){
      if(typeof step.resource!=='string')throw Error('Нужно имя группы ресурсов.');
      if(step.limit!=null)caps[step.resource]=Math.min(caps[step.resource]??64,step.limit);
    }
    const results=Object.create(null),errors=Object.create(null),status=Object.create(null),records=[];
    const waiting=new Set(ids),live=new Map(),load=new Map(),start=now();
    const resources=()=>capacity(typeof opt.resources==='function'?opt.resources():opt.resources||host.resources);
    const canLaunch=(step,res)=>{
      const r=step.resource,n=load.get(r)||0;
      const policy=Math.min(budgets[r]??64,r==='disk'?res.disk:r==='cpu'?res.cpu:res.workers);
      return live.size<Math.min(res.workers,cap)&&n<Math.min(caps[r]??64,policy);
    };
    const execute=async(id,step,evt)=>{
      const inputs=Object.fromEntries(step.deps.map(k=>[k,results[k]]));
      let key,reply;
      const options=o=>({...o,node:id,pure:step.pure===true});
      const ctx={id,call:(name,args,o)=>call(name,args,options(o)),native:(args,o)=>native(args,options(o)),data:(op,input,o)=>data(op,input,options(o)),signal:opt.signal};
      if(step.pure===true){
        const identity=canonical([scope||'cell',opt.environment||'session',id,String(step.run),step.version,inputs]);
        if(size(identity)<=1048576){
          key=identity;
          const saved=memo.get(key)??(store?await store.get(id,key):undefined);
          if(typeof saved==='string'){
            const decoded=JSON.parse(saved);
            if(decoded.key===key&&own(decoded,'value')&&(!step.verify||await step.verify(decoded.value,inputs))){
              evt.reused=true;inc('reused');return decoded.value;
            }
          }
        }
      }
      if(opt.signal?.aborted)throw Error('Пакет отменён до запуска.');
      reply=await step.run(inputs,ctx);
      if(reply?.isError||reply?.error||reply?.structuredContent)check(reply,id);
      if(step.verify&&!await step.verify(reply,inputs))throw failure('Результат не прошёл проверку '+id,reply);
      if(key&&generation===runGeneration&&reply?.structuredContent?.state!=='running'){
        let encoded;
        try{encoded=canonical({key,value:reply})}catch{note({kind:'not-serializable',id})}
        if(encoded&&encoded.length<1048576){
          if(store)await store.put(id,key,encoded);
          if(generation!==runGeneration)return reply;
          if(memoBytes+encoded.length+key.length>4194304){memo.clear();memoBytes=0}
          if(!memo.has(key))memoBytes+=encoded.length+key.length;
          memo.set(key,encoded);
        }
      }
      return reply;
    };
    while(waiting.size||live.size){
      const res=resources();
      for(const id of waiting){
        const step=dag[id],r=step.resource;
        const blocked=step.deps.filter(d=>status[d]==='failed'||status[d]==='skipped');
        if(blocked.length||opt.signal?.aborted){
          status[id]='skipped';waiting.delete(id);
          records.push({type:'step',id,deps:step.deps,status:'skipped',blocked,ms:0,start:now()-start});continue;
        }
        if(!step.deps.every(k=>status[k]==='done')||!canLaunch(step,res))continue;
        waiting.delete(id);load.set(r,(load.get(r)||0)+1);status[id]='running';
        const evt={type:'step',id,deps:step.deps,resource:r,start:now()-start,status:'running',ms:0};
        records.push(evt);
        const task=execute(id,step,evt).then(value=>{
          results[id]=value;status[id]=evt.status='done';
        },cause=>{
          errors[id]=cause;status[id]=evt.status='failed';evt.reason=String(cause?.message||cause).slice(0,280);
        }).finally(()=>{
          evt.ms=now()-start-evt.start;
          load.set(r,load.get(r)-1);live.delete(id);
        });
        live.set(id,task);
      }
      if(live.size)await Promise.race(live.values());
      else if(waiting.size&&![...waiting].some(id=>dag[id].deps.every(dep=>!!status[dep])))
        throw Error('Шаги не могут быть запущены.');
    }
    let end=now()-start;
    if(generation===runGeneration)for(const e of records)record({...e,start:e.start+start-origin});
    const ok=ids.every(id=>status[id]==='done');
    const result={ok,results,errors,status,trace:records,ms:end};
    if(!ok&&opt.strict)throw failure('Не выполнены '+ids.filter(id=>status[id]!=='done').join(', '),result);
    return result;
  }
  const decode=b=>typeof TextDecoder==='function'?new TextDecoder('utf-8',{fatal:true}).decode(b):decodeURIComponent(b.toHex().replace(/../g,'%$&'));
  // Inspect on every decision. A package installed since the last successful
  // cell must be visible, even when the caller memoizes other read operations.
  function interpret(s){
    if(s.projectError)return {kind:'manual',hint:s.projectError,options:[]};
    const c=s.selection;
    if(!c&&s.proposal?.kind==='install')return {...s.proposal,hint:s.input};
    // A source inspection must not dispatch an ordinary branch (e.g. "python"
    // or "node/prettier") that could run the source or write the original.
    if(c?.analysis){
      const {kind,target,execute}=c.analysis;
      if(execute!==false||c.file||!['runtime','library'].includes(c.kind)||
          !/^[a-z]+$/.test(kind)||!/^[a-z]+$/.test(target))
        return {kind:'manual',hint:'Проверьте способ анализа исходника',options:[]};
      const key=c.kind==='library'?c.language+'/'+c.name:c.language;
      return {...c,key:'inspect/'+kind+'/'+target+'/'+key};
    }
    if(c?.kind==='library')return {...c,key:c.language+'/'+c.name};
    if(c?.kind==='runtime')return {...c,key:c.language};
    if(c?.kind==='operation')return {...c,key:'op/'+c.op};
    if(c?.kind==='program')return {...c,key:'program/'+c.name};
    // Keep the compatibility hint. carry a typed, non-executable suggestion
    // through the batch adapter, without copying an arbitrary launch object.
    const f=s.field;
    const info=f?.hint??s.input;
    return {kind:'manual',hint:s.hostTool||s.route||f?.name||s.input,options:Object.keys(s.operations||{}),
      ...(typeof f?.action==='string'&&{action:f.action}),...(typeof f?.run==='boolean'&&{run:f.run}),
      ...(typeof info==='string'&&info&&{detail:info})};
  }
  // Only selections returned by this instance can skip a second lookup.
  // No task text or result is retained after its caller releases the key.
  let picks=new WeakMap();
  function copyChoice(choice){
    if(choice.analysis)choice={...choice,analysis:{...choice.analysis}};
    const l=choice.launch;
    return l?{...choice,launch:{...l,...(l.inputs&&{inputs:{...l.inputs}})}}:{...choice};
  }
  function remember(row){
    const choice=interpret(row);
    picks.set(choice,{choice:copyChoice(choice)});
    return choice;
  }
  async function choose(query,opts={}){
    const project=own(opts,'project')?{project:opts.project}:{};
    const rev=revision(nativeName);
    const selected=row=>{
      if(rev!==revision(nativeName))throw Error('Схема изменилась во время выбора средства');
      return remember(row);
    };
    if(Array.isArray(query)){
      if(!query.length||query.length>12||own(opts,'language'))throw failure('Для 1–12 задач язык задаётся по отдельности');
      const queries=query.map(v=>v&&typeof v==='object'&&!Array.isArray(v)?{...v}:v);
      const s=await data('help',{queries,...project},{node:opts.node,title:opts.pickTitle||'Подобрать средства для '+query.length+' задач'});
      if(!Array.isArray(s.results)||s.results.length!==queries.length)throw failure('Неполный список средств',s);
      return s.results.map(selected);
    }
    const s=await data('help',{query,...project,...(opts.language?{language:opts.language}:{})},
      {node:opts.node,title:opts.pickTitle||'Подобрать средство для задачи'});
    return selected(s);
  }
  // Only an explicit, externally approved local distribution can change the
  // environment. Lookups, auto() and package metadata never grant permission.
  async function ensure(query,opts={}){
    if(typeof query!=='string'||opts.project)throw failure('Установщик общей среды принимает одну задачу без project');
    const approval=own(opts,'approved')&&opts.approved;
    const pin=approval&&{name:approval.name,language:approval.language,version:approval.version,
      integrity:approval.integrity,archive:approval.archive};
    const choice=await choose(query,opts);
    if(!pin)return {choice,installed:false};
    const {name,language,version,archive,integrity}=pin;
    const same=x=>x&&x.name===name&&x.language===language&&x.version===version;
    const missing=x=>same(x)&&x.kind==='install'&&x.source==='distribution-lock'&&x.state==='not_found'&&x.integrity===integrity;
    if(choice.kind==='library'&&same(choice))return {choice,installed:false};
    const absolute=p=>typeof p==='string'&&/^(?:[a-z]:[\\/]|\/(?!\/))/i.test(p)&&
      !/[\0-\x1f]|(?:^|[\\/])\.{1,2}(?:[\\/]|$)/.test(p)&&!p.slice(2).includes(':');
    const ext={python:'.whl',powershell:'.nupkg',node:'.tgz',bun:'.tgz'};
    if(!missing(choice)||!own(ext,language)||!absolute(archive)||!archive.toLowerCase().endsWith(ext[language])||
       typeof integrity!=='string'||!/^(?:sha256:[a-f0-9]{64}|sha512-[a-zA-Z0-9+/]{86}==)$/.test(integrity))
      throw failure('Выбранный пакет, версия или архив не совпадают с разрешёнными',choice);
    const installed=await once('package:'+canonical(pin),async()=>{
      const current=(await native({title:'Проверить установщик для '+name,catalog:{query:name,language,manager:true}})).structuredContent;
      if(current?.items?.some(same))return false;
      if(current?.total!==0||!missing(current.proposal)||!absolute(current.manager)||!/[\\/]packages\.mjs$/.test(current.manager))
        throw failure('Каталог изменился или установщик не подтверждён',current);
      const sha=integrity.startsWith('sha256:');
      // Hash through an isolated Native worker, under the invoking chat's
      // permissions. Treat the approved filename as data, never source.
      const code='import {createReadStream} from "node:fs";import {lstat,realpath} from "node:fs/promises";'+
        'import {createHash} from "node:crypto";import {resolve,relative} from "node:path";'+
        'const file='+JSON.stringify(archive)+';const info=await lstat(file);'+
        'if(!info.isFile()||relative(resolve(file),await realpath(file)))throw Error("Нужен обычный файл");'+
        'const hash=createHash("'+(sha?'sha256':'sha512')+'");for await(const b of createReadStream(file))hash.update(b);'+
        'console.log(hash.digest("'+(sha?'hex':'base64')+'"));';
      const read=await native({title:'Сверить архив '+name,language:'node',mode:'isolated',code});
      const s=read.structuredContent;
      if(s?.state!=='completed'||s.exit_code!==0||(s.stdout??s.streams?.stdout)?.text?.trim()!==integrity.slice(7))
        throw failure('Контрольная сумма архива не совпадает с описью',read);
      const r=await native({title:'Установить '+name+' '+version,mode:'isolated',
        script_path:current.manager,args:['add',language,archive],timeout_ms:120000,yield_after_ms:8000},
        {node:opts.node,timeout:130000});
      if(r.structuredContent?.state!=='completed'||r.structuredContent.exit_code!==0)
        throw failure('Проверьте состояние установки перед повтором',r);
      return true;
    });
    const actual=await choose(query,opts);
    if(actual.kind!=='library'||!same(actual))throw failure('После установки не найдена запрошенная версия',actual);
    return {choice:actual,installed};
  }
  // Only caller-provided branches can run. Never evaluate a package descriptor
  // or run arbitrary code from a service. No speculative retries across languages.
  // A file branch gets its literal path exclusively from the caller. The
  // recommendation can select an existing branch but cannot supply arguments.
  function acceptsFile(language,file){
    if(typeof file!=='string'||file.length>4000||file.includes('\0'))return false;
    const suffix=/[^.\\/:]\.([a-z0-9]{1,3})$/iu.exec(file)?.[1]?.toLowerCase();
    const extensions={node:'js mjs cjs',bun:'ts tsx mts cts js mjs cjs',powershell:'ps1',python:'py pyw',
      sql:'sql',r:'r',julia:'jl',rust:'rs',c:'c',cpp:'cpp cxx cc',lua:'lua',
      matlab:'m',octave:'m',csharp:'csx',wasm:'wat'};
    return own(extensions,language)&&extensions[language].split(' ').includes(suffix);
  }
  async function auto(query,branches,opts={}){
    let choice;
    if(typeof query==='string')choice=await choose(query,opts);
    else{
      const prior=picks.get(query);
      if(!prior||own(opts,'project')||own(opts,'language'))throw failure('Укажите задачу или результат choose из этой ячейки');
      choice=copyChoice(prior.choice);
    }
    const {key,kind,language,source_type,mode}=choice;
    if(!key||!branches||!own(branches,key)||!['library','runtime','operation'].includes(kind))
      throw failure('Нет разрешённой ветки для выбора Native',choice);
    const branch=branches[key];
    if(!branch||typeof branch!=='object'||Array.isArray(branch))throw failure('Нужны параметры ветки',choice);
    const {version,...args}=branch;
    if((choice.signal&&!version)||(version!==undefined&&version!==choice.version))
      throw failure('Сверьте версию выбранного пакета',choice);
    // A short descriptive phrase can title an action. Avoid using a path,
    // code fragment, long identifier or credential-like query in the header.
    const label=typeof query==='string'&&query.length<=80&&
      /^\p{L}{1,24}(?: \p{L}{1,24})+$/u.test(query)&&
      !/(?:парол|токен|секрет|ключ доступ|password|passphrase|secret|token|auth|api key)/iu.test(query)?query:undefined;
    const title=opts.title||args.title||label;
    if(kind==='operation'){
      if(Object.keys(args).some(k=>!['inputs','session_id','title'].includes(k)))throw failure('Операция принимает inputs',choice);
      if(own(args,'inputs')&&(!args.inputs||typeof args.inputs!=='object'||Array.isArray(args.inputs)))
        throw failure('Операция принимает словарь inputs',choice);
      // Only carry typed restrictions. Metadata must never inject paths,
      // code or arbitrary arguments into the user-supplied branch.
      const audit=choice.op==='table.diff'&&(choice.audit===true||choice.launch?.inputs?.audit===true);
      const ocr=choice.op==='document.read'&&['auto','always'].includes(choice.ocr)?choice.ocr:undefined;
      if(ocr&&args.inputs&&own(args.inputs,'ocr')&&args.inputs.ocr!==ocr&&args.inputs.ocr!=='always'&&args.inputs.ocr!==true)
        throw failure('Ветка отключает запрошенное распознавание документа',choice);
      if(audit&&own(args.inputs??{},'audit')&&args.inputs.audit!==true)
        throw failure('Ветка отключает требуемую проверку ключей',choice);
      const shadows=choice.op==='doctor'&&choice.shadow===true;
      if(shadows&&args.inputs&&(own(args.inputs,'languages')||own(args.inputs,'language')&&args.inputs.language!=='python'))
        throw failure('Для проверки имён проекта выберите только Python',choice);
      const versionOnly=choice.op==='profile'&&choice.versionOnly===true;
      if(versionOnly&&args.inputs&&Object.keys(args.inputs).some(k=>k!=='limit'||args.inputs[k]!==0))
        throw failure('Для сверки версии не запрашивайте историю вызовов',choice);
      const inputs=audit?{...args.inputs,audit:true}:shadows?{...args.inputs,language:'python'}:
        versionOnly?{limit:0}:ocr?{...args.inputs,ocr:args.inputs?.ocr??ocr}:args.inputs;
      const value=await data(choice.op,inputs,{node:opts.node,title,session_id:args.session_id,timeout:opts.timeout,
        ...(audit&&choice.launch?.yield_after_ms===15000&&{yield_after_ms:15000})});
      return {choice,value};
    }
    const file=kind==='runtime'&&choice.file===true;
    const sourceOK=file?!own(args,'code')&&acceptsFile(language,args.script_path)
      :!own(args,'script_path')&&typeof args.code==='string'&&args.code.trim();
    if(!sourceOK||
       ['language','op','edit','catalog','values','job_id','job_ids','output_format'].some(k=>own(args,k))||
       (mode&&args.mode&&args.mode!==mode)||(source_type&&args.source_type&&args.source_type!==source_type))
      throw failure('Проверьте исходник и параметры выбранной ветки',choice);
    const env={};
    if(choice.environment==='project'){
      const l=choice.launch;
      if(!l||l.language!==language||!l.project||typeof l.project!=='string'||
        (own(args,'project')&&args.project!==l.project)||(own(args,'interpreter')&&args.interpreter!==l.interpreter))
        throw failure('Среда ветки отличается от результата поиска',choice);
      env.project=l.project;
      if(language==='python'&&l.interpreter)env.interpreter=l.interpreter;
    }else if(args.project||args.interpreter)throw failure('Сначала проверьте среду через choose с project',choice);
    if(choice.check==='doctor'){
      const languages=choice.analysis?.target==='wasm'&&language==='node'?['wasm','node']:[language];
      const d=await data('doctor',{languages},{node:opts.node,title:'Проверить среду · '+language,timeout:opts.timeout});
      for(const lang of languages)if(!own(d.languages??{},lang)||d.languages[lang].state!=='found')
        throw failure('Среда недоступна · '+lang,d);
    }
    const reply=await native({...args,title,language,...env,...(source_type&&{source_type}),...(mode&&{mode})},
      {node:opts.node,timeout:opts.timeout,waitTitle:opts.waitTitle});
    return {choice,reply};
  }
  async function data(op,inputs={},options={}){
    const budget=options.maxBytes===undefined?null:limit(options.maxBytes,1,1073741824,'Бюджет байтов');
    const r=await native({op,inputs,...(options.yield_after_ms!=null&&{yield_after_ms:options.yield_after_ms}),...(options.session_id&&{session_id:options.session_id}),title:options.title},options);
    const s=r?.structuredContent;
    if(!s)throw failure('Нет структурированного ответа Native',r);
    if(!s.job_id){
      if(budget!==null&&(size(s)??Infinity)>budget)throw failure('Исчерпан бюджет результата, байт '+budget,r);
      return s;
    }
    const out=s.stdout??s.streams?.stdout;
    let source=out?.text;
    if(typeof source!=='string'||out.truncated||out.bytes>bytes(source))source=decode((await stream(s.job_id,'stdout',{node:options.node,maxBytes:options.maxBytes})).data);
    if(budget!==null&&bytes(source)>budget)throw failure('Исчерпан бюджет результата, байт '+budget,r);
    let value;
    try{value=JSON.parse(source)}catch{throw failure('Ответ '+op+' не удалось прочитать целиком',r)}
    if(options.strict)check({structuredContent:value},op,true);
    return value;
  }
  function checkpoint(prefix,defaults={}){
    if(typeof prefix!=='string'||!prefix||prefix.length>100)throw Error('Укажите имя задания.');
    const skipped=id=>note({kind:'checkpoint-needs-reference',id});
    return {async get(id,key){
        if(bytes(key)>65536){skipped(id);return}
        const reply=await data('checkpoint.get',{...defaults,id:prefix+'/'+id,version:key,budget:131072});
        if(reply.hit)return reply.value;
        if(reply.filtered)skipped(id);
      },async put(id,key,value){
        if(bytes(value)+bytes(key)>95000){skipped(id);return}
        await data('checkpoint.put',{...defaults,id:prefix+'/'+id,version:key,value});
      }};
  }
  async function recipe(spec,params={},bindings={},options={}){
    if(!Array.isArray(spec?.steps)||!spec.steps.length||!spec.ref?.hash)throw Error('Получите проверенный recipe.plan.');
    if(options.hash&&options.hash!==spec.ref.hash)throw Error('Изменилась версия рецепта.');
    const graph=Object.create(null);
    function read(v,path){
      for(const k of Array.isArray(path)?path:path.split('.')){
        if(!v||typeof v!=='object'||!own(v,k))throw Error('Поле отсутствует '+String(k));v=v[k];
      }
      return v;
    }
    function expand(v,inputs,deps){
      if(!v||typeof v!=='object')return v;
      if(Array.isArray(v))return v.map(x=>expand(x,inputs,deps));
      if(Object.keys(v).length===1){
        if(own(v,'$literal'))return v.$literal;
        if(own(v,'$param'))return read(params,v.$param);
        if(own(v,'$step')){
          if(deps){deps.add(Array.isArray(v.$step)?v.$step[0]:v.$step.split('.')[0]);return}
          return read(inputs,v.$step);
        }
      }
      return Object.fromEntries(Object.entries(v).map(([k,x])=>[k,expand(x,inputs,deps)]));
    }
    for(const step of spec.steps){
      const fn=step.op==='binding'&&own(bindings,step.name)?bindings[step.name]:null;
      if(typeof fn!=='function'&&!['template','value','require','pick'].includes(step.op))throw Error('Нужна явная привязка '+String(step.name||step.op)+' или recipe.run');
      if(own(graph,step.id))throw Error('Повтор шага '+step.id);
      const deps=new Set();expand(step.inputs??{},null,deps);
      graph[step.id]={deps:[...deps],resource:fn?.resource||'general',run:async(input,ctx)=>{
        const p=expand(step.inputs??{},input);
        if(fn)return fn(p,ctx);
        if(step.op==='require'){if(!p.condition)throw Error(p.message||'Не выполнено условие');return p.value??true}
        return step.op==='pick'?read(p.value,p.path):p;
      }};
    }
    return run(graph,options);
  }
  function profile(usage,options={}){
    const n=limit(options.limit??256,0,256,'Длина журнала');
    const count=limit(options.issueLimit??64,0,64,'Число замечаний');
    if(usage!=null&&(!usage||typeof usage!=='object'||Array.isArray(usage)))throw Error('Укажите измерения модели в словаре.');
    const trace=n?timeline.slice(-n).map(x=>({...x,...(x.deps&&{deps:x.deps.slice()})})):[];
    const extra=usage&&['model_calls','input_tokens','output_tokens','cached_tokens','cost','currency']
      .filter(k=>own(usage,k)).map(k=>[k,usage[k]]);
    // Only report repeated model inputs when the caller supplies comparable,
    // non-sensitive fingerprints. They are never retained in trace output.
    for(const [k,v] of extra??[]){
      if(k==='currency'?typeof v!=='string'||!/^[A-Z]{3}$/.test(v):!Number.isFinite(v)||v<0||k!=='cost'&&!Number.isSafeInteger(v))
        throw Error('Неверное измерение модели '+k);
    }
    if(usage&&own(usage,'cached_tokens')&&own(usage,'input_tokens')&&usage.cached_tokens>usage.input_tokens)
      throw Error('Кэшированные токены входят во входные. Проверьте единицы и границы замера.');
    const notes=issues.map(x=>({...x}));
    if(Array.isArray(usage?.request_ids)){
      const unique=new Set(usage.request_ids);
      if(unique.size!==usage.request_ids.length)notes.push({kind:'replayed-model-request',count:usage.request_ids.length-unique.size});
    }
    if(Array.isArray(usage?.input_fingerprints)){
      const ids=usage.input_fingerprints.filter(x=>typeof x==='string'&&x);
      if(new Set(ids).size!==ids.length)notes.push({kind:'repeated-model-input',count:ids.length-new Set(ids).size});
    }
    const result=count?notes.slice(-count):[];
    return {ms:tick(),tools:counts.get('tools')||0,counts:Object.fromEntries(counts),request_bytes:sent,
      response_bytes:received,model:extra?Object.fromEntries(extra):null,issues:result,trace,
      omitted:{trace:events-trace.length,issues:warnings+notes.length-issues.length-result.length}};
  }
  function adapt(reply,kind,field){
    check(reply);
    const src=field?field(reply):reply.structuredContent;
    if(kind==='media')return (reply.content||[]).filter(x=>['image','audio','resource','resource_link'].includes(x.type));
    if(kind==='table'){
      const rows=Array.isArray(src)?src:src?.rows;
      if(!Array.isArray(rows)||!rows.every(r=>r&&typeof r==='object'&&!Array.isArray(r)))throw failure('Нужны записи таблицы',reply);
      return {rows,columns:[...new Set(rows.flatMap(Object.keys))]};
    }
    if(kind==='geometry'){
      const {vertices,faces}=src||{};
      if(!Array.isArray(vertices)||!Array.isArray(faces)||!vertices.every(p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite))||
        !faces.every(f=>Array.isArray(f)&&f.length>=3&&f.every(i=>Number.isInteger(i)&&i>=0&&i<vertices.length)))throw failure('Некорректная сетка',reply);
      return src;
    }
    if(kind==='value')return src;
    throw Error('Нет преобразования '+kind);
  }
  return {call,check,native,health,preflight,batch,saved,handoff,ref,edit,map,discover,run,capacity,profile,pages,stream,report,adapt,data,choose,ensure,auto,recipe,checkpoint,
    clear(){generation=++serial;broken=false;probe=undefined;revisions.clear();picks=new WeakMap();memo.clear();memoBytes=0;seen.clear();registry.clear();schemaCache.clear();known.clear();issues.length=timeline.length=0;counts.clear();sent=received=events=warnings=0}};
}

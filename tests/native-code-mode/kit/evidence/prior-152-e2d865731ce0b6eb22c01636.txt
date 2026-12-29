// This pure factory is also the portable client for Code Mode. It imports
// nothing, never asks for permissions and never evaluates a recipe or MCP data.
// Host tools, their schemas and the persistence adapter are provided by the caller.
export function createFlow(tools, host={}) {
  const entries=()=> Array.from(typeof host.catalog==='function'?host.catalog():host.catalog||[]);
  const now=host.now||(()=>typeof performance==='object'?performance.now():Date.now());
  const tick=()=>Math.max(0,now()-origin);
  const origin=now(),known=new Map(),requests=new Map(),counts=new Map(),seen=new Map();
  const timeline=[],schemaCache=new Map(),issues=[],registry=new Map();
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
  function check(r,name='MCP'){
    if(!r||typeof r!=='object')throw failure(name+' не вернул результат',r);
    const s=r.structuredContent;
    if(r.isError||r.error||['failed','error','timeout','cancelled'].includes(s?.state)||
       (s?.state==='completed'&&s?.exit_code!=null&&s.exit_code!==0))
      throw failure(name+' · '+(s?.stderr?.text||s?.error||r.error?.message||asText(r)||s?.state||'Ошибка'),r);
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
    const listed=entries().find(x=>x.name===name);
    let spec;
    if(!refresh&&name===nativeName&&listed?.description&&typeof tools[name]==='function')spec=listed;
    else if(typeof tools.tool_search==='function' && (name.startsWith('mcp__')||typeof tools[name]!=='function')){
      const started=tick();
      const query=name===nativeName?'native_js js script_path':name.split('__').at(-1);
      let response=await tools.tool_search({query,limit:1});
      if(!response?.tools?.some(s=>s.name===name)){
        inc('discovery');response=await tools.tool_search({query:name.replace(/^mcp__/,'').replaceAll('__',' '),limit:8});
      }
      spec=response?.tools?.find(x=>x.name===name);
      inc('discovery');timeline.push({type:'discovery',name,ms:tick()-started,start:started,bytes:size(response),ok:!!spec});
      if(!spec) {known.set(name,'unavailable');throw failure('В этом подключении нет '+name,response)}
    }else if(typeof tools[name]==='function'&&(listed||own(tools,name)))spec=listed||{name};
    if(!spec||typeof tools[name]!=='function'){known.set(name,'unavailable');throw Error('Инструмент недоступен '+name)}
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
  async function call(name,args={},opts={}){
    if(name===nativeName&&args&&typeof args==='object'&&!Array.isArray(args))args={...args,title:caption(args)};
    const key=opts.readOnly===true?canonical([name,args,opts.version??null]):null;
    if(key!==null&&opts.version!==undefined&&seen.has(key)){inc('reused');return JSON.parse(seen.get(key))}
    const doCall=async()=>{
      if(!schemaCache.has(name))await once('schema:'+name,()=>discover(name));
      const evt={type:'tool',name,start:tick(),node:opts.node,request_bytes:size(args),ok:false};
      timeline.push(evt);inc('tools');
      if(key&&key.length<=12000&&registry.size<256){const count=registry.get(key)||0;registry.set(key,count+1);if(count)issues.push({kind:'repeated-read',name,count:count+1})}
      try{
        const response=await tools[name](args);
        known.set(name,'answered');evt.response_bytes=size(response);
        const r=check(response,name);evt.ok=true;known.set(name,'verified');
        if(key&&key.length<=32768&&opts.version!==undefined&&r.structuredContent?.state!=='running'&&evt.response_bytes!=null&&evt.response_bytes<262144&&seen.size<64){
          try{canonical(r);seen.set(key,enc(r))}catch{}
        }
        return r;
      }catch(e){known.set(name,e.reply?'operation-error':'transport-error');throw e}
      finally{evt.ms=tick()-evt.start}
    };
    return key?once('call:'+key,doCall):doCall();
  }
  const nativeName='mcp__native_js__js';
  async function native(args,opt={}){
    const send=a=>call(nativeName,{output_format:'raw',...a},opt);
    let r=await send(args),s=r.structuredContent;
    const started=now(),id=s?.job_id;
    if(opt.wait!==false&&id){
      let n=0;
      const budget=limit(opt.timeout??120000,1,86400000,'Срок ожидания, мс');
      // The client is portable across older servers. Choose one event-based
      // wait only when the connected tool declares it, never on a timeout retry.
      const schema=schemaCache.get(nativeName);
      const extended=schema?.inputSchema?.properties?.wait_total_ms?.maximum===300000||
        /\bwait_total_ms\??\s*:\s*number\b/u.test(schema?.description??'');
      while(s?.state==='running'){
        const left=Math.floor(budget-(now()-started));
        if(left<1||n>=256)throw failure('Ожидание завершено, проверьте job_id '+id,r);
        if(++n===4)issues.push({kind:'long-wait',job:id});
        inc('waits');
        const span=extended&&left>15000?{wait_total_ms:Math.min(left,300000)}:{wait_ms:Math.min(left,15000)};
        r=await call(nativeName,{title:opt.waitTitle||'Дождаться результата · '+caption(args),job_id:id,...span,output_format:'raw'},{node:opt.node});
        s=r.structuredContent;
        if(s?.job_id!==id)throw failure('Изменился идентификатор запуска',r);
      }
    }
    if(args.code&&typeof args.code==='string'&&args.code.length<=12000&&registry.size<256){
      const k='source:'+args.code;
      if(registry.has(k))issues.push({kind:'repeated-source',chars:args.code.length});
      registry.set(k,1);
    }
    return r;
  }
  async function pages(get,{first=null,next=x=>x.next_cursor,rows=x=>x.rows,expected,key,max=2048,checkPage,onPage,keep=true}={}){
    limit(max,1,100000,'Число страниц');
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
      if(keep){originals.push(raw);for(const x of part)result.push(x)}
      if(onPage)await onPage(part,raw,n);
      items+=part.length;
      cursor=next(data,n);
      if(cursor===undefined)throw failure('Нет признака конца или курсора страницы '+(n+1),raw);
      if(cursor===null){
        if(expected!==undefined&&expected!==items)throw failure('Получено '+items+' из '+expected,raw);
        return {rows:result,originals,count:items,pages:n+1,complete:true};
      }
    }
    throw Error('Превышен предел страниц. Полнота не подтверждена.');
  }
  async function stream(job_id,stream='stdout',opts={}){
    const b64=s=>Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(Buffer.from(s,'base64'));
    const utf8=b=>typeof TextDecoder==='function'?new TextDecoder('utf-8',{fatal:true}).decode(b):
      decodeURIComponent(b.toHex().replace(/../g,'%$&'));
    let offset=0,total,digest,n=0;const parts=[];
    const cap=limit(opts.maxBytes??16777216,1,1073741824,'Бюджет байтов');
    do{
      const response=await native({title:opts.title,job_id,stream,offset,preview:false},{wait:false,node:opts.node});
      const link=response.content?.find(x=>x.type==='resource_link'&&x.name===stream);
      if(!link?.uri?.startsWith('data:application/json;base64,'))throw failure('Нет исходного потока '+stream,response);
      const p=JSON.parse(utf8(b64(link.uri.split(',')[1]))),buf=b64(p.base64);
      if(!n){total=p.bytes;digest=p.sha256}
      if(!Number.isSafeInteger(total)||total<0||total>cap||p.bytes!==total||p.offset!==offset||
        p.sha256!==digest||offset+buf.length>total||(!buf.length&&total)||
        p.next_offset!==(offset+buf.length===total?null:offset+buf.length))
        throw failure('Нарушен диапазон или лимит исходника, байт '+offset,response);
      if(opts.onPart)await opts.onPart(buf,p);else parts.push(buf);
      offset+=buf.length;n++;
    }while(offset<total);
    if(opts.onPart)return {bytes:offset,sha256:digest,pages:n};
    const data=new Uint8Array(total);let pos=0;for(const b of parts){data.set(b,pos);pos+=b.length}
    return {data,bytes:offset,sha256:digest,pages:n};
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
      if(step.pure===true&&step.version===undefined)throw Error('Нет версии входов чистого шага '+id);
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
      const ctx={id,call:(name,args,o)=>call(name,args,{...o,node:id}),native:(args,o)=>native(args,{...o,node:id}),data:(op,input,o)=>data(op,input,{...o,node:id}),signal:opt.signal};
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
      if(key&&reply?.structuredContent?.state!=='running'){
        let encoded;
        try{encoded=canonical({key,value:reply})}catch{issues.push({kind:'not-serializable',id})}
        if(encoded&&encoded.length<1048576){
          if(store)await store.put(id,key,encoded);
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
    timeline.push(...records.map(e=>({...e,start:e.start+start-origin})));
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
    if(c?.kind==='library')return {...c,key:c.language+'/'+c.name};
    if(c?.kind==='runtime')return {...c,key:c.language};
    if(c?.kind==='operation')return {...c,key:'op/'+c.op};
    if(c?.kind==='program')return {...c,key:'program/'+c.name};
    return {kind:'manual',hint:s.hostTool||s.route||s.field?.name||s.input,options:Object.keys(s.operations||{})};
  }
  // Only selections returned by this instance can skip a second lookup.
  // No task text or result is retained after its caller releases the key.
  let picks=new WeakMap();
  function remember(row,task){
    const choice=interpret(row);
    const launch=choice.launch?{...choice.launch}:undefined;
    const query=typeof task==='string'?task:task.query;
    picks.set(choice,{query,choice:{...choice,...(launch&&{launch})}});
    return choice;
  }
  async function choose(query,opts={}){
    const project=own(opts,'project')?{project:opts.project}:{};
    if(Array.isArray(query)){
      if(!query.length||query.length>12||own(opts,'language'))throw failure('Для 1–12 задач язык задаётся по отдельности');
      const queries=query.map(v=>v&&typeof v==='object'&&!Array.isArray(v)?{...v}:v);
      const s=await data('help',{queries,...project},{node:opts.node,title:opts.pickTitle||'Подобрать средства для '+query.length+' задач'});
      if(!Array.isArray(s.results)||s.results.length!==queries.length)throw failure('Неполный список средств',s);
      return s.results.map((row,i)=>remember(row,queries[i]));
    }
    const s=await data('help',{query,...project,...(opts.language?{language:opts.language}:{})},
      {node:opts.node,title:opts.pickTitle||'Подобрать средство · '+String(query).slice(0,54)});
    return remember(s,query);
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
      query=prior.query;
      choice={...prior.choice};
      if(choice.launch)choice.launch={...choice.launch};
    }
    const {key,kind,language,source_type,mode}=choice;
    if(!key||!branches||!own(branches,key)||!['library','runtime','operation'].includes(kind))
      throw failure('Нет разрешённой ветки для выбора Native',choice);
    const branch=branches[key];
    if(!branch||typeof branch!=='object'||Array.isArray(branch))throw failure('Нужны параметры ветки',choice);
    const {version,...args}=branch;
    if((choice.signal&&!version)||(version!==undefined&&version!==choice.version))
      throw failure('Сверьте версию выбранного пакета',choice);
    const title=opts.title||args.title||String(query).trim().slice(0,78);
    if(kind==='operation'){
      if(Object.keys(args).some(k=>!['inputs','session_id','title'].includes(k)))throw failure('Операция принимает inputs',choice);
      const value=await data(choice.op,args.inputs,{node:opts.node,title,session_id:args.session_id,timeout:opts.timeout});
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
      const d=await data('doctor',{languages:[language]},{node:opts.node,title:'Проверить среду · '+language,timeout:opts.timeout});
      if(!own(d.languages??{},language)||d.languages[language].state!=='found')
        throw failure('Среда недоступна · '+language,d);
    }
    const reply=await native({...args,title,language,...env,...(source_type&&{source_type}),...(mode&&{mode})},
      {node:opts.node,timeout:opts.timeout,waitTitle:opts.waitTitle});
    return {choice,reply};
  }
  async function data(op,inputs={},options={}){
    const r=await native({op,inputs,...(options.session_id&&{session_id:options.session_id}),title:options.title},options);
    const s=r?.structuredContent;
    if(!s)throw failure('Нет структурированного ответа Native',r);
    if(!s.job_id)return s;
    const out=s.stdout??s.streams?.stdout;
    let source=out?.text;
    if(typeof source!=='string'||out.truncated||out.bytes>bytes(source))source=decode((await stream(s.job_id,'stdout',{node:options.node,maxBytes:options.maxBytes})).data);
    try{return JSON.parse(source)}catch{throw failure('Ответ '+op+' не удалось прочитать целиком',r)}
  }
  function checkpoint(prefix,defaults={}){
    if(typeof prefix!=='string'||!prefix||prefix.length>100)throw Error('Укажите имя задания.');
    const skipped=id=>issues.push({kind:'checkpoint-needs-reference',id});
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
      if(!fn&&!['template','value','require','pick'].includes(step.op))throw Error('Нужна явная привязка '+String(step.name||step.op)+' или recipe.run');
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
  function profile(usage){
    const sum=k=>timeline.reduce((n,r)=>n+(r[k]||0),0);
    const calls=timeline.filter(x=>x.type==='tool');
    const extra=usage&&['model_calls','input_tokens','output_tokens','cached_tokens','cost','currency']
      .filter(k=>own(usage,k)).map(k=>[k,usage[k]]);
    // Only report repeated model inputs when the caller supplies comparable,
    // non-sensitive fingerprints. They are never retained in trace output.
    const notes=issues.slice();
    if(Array.isArray(usage?.request_ids)){
      const unique=new Set(usage.request_ids);
      if(unique.size!==usage.request_ids.length)notes.push({kind:'replayed-model-request',count:usage.request_ids.length-unique.size});
    }
    if(Array.isArray(usage?.input_fingerprints)){
      const ids=usage.input_fingerprints.filter(x=>typeof x==='string'&&x);
      if(new Set(ids).size!==ids.length)notes.push({kind:'repeated-model-input',count:ids.length-new Set(ids).size});
    }
    return {ms:tick(),tools:calls.length,counts:Object.fromEntries(counts),request_bytes:sum('request_bytes'),
      response_bytes:sum('response_bytes'),model:extra?Object.fromEntries(extra):null,
      issues:notes,trace:timeline.map(x=>({...x}))};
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
  return {call,check,native,map,discover,run,capacity,profile,pages,stream,adapt,data,choose,ensure,auto,recipe,checkpoint,
    clear(){picks=new WeakMap();memo.clear();memoBytes=0;seen.clear();registry.clear();schemaCache.clear();known.clear();issues.length=timeline.length=0;counts.clear()}};
}

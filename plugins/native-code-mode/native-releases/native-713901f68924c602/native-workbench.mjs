// Dispatch only. Data, interpreters, user paths and recipes stay in the language sandbox.
import path from 'node:path';
import {readFile} from 'node:fs/promises';
import {diskBudget} from './native-activity.mjs';
import {fileURLToPath} from 'node:url';
import {createHash,randomBytes,randomUUID} from 'node:crypto';
import {extraLanguages as languages,topics,helpTopics} from './native-inline-routing.mjs';
const VERSION='1.0.62';
// A renderer can request a different window of exactly one immutable reference.
const windows=new Map();
function grantLocations(p,auth,opts,session,view){
  if(!session||p.space?.scope==='call'||opts.session_id==='auto'||view?.kind!=='trace')return;
  const data=view.data;
  if(!data||typeof data!=='object')return;
  const items=Array.isArray(data)?data:(data.matches??data.records??data.sources??data.affected??[data]);
  if(!Array.isArray(items))return;
  const entries=new Map();
  let bytes=0;
  for(const [i,o]of items.entries()){
    if(!o?.loc||typeof o.loc!=='object')continue;
    const hash=o.hash??data.hash;
    if(!/^[a-f0-9]{64}$/.test(hash))continue;
    let file=o.path??data.path;
    if(typeof file!=='string')file='';
    if(!path.isAbsolute(file)&&typeof o.url==='string'&&o.url.startsWith('file:')){try{file=fileURLToPath(o.url)}catch{continue}}
    if(!path.isAbsolute(file??''))continue;
    const loc=o.loc;
    const pdf=/\.pdf$/i.test(file)&&Number.isSafeInteger(loc.page)&&loc.page>0;
    const excel=/\.xls[xm]$/i.test(file)&&typeof loc.sheet==='string'&&!!loc.sheet&&typeof loc.cell==='string'&&/^[A-Z]{1,3}[1-9][0-9]{0,6}$/.test(loc.cell);
    if(!pdf&&!excel)continue;
    const d={focus:true,path:file,hash,loc};
    bytes+=Buffer.byteLength(JSON.stringify(d));
    if(bytes>65536||entries.size>=200)break;
    entries.set(i,d);
  }
  if(!entries.size)return;
  while(windows.size>=40)windows.delete(windows.keys().next().value);
  const key=randomBytes(24).toString('hex');
  windows.set(key,{session,scope:auth.sessionScope,thread:auth.thread,entries,inputs:{kind:'source'},
    opts:{session_id:opts.session_id??'lab',...(opts.cwd&&{cwd:opts.cwd})},until:Date.now()+1800000});
  view.locations={key,indices:[...entries.keys()]};
}
const grant=(p,auth,opts,session)=>{
  if(typeof session!=='string'||!session)return;
  if(!['table','sql','pdf'].includes(p.kind)||!p.data||p.space?.scope==='call'||opts.session_id==='auto')return;
  const ref=p.data.ref;
  const pdf=p.kind==='pdf';
  if(pdf?(!path.isAbsolute(p.data.path||'')||!/^[a-f0-9]{64}$/.test(p.data.hash)):
     (!ref||typeof ref.name!=='string'||!Number.isSafeInteger(ref.version)||!/^[a-f0-9]{64}$/.test(ref.hash)))return;
  while(windows.size>=40)windows.delete(windows.keys().next().value);
  const key=randomBytes(24).toString('hex');
  const data=pdf?{path:p.data.path,hash:p.data.hash,...(p.data.query&&{query:String(p.data.query).slice(0,320)})}:{ref};
  const inputs={kind:p.kind,data,...(p.storage&&{storage:p.storage}),...(p.space&&{space:p.space})};
  if(Buffer.byteLength(JSON.stringify(inputs))>4096)return;
  windows.set(key,{session,scope:auth.sessionScope,thread:auth.thread,inputs,opts:{session_id:opts.session_id??'lab',...(opts.cwd&&{cwd:opts.cwd})},until:Date.now()+1800000});
  return key;
};
export async function readWindow(args,meta,services){
  const {authority,execution}=services;
  const old=windows.get(args.key);
  // UI requests may omit sessionId. Only the original, server-issued grant can
  // supply it. The live thread, launcher, cwd, policy and any provided ID must match.
  if(!old||old.busy||old.until<Date.now()||old.thread!==meta?.threadId||
    (Object.hasOwn(meta,'sessionId')&&meta.sessionId!==old.session))throw Error('Недействительное окно просмотра.');
  meta={...meta,sessionId:old.session};
  const auth=authority(meta);
  if(old.scope!==auth.sessionScope||old.thread!==auth.thread)
    throw Error('Откройте эту таблицу или PDF повторно в исходном чате.');
  if(!Number.isSafeInteger(args.offset)||args.offset<0||args.workbench!==true||
     Object.keys(args).some(k=>!['offset','key','workbench','sort','desc','count'].includes(k))||
     (args.sort!=null&&(typeof args.sort!=='string'||args.sort.length>160))||
     (args.count!=null&&(!Number.isInteger(args.count)||args.count<1||args.count>100)))throw Error('Некорректный диапазон просмотра.');
  old.busy=true;
  try{
    const inputs={...old.inputs};
    if(old.entries){
      inputs.data=old.entries.get(args.offset);
      if(!inputs.data||args.sort!=null||args.count!=null||args.desc!=null)throw Error('Неизвестная область документа.');
    }else if(inputs.kind==='pdf')inputs.data={...inputs.data,page:args.offset+1};
    else Object.assign(inputs,{start:args.offset,limit:args.count||32,...(args.sort&&{sort:args.sort,desc:!!args.desc})});
    const {params}=await workbench({op:'view',inputs,output_format:'raw',...old.opts,title:'Открыть область просмотра',yield_after_ms:15000,timeout_ms:18000},{...services,auth},true);
    const request=(name,p)=>execution.call({method:'tools/call',id:randomUUID(),params:{name,arguments:p,_meta:meta}});
    let result=await request('python',params);
    if(result?.structuredContent?.state==='running')result=await request('exec_wait',{job_id:result.structuredContent.job_id,wait_ms:4000,output_format:'raw'});
    const shown=result?._meta?.['native-execution/workbench']?.view;
    if(result?.isError||!shown||shown.kind!==inputs.kind)throw Error('Нельзя прочитать область просмотра. Проверьте доступность версии и прав.');
    return {content:[],_meta:{'native-execution/window':shown}};
  }finally{old.busy=false}
}
const key=v=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const allowed=new Set(['op','inputs','code','title','language','session_id','output_format','save_as','load_values','load_versions','load_parts','if_version','yield_after_ms','timeout_ms','cwd','result_language']);
const pyLoader=[
  'def _native_workbench_121():',
  '    import importlib.util as u, sys, os',
  '    cache=sys.dont_write_bytecode',
  '    sys.dont_write_bytecode=True',
  '    try:',
  '        ctl=native_values["nativeLabControl"]',
  '        k="_native_lab_121"',
  '        pkg=sys.modules.get(k)',
  '        if pkg is None:',
  '            spec=u.spec_from_file_location(k,ctl["module"],submodule_search_locations=[os.path.dirname(ctl["module"])])',
  '            pkg=u.module_from_spec(spec)',
  '            sys.modules[k]=pkg',
  '            try:spec.loader.exec_module(pkg)',
  '            except BaseException:',
  '                sys.modules.pop(k,None);raise',
  '        if os.path.normcase(pkg.__file__)!=os.path.normcase(ctl["module"]):raise RuntimeError("Сменился выпуск Native.")',
  '        pkg.run(globals())',
  '    finally:sys.dont_write_bytecode=cache',
  'try:_native_workbench_121()',
  'finally:del _native_workbench_121'
].join('\n');
function profileReport({connection,usage,tool_calls,failed,waits,request_bytes,response_bytes,repeated_by_type}){
  const show=(label,counts,names={})=>{
    const rows=Object.entries(counts??{}).map(([k,n])=>(names[k]??k)+' '+n);
    return rows.length?label+' · '+rows.join(', '):'';
  };
  return [
    'Native '+VERSION+' · это подключение',
    connection.status==='different'?'Установлена '+connection.installed.version+'. Здесь ещё работает '+VERSION+'. Для смены версии нужно переподключение Native.':
      connection.status==='unverified'?'Версия установки в профиле не подтверждена.':'Версия совпадает с установленной.',
    'Вызовов '+tool_calls+' · ошибок '+failed+' · ожиданий '+waits,
    show('Запросы',usage?.routes,{inline:'ячейки',script:'файлы',lookup:'поиск и справка',operation:'операции',edit:'правки и повторы',data:'данные',wait:'ожидания',cancel:'отмена',page:'чтение',control:'управление',reset:'сброс'}),
    show('Среды ячеек и файлов',usage?.languages),
    show('Готовые операции',usage?.operations),
    show('Поиск и справка',usage?.lookups),
    show('Работа с исходниками',usage?.edits),
    usage?.pending_waits?'Ещё выполнялись после ожидания · '+usage.pending_waits:'',
    repeated_by_type?.source?'Одинаковый исходник · '+repeated_by_type.source+' повторов. Для тех же вычислений с новыми данными подойдёт edit с action «rerun».':'',
    'Запросы '+request_bytes+' Б · ответы '+response_bytes+' Б',
    usage?.discovery?.calls?'Отдельно help и kit · '+usage.discovery.calls+' запросов · '+usage.discovery.request_bytes+' Б входа · '+usage.discovery.response_bytes+' Б ответа · ошибок '+usage.discovery.failed:'',
    'Учтено это подключение. Запросы help и kit показаны отдельно от счётчика вызовов.'
  ].filter(Boolean).join('\n');
}
function renderInline(title,data,raw,source){
  const content=[{type:'text',text:source||JSON.stringify(data,null,raw?2:4)}];
  return {content,...(raw&&{structuredContent:data}),_meta:{'native-execution/title':title}};
}
// Merge only simultaneous read requests from the same chat, permission
// scope, directory and store. Nothing survives until the next dispatch.
// In particular an install followed by an awaited lookup always sees disk.
const reads=new Map();
function gather(kind,root,auth,input,lookup){
  if(!auth?.sessionScope||!auth.thread||!root)return lookup([input]).then(rows=>rows[0]);
  const key=JSON.stringify([kind,root,auth.thread,auth.sessionScope,auth.cwd]);
  let wave=reads.get(key);
  if(!wave||wave.length===12){
    wave=[];
    reads.set(key,wave);
    setImmediate(async()=>{
      if(reads.get(key)===wave)reads.delete(key);
      try{
        const rows=await lookup(wave.map(row=>row.input));
        if(rows.length!==wave.length)throw Error('Неполный ответ при поиске.');
        for(const [index,entry]of wave.entries())entry.resolve(rows[index]);
      }catch(error){
        // A malformed or unreadable manifest in one runtime must not
        // suppress results from other runtimes. Only metadata reads retry.
        if(wave.length===1){wave[0].reject(error);return;}
        for(const entry of wave){
          try{entry.resolve((await lookup([entry.input]))[0]);}
          catch(failure){entry.reject(failure);}
        }
      }
    });
  }
  return new Promise((resolve,reject)=>wave.push({input,resolve,reject}));
}
export async function workbench(args,context,readOnlyPage=false) {
  if(args.op!=='help')return selectedOperation(args,context,readOnlyPage);
  // Normalise only help descriptions, never executable source, paths or arguments.
  const input=args.inputs;
  if(input&&typeof input==='object'&&!Array.isArray(input)){
    const flat=v=>typeof v==='string'&&v.length<=256&&/[\r\n\t]/u.test(v)&&
      /[a-zа-яё]/iu.test(v)&&/[;()=<>{}$]/u.test(v)?v.replace(/[\r\n\t]/gu,' '):v;
    const fields=v=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.hasOwn(v,'query')?
      {...v,query:flat(v.query)}:flat(v);
    if(typeof input.query==='string'&&/[\r\n\t]/u.test(input.query)&&input.query.length<=256)
      args={...args,inputs:fields(input)};
    else if(Array.isArray(input.queries)&&input.queries.length<=12)
      args={...args,inputs:{...input,queries:input.queries.map(fields)}};
  }
  // The optional host dependency root is consulted last, never on startup.
  // It cannot replace a project dependency or broaden a managed profile.
  const fields=args.inputs, batch=fields?.queries;
  // inspectEnvironment runs the same fixed read-only helper as an explicit
  // project query. A denied or missing host module leaves the answer alone.
  const scope=context.inspectEnvironment && context.auth?.state?.permissionProfile?.type;
  if((scope==='disabled'||scope==='managed')&&
      !fields?.topic&&[undefined,'raw','raw_view','report'].includes(args.output_format)&&
      (batch===undefined||Array.isArray(batch)&&batch.length<=12)){
    const rows=batch??[fields];
    const eligible=rows.some(q=>{
      const s=typeof q==='string'?q:q?.query;
      return typeof s==='string'&&s.length<=256&&
        /playwright|puppeteer|chromium|headless|браузер|browser|viewport|скриншот|верстк|вёрстк|адаптивн|screenshot|responsive|отрисов|рендер|страниц|высот|ширин|\b(?:dom|html|css|layout|webpage|render\w*|width|height|(?:offset|client)(?:width|height)|getboundingclientrect)\b/iu.test(s);
    });
    if(eligible){
      const {hostBrowser}=await import('./native-help-list.mjs');
      const resolved=await hostBrowser(args,context,rows,helpTopics,
        changed=>selectHelp(changed,context,readOnlyPage));
      if(resolved)return resolved;
    }
  }
  return selectHelp(args,context,readOnlyPage);
}
async function selectHelp(args,context,readOnlyPage){
  const p=args.inputs??{};
  const explicit=Object.hasOwn(p,'project')||Object.hasOwn(args,'project');
  const {auth,inspectEnvironment}=context;
  if(Array.isArray(p.queries)&&p.queries.some(v=>v&&typeof v==='object'&&ownProject(v))){
    if(Object.keys(args).some(k=>!['op','title','output_format','inputs','project'].includes(k))||
       ownProject(p)&&ownProject(args)||Array.isArray(p)||Object.keys(p).some(k=>!['queries','project'].includes(k))||
       ![undefined,'raw','raw_view','report'].includes(args.output_format))
      throw Error('Для пакета поиска укажите queries. Среду задавайте внутри задачи.');
    const {projectList}=await import('./native-help-list.mjs');
    const raw=args.output_format==='raw';
    const {index,lines}=await projectList(context.packages?.root,p.queries,ownProject(p)?p.project:args.project,
      helpTopics,VERSION,raw,context);
    const title=(typeof args.title==='string'&&args.title.trim().slice(0,80).toWellFormed())||'Подобрать средства по проектам';
    return {result:renderInline(title,index,raw,lines)};
  }
  // No directory scans at startup or on ordinary execution. Consider the
  // current project only during a real search within a local unrestricted cwd.
  const implicit=!explicit&&inspectEnvironment&&auth?.state?.permissionProfile?.type==='disabled'&&
    /^[a-z]:[\\/][^\\/]/iu.test(auth.cwd)&&!p.topic&&(typeof p.query==='string'||Array.isArray(p.queries));
  if(!explicit&&!implicit)return selectedOperation(args,context,readOnlyPage);
  if(explicit&&(Object.keys(args).some(k=>!['op','title','output_format','inputs','language','project'].includes(k))||
     ownProject(p)&&ownProject(args)||!p||Array.isArray(p)||typeof p!=='object'||
     ![undefined,'raw','raw_view','report'].includes(args.output_format)))
    throw Error('Для поиска по проекту передайте только op help, title и inputs с project.');
  const {project:top,...plain}=args;
  const {project=top===undefined?true:top,...inputs}=p;
  plain.inputs=inputs;
  // A drive is not a project. An automatic package lookup can still use
  // the shared installation. Never probe a drive or accept a literal root.
  if(project===false)return selectedOperation(plain,context,readOnlyPage);
  const {readProjectRequest,useProjectReply,describeProject,projectCannotOverride,projectQuery,bindProjectFile,sharedDriveSearch}=await import('./native-project.mjs');
  if(sharedDriveSearch(project,auth?.cwd,inputs))return selectedOperation(plain,context,readOnlyPage);
  // Only overlap independent work after the planner confirms a library lookup.
  // A plain operation never scans a project. A miss cannot mask the main reply.
  const requestForProject=()=>readProjectRequest({
    ...inputs,project,...(args.language&&{language:args.language})
  },auth);
  async function inspectProject(request=requestForProject(),rows) {
    const {root,queries}=request;
    const slots=[];
    const active=rows?queries.filter((_,i)=>{
      if(rows[i]&&projectCannotOverride(rows[i]))return false;
      slots.push(i);
      return true;
    }).map((item,i)=>projectQuery(item,rows[slots[i]])):queries;
    const read=async batch=>{
      const result=await inspectEnvironment(auth,{root,queries:batch});
      if(result?.root!==root||!Array.isArray(result.environments)||
         !Array.isArray(result.matches)||result.matches.length!==batch.length)
        throw Error('Неполный ответ при поиске в проекте.');
      return result;
    };
    const compact=active.length===1&&auth?.state?.permissionProfile?.type==='disabled'?
      await gather('project',root,auth,active[0],async batch=>{
        const result=await read(batch);
        return result.matches.map(match=>({
          root,environments:result.environments.map(item=>({...item})),
          matches:[match&&{...match}],
        }));
      }):await read(active);
    if(active.length===queries.length)return compact;
    const matches=queries.map(()=>null);
    slots.forEach((index,i)=>{matches[index]=compact.matches[i]});
    return {...compact,matches};
  }
  let probe, prior, lookup, pending;
  if (implicit) {
    const start = queries => {
      pending ??= inspectProject(queries?{...requestForProject(),queries}:undefined).catch(() => undefined);
    };
    prior = await selectedOperation(plain, context, readOnlyPage, data => { lookup = data; }, start);
    if (!lookup || lookup.separated || (lookup.results ?? [lookup]).every(projectCannotOverride)) return prior;
    // No library lookup was requested. An implicitly discovered package must
    // not replace a plain runtime or open a directory for a simple command.
    if(!pending&&(lookup.results??[lookup]).every(row=>projectCannotOverride(row)||row.selection?.kind==='runtime'))return prior;
    start();
    probe = await pending;
    if (!probe) return prior;
  } else {
    const request=requestForProject();
    if(!request.queries.length)probe=await inspectProject(request);
    else {
      // Explicit project requests must still validate the root and return
      // the list of environments, even if no catalog is needed. For one
      // library, overlap project and shared discovery, observing both errors.
      const begin=queries=>{
        pending??=inspectProject(queries?{...request,queries}:request).then(value=>({value}),error=>({error}));
      };
      const answer=await selectedOperation({...plain,output_format:'raw'},context,readOnlyPage,
        undefined,request.queries.length===1?begin:undefined);
      lookup=answer.result.structuredContent;
      if(pending){
        const done=await pending;
        if('error'in done)throw done.error;
        probe=done.value;
      }else{
        probe=await inspectProject(request,lookup.results??[lookup]);
      }
    }
  }
  const hasQuery=probe.matches.length>0;
  const raw=args.output_format==='raw';
  if(implicit&&!probe.matches.some(Boolean))return prior;
  const base=lookup??{version:VERSION,input:'Для проекта задайте project при запуске. В общей среде опустите это поле.'};
  if(base.separated)return selectedOperation(plain,context,readOnlyPage);
  const data=useProjectReply(base,probe,inputs);
  if(explicit)for(const row of data.results??[data])bindProjectFile(row,probe);
  const title=(typeof args.title==='string'&&args.title.trim().slice(0,80).toWellFormed())||'Проверить среды проекта';
  const {choiceText}=await import('./native-task-choices.mjs');
  const lines=hasQuery?(data.results??[data]).map((row,i)=>{
    const pick=row.selection??row.proposal;
    const info=row.projectError??(pick?choiceText(pick,topics):row.field?.hint??row.input??'Совпадений в среде проекта нет.');
    return (data.results?(i+1)+'. ':'')+(pick?.environment==='project'?'В проекте · ':
      pick?.environment==='native'?'Общая среда · ':'')+info;
  }):[data.input];
  return {result:renderInline(title,data,raw,[describeProject(data),...lines].join('\n\n'))};
}
const ownProject=v=>Object.hasOwn(v,'project');
async function selectedOperation(args,{auth,codexHome,packages,activity,profile,release,session,discoverPrimary,guestFile},readOnlyPage=false,observeLookup,onLibrary) {
  // Do not parse a rendered string or repeat the catalog scan on a project miss.
  const inline=observeLookup ? (title,data,raw,text)=>{
    observeLookup(data);
    return renderInline(title,data,raw,text);
  } : renderInline;
  // A runtime on a lookup is a filter only. Preserve all execution guards
  // and reject conflicting environments or extra fields.
  if(args.op==='help'&&Object.hasOwn(args,'language')&&typeof args.inputs?.query==='string'&&
     args.inputs.query.trim()&&!Array.isArray(args.inputs)&&Object.keys(args.inputs).every(k=>k==='query'||k==='language')){
    const {packageRuntime,validSearchRuntime}=await import('./native-task-choices.mjs');
    const {language,inputs,...rest}=args;
    if(typeof language!=='string'||!validSearchRuntime(language)||
       (Object.hasOwn(inputs,'language')&&packageRuntime(language)!==packageRuntime(inputs.language)))
      throw Error('Укажите одну среду поиска в inputs.language.');
    args={...rest,inputs:{...inputs,language:inputs.language??language}};
  }
  // A doctor filter is not an execution request. Do not accept source,
  // alternate executables or implicit language changes on this route.
  let inspect;
  if(args.op==='doctor'&&(Object.hasOwn(args,'language')||Object.hasOwn(args.inputs??{},'language')||Object.hasOwn(args.inputs??{},'languages'))){
    const {language,inputs={},...rest}=args;
    if(!inputs||typeof inputs!=='object'||Array.isArray(inputs)||
       Object.keys(inputs).some(k=>!['language','languages'].includes(k))||
       Object.keys(rest).some(k=>!['op','title','output_format','timeout_ms','yield_after_ms','cwd'].includes(k)))
      throw Error('Проверка среды не запускает код. Используйте doctor с language или inputs.languages.');
    const names=inputs.languages??[language??inputs.language];
    if((Object.hasOwn(args,'language')&&(!language||Object.hasOwn(inputs,'language')&&language!==inputs.language))||
       (Object.hasOwn(inputs,'languages')&&(!Array.isArray(inputs.languages)||Object.hasOwn(args,'language')||Object.hasOwn(inputs,'language')))||
       !Array.isArray(names)||names.length<1||names.length>16)throw Error('Для doctor укажите один language либо список inputs.languages.');
    const canonical=n=>['js','javascript'].includes(n)?'node':['ts','typescript'].includes(n)?'bun':n;
    inspect=[...new Set(names.map(canonical))];
    if(inspect.some(n=>![...languages,'node','python','bun','powershell'].includes(n)))
      throw Error('Неизвестная среда doctor. Для общего списка опустите фильтр.');
    args={...rest,inputs:{languages:inspect}};
  }
  const lang=args.language, code=args.code;
  if(!args.op&&languages.includes(lang)&&Object.hasOwn(args,'args')){
    const {args:argv,...rest}=args;
    if(!Array.isArray(argv)||argv.length>128||argv.some(s=>typeof s!=='string'||s.length>4000||!s.isWellFormed()||s.includes('\0')))
      throw Error('Нужен массив строковых аргументов.');
    if(Object.hasOwn(rest,'inputs')&&(!rest.inputs||typeof rest.inputs!=='object'||Array.isArray(rest.inputs)||Object.hasOwn(rest.inputs,'args')))
      throw Error('Передайте args только один раз и используйте словарь inputs.');
    if(argv.length&&['sql','csharp','matlab'].includes(lang))throw Error(lang==='sql'?'Для SQL используйте inputs.bind.':'Используйте inputs.values.');
    args=argv.length?{...rest,inputs:{...rest.inputs,args:argv}}:rest;
  }
  if(!args.op&&!languages.includes(lang))throw Error('Укажите op или язык.');
  if(args.op&&lang)throw Error('Передайте только op либо language.');
  const op=args.op||(lang==='sql'?'query':'language');
  if(typeof op!=='string'||!(Object.hasOwn(topics,op)||(!args.op&&op==='language')))throw Error('Неизвестная операция Native. Выберите op help.');
  if(!['raw','raw_view','report',undefined].includes(args.output_format))throw Error('Неизвестный формат.');
  const once=lang!==undefined && args.mode==='isolated';
  if(lang!==undefined && Object.hasOwn(args,'mode')){
    if(!['session','isolated'].includes(args.mode))throw Error('Для этого языка доступны session и isolated. Для фонового запуска укажите yield_after_ms.');
    if(once&&['session_id','load_values','load_versions','load_parts','save_as','if_version'].some(k=>Object.hasOwn(args,k)))
      throw Error('Для именованного сеанса и обмена сохранёнными значениями выберите mode:"session". Код не выполнялся.');
    const {mode,...rest}=args;
    args=rest;
  }
  if(Object.keys(args).some(k=>!allowed.has(k)))throw Error('Не смешивайте op или расширенный язык с файловым запуском, настройками либо повторным чтением.');
  if ((lang && (typeof code!=='string'||!code.trim()))||(!lang&&Object.hasOwn(args,'code')))throw Error('Передайте код через language или используйте op с inputs.');
  const p=args.inputs??{};
  if(!p||typeof p!=='object'||Array.isArray(p)||Object.hasOwn(p,'nativeLabControl'))throw Error('Нужен словарь inputs без зарезервированных имён.');
  if(op==='index.search'){
    if(!Object.hasOwn(p,'name')||typeof p.name!=='string'||!p.name.trim())
      throw Error('Для index.search укажите inputs.name созданного индекса и inputs.query. Для поиска инструмента или методики используйте op:"help" с inputs.query.');
    if(!Object.hasOwn(p,'query')||typeof p.query!=='string'||!p.query.trim())
      throw Error('Для index.search укажите непустой текст в inputs.query.');
  }
  const title=(typeof args.title==='string'?args.title.trim():'').slice(0,80).toWellFormed()||
    (lang?'Выполнить '+lang:topics[op].split(' · ')[0]);
  const raw=args.output_format==='raw';
  if(['help','profile','kit','api'].includes(op)){
    if(Object.keys(args).some(k=>!['op','title','output_format','inputs'].includes(k)))throw Error('Управляющий вызов не запускает программу.');
    if(op==='help'){
      if(Object.hasOwn(p,'queries')||typeof p.query==='string'&&/[,;]\s/u.test(p.query)){
        const {helpList}=await import('./native-help-list.mjs');
        const batch=await helpList(packages?.root,p,helpTopics,VERSION,raw,Array.isArray(p.queries)?onLibrary:undefined);
        if(batch)return {result:inline(title,batch.index,raw,batch.lines)};
      }
      if(Object.hasOwn(p,'query')){
        const {recommend}=await import('./native-operation-help.mjs');
        if(p.topic!=null&&!Object.keys(helpTopics).some(k=>k.split('.')[0]===p.topic))throw Error('Нет такого раздела.');
        const match=recommend(helpTopics,p);
        const {operations,field,hostTool,route}=match;
        const index={version:VERSION,operations};
        if(route){
          Object.assign(index,route,{operations:{}});
          return {result:inline(title,index,raw,raw?undefined:index.input)};
        }
        if(hostTool){
          index.hostTool=hostTool.name;
          index.input=hostTool.hint;
          return {result:inline(title,index,raw,raw?undefined:index.input)};
        }
        if(field)index.field=field;
        if(packages?.root&&!p.topic&&Object.keys(p).every(k=>k==='query'||k==='language')){
          const {chooseTask,choiceText,usageAdvice,environmentAdvice,runtimeAdvice}=await import('./native-task-choices.mjs');
          const pick=await chooseTask(packages.root,p,match,topics,
            (input, read) => {
              onLibrary?.(match.inspection||match.domain?.name?[input]:undefined);
              return gather('packages', packages.root, auth, input, read);
            });
          if(pick) {
            if(pick.kind==='install'){
              index.proposal=pick;
              index.operations={};
              index.input='Сверьте проект и полномочия. Только для разрешённой установки передайте proposal.next и title отдельным вызовом. Проверьте пакет через $native-install.';
              return {result:inline(title,index,raw,raw?undefined:choiceText(pick,topics))};
            }
            index.selection=pick;
            if((pick.launch||pick.check==='doctor')&&!(pick.kind==='runtime'&&
              (index.field?.name==='language'||pick.launch&&pick.file&&index.field?.name==='script_path')))delete index.field;
            if(pick.kind==='operation')index.operations={[pick.op]:topics[pick.op],...operations};
            else if(pick.kind!=='runtime'||pick.check)index.operations={};
            const advice=[usageAdvice(pick),environmentAdvice(pick)].filter(Boolean).join(' ');
            index.input=pick.shadow||pick.versionOnly?choiceText(pick,topics):pick.audit?'К selection.launch.inputs добавьте before, after и key. Сохраните audit:true. Укажите title, проверьте ok и issues.':
              pick.kind==='operation'?'К selection.launch добавьте title и inputs.':
              pick.kind==='runtime'?runtimeAdvice(pick):
              pick.kind==='program'?'Сверьте путь и аргументы программы.':
              advice?advice+' Не исполняйте метаданные.':'Проверьте импорт и действие в указанной среде. Не исполняйте метаданные.';
            return {result:inline(title,index,raw,raw?undefined:choiceText(pick,topics))};
          }
        }
        index.input=field?'Используйте указанное поле js напрямую, без op.':
          Object.keys(operations).length?'Передайте выбранный op и словарь inputs. Уточните критерии и проверьте ссылки перед записью.':
          'Совпадений нет. Запросите op help без параметров или уточните задачу. Для библиотек используйте catalog.';
        const lines=field?[field.name+' — '+field.hint]:Object.entries(operations).map(([name,desc])=>name+' — '+desc);
        return {result:inline(title,index,raw,raw?undefined:[...lines,index.input].join('\n'))};
      }
      const list=Object.entries(helpTopics).filter(([k])=>p.action?k===p.action:(p.topic?k.split('.')[0]===p.topic:true));
      if(!list.length)throw Error('Нет такого раздела.');
      const index={version:VERSION,languages,operations:p.action||p.topic?Object.fromEntries(list):[...new Set(list.map(([k])=>k.split('.')[0]))],
        input:'Параметры в inputs. Для списка операций раздела задайте inputs.topic. Для одной — inputs.action.',
        result:'Бюджет в inputs.budget, выбор полей в fields, указатель original. Для полного результата object.read или object.page.'};
      if(p.action==='query'||p.topic==='table')index.install={skill:'$native-install',parts:['tables']};
      if(p.topic==='document'||p.topic==='index'||p.action==='document.read'||p.action==='view')
        index.install={skill:'$native-install',parts:['readers'],ocr:'documents'};
      return {result:inline(title,index,raw)};
    }
    if(op==='api')return {result:inline(title,{packages:packages?.root,tables:new URL('./native-data.mjs',import.meta.url).href,python:import.meta.dirname,flow:new URL('./native-flow.mjs',import.meta.url).href},raw)};
    const summary=activity.get(auth.sessionScope,p.limit);
    Object.assign(summary.resources,await diskBudget(codexHome));
    if(op==='profile'){
      if(p.usage!=null){
        if(!p.usage||typeof p.usage!=='object'||Array.isArray(p.usage))throw Error('Передайте численные данные о расходе.');
        const reported={};
        for(const k of ['model_calls','input_tokens','output_tokens','cached_tokens','cost','currency']){
          const v=p.usage[k];
          if(v==null)continue;
          if(k==='currency'?typeof v!=='string'||!/^[A-Z]{3}$/.test(v):
            !Number.isFinite(v)||v<0||(k!=='cost'&&!Number.isSafeInteger(v)))throw Error('Неверные данные о расходе.');
          reported[k]=v;
        }
        if(Object.keys(reported).length)summary.model={...reported,source:'caller'};
      }
      // Observe on request, never read installation files on an ordinary run.
      const {installedPlugin}=await import('./native-settings.mjs');
      const installed=codexHome?installedPlugin(codexHome):undefined;
      const status=!installed?.version||!release?'unverified':
        installed.engine===release&&installed.version===VERSION?'current':'different';
      const connection={active:{version:VERSION,engine:release},installed:installed??null,status};
      const body={version:VERSION,release,connection,startup:profile(),...summary};
      const result=inline(title,body,raw,raw?undefined:profileReport(body));
      result._meta['native-execution/workbench']={op,view:{kind:'json',data:body}};
      return {result};
    }
    const {createFlow}=await import('./native-flow.mjs');
    const script='('+createFlow.toString()+')';
    const sha256=createHash('sha256').update(script).digest('hex');
    const expected=(await readFile(new URL('./flow.sha256',import.meta.url),'utf8')).trim();
    if(expected!==sha256)throw Error('Библиотека Code Mode отличается от сборки. Восстановите плагин.');
    const {resources}=summary;
    return {result:inline(title,{version:VERSION,script,sha256,resources},raw,
      'Библиотека Code Mode '+VERSION+' · '+Buffer.byteLength(script)+' Б · SHA-256 '+sha256+(raw?'':'\nДля загрузки укажите output_format raw.'))};
  }
  const control={op,code,language:lang,callRoot:auth.cwd,
    root:path.join(codexHome,'code-mode','native-data'),module:path.join(import.meta.dirname,'native_lab','__init__.py'),
    toolsRoot:packages?.root,chat:key(auth.thread),session:auth.sessionScope,
    policy:key([auth.launcher,auth.state.permissionProfile,auth.state.useMxc,auth.state.useLegacyLandlock]),
    save:!!args.save_as};
  if(inspect){
    const primary=inspect.filter(n=>!languages.includes(n));
    if(primary.length)control.primary=await discoverPrimary(auth,primary);
  }
  if(once)control.once=true;
  if(lang==='matlab'&&auth.state.permissionProfile?.type!=='disabled')control.temporaryPreferences=true;
  // Only set by the bridge, never by a user-provided inputs object.
  if(guestFile&&op==='language'){
    const {file,sha256}=guestFile;
    control.script={file,sha256};
  }
  const {inputs,language,code:_,op:__,...opts}=args;
  if(op==='view'&&!readOnlyPage)control.viewKey=grant(p,auth,opts,session);
  // Only C# keeps bindings in a long-lived compiler session. The other
  // guest processes exit after one invocation. Reuse their idle dispatchers
  // instead of pinning a Python process per language. Never redirect a named run.
  const pooled=op==='language'&&lang!=='csharp'&&opts.session_id===undefined&&!once;
  const params={...opts,title,code:pyLoader,inputs:{...p,nativeLabControl:JSON.parse(JSON.stringify(control))},
    session_id:opts.session_id??(op.startsWith('snapshot.')?'main':pooled||once?'auto':op==='language'?'lab-'+lang:'lab')};
  // The dispatcher still uses the private exchange protocol. An isolated
  // invocation owns both the interpreter and dispatcher until its last frame.
  if(once)params[Symbol.for('native-execution/guest-once')]=true;
  if(pooled)params[Symbol.for('native-execution/guest-pool')]=true;
  if (op==='language') {
    // The outer watchdog always wins. Supplying it alone must not silently
    // restore the dispatcher's unrelated 60-second default on a cold launch.
    if(opts.timeout_ms==null){
      const seconds=Number.isInteger(p.seconds)?p.seconds:lang==='matlab'?240:60;
      params.timeout_ms=Math.max(1000,Math.min(3600000,(seconds+10)*1000));
      if(p.seconds==null && lang==='matlab')params.inputs.seconds=seconds;
    }else if(!Object.hasOwn(p,'seconds')&&Number.isInteger(opts.timeout_ms)&&opts.timeout_ms>0){
      params.inputs.seconds=Math.min(3600,Math.ceil(opts.timeout_ms/1000));
    }
  }
  const caption=lang||'json';
  const printable=lang?code:op==='query'&&typeof p.sql==='string'?p.sql:JSON.stringify({op,inputs:Object.keys(p)},null,4);
  // A Symbol cannot be injected from JSON-RPC. Keep the actual source on the visible card.
  params[Symbol.for('native-execution/display-source')]={language:op==='query'?'sql':caption,code:printable};
  if(guestFile){
    const {path,sha256,bytes}=guestFile;
    params[Symbol.for('native-execution/guest-file')]={path,sha256,bytes,language:lang};
  }
  params[Symbol.for('native-execution/authorize-view')]=record=>{
    if(!record || record.op!==op)return;
    // Explicit, hash-bound locations use the same path and scope checks as indexed hits.
    // Never use a substituted location from an archived result to grant a new preview.
    if(op==='view'&&p.kind==='trace'&&record.view?.kind==='trace'){
      if(!p.data||typeof p.data!=='object'||Object.hasOwn(p.data,'ref'))return;
      const source={kind:'trace',data:p.data};
      grantLocations(p,auth,opts,session,source);
      if(source.locations)record.view.locations=source.locations;
      return;
    }
    if(['index.source','index.search','document.read','document.verify'].includes(op))
      return grantLocations(p,auth,opts,session,record.view);
    if(!['query','table.write','table.page'].includes(op))return;
    const v=record.view,ref=v?.data?.object?.ref??v?.data?.source?.ref;
    if(!ref||v.key||!v.data.rows||v.data.total<=v.data.rows.length)return;
    const windowKey=grant({...p,kind:v.kind,data:{ref}},auth,opts,session);
    if(windowKey){v.key=windowKey;v.data.ref=ref}
  };
  return {params,title,display:{language:op==='query'?'sql':caption,code:printable},op};
}

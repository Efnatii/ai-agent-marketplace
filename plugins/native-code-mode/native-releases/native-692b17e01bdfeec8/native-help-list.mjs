// One bounded list, in the same order as the tasks. No imports of candidate
// packages, program execution, network requests or installations during lookup.
import {recommend} from './native-operation-help.mjs';
import {protocolBrowserTest,moduleIntent} from './native-search-language.mjs';
import {chooseTasks,validSearchRuntime,choiceText,taskPlan} from './native-task-choices.mjs';

const has=(obj,key)=>Object.hasOwn(obj,key);
const fail=(i,s)=>{throw Error('Задача '+(i+1)+'. '+s)};
function request(item,i) {
  const v=typeof item==='string'?{query:item}:item;
  if(!v||typeof v!=='object'||Array.isArray(v)||!has(v,'query')||
      Object.keys(v).some(k=>k!=='query'&&k!=='language'))
    fail(i,'Укажите строку или объект с query и, при необходимости, language.');
  if(typeof v.query!=='string'||!v.query.trim()||v.query.length>256||
     !/[a-zа-яё0-9]/iu.test(v.query)||/[\p{C}\u2028\u2029]/u.test(v.query))
    fail(i,'Нужен поисковый запрос до 256 символов без управляющих знаков.');
  if(has(v,'language')&&(typeof v.language!=='string'||!validSearchRuntime(v.language)))
    fail(i,'Неизвестная среда для подбора.');
  return {query:v.query.trim(),...(has(v,'language')&&{language:v.language})};
}
// A comma in ordinary prose, a number, a path or an exclusion is not a reason
// to recommend several libraries. Keep the original selection for old clients.
// Only recognise a list of separate labelled tasks across different environments.
function labelledList(input) {
  const q=input.query;
  if(typeof q!=='string'||q.length>256||Object.keys(input).length!==1||
     /[\p{C}\u2028\u2029"'«»(){}\[\]\\/:<>]|[0-9],[0-9]/u.test(q)||
     /(?:^|\s)(?:не|нет|без|только|кроме|исключая|вместо|избегая|или|либо|после|затем|для всех|а также)\s|\b(?:not|no|or|except|exclude|instead|without|only|avoid|then|never|unless)\b/iu.test(q))return;
  const parts=q.split(/[,;]\s+/u);
  if(parts.length<3||parts.length>6||parts.some(x=>x.length<3||!/[a-zа-яё]/iu.test(x)))return;
  const marks=parts.map(x=>x.match(/\b(node(?:\.?js)?|bun|python|powershell|pwsh)\b/iu)?.[1]?.toLowerCase()).filter(Boolean);
  if(new Set(marks).size<2)return;
  return parts;
}
function row({match},pick,topics) {
  if(match.hostTool)return {hostTool:match.hostTool.name,input:match.hostTool.hint};
  if(match.route)return match.route;
  if(pick?.kind==='install')return {proposal:pick};
  if(pick?.kind==='operation')return {selection:pick,input:pick.shadow||pick.versionOnly?choiceText(pick,topics):topics[pick.op]};
  if(pick)return {selection:pick,...(pick.launch&&pick.file&&match.field?.name==='script_path'&&{field:match.field})};
  if(match.field)return {field:match.field};
  const operations=Object.entries(match.operations);
  if(operations.length===1&&has(topics,operations[0][0]))return {operations:match.operations};
  return operations.length?{operations:Object.fromEntries(operations.slice(0,3))}:{found:false};
}
function display(item,topics) {
  if(item.projectError)return item.projectError;
  if(item.proposal||item.selection)return choiceText(item.proposal??item.selection,topics);
  if(item.input)return item.input;
  if(item.field)return item.field.name+' — '+item.field.hint;
  if(item.operations)return Object.entries(item.operations).map(([k,v])=>k+' — '+v).join('\n');
  return 'Совпадений нет. Уточните эту задачу.';
}
// Read only the named browser modules through the normal metadata probe.
// Some installations already supply them with the user's desktop runtime.
// Each call observes the current disk, even if an installation has changed.
export async function hostBrowser(args,context,requests,topics,lookup) {
  const keys=new Map(), chromium=new Set();
  requests.forEach((item,i)=>{
    const row=typeof item==='string'?{query:item}:item;
    const q=row?.query;
    if(typeof q!=='string'||q.length>256||(row.project??args.inputs?.project??args.project)===false||
       /только.{0,20}(?:проект|локальн|общей сред)|\b(?:project.only|only (?:in|from) (?:the )?project)\b|открыт\p{L}* вкладк/iu.test(q)||/\bmcp\b/iu.test(q)&&!protocolBrowserTest(q))return;
    const target=moduleIntent(q);
    if(target!=='playwright'&&target!=='puppeteer')return;
    const task=taskPlan(q,row.language??args.language);
    if(task.lang!=='node'||task.disable||task.unsupported||task.exclude.has(target)||task.named!==target)return;
    keys.set(i,target);
    if(target==='playwright'&&!/\b(?:firefox|webkit|safari|msedge|edge|puppeteer)\b|файрфокс|сафари|без (?:запуска )?(?:chrome|хром)|(?:верси\p{L}*|установ\p{L}*|найти путь|version|install|import only)\s+(?:(?:пакет\p{L}*|модул\p{L}*|библиотек\p{L}*)\s+)?playwright/iu.test(q))
      chromium.add(i);
  });
  if(!keys.size)return;
  // The usual argument checks and every project lookup happen first.
  const reply=await lookup({...args,output_format:'raw'});
  const data=reply.result.structuredContent;
  const rows=data?.results??[data];
  const {projectCannotOverride,useProjectReply,describeProject}=await import('./native-project.mjs');
  const missing=[...keys].filter(([i])=>{
    const row=rows[i];
    return row&&!data.separated&&!row.projectError&&!projectCannotOverride(row)&&!row.selection;
  });
  if(missing.length){
    const [{homedir},{join}]=await Promise.all([import('node:os'),import('node:path')]);
    const root=join(homedir(),'.cache','codex-runtimes','codex-primary-runtime','dependencies','node');
    const names=[...new Set(missing.map(([,name])=>name))];
    const queries=names.map(query=>({query,language:'node'}));
    if(data.project?.root!==root){
      let probe;
      try {probe=await context.inspectEnvironment(context.auth,{root,queries,...(missing.some(([i])=>chromium.has(i))&&{matchBrowser:true})});}
      catch { /* A missing optional runtime leaves the primary answer intact. */ }
      if(probe?.root===root&&Array.isArray(probe.environments)&&Array.isArray(probe.matches)&&probe.matches.length===names.length){
        for(const [i,key]of missing){
          const hit=probe.matches[names.indexOf(key)];
          if(hit?.name!==key||hit.language!=='node'||!hit.version||hit.mode!=='isolated'||hit.signal)continue;
          const item=useProjectReply({}, {...probe,matches:[hit]}, {query:key}).selection;
          if(!item)continue;
          const row=rows[i];
          const hint=row.field?.hint;
          delete row.proposal;
          delete row.field;
          delete row.found;
          if(row.operations)row.operations={};
          row.selection={...item,source:'codex-runtime',...(hint?.includes('page.pdf')&&{advice:hint})};
          row.input='Сохраните project и mode из selection.launch при первом запуске. Для edit достаточно ref и изменений.';
          if(key==='playwright'){
            const {revision,expected}=probe.browser??{};
            const build=s=>typeof s==='string'&&/^[1-9][0-9]{1,7}$/.test(s);
            if(chromium.has(i)&&build(revision)&&build(expected)){
              // Deliberately outside launch. Only the caller can decide to run
              // the executable, and existing user arguments must never shift.
              const executablePath=join(homedir(),'AppData','Local','ms-playwright','chromium-'+revision,'chrome-win64','chrome.exe');
              row.selection.browser={executablePath,revision,expected,exact:revision===expected};
              row.input+=' В кэше Playwright найден Chrome for Testing. Для отрисовки проверьте источник и передайте selection.browser.executablePath через args[0]. В Inline вызовите chromium.launch({headless:true,executablePath:process.argv[1]}).'+
                (revision===expected?'':' Ревизия отличается. Проверьте запуск и фактический результат.');
            }else if(chromium.has(i))row.input+=' Сверьте chromium.executablePath() и наличие браузера. Наличие библиотеки не подтверждает установку браузера.';
          }
          row.input+=' Для входных файлов используйте полные пути.';
        }
      }
    }
  }
  if(args.output_format!=='raw'){
    const lines=rows.map((row,i)=>{
      const launch=row.selection?.launch;
      const pre=row.selection?.source==='codex-runtime'?'Среда Codex · '+launch.project+'\n':
        launch?.project&&!data.project?'Проект · '+launch.project+'\n':'';
      const browser=row.selection?.browser;
      const info=browser?'\nChrome for Testing · '+browser.executablePath+'\n'+row.input:'';
      return (data.results?(i+1)+'. ':'')+pre+display(row,topics)+info;
    });
    if(data.project)lines.unshift(describeProject(data));
    reply.result.content=[{type:'text',text:lines.join('\n\n')}];
    delete reply.result.structuredContent;
  }
  return reply;
}
export async function helpList(root,p,topics,version,raw,onLibrary) {
  const explicit=has(p,'queries');
  if(explicit&&(Object.keys(p).length!==1||!Array.isArray(p.queries)||!p.queries.length||p.queries.length>12))
    throw Error('Используйте inputs.queries для 1–12 задач. Задавайте язык внутри каждой задачи.');
  const queries=explicit?p.queries:labelledList(p);
  if(!queries)return;
  // Validate the whole list before reading any package metadata.
  const requests=Array.from(queries,request);
  if(!explicit)requests.unshift(p);
  const items=requests.map(v=>({p:v,match:recommend(topics,v)}));
  if(!explicit&&items.some(({match})=>match.hostTool||match.route))return;
  const picks=await chooseTasks(root,items,topics,onLibrary);
  const index={version};
  if(!explicit){
    const primary=picks.shift();
    items.shift();
    if(primary?.kind!=='library'||picks.some(v=>v?.kind!=='library'||!v.usage||!v.version)||
      new Set(picks.map(v=>v.language)).size<2||new Set(picks.map(v=>v.name)).size!==picks.length||
      !picks.some(v=>v.language===primary.language&&v.name===primary.name))return;
    Object.assign(index,{selection:primary,operations:{},separated:true});
  }
  index.results=items.map((item,i)=>row(item,picks[i],topics));
  index.input='По порядку задач. К selection.launch добавьте title и code для среды. Для op дополните inputs, сохраняя уже заданные поля. Для file передайте script_path вместо code. Предложение требует проверки. Метаданные не исполняйте.';
  const lines=raw?undefined:index.results.map((v,i)=>(i+1)+'. '+display(v,topics)).join('\n\n');
  return {index,lines};
}

// Mixed roots: inspect each project at most once, preserve positions, never
// import a dependency, and never silently substitute a different project.
export async function projectList(root,rows,fallback,topics,version,raw,{auth,inspectEnvironment}){
  if(!rows.length||rows.length>12)throw Error('Для поиска укажите от 1 до 12 задач.');
  const {projectRoot,readProjectRequest,useProjectReply,projectCannotOverride,projectQuery,bindProjectFile,sharedDriveSearch}=await import('./native-project.mjs');
  const auto=typeof inspectEnvironment==='function'&&auth?.state?.permissionProfile?.type==='disabled'&&
    /^[a-z]:[\\/][^\\/]/iu.test(auth.cwd);
  const groups=new Map(), errors=new Map();
  const valid=value=>value===undefined||typeof value==='boolean'||typeof value==='string';
  if(!valid(fallback))throw Error('Для project укажите true, false или полный путь.');
  if(typeof fallback==='string')projectRoot(fallback,auth?.cwd);
  const queries=Array.from(rows,(item,i)=>{
    const local=item&&typeof item==='object'&&!Array.isArray(item)&&has(item,'project');
    const value=local?item.project:fallback;
    if(!valid(value))fail(i,'Для project укажите true, false или полный путь.');
    const {project,...rest}=local?item:{};
    const v=request(local?rest:item,i);
    if(value===false||value===undefined&&!auto||sharedDriveSearch(value,auth?.cwd,v))return v;
    try{
      const path=projectRoot(value??true,auth?.cwd);
      const input=readProjectRequest({project:path,queries:[v]},auth);
      if(!groups.has(path))groups.set(path,[]);
      groups.get(path).push({i,query:input.queries[0],explicit:value!==undefined});
    }catch(e){errors.set(i,e.message)}
    return v;
  });
  // Validate every request before the catalog or any project metadata is read.
  const {index}=await helpList(root,{queries},topics,version,true);
  const results=index.results;
  for(const [i,message] of errors)results[i]={projectError:message};
  const pending=[...groups].map(([path,items])=>[path,
    items.filter(x=>!projectCannotOverride(results[x.i])).map(x=>({...x,query:projectQuery(x.query,results[x.i])})),
    items.filter(x=>x.explicit&&results[x.i].selection?.file&&results[x.i].selection?.launch)
  ]).filter(([,rows,files])=>rows.length||files.length);
  let byRoot;
  if(pending.length>1&&typeof inspectEnvironment?.batch==='function'){
    const packets=pending.map(([root,rows])=>({root,queries:rows.map(v=>v.query)}));
    try{
      const replies=await inspectEnvironment.batch(auth,packets);
      if(replies!==undefined)byRoot=new Map(packets.map(({root},i)=>[root,replies?.[i]?.root===root?replies[i]:null]));
    }catch{byRoot=new Map()}
  }
  async function worker(){
    while(pending.length){
      const [path,items,files]=pending.shift();
      const queries=items.map(v=>v.query);
      try{
        const probe=byRoot?byRoot.get(path):await inspectEnvironment(auth,{root:path,queries});
        if(!probe||probe.root!==path)throw Error('Проверьте папку проекта.');
        const data={results:items.map(({i})=>results[i])};
        useProjectReply(data,probe,{queries});
        for(const {i} of files)bindProjectFile(results[i],probe);
      }catch{
        for(const {i,explicit} of [...items,...files])if(explicit)results[i]={projectError:'Не удалось проверить среду проекта. Сверьте путь и доступ.'};
      }
    }
  }
  // For unbatched adapters retain the two-reader limit. Never retry a denial
  // through an unscoped in-process reader.
  await Promise.all(Array.from({length:Math.min(2,pending.length)},worker));
  const lines=raw?undefined:results.map((v,i)=>{
    const l=v.selection?.launch;
    const env=l?.project?'Проект · '+l.project+'\n':v.selection?.environment==='native'?'Общая среда · ':'';
    return (i+1)+'. '+env+display(v,topics);
  }).join('\n\n');
  return {index,lines};
}

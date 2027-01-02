// A project is an explicit dependency root. Its path grants no authority and is
// never interpreted as activation code. Do not read .env, rc files or scripts.
import path from 'node:path';
import {nativeScriptLanguage,extraLanguages} from './native-inline-routing.mjs';
import {versionedAnalysis} from './native-source-inspection.mjs';
const p=path.win32;
const own=(o,k)=>Object.hasOwn(o,k);
export function sharedDriveSearch(value,cwd,request) {
  if(value!==true||!/^([a-z]):[\\/]$/iu.test(cwd))return false;
  const queries=request?.queries??[request];
  if(!Array.isArray(queries)||!queries.length||queries.length>12)return false;
  return queries.every(item=>{
    const q=typeof item==='string'?item:item?.query;
    return typeof q==='string'&&q.length>0&&q.length<=256&&
      !/только.{0,20}проект|\b(?:project.only|only (?:in|from) (?:the )?project)\b/iu.test(q);
  });
}
export function projectRoot(value,cwd){
  const name=value===true?cwd:value;
  if(typeof name!=='string'||name.length>3500||!name.isWellFormed()||!/^[a-z]:[\\/]/i.test(name)||
     /[;:<>"|?*\u0000-\u001f]/.test(name.slice(2))||
     name.split(/[\\/]/).slice(1).some(dir=>/^[.]{1,2}$|[ .]$/.test(dir)))
    throw Error('project — полный путь к папке проекта на локальном диске или true для текущей папки.');
  const root=p.normalize(name).replace(/[\\]+$/u,'');
  if(root.length<=2)throw Error('Выберите папку проекта, а не корень диска.');
  return root;
}
// Use the checked project folders from the sandboxed metadata probe only.
// Keep .venv priority. Disambiguate other environments before execution.
function projectPython(root,environments){
  const found=environments.filter(v=>v.language==='python'&&typeof v.interpreter==='string'&&
    p.isAbsolute(v.interpreter)&&/^(?:\.?venv|env|\.runtime\\python)\\Scripts\\python\.exe$/iu.test(p.relative(root,v.interpreter)));
  const preferred=found.find(e=>p.relative(root,e.interpreter).toLowerCase()==='.venv\\scripts\\python.exe');
  if(preferred)return preferred.interpreter;
  if(found.length===1)return found[0].interpreter;
  throw Error(found.length?'Несколько окружений Python. Выберите interpreter из op help с project и именем зависимости.':
    'Python проекта не найден. Проверьте .venv, venv, env или .runtime/python через op help с project.');
}
export async function resolveProjectPython(a,auth,inspect){
  if(!own(a,'project')||a.project===false||own(a,'interpreter')||
     (a.language??nativeScriptLanguage(a.script_path))!=='python')return a;
  const root=projectRoot(a.project,a.cwd??auth.cwd);
  if(a.cwd!==undefined&&projectRoot(a.cwd)!==root)throw Error('project и cwd должны задавать одну папку.');
  const result=await inspect(auth,{root,queries:[]});
  if(!result||result.root!==root||!Array.isArray(result.environments))throw Error('Не удалось проверить окружения проекта.');
  return {...a,project:root,interpreter:projectPython(root,result.environments)};
}
export function prepareProjectCall(args,auth) {
  if(!own(args,'project'))return args;
  if(own(args,'op')||own(args,'catalog')||own(args,'values')||own(args,'job_id')||own(args,'job_ids')||
     !own(args,'code')&&!own(args,'script_path'))throw Error('Укажите project при запуске или в inputs для op:"help".');
  const {project,...a}=args;
  if(project===false)return a;
  const root=projectRoot(project,a.cwd??auth.cwd);
  if(a.cwd!==undefined&&projectRoot(a.cwd)!==root)throw Error('project и cwd должны задавать одну папку.');
  const language=a.language??nativeScriptLanguage(a.script_path)??'node';
  if(!['python','powershell','bun','node'].includes(language))throw Error('Выберите среду проекта Python, Node.js, Bun или PowerShell.');
  if(language==='python'){
    a.interpreter??=p.join(root,'.venv','Scripts','python.exe');
    if(typeof a.interpreter!=='string'||!p.isAbsolute(a.interpreter)||
       !/^(?:\.?venv|env|\.runtime\\python)\\Scripts\\python\.exe$/i.test(p.relative(root,a.interpreter)))
      throw Error('Для нестандартного окружения задайте interpreter и cwd отдельно, без project.');
  }
  if(language==='node'&&!a.script_path&&!['isolated','detached'].includes(a.mode)){
    // Keep the stock REPL's real cwd and lease. Only the search root of a
    // separate REPL changes. No cwd or private option reaches stock tools.
    delete a.cwd;
  }else a.cwd=root;
  return {...a,[projectKey]:root};
}
export const projectKey=Symbol('native project');
export function environmentRoot(args){return args?.[projectKey];}
export function projectModulePath(root,standard) {
  const [builtin,...rest]=standard.split(p.delimiter);
  return [builtin,p.join(root,'Modules'),p.join(root,'powershell','Modules'),...rest].join(p.delimiter);
}
export function readProjectRequest(input,auth){
  const value=own(input,'project')?input.project:false;
  if(value===false)return;
  const root=projectRoot(value,auth.cwd);
  if(Object.keys(input).some(k=>!['project','query','queries','language'].includes(k))||
      (own(input,'queries')&&(own(input,'language')||own(input,'query')))||
      (own(input,'language')&&!own(input,'query')))
    throw Error('Для поиска в проекте укажите project и один из вариантов — query с языком или queries.');
  const rows=own(input,'queries')?input.queries:own(input,'query')?[{query:input.query,language:input.language}]:[];
  if(!Array.isArray(rows)||rows.length>12||own(input,'queries')&&!rows.length)throw Error('В проекте можно искать от 1 до 12 задач.');
  const queries=rows.map(row=>{
    const item=typeof row==='string'?{query:row}:row;
    if(!item||typeof item!=='object'||Object.keys(item).some(k=>k!=='query'&&k!=='language')||
       typeof item.query!=='string'||!item.query.trim()||item.query.length>256||/[\p{C}\u2028\u2029]/u.test(item.query)||
       item.language!==undefined&&!['node','js','javascript','powershell','python','bun','ts','typescript'].includes(item.language)&&
         !extraLanguages.includes(item.language))
      throw Error('Укажите задачу до 256 знаков и, если нужно, одну из сред проекта.');
    return {query:item.query,language:item.language};
  });
  return {root,queries};
}
// A local package cannot replace a direct command, a host tool or a Native
// operation. Use this same rule before probing and when merging a mixed batch.
function exactCandidate(row) {
  return row.field?.projectCandidate??row.selection?.projectCandidate??
    (row.selection?.kind==='library'&&row.selection.name&&row.selection.advice?row.selection:undefined);
}
export function projectQuery(request,row) {
  const tool=row&&exactCandidate(row);
  return tool?{query:tool.name,language:tool.language}:request;
}
export const projectCannotOverride=row=>!exactCandidate(row)&&!!(row.hostTool||row.route||row.selection?.kind==='operation'||
  row.selection?.advice&&row.selection.kind==='runtime'||
  row.selection?.kind==='program'||row.selection?.check==='doctor'||row.selection?.file===true||
  row.field&&!row.selection&&(row.field.sourceText||row.field.pathRequired||row.field.ambiguousScript||
    !(row.field.name==='project'&&row.field.packageLookup)&&
    !['catalog','code','language'].includes(row.field.name)));
export function bindProjectFile(row,probe){
  const choice=row.selection;
  if(!choice?.file||!choice.launch)return;
  const {root,environments}=probe;
  const launch={...choice.launch,project:root};
  if(choice.language==='python'){
    try{launch.interpreter=projectPython(root,environments)}
    catch(error){
      row.projectError=error.message;
      delete row.selection;
      row.input=error.message;
      return;
    }
  }
  row.selection={...choice,launch,environment:'project'};
}
export function useProjectReply(data,probe,inputs) {
  const {root,environments,matches}=probe;
  const rows=data.results??[data];
  if(!root||!Array.isArray(environments)||!Array.isArray(matches)||matches.length!==(inputs.queries?.length??(inputs.query?1:0))||
     matches.length&&matches.length!==rows.length)throw Error('Неполный ответ при поиске в проекте.');
  const project={root,environments};
  data.project=project;
  for(const [i,hit]of matches.entries()){
    const row=rows[i];
    if(projectCannotOverride(row))continue;
    // A name or a known capability in the shared catalog beats an
    // unrelated fuzzy match from a local README or package description.
    const exact=exactCandidate(row);
    const selected=exact??row.selection;
    const weaker=hit?.signal&&selected&&!selected.signal&&
      selected.name?.toLowerCase()!==hit.name.toLowerCase();
    if(!hit||weaker||exact&&(exact.language!==hit.language||exact.name.toLowerCase()!==hit.name.toLowerCase())){
      if(row.selection?.kind==='library')row.selection.environment='native';
      continue;
    }
    const {name,language,usage,version,signal,purpose,mode}=hit;
    if(!usage||!name||!environments.some(e=>e.language===language))continue;
    // A package match belongs to one interpreter. Never bind a hit from
    // .runtime/python to the project's first .venv (or to a shared Python).
    const env=environments.find(e=>e.language===language&&
      (language!=='python'||!hit.interpreter||e.interpreter===hit.interpreter));
    if(!env||language==='python'&&!env.interpreter)continue;
    const launch={language,project:root,...(language==='python'&&{interpreter:env.interpreter}),
      ...(mode&&{mode}),...(language==='bun'&&(hit.source_type==='typescript'||selected?.source_type==='typescript')&&{source_type:'typescript'})};
    row.selection=versionedAnalysis({kind:'library',language,name,usage,version,environment:'project',launch,...(mode&&{mode}),
      ...(selected?.analysis&&{analysis:selected.analysis}),...(exact?.advice&&{advice:exact.advice}),
      ...(purpose&&{purpose}),...(signal&&{signal}),...(launch.source_type&&{source_type:launch.source_type})});
    delete row.proposal;
    if(row.operations)row.operations={};
    delete row.field;
    if(!data.results)row.input=row.selection.advice||'Передайте selection.launch и собственный code. Проверьте импорт и путь в проекте.';
  }
  return data;
}
export function describeProject(data){
  const {root,environments}=data.project;
  return ['Проект · '+root,...environments.map(e=>e.language+' · '+(e.interpreter||e.modules)),
      ...(!environments.length?['Нет стандартных папок зависимостей. Для общей среды опустите project.']:[])].join('\n');
}

// Run in the requesting sandbox for managed profiles. Discovery does not
// activate an environment or run any package, interpreter, hook or .pth.
import path from 'node:path';
import {realpath,lstat} from 'node:fs/promises';
import {projectRoot} from './native-project.mjs';
// Load package metadata only when a supported environment was found.
async function physical(file,dir=true){
  try {
    const stat=await lstat(file);
    if(stat.isSymbolicLink()||!(dir?stat.isDirectory():stat.isFile()))return;
    if(path.relative(file,await realpath(file))==='')return file;
  }catch(error){
    if(!['ENOENT','ENOTDIR','EPERM','EACCES'].includes(error.code))throw error;
  }
}
async function venv(root) {
  if(!await physical(root))return;
  const interpreter=path.join(root,'Scripts','python.exe');
  const [cfg,exe]=await Promise.all([physical(path.join(root,'pyvenv.cfg'),false),physical(interpreter,false)]);
  if(cfg&&exe)return {root,interpreter};
}
export async function inspectProject({root,queries}) {
  const directory=projectRoot(root);
  if(!await physical(directory))throw Error('Каталог проекта недоступен или перенаправлен.');
  const at=(...parts)=>path.join(directory,...parts);
  const [hidden,ordinary,short,local,node,modules,nested]=await Promise.all([
    venv(at('.venv')),venv(at('venv')),venv(at('env')),
    physical(at('.runtime')).then(dir=>dir&&venv(path.join(dir,'python'))),physical(at('node_modules')),
    physical(at('Modules')),physical(at('powershell','Modules')),
  ]);
  const pythons=[hidden,ordinary,short,local].filter(Boolean),ps=modules??nested;
  const environments=[];
  for(const py of pythons)environments.push({language:'python',interpreter:py.interpreter});
  if(node)for(const language of ['node','bun'])environments.push({language,modules:node});
  if(ps)environments.push({language:'powershell',modules:ps});
  if(!environments.length||!queries.length)return {root:directory,environments,matches:queries.map(()=>null)};
  const {projectMatches}=await import('./native-package-catalog.mjs');
  const matches=await projectMatches(directory,{python:pythons[0]?.root,node,powershell:ps},queries);
  const bind=(hit,env)=>hit?.language==='python'&&env?{...hit,interpreter:env.interpreter}:hit;
  matches.forEach((v,i)=>{matches[i]=bind(v,pythons[0])});
  // Fixed order for equal names. Do not rescan other runtimes or settle
  // a weak metadata/typo hit if an exact library exists in another venv.
  for(const env of pythons.slice(1)){
    const missing=[];
    queries.forEach(({language},i)=>{
      if((!language||language==='python')&&(!matches[i]||matches[i].signal))missing.push(i);
    });
    if(!missing.length)break;
    const alternatives=await projectMatches(directory,{python:env.root},missing.map(i=>queries[i]));
    alternatives.forEach((hit,j)=>{
      const i=missing[j];
      if(hit&&(!matches[i]||!hit.signal))matches[i]=bind(hit,env);
    });
  }
  return {root:directory,environments,matches};
}

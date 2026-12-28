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
  const [hidden,ordinary,short,node,modules,nested]=await Promise.all([
    venv(at('.venv')),venv(at('venv')),venv(at('env')),physical(at('node_modules')),
    physical(at('Modules')),physical(at('powershell','Modules')),
  ]);
  const py=hidden??ordinary??short,ps=modules??nested;
  const environments=[];
  if(py)environments.push({language:'python',interpreter:py.interpreter});
  if(node)for(const language of ['node','bun'])environments.push({language,modules:node});
  if(ps)environments.push({language:'powershell',modules:ps});
  const matches=environments.length?await (await import('./native-package-catalog.mjs')).projectMatches(directory,{python:py?.root,node,powershell:ps},queries):
    queries.map(()=>null);
  return {root:directory,environments,matches};
}

// Run in the requesting sandbox for managed profiles. Discovery does not
// activate an environment or run any package, interpreter, hook or .pth.
import path from 'node:path';
import {realpath,lstat,opendir,open} from 'node:fs/promises';
import {homedir} from 'node:os';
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
// Inspect only the standard cache of the current user, in the same permission
// scope as the package query. A metadata file never supplies a path or command.
async function expectedChromium(directory) {
  const file=path.join(directory,'node_modules','playwright-core','browsers.json');
  if(!await physical(file,false))return;
  const fd=await open(file,'r');
  try {
    const bytes=Buffer.alloc(32769);
    const {bytesRead}=await fd.read(bytes,0,bytes.length,0);
    if(bytesRead===bytes.length)return;
    const rows=JSON.parse(bytes.toString('utf8',0,bytesRead)).browsers;
    const rev=Array.isArray(rows)&&rows.find(r=>r?.name==='chromium')?.revision;
    if(typeof rev==='string'&&/^[1-9][0-9]{1,7}$/.test(rev))return rev;
  } finally {await fd.close();}
}
export async function localChromium(cache,directory) {
  // The package build wins. For an alternative require one unambiguous,
  // completed full installation. No blind "latest" choice and no downloads.
  if(!await physical(cache))return;
  const expected=await expectedChromium(directory);
  if(!expected)return;
  const available=async revision=>{
    const root=path.join(cache,'chromium-'+revision);
    if(!await physical(root)||!await physical(path.join(root,'INSTALLATION_COMPLETE'),false))return false;
    const dir=path.join(root,'chrome-win64');
    if(!await physical(dir))return false;
    const file=path.join(dir,'chrome.exe');
    return Boolean(await physical(file,false))&&(await lstat(file)).size>0;
  };
  if(await available(expected))return {expected,revision:expected};
  let revision,count=0;
  for await(const entry of await opendir(cache)){
    if(++count>64)return;
    if(!entry.isDirectory()||entry.isSymbolicLink())continue;
    const build=/^chromium-([1-9][0-9]{1,7})$/.exec(entry.name)?.[1];
    if(!build||build===expected||!await available(build))continue;
    if(revision)return;
    revision=build;
  }
  if(revision)return {expected,revision};
}
export async function inspectProject({root,queries,matchBrowser=false}) {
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
  const result={root:directory,environments,matches};
  if(matchBrowser===true&&process.platform==='win32'&&!process.env.PLAYWRIGHT_BROWSERS_PATH&&
      directory===path.join(homedir(),'.cache','codex-runtimes','codex-primary-runtime','dependencies','node')&&
      matches.some(m=>m?.name==='playwright'&&m.language==='node'&&m.mode==='isolated'&&!m.signal)){
    const cache=path.join(homedir(),'AppData','Local','ms-playwright');
    const browser=await localChromium(cache,directory).catch(()=>undefined);
    if(browser)result.browser=browser;
  }
  return result;
}

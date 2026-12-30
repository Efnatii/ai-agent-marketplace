// Resolves only literal imports in the current REPL program, inside Bun's own grant.
// Never hook global resolution, change the working directory or alter a script file.
import { isBuiltin } from 'node:module';
import { lstatSync, readFileSync, realpathSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

function manifest(dir) {
  const file=path.join(dir,'package.json');
  const meta=lstatSync(file,{throwIfNoEntry:false});
  if(!meta)return;
  if(!meta.isFile()||meta.size>1048576)throw Error('Unsupported package manifest');
  return JSON.parse(readFileSync(file,'utf8').replace(/^\uFEFF/,''));
}

function ownedByProject(cwd,pkg) {
  for(let dir=cwd; ;dir=path.dirname(dir)){
    if(lstatSync(path.join(dir,'node_modules',pkg),{throwIfNoEntry:false}))return true;
    const p=manifest(dir);
    if(p&&(p.name===pkg||['dependencies','devDependencies','peerDependencies','optionalDependencies'].some(k=>Object.hasOwn(p[k]??{},pkg))))return true;
    if(path.dirname(dir)===dir)return false;
  }
}
function under(root,target) {
  const rel=path.relative(root,target);
  return !!rel&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&!path.isAbsolute(rel);
}

// Bun's REPL accepts dynamic imports only. Restrict the bridge to ordinary
// bindings reported by the module lexer. Leave strings, comments, import()
// and standalone script modules alone. No text from package metadata is code.
const identifier=/^[$_\p{ID_Start}][$\u200c\u200d_\p{ID_Continue}]*$/u;
function lowerImport(clause,name){
  const value='await import('+JSON.stringify(name)+')';
  if(!clause)return value;
  const bindings=[];
  const [first,rest]=clause.split(/,(.*)/s);
  if(identifier.test(first.trim())){
    bindings.push('default:'+first.trim());
    clause=rest?.trim()??'';
  }
  if(clause.startsWith('*')){
    const match=clause.match(/^\*\s*as\s+(\S+)$/u);
    if(!match||!identifier.test(match[1]))return;
    return 'const '+match[1]+'='+value+(bindings.length?', {'+bindings[0]+'}='+match[1]:'');
  }
  if(clause){
    if(!clause.startsWith('{')||!clause.endsWith('}'))return;
    const parts=clause.slice(1,-1).split(',');
    if(!parts.at(-1).trim())parts.pop();
    for(const part of parts){
      const aliases=part.trim().split(/\s+as\s+/u);
      if(aliases.length>2||!aliases.every(v=>identifier.test(v)))return;
      bindings.push(aliases.join(':'));
    }
  }
  return bindings.length?'const {'+bindings.join(',')+'}='+value:value;
}
export function cellImports(lexer,source){
  let refs;
  try{[refs]=lexer.parse(source)}catch{return source}
  let header='',body='',pos=0;
  for(const {t,n,s,ss,se,a} of refs){
    if(t!==1||typeof n!=='string'||source.slice(ss,ss+6)!=='import')continue;
    const head=source.slice(ss+6,s-1).trim();
    const clause=head.replace(/\bfrom$/u,'').trim();
    const statement=a<0&&(!head||head!==clause)&&lowerImport(clause,n);
    if(!statement)throw new SyntaxError('Для этого вида импорта в ячейке Bun используйте await import() или отдельный модуль.');
    header+=statement+';';
    body+=source.slice(pos,ss)+source.slice(ss,se).replace(/[^\r\n]/gu,'');
    pos=se;
  }
  return pos?header+body+source.slice(pos):source;
}

export async function makeResolver(lexer,modules) {
  await lexer.init;
  const roots=modules?.split(path.delimiter)??[];
  if(!roots.length||roots.some(dir=>!path.isAbsolute(dir)||path.basename(dir)!=='node_modules'))return source=>source;
  return function prepare(source){
    let refs;
    try{[refs]=lexer.parse(source);}catch{return source;}
    let from=0,body='';
    const catalogs=new Map();
    const paths=new Map();
    function locate(name) {
      if(paths.has(name))return paths.get(name);
      paths.set(name,null);
      if(!/^(?:@[a-zA-Z0-9_~-][\w.~-]*\/)?[a-zA-Z0-9_~-][\w.~-]*(?:\/[\w~-][\w.~-]*)*$/.test(name)
          ||name.length>512||name==='bun'||isBuiltin(name))return;
      const parts=name.split('/');
      const pkg=parts.slice(0,name.startsWith('@')?2:1).join('/');
      if(isBuiltin(pkg))return;
      try{
        const modules=roots.length===1?roots[0]:roots.find(r=>lstatSync(path.join(r,pkg),{throwIfNoEntry:false}));
        if(!modules)return;
        if(!catalogs.has(modules))catalogs.set(modules,manifest(path.dirname(modules))??{});
        if(!Object.hasOwn(catalogs.get(modules).dependencies??{},pkg))return;
        const cwd=process.cwd();
        try{Bun.resolveSync(name,cwd);return;}
        catch(error){if(error.code!=='ERR_MODULE_NOT_FOUND'&&error.code!=='MODULE_NOT_FOUND')return;}
        if(ownedByProject(cwd,pkg))return;
        const file=Bun.resolveSync(name,modules);
        const directory=path.join(modules,pkg);
        if(!under(directory,file)||!under(realpathSync(modules),realpathSync(file)))return;
        const href=pathToFileURL(file).href.replaceAll("'",'%27');
        paths.set(name,href);
        return href;
      }catch{return;}
    }
    for(const {n,t,s,e}of refs){
      if(!n||(t!==1&&t!==2))continue;
      const a=t===2?s+1:s,b=t===2?e-1:e;
      if(a<from||source.slice(a,b)!==n||!["'",'"'].includes(source[a-1])||source[a-1]!==source[b])continue;
      const file=locate(n);
      if(file){body+=source.slice(from,a)+file;from=b;}
    }
    return from?body+source.slice(from):source;
  };
}

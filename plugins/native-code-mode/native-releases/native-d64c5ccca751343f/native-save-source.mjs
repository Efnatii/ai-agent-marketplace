// Optional export of the user's immutable, unformatted source. No generated
// wrapper, exchange value, command line or session bootstrap goes into a file.
import path from 'node:path';
import {createHash,randomBytes} from 'node:crypto';
import * as fs from 'node:fs/promises';
const suffix={
  js:['.js','.mjs','.cjs'],node:['.js','.mjs','.cjs'],javascript:['.js','.mjs','.cjs'],
  bun:['.js','.mjs','.cjs','.jsx'],typescript:['.ts','.mts','.cts','.tsx'],ts:['.ts','.mts','.cts','.tsx'],
  powershell:['.ps1','.psm1'],python:['.py','.pyw'],c:['.c'],cpp:['.cpp','.cxx','.cc'],csharp:['.cs','.csx'],
  julia:['.jl'],matlab:['.m'],octave:['.m'],r:['.r'],sql:['.sql'],rust:['.rs'],lua:['.lua'],wasm:['.wat']
};
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const p=path.win32;
const invalid=reason=>{throw Object.assign(Error(reason+' Код не выполнялся.'),{name:'NativeSourceError'});};
const device=/^(?:aux|con|nul|prn|clock\$|conin\$|conout\$|(?:com|lpt)[1-9¹²³])(?: *\.|$)/i;
function target(location,base,filename,ext){
  if(location===true)location=p.join('.native','sources',filename);
  if(typeof location!=='string'||!location||!location.isWellFormed()||location.length>3000)
    invalid('save_source принимает true или путь к исходнику.');
  const abs=/^[a-z]:[\\/]/i.test(location);
  const rest=abs?location.slice(3):location.replace(/^\.[\\/]/,'');
  if(!rest||/[<>:"|?*\u0000-\u001f]/u.test(rest)||rest.split(/[\\/]/).some(x=>!x||x.length>245||device.test(x)||/[. ]$/.test(x)))
    invalid('Укажите обычный локальный путь без переходов между папками.');
  const dest=p.resolve(base,abs?location:rest);
  if(!/^[a-z]:\\/iu.test(dest)||dest.length>3200||!ext.includes(p.extname(dest).toLowerCase()))
    invalid('Укажите файл своего языка с расширением '+ext.join(', ')+'.');
  return dest;
}

export function sourceDestination(value,auth,home,execute) {
  return (revision,args,previous)=>{
    const type=revision.language;
    const ext=Object.hasOwn(suffix,type)&&suffix[type];
    if(!ext||!revision.code?.isWellFormed())invalid('Нет допустимого исходника.');
    const base=(typeof args.project==='string'?args.project:args.cwd)??auth.cwd;
    if(!/^[a-z]:[\\/]/i.test(base??''))invalid('Нет локальной папки запуска.');
    const hash=sha(revision.code);
    const key=sha(String(auth.thread)).slice(0,16);
    const file='cell-'+key+'-'+revision.branch.slice(0,64)+ext[0];
    const folder=value===true&&p.parse(base).root===base?home:base;
    const destination=target(value,folder,file,ext);
    const plan={destination,code:revision.code,hash,previous:previous===undefined?undefined:sha(previous)};
    const receipt={path:destination,ref:revision.ref,sha256:hash,bytes:Buffer.byteLength(revision.code)};
    return async()=>{
      let state;
      try{state=(await execute(auth,plan)).state;}catch{}
      if(!['created','updated','unchanged','conflict','busy'].includes(state))state='failed';
      const messages={created:'Исходник сохранён',updated:'Обновлена предыдущая версия',unchanged:'Исходник совпадает',
        conflict:'Конфликт версий. Файл оставлен без изменений',busy:'Файл занят. Повторите только экспорт',
        failed:'Не удалось сохранить исходник. Проверьте путь и права, повторите только экспорт'};
      const ok=['created','updated','unchanged'].includes(state);
      const note=messages[state]+' · '+destination+(ok?'':' · edit.action="export", ref="'+revision.ref+'"');
      return {...receipt,state,ok,note};
    };
  };
}

// Never truncate an existing file. Serialize competing publishers, check the
// entire prior revision and commit a complete, flushed file on the same volume.
export async function writeSource({destination,code,hash,previous}) {
  if(typeof code!=='string'||code.length>1048576||sha(code)!==hash||!p.isAbsolute(destination))throw Error('bad input');
  const directory=p.dirname(destination);
  const ensure=async folder=>{
    const stat=await fs.lstat(folder);
    if(!stat.isDirectory()||stat.isSymbolicLink()||p.relative(folder,await fs.realpath(folder)))throw Error('bad parent');
  };
  const drive=p.parse(directory).root;
  let folder=drive;
  for(const part of directory.slice(drive.length).split(p.sep).filter(Boolean)){
    folder=p.join(folder,part);
    try{await ensure(folder);}catch(e){
      if(e.code!=='ENOENT')throw e;
      try{await fs.mkdir(folder);}catch(error){if(error.code!=='EEXIST')throw error;}
      await ensure(folder);
    }
  }
  const id=sha(p.basename(destination).toLowerCase()).slice(0,24);
  const lock=p.join(directory,'.native-save-'+id+'.lock');
  const temp=p.join(directory,'.native-'+randomBytes(12).toString('hex')+'.tmp');
  let gate,created=false;
  try {
    try{gate=await fs.open(lock,'wx');}catch(e){if(e.code==='EEXIST')return {state:'busy'};throw e;}
    const handle=await fs.open(temp,'wx');
    created=true;
    try{await handle.writeFile(code,'utf8');await handle.sync();}finally{await handle.close();}
    await ensure(directory);
    let stat;
    try{stat=await fs.lstat(destination);}catch(e){if(e.code!=='ENOENT')throw e;}
    if(!stat) {
      // Atomic create with no replacement. No window between checking and publishing.
      try{await fs.link(temp,destination);}
      catch(e){
        if(e.code==='EEXIST')return {state:'conflict'};
        if(!['ENOSYS','EPERM','ENOTSUP','EACCES','EINVAL'].includes(e.code))throw e;
        await fs.copyFile(temp,destination,fs.constants.COPYFILE_EXCL);
      }
      return {state:'created'};
    }
    if(!stat.isFile()||stat.isSymbolicLink()||stat.size>4*1048576||stat.nlink!==1||
       p.relative(destination,await fs.realpath(destination)))return {state:'conflict'};
    const bytes=await fs.readFile(destination);
    const old=sha(bytes);
    if(old===hash)return {state:'unchanged'};
    if(previous!==old)return {state:'conflict'};
    const check=await fs.lstat(destination);
    if(stat.ino!==check.ino||stat.size!==check.size||stat.mtimeMs!==check.mtimeMs||check.nlink!==1||
       check.isSymbolicLink())return {state:'conflict'};
    await fs.rename(temp,destination);
    created=false;
    return {state:'updated'};
  }finally{
    if(created)await fs.unlink(temp).catch(()=>{});
    if(gate){
      await gate.close().catch(()=>{});
      await fs.unlink(lock).catch(()=>{});
    }
  }
}

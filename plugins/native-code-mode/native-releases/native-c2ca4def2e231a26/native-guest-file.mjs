// One bounded snapshot for display, history and execution. Only the fixed
// reader below is used inside a constrained profile, never the user's source.
import path from 'node:path';
import {open,stat} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {extraLanguages,guestLanguage} from './native-inline-routing.mjs';
import {projectRoot} from './native-project.mjs';

const owns=(o,k)=>Object.hasOwn(o,k);
const sourceLimit=1024*1024;
const invalid=message=>{throw Object.assign(Error(message),{name:'NativeSourceError'})};
const readFailure='Не удалось прочитать исходник в текущем профиле. Проверьте путь и разрешения. Код не выполнялся.';
const chars=/[\u0000-\u001f\u007f<>:"|?*]/u;
const drive=/^[a-z]:[\\/]/i;
const device=/^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])(?:\s*\.|$)/iu;
function local(value,absolute=false) {
  if(typeof value!=='string'||!value.trim()||!value.isWellFormed()||value.length>4000)
    invalid('Укажите путь к локальному файлу.');
  const full=drive.test(value);
  if(absolute&&!full||!full&&/^[\\/]/u.test(value))invalid('Для cwd укажите абсолютный путь на локальном диске. Для файла допустим и относительный путь.');
  const rest=full?value.slice(3):value;
  if(chars.test(rest)||rest.split(/[\\/]/u).some(part=>part!=='.'&&part!=='..'&&(/[. ]$/u.test(part)||device.test(part))))
    invalid('Проверьте символы в пути. Нужен локальный файл исходного кода.');
  return value;
}
export async function readGuestFile({file}){
  // This worker receives a path, never an operation, shell command or interpreter.
  try {
    local(file,true);
    if(!guestLanguage(file))return {error:readFailure};
    if(!(await stat(file)).isFile())return {error:readFailure};
    const stream=await open(file,'r');
    try {
      const first=await stream.stat();
      if(!first.isFile())return {error:readFailure};
      if(first.size>sourceLimit)return {error:'Размер исходника превышает 1 МиБ. Для большого проекта используйте его сборщик.'};
      const bytes=Buffer.alloc(first.size+1);
      let at=0;
      while(at<bytes.length){
        const {bytesRead}=await stream.read(bytes,at,bytes.length-at,at);
        if(!bytesRead)break;
        at+=bytesRead;
      }
      const last=await stream.stat();
      if(at!==first.size||last.size!==first.size||first.mtimeMs!==last.mtimeMs)
        return {error:'Файл меняется во время чтения. Запуск отменён.'};
      return {base64:bytes.subarray(0,at).toString('base64')};
    }finally{await stream.close()}
  }catch{return {error:readFailure}}
}

const fields=new Set(['title','script_path','language','mode','cwd','project','args','inputs',
  'timeout_ms','yield_after_ms','session_id','result_language','output_format','code_ref',
  'save_as','if_version','load_values','load_versions','load_parts']);
export async function prepareGuestFile(args,auth,read){
  const {script_path,language,project,...rest}=args;
  if(Object.keys(args).some(k=>!fields.has(k)))
    invalid('Для запуска файла передайте script_path без code, edit, save_source, op или параметров ожидания.');
  const ext=guestLanguage(local(script_path));
  const lang=language===undefined||language==='auto'?ext:language;
  if(ext==='m'&&lang==='m')invalid('Для файла .m укажите language "matlab" либо "octave".');
  if(!extraLanguages.includes(lang)||(ext==='m'?!['matlab','octave'].includes(lang):lang!==ext))
    invalid('Язык не соответствует расширению файла. Укажите верный language или путь к исходнику.');
  if(owns(rest,'mode')&&!['session','isolated'].includes(rest.mode))
    invalid('Для этого файла доступны mode "session" и "isolated".');
  if(owns(rest,'output_format')&&!['report','raw','raw_view'].includes(rest.output_format))
    invalid('Неизвестный формат.');
  if(owns(rest,'inputs')&&(!rest.inputs||Array.isArray(rest.inputs)||typeof rest.inputs!=='object'||owns(rest.inputs,'nativeLabControl')))
    invalid('Передайте словарь inputs без зарезервированных имён.');
  if(owns(rest,'args')){
    if(!Array.isArray(rest.args)||rest.args.length>128||rest.args.some(x=>typeof x!=='string'||x.length>4000||!x.isWellFormed()||x.includes('\0')))
      invalid('Передайте до 128 строковых аргументов без нулевого байта.');
    if(owns(rest.inputs??{},'args'))invalid('Передайте args только один раз.');
    if(rest.args.length&&['csharp','matlab','sql'].includes(lang))
      invalid(lang==='sql'?'Для SQL используйте inputs.bind.':'Для этого языка передайте inputs.values.');
  }
  if(owns(rest.inputs??{},'args')){
    const argv=rest.inputs.args;
    if(!Array.isArray(argv)||argv.length>128||argv.some(v=>{
      if(typeof v==='number'&&lang==='wasm')return !Number.isFinite(v);
      return typeof v!=='string'||v.length>4000||!v.isWellFormed()||v.includes('\0');
    }))invalid('Проверьте значения в inputs.args. Можно передать до 128 аргументов.');
    if(argv.length&&['csharp','matlab'].includes(lang))invalid('Для этого языка передайте inputs.values.');
  }
  if(lang==='sql'&&['code','sql','args'].some(k=>owns(rest.inputs??{},k)))
    invalid('Для файла SQL запрос берётся из script_path. Передайте данные в inputs.tables и параметры в inputs.bind.');
  let cwd=local(owns(rest,'cwd')?rest.cwd:auth.cwd,true);
  if(owns(args,'project')&&project!==false){
    try{
      const root=projectRoot(project,cwd);
      if(owns(rest,'cwd')&&projectRoot(cwd)!==root)invalid('project и cwd должны задавать одну папку.');
      rest.cwd=cwd=root;
    }catch(e){invalid(e.message)}
  }
  const file=local(path.win32.resolve(cwd,script_path),true);
  let snapshot;
  try{snapshot=await read(auth,{file})}
  catch{invalid(readFailure)}
  if(snapshot?.error)invalid(snapshot.error);
  if(typeof snapshot?.base64!=='string'||snapshot.base64.length>1398104)invalid(readFailure);
  const bytes=Buffer.from(snapshot.base64,'base64');
  if(bytes.length>sourceLimit||bytes.toString('base64')!==snapshot.base64)invalid(readFailure);
  let code;
  try{code=new TextDecoder('utf-8',{fatal:true}).decode(bytes)}
  catch{invalid('Нужен текстовый исходник в UTF-8. Код не выполнялся.')}
  if(!code.trim()||code.includes('\0'))invalid('Нужен непустой текстовый исходник без нулевых байтов.');
  if(typeof rest.title!=='string'||!rest.title.trim())rest.title=('Выполнить '+path.win32.basename(file)).slice(0,80).toWellFormed();
  const sha256=createHash('sha256').update(bytes).digest('hex');
  return {args:{...rest,language:lang,code},file,sha256,bytes:bytes.length,path:script_path};
}

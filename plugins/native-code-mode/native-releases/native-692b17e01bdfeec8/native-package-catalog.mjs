// Discover changes on every query. Reuse only facts with identical file identity.
// Third-party metadata can contribute tokens for ranking. It is never returned,
// evaluated or imported.
import {promises as fs} from 'node:fs';
import path from 'node:path';
import {sharedModules} from './native-package-layout.mjs';
import {taskPlan,taskScore,packageRuntime,environmentAdvice} from './native-task-choices.mjs';
import {measureSignals,signals,moduleSignals,pythonSignals} from './native-package-signals.mjs';
import {possibleTypo,closeName} from './native-search-language.mjs';

const validName=/^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
const npmName=/^(?:@[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}\/)?[A-Za-z0-9_-][A-Za-z0-9_.-]{0,119}$/;
const versionName=/^\d[A-Za-z0-9.+!_-]{0,62}$/;
const key=(s)=>s.toLowerCase().replace(/[-_.]+/g,'-');
const words=s=>s.toLowerCase().replaceAll('ё','е').split(/[^a-zа-яё0-9+#]+/u).filter(Boolean);
const skipError=e=>['ENOENT','ENOTDIR'].includes(e.code);
let guide;
class CatalogError extends Error {}
function check(condition,why) {if(!condition)throw new CatalogError(why);}
function options(args,maxQuery=100) {
  let v=args.catalog;
  // Accept an unambiguous list from a caller using the singular field. The
  // existing batch validation still applies, including the 20-item budget.
  if(v&&typeof v==='object'&&!Array.isArray(v)){
    if(Array.isArray(v.query)&&!Object.hasOwn(v,'queries')){
      const {query,...rest}=v;
      v={...rest,queries:query};
    }
    // Narrow a declared lookup only. A bare catalog must remain separate
    // from execution fields, and conflicting runtimes must not be guessed.
    if(Object.hasOwn(args,'language')&&
       (typeof v.query==='string'&&v.query.trim()||Array.isArray(v.queries)&&v.queries.length)){
      const {language,...rest}=args;
      check(typeof language==='string'&&(v.language===undefined||packageRuntime(v.language)===packageRuntime(language)),
        'Укажите одну среду поиска в catalog.language.');
      args=rest;
      v={...v,language};
    }
  }
  check(Object.keys(args).every(k=>['title','catalog','output_format'].includes(k)) &&
    ['report','raw','raw_view',undefined].includes(args.output_format) &&
    (args.title===undefined || (typeof args.title==='string'&&args.title.length<=80)),
    'Запрос catalog принимается отдельно от запуска, правки и чтения данных.');
  check(v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).every(k=>['language','query','queries','limit','offset','manager'].includes(k)),
    'Передайте объект catalog с query или queries, language, limit, offset или manager.');
  check(v.manager===undefined||typeof v.manager==='boolean','Для catalog.manager укажите true или false.');
  const language=packageRuntime(v.language);
  const {query='',queries,limit,offset=0}=v;
  check([undefined,'python','node','bun','powershell','program'].includes(language),
    'Для catalog.language укажите python, node, bun (typescript), powershell или program.');
  const many=queries!==undefined;
  check(!many || (!Object.hasOwn(v,'query')&&Array.isArray(queries)&&queries.length>0&&queries.length<=12),
    'Используйте query для одного запроса или queries для списка из 1–12 строк.');
  const lines=many?Array.from(queries):[query];
  const take=limit===undefined?(many?Math.min(3,Math.floor(20/lines.length)):6):limit;
  check(Number.isInteger(take)&&take>=1&&take<=20&&take*lines.length<=20&&Number.isInteger(offset)&&offset>=0&&offset<=100000,
    'Уточните границы поиска. limit действует для каждого запроса, всего до 20 позиций. Для этого списка limit от 1 до '+Math.floor(20/lines.length)+'. offset от 0 до 100000.');
  const plans=lines.map(q=>{
    check(typeof q==='string'&&q.length<=maxQuery&&!/[\p{C}\u2028\u2029]/u.test(q)&&(!many||q.trim().length),
      'Каждая строка запроса должна содержать от 1 до 100 печатных символов.');
    return makeQuery(q.trim(),language);
  });
  return {plans,language,limit:take,offset,many,wantManager:v.manager};
}
const safeVersion=s=>typeof s==='string'&&versionName.test(s);
const plainEntry=async (p, directory=false)=>{
  try {const st=await fs.lstat(p);
    if(st.isSymbolicLink()||!(directory?st.isDirectory():st.isFile()&&st.nlink===1))return;
    return st;
  } catch(e) {if(!skipError(e))throw e;}
};
async function eachBounded(values,task) {
  let next=0;
  const visit=async()=>{while(next<values.length)await task(values[next++]);};
  await Promise.all(Array.from({length:Math.min(6,values.length)},visit));
}
async function names(dir) {
  // Do not follow a package's directory link, a junction or a manager prefix
  // resolving to another physical path.
  try {
    if(!await plainEntry(dir,true)||path.relative(dir,await fs.realpath(dir))!=='')return [];
    return await fs.readdir(dir,{withFileTypes:true});
  } catch(e) {if(!skipError(e))throw e;return [];}
}
async function small(file,max=65536,known) {
  const st=known??await plainEntry(file);
  if(!st||st.size>max)return;
  let h;
  try {
    h=await fs.open(file,'r');
    const fd=await h.stat();
    if(fd.dev!==st.dev||fd.ino!==st.ino||fd.size>max||fd.nlink!==1)return;
    const dst=Buffer.alloc(fd.size);
    const {bytesRead}=await h.read(dst,0,dst.length,0);
    return bytesRead===fd.size?dst.toString('utf8').replace(/^\uFEFF/,''):undefined;
  } catch(e) {if(!skipError(e))throw e;}
  finally {await h?.close();}
}
async function manifest(file,known) {
  try {return JSON.parse(await small(file,262144,known)??'{}');}
  catch(e){if(!(e instanceof SyntaxError))throw e;}
}
// Page boundaries count only parseable packages. Invalid descriptors cannot
// cause a valid row to be repeated or skipped on the next page.
const manifests=new Map();
const metadata=new Map();
const fileStamp=st=>[st.dev,st.ino,st.size,st.ctimeMs,st.mtimeMs,st.birthtimeMs].join(':');
async function validatedField(file,max,parse,identity=''){
  const st=await plainEntry(file);
  if(!st||st.size>max)return;
  const stamp=fileStamp(st)+'|'+identity;
  const previous=metadata.get(file);
  if(previous?.stamp===stamp)return previous.value;
  if(path.relative(file,await fs.realpath(file))!=='')return;
  const content=await small(file,max,st);
  if(!content)return;
  const value=parse(content);
  if(metadata.size>=1536)metadata.delete(metadata.keys().next().value);
  metadata.set(file,{stamp,value});
  return value;
}
async function optionalProbe(fn){
  try{return await fn();}
  catch(e){if(!skipError(e)&&!['EACCES','EPERM','EBUSY'].includes(e.code))throw e;}
}
async function packageFacts(file,name) {
  const st=await plainEntry(file);
  if(!st || st.size>262144 || st.size<2)return;
  const stamp=fileStamp(st);
  const cached=manifests.get(file);
  if(cached?.stamp===stamp && cached.name===name)return cached;
  const pkg=await manifest(file,st);
  if(pkg?.name!==name||!safeVersion(pkg.version))return;
  if(manifests.size>=2048)manifests.delete(manifests.keys().next().value);
  const bins=typeof pkg.bin==='string'?{[name.split('/').at(-1)]:pkg.bin}:pkg.bin;
  const commands=new Map();
  if(bins&&typeof bins==='object')for(const [cmd,rel] of Object.entries(bins)){
    if(!validName.test(cmd)||typeof rel!=='string'||rel.length>180||commands.size>=128)continue;
    const entry=rel.replace(/^\.\//,'');
    if(entry.split('/').every(part=>validName.test(part)))commands.set(cmd,entry);
  }
  const facts={stamp,name,version:pkg.version,commands,exportOnly:!!pkg.exports&&!pkg.main,
    features:signals(pkg.keywords,pkg.description)};
  manifests.set(file,facts);
  return facts;
}
// npm generates .cmd shims on Windows. Resolve the *original* Node script
// instead, so the caller can pass a literal argv without invoking a shell.
// Use the local lock only to locate candidates. Check package.json and file.
async function npmPrograms(root,store,terms) {
  const dir=path.join(root,store,'node_modules');
  const shims=await names(path.join(dir,'.bin'));
  // Read command metadata only when a CLI was requested. Regular library
  // queries should not pay for opening the package of every installed binary.
  const discover=terms.some(p=>p.language==='program'&&!p.task.disable&&p.task.signals.size>=2);
  const wanted=new Set(shims.filter(e=>e.isFile()&&/\.cmd$/i.test(e.name)).map(e=>e.name.slice(0,-4))
    .filter(n=>validName.test(n)&&(discover||terms.some(q=>score(n,null,q.terms,q.query,'',{})>=0))));
  if(!wanted.size)return [];
  let lock;
  try{lock=JSON.parse(await small(path.join(dir,'.package-lock.json'),2097152)??'{}');}
  catch(e){if(e instanceof SyntaxError)return [];throw e;}
  const candidates=[];
  for(const [key,meta]of Object.entries(lock?.packages??{})){
    if(!key.startsWith('node_modules/')||!meta?.bin)continue;
    const name=key.slice('node_modules/'.length);
    if(!npmName.test(name))continue;
    const commands=typeof meta.bin==='string'?[name.split('/').at(-1)]:Object.keys(meta.bin);
    for(const cmd of commands)if(wanted.has(cmd))candidates.push([name,cmd,commands.length===1]);
  }
  const output=[];
  await eachBounded(candidates,async ([name,cmd,single])=>{
    const base=path.join(dir,name);
    try{
      if(path.relative(base,await fs.realpath(base))!=='')return;
      const pkg=await packageFacts(path.join(base,'package.json'),name);
      const rel=pkg?.commands.get(cmd);
      if(!rel)return;
      const source=path.join(base,rel);
      if(!await plainEntry(source)||path.relative(source,await fs.realpath(source))!=='')return;
      const relative_path=path.relative(root,source).replaceAll('\\','/');
      output.push({name:cmd,version:pkg.version,store,package:name,relative_path,features:discover&&single&&pkg.commands.size===1?pkg.features:undefined});
    }catch(e){if(!skipError(e))throw e;}
  });
  return output;
}
async function listCommands(root,terms,add) {
  const groups=await Promise.all(['node','bun'].map(s=>npmPrograms(root,s,terms)));
  const seen=new Set();
  for(const {name,version,store,package:owner,relative_path,features} of groups.flat()){
    const id=JSON.stringify([name,owner,version]);
    if(seen.has(id))continue;
    seen.add(id);
    add('program',name,version,undefined,{store,package:owner,relative_path,interpreter:'node'},null,features?()=>features:null);
  }
}
const pythonNames=new Set(('False None True and as assert async await break class continue def del elif else except finally for from global '+
 'if import in is lambda nonlocal not or pass raise return try while with yield').split(' '));
const validIdentifier=s=>/^[A-Za-z_]\w{0,96}$/.test(s||'')&&!pythonNames.has(s);
async function python(root,add,wantPrograms,project,selected) {
  const base=project?.python??path.join(root,'python');
  const site=path.join(base,'Lib','site-packages');
  const main=await names(site);
  const layers=new Map([[site,main]]);
  const links=project?[]:main.filter(k=>k.isFile()&&/^[-a-zA-Z0-9._]+\.pth$/.test(k.name)).sort((a,b)=>a.name.localeCompare(b.name));
  const dirs=new Map();
  await eachBounded(links,async e=>{
    // Recheck the file identity on every request. Keep only a validated
    // layer identifier. Never cache listings or interpret import statements.
    const layer=await validatedField(path.join(site,e.name),512,
      value=>/^\.\.\/\.\.\/NativePacks\/([A-Za-z0-9][A-Za-z0-9_-]{0,90})\r?\n?$/.exec(value)?.[1],
      'native-layer');
    if(layer) {
      const directory=path.join(base,'NativePacks',layer);
      dirs.set(e,[directory,await names(directory)]);
    }
  });
  // Respect .pth order even if later directories were faster.
  for(const link of links)if(dirs.has(link))layers.set(...dirs.get(link));
  const seen=new Set();
  for(const [dir,entries] of layers) {
    const present=new Set(entries.filter(e=>e.isDirectory()||e.isFile()).map(e=>e.name));
    for(const entry of entries) {
      if(!entry.isDirectory())continue;
      const m=/^([a-zA-Z0-9_.]+)-([A-Za-z0-9.+!_]+)\.dist-info$/.exec(entry.name);
      if(!m||!validName.test(m[1])||!safeVersion(m[2]))continue;
      const name=key(m[1]);
      if(selected && !selected.names.has(name))continue;
      if(seen.has(name))continue;
      seen.add(name);
      const hint=guide.python[name]?.[2];
      const mod=m[1].replaceAll('.','_');
      const fallback=validIdentifier(mod)&&(present.has(mod)||present.has(mod+'.py'))?mod:undefined;
      const actual=hint||fallback;
      if(hint && !present.has(hint.split('.')[0]) && !present.has(hint+'.py') &&
         !entries.some(e=>e.isFile() && e.name.startsWith(hint+'.') && /\.(so|pyd)$/.test(e.name)))continue;
      const dist=path.join(dir,entry.name);
      add('python',name,m[2],actual?'import '+actual:undefined,{},null,hint?null:async request=>{
        const facts=await validatedField(path.join(dist,'METADATA'),262144,s=>pythonSignals(s,name,m[2]),name+'@'+m[2]);
        if(!facts)return;
        if(!actual){
          const id=await validatedField(path.join(dist,'top_level.txt'),512,s=>s.trim());
          if(!validIdentifier(id)||!(present.has(id)||present.has(id+'.py')))return;
          request.usage='import '+id;
        }
        return facts;
      });
    }
  }
  if(!wantPrograms)return;
  await eachBounded([path.join(base,'Scripts'),...[...layers.keys()].slice(1).map(d=>path.join(d,'bin'))],async dir=>{
    for(const file of await names(dir)){
      if(file.isFile()&&/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,84}\.exe$/i.test(file.name))
        add('program',file.name,undefined,undefined,{relative_path:path.relative(root,path.join(dir,file.name)).replaceAll('\\','/')});
    }
  });
}
async function npm(root,language,add,project,selected) {
  const store=project?root:path.join(root,language);
  const dir=path.join(store,'node_modules');
  const entries=await names(dir);
  if(!entries.length)return;
  // Scope directory enumeration and the top-level manifest are independent.
  // Only directories already validated in this search may be visited.
  const scopes = entries.filter(entry => entry.isDirectory() &&
    (!selected || selected.scopes.has(entry.name.toLowerCase())) &&
    /^@[a-zA-Z0-9_-][a-zA-Z0-9_.-]*$/.test(entry.name));
  const contents = new Map();
  const [info] = await Promise.all([
    manifest(path.join(store, 'package.json')),
    eachBounded(scopes, async scope => {
      contents.set(scope.name, await names(path.join(dir, scope.name)));
    }),
  ]);
  const top=new Set(['dependencies','devDependencies','optionalDependencies'].flatMap(k=>Object.keys(info?.[k]??{})));
  const save=(name)=>{
    if(!npmName.test(name))return;
    if(selected && !selected.names.has(name.toLowerCase()))return;
    const spec=guide.node[name]?.[2]??name;
    const separate=language==='node'&&guide.node[name]?.[3];
    add(language,name,undefined,'await import("'+spec+'")',
      {...(separate?{mode:'isolated'}:{}),...(top.has(name)?{direct:true}:{})},
      path.join(dir,name,'package.json'),top.has(name)&&!guide.node[name]?async()=>{
        const file=path.join(dir,name,'package.json');
        if(path.relative(file,await fs.realpath(file))!=='')return;
        return (await packageFacts(file,name))?.features;
      }:null);
  };
  for (const entry of entries) {
    if (!entry.isDirectory()) continue;
    const children = contents.get(entry.name);
    if (children) {
      for (const sub of children) if (sub.isDirectory()) save(entry.name + '/' + sub.name);
    } else save(entry.name);
  }
}
async function powershell(root,add,project,selected) {
  const ps=project?.powershell??path.join(root,'powershell','Modules');
  await eachBounded(await names(ps),async entry=>{
    if(!entry.isDirectory()||!validName.test(entry.name))return;
    if(selected && !selected.names.has(entry.name.toLowerCase()))return;
    const dir=path.join(ps,entry.name);
    const versions=(await names(dir)).filter(e=>e.isDirectory()&&/^\d{1,10}(?:\.\d{1,10}){1,3}$/.test(e.name))
      .map(e=>e.name).sort((a,b)=>b.localeCompare(a,'en',{numeric:true}));
    for (const v of [...versions,'']) {
      const files=await names(path.join(dir,v));
      if(!files.some(f=>f.isFile()&&['.psd1','.psm1','.dll'].includes(path.extname(f.name).toLowerCase())&&
        path.parse(f.name).name.toLowerCase()===entry.name.toLowerCase())) continue;
      const manifestFile=files.find(f=>f.isFile()&&f.name.toLowerCase()===entry.name.toLowerCase()+'.psd1');
      add('powershell',entry.name,v||undefined,"Import-Module '"+entry.name+"'"+(v?' -RequiredVersion '+v:''),{},null,
        manifestFile&&!guide.powershell[entry.name.toLowerCase()]?
          ()=>validatedField(path.join(dir,v,manifestFile.name),131072,moduleSignals):null);
      break;
    }
  });
}

// Only the built-in index supplies display text. Preserve exact names.
const synonyms=new Map();
for (const set of [
  'электроника рэа', 'электротехника электрика', 'cad кад сапр',
  'таблица таблицу таблиц таблицы таблицах таблицами таблице', 'чертеж чертежи чертежа чертежей',
  'документ документов документа документы документе', 'смета сметы смету', 'ведомость ведомости ведомостей',
  'скан сканы скана сканов скане скану сканах', 'текст текста тексты текстов текстом', 'ocr распознай распознавание распознать распознавания',
  'изображение изображениях изображений изображения изображением картинка картинки картинок фотография фотографии фото',
  'преобразование преобразования преобразовать преобразуй конвертация конвертировать конвертируй превратить перевести',
  'схема схемы схему схем схеме', 'аудио аудиозапись', 'архив архивы архива',
  'русский русском русского русских русскоязычный кириллица', 'формула формулы формул формулами',
  'лист листа листы листов листам', 'страница страниц страницы страницах постранично страницам',
  'заголовок заголовки заголовков', 'презентация презентаций презентации презентацию презентацией',
  'слайд слайда слайды слайдов slides', 'почта письмо письма писем', 'склейка объединение объединить объединять склеить объединяй',
  'строка строку строки строк строками строке', 'похожий похожие похожих нечеткое нечеткий примерно',
  'сравнение сравнить сравни сравнивать различия разница отличия отличий', 'проверка проверить проверь валидация',
  'токен токенов токены', 'сборка сборку сборки сборок', 'модель модели моделью', 'платы плата плату',
  'электрическая электрические электрическую электрических электрической', 'рисование нарисовать начертить нарисуй построить',
  'граф графа графов графе графы графами', 'график графики графика графиков', 'матрица матрицы матриц матрицами',
  'математика математический математические', 'расчет расчета расчетов расчетами расчеты',
  'единица единицы единиц', 'измерение измерения измерений', 'время времени', 'кодировка кодировки кодировок кодировке кодировку',
  'число числа чисел', 'точный точные точную точная точной точность', 'цена цены цен стоимости стоимость', 'сумма сумму суммирование',
  'поток потоковый потоково потока потоковое поточно', 'моделирование симуляция', 'журнал журналы журналов логи лога лог',
  'файл файла файлы файлов файле', 'индекс индексация индексировать', 'подсчет посчитать посчитай посчитайте',
  'qr qrcode', 'кратчайший кратчайшие', 'данные данных данными', 'объем объема объемы',
  'текст тексту текстовому', 'геометрия геометрию геометрии', 'чертеж чертеже чертежу',
  'размер размеры размеров размера', 'проверка проверки проверку проверять', 'формат формате форматы формата форматов',
  'дата даты дат датами дату', 'тест тесты тестирование тестов', 'тип типа типы типов', 'название имени имена имя названию',
  'язык языках', 'свойства свойство свойствам', 'анализ анализа анализу', 'таблица таблице табличные',
  'единица единицах', 'напряжение напряжения', 'ток тока токов', 'инструмент инструменты', 'документ документам документах',
  'большие большой больших огромных', 'путь пути', 'свойства свойств', 'самостоятельно локально офлайн offline'
]) {
  const [canonical,...forms]=set.replaceAll('ё','е').split(' ');
  for(const v of forms)if(!synonyms.has(v))synonyms.set(v,canonical);
}
const ignore=new Set(('и или для по из в у со с на к без от до а мне два две двух как язык языке '+
  'a of to for the in from with please можно нужно надо помоги подскажи покажи выбрать подбери подобрать найти найди библиотека библиотеку средство утилита пакет инструмент модуль '+
  'получить достать вынуть извлечь извлечения извлечение вытащить вытащи извлеки прочти прочитать прочитай чтение читать открыть открой считать просмотри посмотреть парсить распарсить разобрать разбери разбор парсинг '+
  'сформировать создать сделай сделать записать сохрани сохранить создай выгрузить выгрузи обработать проанализировать анализировать обработка запустить запусти '+
  'посчитать посчитай посчитайте рассчитать рассчитай работы работать определить определи файл файлы книга книгу книги книг программу набор файла').split(/\s+/));
const dialect=new Map(Object.entries({python:'python',py:'python',node:'node','node.js':'node',nodejs:'node',bun:'bun',powershell:'powershell',pwsh:'powershell'}));
// A format is not a capability. In particular, an XLSX reader does not
// satisfy an explicit request for a writer. Never infer support for a new
// third-party package from its metadata or from the name of an npm package.
const readers=new Set(('read-excel-file python-calamine pyxlsb xlrd unpdf pymupdf4llm pdfplumber '+
  'native-documents csv-parse jsqr zxing-cpp yauzl mammoth dbfread exifr exifread').split(' '));
const writers=new Set('write-excel-file xlsxwriter reportlab csv-stringify qrcode segno svgwrite xmlbuilder2'.split(' '));
const editors=new Set(('openpyxl importexcel python-docx python-pptx pypdf pymupdf pikepdf pdf-lib '+
  'd3-dsv papaparse pngjs jpeg-js ezdxf py7zr fflate tar-stream pyshp').split(' '));
const readIntent=new Set('чтение читать прочитать прочитай открыть извлечь извлечение извлечения разобрать считать распарсить разбор read'.split(' '));
const writeIntent=new Set('записать запись запиши создать создание создай сформировать сохранить сохрани write'.split(' '));
const htmlWriter=new Set(['marked','markdown-it','markdown-it-py']);
const mdWriter=new Set(['markdownify','turndown','turndown-plugin-gfm','native-documents','markitdown']);
function operation(words,label) {
  const flow=/\b(html?|markdown|md)\s*(?:->|→|\s+(в|из|to|from)\s+)\s*(html?|markdown|md)\b/u.exec(label);
  if(flow){
    const output=flow[2]==='из'||flow[2]==='from'?flow[1]:flow[3];
    return output.startsWith('htm')?'html':'markdown';
  }
  const read=words.some(t=>readIntent.has(t));
  const write=words.some(t=>writeIntent.has(t));
  return read===write?null:read?'read':'write';
}
function capability(name,hint,action,rank) {
  if(!action||!hint||rank<0||rank===10000)return rank;
  const id=key(name);
  if(action==='html'||action==='markdown'){
    if(htmlWriter.has(id))return action==='html'?rank+96:-1;
    if(mdWriter.has(id))return action==='markdown'?rank+96:-1;
    return rank;
  }
  if(editors.has(id))return rank+72;
  if(readers.has(id))return action==='read'?rank+96:-1;
  if(writers.has(id))return action==='write'?rank+96:-1;
  return rank;
}
function makeQuery(label,language) {
  const query=label.toLowerCase().replaceAll('ё','е');
  const leading=/^(python|py|node\.?js|node|bun|powershell|pwsh)\s+(.+)$/.exec(query);
  const trailing=/^(.+?)\s+(?:(?:в|на|через|in|using)\s+)?(python|node\.?js|node|bun|powershell|pwsh)$/.exec(query);
  const hint=dialect.get(leading?.[1]??trailing?.[2]);
  const chosen=language??hint;
  const plain=hint===chosen?(leading?.[2]??trailing?.[1]??query):query;
  const tokens0=words(plain.replace(/\bqr[- ]код/gu,'qr'));
  check(!query||tokens0.length,'Уточните название пакета или задачу для поиска.');
  const action=operation(tokens0,plain);
  const kept=tokens0.filter(t=>!ignore.has(t)&&(!action||!(action==='write'?writeIntent:readIntent).has(t)));
  const convert=action==='html'||action==='markdown';
  const terms=[...new Set((kept.length?kept:tokens0).map(x=>convert&&x==='md'?'markdown':convert&&x==='htm'?'html':synonyms.get(x)??x))];
  const task=taskPlan(label,chosen);
  return {label,language:task.lang,query:plain,terms,action,task};
}
function tokens(s){return words(s).map(x=>synonyms.get(x)??x);}
const hintTerms=new WeakMap();
// Cache only pure tokenization. The store, versions, files and query results
// stay live. A newly installed or removed tool is visible on the next call.
const focusMemo=new Map();
function focusTerms(name,alias){
  const index=name+' '+alias;
  let value=focusMemo.get(index);
  if(!value){
    if(focusMemo.size>=2048)focusMemo.delete(focusMemo.keys().next().value);
    value=tokens(index);
    focusMemo.set(index,value);
  }
  return value;
}
function guideTerms(hint) {
  if(!Array.isArray(hint))return [[],[]];
  if(!hintTerms.has(hint))hintTerms.set(hint,[tokens(hint[0]),tokens(hint[1])]);
  return hintTerms.get(hint);
}
const isPartial=t=>t.length>=4 && t!=='step';
function score(name,hint,terms,query,usage,extra) {
  const n=name.toLowerCase();
  const alias=hint?.[2]?.toLowerCase()??'';
  if(query&&(n===query||key(n)===key(query)||alias===query))return 10000;
  const focus=focusTerms(n,alias);
  const [a,b]=guideTerms(hint);
  let points=(hint?30:0)+(extra.direct?2:0)+(n==='native-documents'?15:0);
  // Prefer a drawing for the bare engineering term. Named formats and exact
  // package names keep their own meaning, e.g. "JSON схема" or "ajv".
  if(terms.length===1 && terms[0]==='схема'&&b.includes('электротехника'))points+=22;
  if(terms.length===1 && terms[0]==='смета' && a.includes('xlsx'))points+=editors.has(key(n))?45:18;
  if(terms.length===1 && terms[0]==='электротехника' && a.includes('схема'))points+=30;
  // In a general format-inspection request, prefer a reader for a concrete
  // executable format ahead of generic bit manipulation and OS logs.
  if(terms.length===1 && terms[0]==='rea' && ['pe','elf','macho'].some(t=>a.includes(t)))points+=4;
  for(const term of terms) {
    if(focus.includes(term))points+=110;
    else if(isPartial(term)&&focus.some(t=>t.startsWith(term)))points+=65;
    else if(a.includes(term))points+=60;
    else if(b.includes(term))points+=50;
    else if(isPartial(term)&&[...a,...b].some(t=>t.startsWith(term)))points+=25;
    else if(isPartial(term)&&n.includes(term))points+=16;
    else if(isPartial(term)&&usage?.toLowerCase().includes(term))points+=6;
    else return -1;
  }
  return points;
}

const order=(a,b)=>b.rank-a.rank||a.item.name.localeCompare(b.item.name,'en')||
    Number(!!a.item.mode)-Number(!!b.item.mode)||b.item.language.localeCompare(a.item.language,'en')||
    (a.item.relative_path??'').localeCompare(b.item.relative_path??'','en');
function page(plan,offset,limit){
  let list=plan.rows.filter(r=>!r.probe||r.probe.valid);
  if(plan.approximate) {
    const similar=list.filter(r=>r.near);
    const unique=new Set(similar.map(r=>r.item.name.toLowerCase())).size===1;
    if(unique&&!list.some(r=>!r.near&&r.rank>=1000))
      list=similar.map(r=>({...r,item:{...r.item,signal:'spelling'}}));
    else list=list.filter(r=>!r.near);
  }
  const language=plan.language;
  list.sort(order);
  if(!language){
    // For tasks show distinct options before repeating the same library in
    // another runtime. An exact lookup keeps all its runtimes together.
    const seen=new Set();
    for(const row of list) {
      const group=['node','bun'].includes(row.item.language)?row.item.name:null;
      if(!group||row.rank===10000)continue;
      if(seen.has(group))row.rank-=2000;
      seen.add(group);
    }
    list.sort(order);
  }
  const items=list.slice(offset,offset+limit).map(row=>row.item);
  const total=list.length;
  const next_offset=offset+items.length<total?offset+items.length:null;
  return {total,offset,next_offset,items};
}


// Prepared from the plugin's own distribution manifests. These are suggestions
// for missing capabilities, never search hits, execution grants or registry data.
let pins;
async function lockedPackages(){
  const base=new URL('../../packages/native/analysis/',import.meta.url);
  const load=async f=>fs.readFile(new URL(f,base));
  const [meta,manifest,tree]=await Promise.all([load('analysis.lock.json'),load('package.json.lock'),load('package-lock.json.lock')]);
  const {createHash}=await import('node:crypto');
  const hash=x=>createHash('sha256').update(x).digest('hex');
  const lock=JSON.parse(meta);
  const result=new Map();
  function put(group,name,version,integrity){
    if(!safeVersion(version)||!(group==='node'?npmName:validName).test(name))return;
    const k=name.toLowerCase();
    if(!Object.hasOwn(guide[group],k))return;
    const id=group+'/'+k;
    if(!result.has(id))result.set(id,{name,version,integrity});
  }
  for(const [key,r]of Object.entries(lock.python??{})){
    if(/^[a-f0-9]{64}$/u.test(r.sha256)&&r.filename?.endsWith('.whl'))put('python',key,r.version,'sha256:'+r.sha256);
  }
  for(const [name,r]of Object.entries(lock.powershell??{})){
    if(name===r.name&&/^[a-f0-9]{64}$/u.test(r.sha256)&&r.filename?.endsWith('.nupkg'))put('powershell',name,r.version,'sha256:'+r.sha256);
  }
  if(hash(manifest)===lock.npm?.sha256?.['package.json']&&hash(tree)===lock.npm?.sha256?.['package-lock.json']){
    const deps=JSON.parse(tree).packages;
    for(const [name,version]of Object.entries(JSON.parse(manifest).dependencies??{})){
      const pin=deps['node_modules/'+name];
      if(pin?.version===version&&/^sha512-[a-z0-9+/]{86}==$/iu.test(pin.integrity))put('node',name,version,pin.integrity);
    }
  }
  return result;
}
const noInstall=/(?:не (?:став(?:ь|ить)|устанавлива|установи|добавля|меняй|изменяй|разрешен\p{L}* установ|нужн\p{L}* установ)|запрещен\p{L}* установ|установ\p{L}* запрещен|установ\p{L}* не (?:нуж|разреш)|не (?:надо|нужно) (?:ставить|устанавливать)|без (?:новых |дополнительных )?(?:установ|доустанов|загруз|изменен|подключен)|только (?:уже )?(?:имеющ|доступн|установлен)|\b(?:do not install|never install|no installation|no downloads|don't install|no installs?|without installing|installed only|no new packages|read.only)\b)/iu;
async function available(plan){
  const t=plan.task;
  if(t.unsupported||t.disable||noInstall.test(t.q)||t.lang==='program'||!t.q.trim())return;
  if(/(?:https?:|file:|[\\]|(?:^|\s)\.\.?\/|(?:^|\s)\/[^/])/iu.test(t.q))return;
  const ranks=new Map();
  const consider=(group,k,points)=>{
    if(t.lang&&group!==(t.lang==='bun'?'node':t.lang))return;
    if(!Object.hasOwn(guide[group],k)||t.exclude.has(k))return;
    const alias=guide[group][k]?.[2];
    if(alias&&t.exclude.has(alias.toLowerCase()))return;
    const id=group+'/'+k;
    ranks.set(id,Math.max(ranks.get(id)||0,points));
  };
  const groups=['python','node','powershell'];
  // Exact names always outrank topic matches. Never derive a package name
  // from a guessed filename, a metadata token, a URL or a partial package.
  const exact=plan.query.toLowerCase();
  for(const group of groups){
    consider(group,exact,5000);
    for(const [k,score] of t.scope)consider(group,k,score);
    if(!t.multi&&!t.scope.size&&t.essential){
      for(const [k,score] of taskPlan('формат '+t.q,t.lang).scope)consider(group,k,score);
    }
    if(t.multi && !t.scope.size && (t.discovery||/верси|\bversion\b/u.test(t.q)))
      for(const k of t.queryWords)if(k.length>2&&!['node','python','bun'].includes(k))consider(group,k,2900);
  }
  if(!ranks.size)return;
  const entries=[...ranks].sort((a,b)=>b[1]-a[1]);
  if(entries.length>1&&entries[0][1]===entries[1][1])return;
  let known;
  try{
    pins??=lockedPackages();
    known=await pins;
  }catch{pins=undefined;return;}
  const [id]=entries[0];
  const item=known.get(id);
  if(!item)return;
  const group=id.slice(0,id.indexOf('/'));
  const language=t.lang??group;
  return {kind:'install',state:'not_found',language,...item,
    skill:'$native-install',source:'distribution-lock',
    next:{catalog:{query:item.name,language,manager:true}},
    ...(language==='bun'&&t.ts?{source_type:'typescript'}:{})};
}
function offerText(x,manager){
  if(!x.next&&manager)return 'В каталоге нет '+x.name+' '+x.version+'. Менеджер проверен.\n'+
    'Если установка разрешена и архив проверен, следующий вызов Native — запуск файла. Повторный поиск не нужен.\n'+
    'script_path = '+manager+'\nmode = isolated\nargs = ["add","'+x.language+'","путь проверенного архива"]\n'+
    'Добавьте title и подставьте путь архива в args[2]. Опустите language, code, op и catalog. Менеджер работает в Node.js. Затем проверьте импорт '+x.name+' и результат.'+
    (x.verify?' Версия после установки — из catalog. '+(x.verify.advice||''):'');
  return 'В каталоге совпадений нет. В поставке указана версия '+x.name+' '+x.version+' · '+x.language+
    '. Если установка разрешена, проверьте менеджер. В следующем вызове передайте title и поле catalog (query="'+x.name+'", language="'+x.language+'", manager=true) без op и code.';
}

function linesForPage({items,total,next_offset,offset,proposal},manager) {
  if(proposal&&!total)return [offerText(proposal,manager)];
  const lines=items.map(x=>'• '+x.name+(x.version?' '+x.version:'')+' · '+x.language+
    (x.mode?' · mode='+x.mode:'')+(x.purpose?' — '+x.purpose:'')+
    (x.usage||x.relative_path?'\n  '+(x.usage||x.relative_path):'')+(x.signal?'\n  По описанию пакета. Проверьте назначение и версию.':''));
  const summary=(total&&items.length?'Установлено · '+(offset+1)+'–'+(offset+items.length)+' из '+total:
    total?'Конец списка. Установлено по запросу · '+total:'В общем каталоге Native совпадений нет.');
  return [summary,...lines,...(next_offset===null?[]:['Дальше · catalog.offset='+next_offset])];
}

export async function searchPackages(root,args) {
  return search(root,options(args));
}
// A batch holds no cache beyond this call. Every plan keeps its own runtime,
// exclusions and ranking. Read matching directories once per wave.
function shortlist(plan,language) {
  const task=plan.task;
  if(language||task.lang||task.discovery||!task.scope.size||task.exclude.size)return;
  const [best,second]=[...task.scope].sort((a,b)=>b[1]-a[1]);
  const families=['python','powershell','node'].filter(k=>Object.hasOwn(guide[k],best[0]));
  // Node and Bun have separate available packages. Only try the Node
  // preference when the guide does not require an isolated Node runner.
  // Absence, a different winner or a missing entry falls through to all hosts.
  const family=families.length===1?families[0]:undefined;
  const explicit=[...task.queryWords].some(w=>w!==best[0]&&!task.scope.has(w)&&
    ['node','powershell','python'].some(k=>Object.hasOwn(guide[k],w)));
  if(!explicit&&family&&(family!=='node'||!guide.node[best[0]]?.[3])&&best[1]>(second?.[1]??0)+25)
    return {family,name:best[0]};
}
function usable(task,data) {
  const item=data.items[0];
  if(!item&&data.proposal)return data.proposal;
  if(!item||!(item.usage||item.relative_path))return;
  // Python distributions normalise runs of dots, dashes and underscores.
  // score() recognises the alias. Preserve the same exact match in help.
  if(item.language==='python'&&[...task.queryWords].some(s=>key(s)===key(item.name)))return item;
  if(item.signal||task.scope.has(item.name.toLowerCase())||task.queryWords.has(item.name.toLowerCase())||
     task.q===item.name.toLowerCase()||task.multi&&task.metadataTerms.size>0&&item.purpose)return item;
}
// Only narrow the first choice in help, never pages of the catalog. The upper bound for an ordinary
// token match comes from score and capability above. Metadata scores at most
// 740. Whitespace rules out an exact identifier (10000); scope and every
// explicit token remain eligible. Unknown or ambiguous cases fall back.
function guaranteed(plan, name) {
  if(plan.language&&name===plan.query)return true;
  const terms=plan.terms.length;
  const ceiling=32+110*terms+96+(terms===1?45:0);
  const priority=plan.task.scope.get(name);
  return priority>=1000 && priority>ceiling;
}
function candidates(plan) {
  const {language,task,query}=plan;
  // Match the literal name first, using a fresh directory listing. Keep
  // the regular search for an absent or unusable module, aliases and typos.
  if(language&&language!=='program'&&!task.disable&&
     Object.hasOwn(guide[language==='bun'?'node':language]??{},query)&&
     (validName.test(query)||npmName.test(query)))return new Set([query]);
  if (!language || language==='program' || !/\s/u.test(query) ||
      !task.multi || task.disable || task.unsupported || task.exclude.size || !task.scope.size) return;
  const table=guide[language==='bun'?'node':language];
  if (!table || ![...task.scope].some(([name])=>guaranteed(plan,name) && Object.hasOwn(table,name))) return;
  const names=new Set([...task.scope.keys(),...task.queryWords]);
  if (language==='python') for (const name of [...names]) names.add(key(name));
  return names;
}

// A strict dependency request cannot select another name. Restrict directory
// traversal in that case only. A single open-ended row restores the full scan.
function namedModules(plans,languages) {
  const names=new Set();
  for(const plan of plans){
    if(plan.language&&!languages.includes(plan.language))continue;
    const t=plan.task;
    if(!t.named||!['playwright','puppeteer','acorn'].includes(t.named)||t.exclude.has(t.named))return;
    names.add(t.named);
  }
  if(names.size)return {names,scopes:new Set()};
}
function filterFamily(plans, narrowed, language) {
  if (!narrowed) return;
  const names=new Set();
  for (const [i,plan] of plans.entries()) {
    if (plan.language && plan.language!==language) continue;
    // The same inventory supplies every query in the wave, including any
    // less specific query. An unfiltered consumer needs the full family.
    if (!narrowed[i]) return;
    for (const name of narrowed[i]) names.add(name);
  }
  const scopes=new Set([...names].filter(n=>n.startsWith('@')).map(n=>n.split('/')[0]));
  return {names,scopes};
}
export async function lookupTasks(root,requests) {
  check(Array.isArray(requests)&&requests.length>=1&&requests.length<=12,'Для поиска нужно от 1 до 12 задач.');
  const make=(query,language)=>options({catalog:{query,language,limit:1}},256).plans[0];
  const full=requests.map(({query,language})=>make(query,language));
  guide??=JSON.parse(await fs.readFile(new URL('./native-package-index.json',import.meta.url),'utf8'));
  const cuts=full.map((plan,i)=>shortlist(plan,requests[i].language));
  const initial=full.map((plan,i)=>cuts[i]?make(requests[i].query,cuts[i].family):plan);
  const pages=async (plans,narrowed)=>(await search(root,{plans,narrowed,limit:1,offset:0,many:true})).data.results;
  const narrowed=initial.map(candidates);
  const rows=await pages(initial,narrowed);
  // A missing, incompatible or ambiguous package cannot win a short list.
  const retry=[];
  for(const [i,cut]of cuts.entries()){
    const winner=rows[i].items[0];
    const name=winner?.name.toLowerCase();
    const family=initial[i].language;
    const table=family && guide[family==='bun'?'node':family];
    const uncertain=narrowed[i] && (!winner?.usage || !Object.hasOwn(table,name) ||
      !guaranteed(initial[i],name));
    if(uncertain || (cut && (!winner?.usage || name!==cut.name)))retry.push(i);
  }
  if(retry.length){
    const fallback=await pages(retry.map(i=>full[i]));
    retry.forEach((i,n)=>{rows[i]=fallback[n]});
  }
  return rows.map((row,i)=>usable(full[i].task,row));
}
export async function lookupTask(root,query,language) {
  const [item]=await lookupTasks(root,[{query,language}]);
  return item;
}
// Called only inside the restricted probe process between independent requests.
export function clearProjectMetadata(){
  manifests.clear();
  metadata.clear();
  focusMemo.clear();
}
export async function projectMatches(root,project,requests) {
  const plans=requests.map(({query,language})=>makeQuery(query,packageRuntime(language)));
  if(!plans.length)return [];
  const {data}=await search(root,{plans,limit:1,offset:0,many:true,project});
  return data.results.map((row,i)=>{
    const task=plans[i].task;
    const item=usable(task,row);
    if(!item)return null;
    return task.ts&&item.language==='bun'?{...item,source_type:'typescript'}:item;
  });
}
async function search(root,{plans,narrowed,limit,offset,many,wantManager,project}) {
  check(root&&path.isAbsolute(root),'Общее хранилище Native не подготовлено. Сначала проверьте установку среды.');
  guide??=JSON.parse(await fs.readFile(new URL('./native-package-index.json',import.meta.url),'utf8'));
  const pending=[],signalsToRead=[];
  for(const plan of plans) {
    plan.rows=[];
    // Manager/install and executable lookups are always exact.
    plan.approximate=!wantManager&&possibleTypo(plan.query,plan.task);
  }
  function add(runtime,name,version,usage,extra={},source,loadSignals) {
    const category=runtime==='bun'?'node':runtime;
    const hint=guide[category]?.[category==='python'?key(name):name.toLowerCase()];
    let item,probe;
    for(const p of plans) {
      if(p.language&&runtime!==p.language)continue;
      const strict=score(name,hint,p.terms,p.query,usage,extra);
      const rank=capability(name,hint,p.action,taskScore(p.task,name,usage,hint,strict));
      const near=p.approximate&&runtime!=='program'&&usage&&
        (hint||extra.direct)&&closeName(p.approximate,name.toLowerCase());
      if(rank<0&&!near)continue;
      if(!item) {
        item={language:runtime,name,...(version&&{version}),...(usage&&{usage}),...(hint?.[0]&&{purpose:hint[0]}),...extra};
        if(source){
          probe={source,item,valid:false};
          pending.push(probe);
        }
      }
      p.rows.push({rank,probe,item,near});
    }
    if(loadSignals&&!hint){
      signalsToRead.push({runtime,name,item,loadSignals,source,base:{language:runtime,name,...(version&&{version}),...(usage&&{usage}),...extra}});
    }
  }
  const need=language=>plans.some(p=>!p.language||p.language===language);
  const todo=[];
  const wantPrograms=!project&&need('program');
  const selected=language=>filterFamily(plans,narrowed,language)??
    (language==='node'||language==='bun'?namedModules(plans,[language]):undefined);
  if((!project||project.python)&&(need('python')||wantPrograms))todo.push(python(root,add,wantPrograms,project,selected('python')));
  if(wantPrograms)todo.push(listCommands(root,plans.filter(p=>!p.language||p.language==='program'),add));
  if(project?.node&&(need('node')||need('bun'))){
    // A project shares node_modules between JS and TS. Read the manifest once.
    const both=(_,name,version,usage,extra,...rest)=>{
      if(need('node'))add('node',name,version,usage,extra,...rest);
      if(need('bun')){
        const {mode,...direct}=extra;
        add('bun',name,version,usage,direct,...rest);
      }
    };
    todo.push(npm(root,'node',both,project,namedModules(plans,['node','bun'])));
  }else if(!project){
    const common=sharedModules(root);
    const languages=['node','bun'].filter(need);
    if(!common || !languages.length){
      for(const lang of languages)todo.push(npm(root,lang,add,null,selected(lang)));
    }else{
      // Enumerate the common graph once. Keep a private overlay ahead of the
      // baseline even when both provide the same name at different versions.
      todo.push((async()=>{
        const local=new Map(languages.map(lang=>[lang,new Set()]));
        await Promise.all(languages.map(lang=>npm(root,lang,(type,name,...rest)=>{
          local.get(lang).add(name.toLowerCase());
          add(type,name,...rest);
        },null,selected(lang))));
        const filters=languages.map(selected);
        const narrow=filters.every(Boolean)?{
          names:new Set(filters.flatMap(f=>[...f.names])),
          scopes:new Set(filters.flatMap(f=>[...f.scopes]))
        }:null;
        await npm(path.dirname(common),'node',(_,name,version,usage,flags,...rest)=>{
          for(const lang of languages){
            if(local.get(lang).has(name.toLowerCase()))continue;
            const properties={...flags,shared:true};
            if(lang==='bun')delete properties.mode;
            add(lang,name,version,usage,properties,...rest);
          }
        },true,narrow);
      })());
    }
  }
  if(need('powershell')&&(!project||project.powershell))todo.push(powershell(root,add,project,selected('powershell')));
  await Promise.all(todo);
  const missing=plans.filter(p=>p.query&&p.task.signals.size&&!p.task.disable&&
    !p.rows.some(r=>r.rank>=1000||r.rank>=30&&!p.task.multi&&r.item.purpose));
  await eachBounded(signalsToRead.filter(v=>missing.length||v.item&&!v.item.usage&&!v.item.relative_path),async row=>{
    const interested=missing.filter(p=>(!p.language||p.language===row.runtime)&&
      !p.task.exclude.has(row.name.toLowerCase())&&(!row.item||!p.rows.some(r=>r.item===row.item)));
    if(!interested.length&&(!row.item||row.item.usage||row.item.relative_path))return;
    const features=await optionalProbe(()=>row.loadSignals(row.base));
    if(!features||!(row.base.usage||row.base.relative_path))return;
    if(row.base.usage&&row.item&&!row.item.usage)row.item.usage=row.base.usage;
    let candidate,probe;
    for(const p of interested){
      if(row.base.usage&&p.task.exclude.has(row.base.usage.replace(/^import /,'').toLowerCase()))continue;
      const rank=measureSignals(p.task,features);
      if(rank<0)continue;
      if(!candidate){
        candidate={...row.base,signal:'metadata'};
        if(row.source){
          probe={source:row.source,item:candidate,valid:false};
          pending.push(probe);
        }
      }
      p.rows.push({rank,item:candidate,probe});
    }
  });
  await eachBounded(pending,async row=>{
    const facts=await packageFacts(row.source,row.item.name);
    if(!facts)return;
    row.valid=true;
    row.item.version=facts.version;
    // Bun 1.4 did not honor exports-only NODE_PATH entries outside the
    // package tree. Resolve the installed copy, without auto-install.
    if(!project && row.item.language==='bun' && facts.exportOnly) {
      const spec=guide.node[row.item.name]?.[2]??row.item.name;
      const origin=sharedModules(root)?'process.env.NODE_PATH.split(";")['+(row.item.shared?1:0)+']':'process.env.NODE_PATH';
      row.item.usage='await import(Bun.resolveSync("'+spec+'",'+origin+'))';
    }
  });
  const data=many?{results:plans.map(plan=>({query:plan.label,...page(plan,offset,limit)}))}:page(plans[0],offset,limit);
  if(!project&&!offset){
    const pages=many?data.results:[data];
    for(let i=0;i<pages.length;i++){
      if(pages[i].total)continue;
      if(narrowed?.[i])continue; // Wait for a full search before offering an install.
      const offer=await available(plans[i]);
      if(offer){
        if(wantManager){
          delete offer.next;
          const advice=environmentAdvice({...offer,kind:'library'});
          offer.verify={catalog:{language:offer.language,query:offer.name},...(advice&&{advice})};
        }
        pages[i].proposal=offer;
      }
    }
  }
  if(wantManager) {
    const manager=path.join(root,'packages.mjs');
    const st=await plainEntry(manager);
    check(st&&st.size<=131072&&path.relative(manager,await fs.realpath(manager))==='',
      'Менеджер пакетов в профиле не подготовлен или путь перенаправлен. Проверьте установку Native.');
    const [current,original]=await Promise.all([fs.readFile(manager),
      fs.readFile(new URL('../../packages/native/packages.mjs',import.meta.url))]);
    check(current.equals(original),'Менеджер пакетов отличается от файла в поставке Native. Проверьте установку.');
    data.manager=manager;
  }
  const lines=many?data.results.flatMap((entry,index)=>[
    (index+1)+'. '+entry.query, ...linesForPage(entry,data.manager),''
  ]):linesForPage(data,data.manager);
  if(data.manager&&!(many?data.results:[data]).some(p=>p.proposal))lines.push('Установщик · '+data.manager);
  return {data,text:lines.join('\n').trim()};
}

export async function catalogReply(packages,args,authorize) {
  let title=(typeof args.title==='string'&&args.title.trim().slice(0,80).toWellFormed())||'Подобрать установленные инструменты';
  const _meta={'native-execution/title':title};
  try {
    authorize();
    const {data,text}=await searchPackages(packages?.root,args);
    const raw=args.output_format==='raw';
    // Each match remains in structuredContent. Keep the short aggregate for
    // clients that render text as well as structured data. Report shows all.
    const brief=raw&&data.results?
      data.results.map((r,i)=>(i+1)+'. '+r.query+' · '+r.items.length+' из '+r.total).join('\n'):text;
    return {content:[{type:'text',text:brief}],_meta,...(raw&&{structuredContent:data})};
  }catch(e) {
    const message=e instanceof CatalogError?e.message:'Не удалось прочитать каталог в этом профиле. Проверьте права и подключение Native.';
    return {isError:true,_meta,content:[{type:'text',text:message}]};
  }
}

import {blocked,excludedTools,requestedTools} from './native-search-language.mjs';

// The object of an inspection is data. Identifying the language of that
// object is independent from choosing the runtime that can parse it.
const formats = new Map();
for (const [name, extensions] of Object.entries({
  powershell:'ps1 psm1 psd1', python:'py pyw pyi', javascript:'js cjs mjs jsx',
  typescript:'ts cts mts tsx', sql:'sql', c:'c', cpp:'cc cpp cxx hpp hxx',
  csharp:'cs csx', rust:'rs', r:'r', julia:'jl', lua:'lua', wasm:'wat',
  m:'m', json:'json', jsonc:'jsonc', yaml:'yaml yml', toml:'toml',
  xml:'xml', html:'html htm', css:'css', csv:'csv', shell:'sh bash',
  markdown:'md markdown', java:'java', go:'go', ruby:'rb', php:'php'
})) for (const ext of extensions.split(' ')) formats.set(ext,name);

const suffix = /(?:[\p{L}\p{N}_-]+\.)*[\p{L}\p{N}_-]*\.([a-z][a-z0-9]*)(?![\p{L}\p{N}_/\\-]|\.[\p{L}\p{N}_-]|[?#]\S)/gu;
const names = [
  ['powershell',/\b(?:powershell|pwsh|psscriptanalyzer)\b/u],
  ['python',/\bpython(?:3(?:\.\d+)?)?\b|питон/u],
  ['typescript',/\b(?:typescript|tsx|ts)\b/u], ['javascript',/\b(?:javascript|node(?:\.js)?|jsx|js)\b/u],
  ['sql',/\bsql\b/u],['cpp',/\bc\+\+|\bcpp\b/u],['csharp',/\bc#|\bcsharp\b/u],
  ['c',/\bc\b(?![+#:])/u], ['rust',/\brust\b/u],['r',/\br\b/u],['julia',/\bjulia\b/u],
  ['lua',/\blua\b/u],['wasm',/\b(?:wat|wasm|webassembly)\b/u],
  ['matlab',/\bmatlab\b/u],['octave',/\boctave\b/u],
  ...['jsonc','json','yaml','toml','xml','html','css','csv','java','go','ruby','php','markdown'].map(x=>[x,new RegExp('\\b'+x+'\\b','u')]),
  ['shell',/\b(?:bash|shell)\b/u]
];
const syntax = /синтакс|\b(?:syntax|syntactic\w*|well[- ]formed\w*|ast)\b|дерев\p{L}* разбора/u;
const lint = /статическ\p{L}*\s+(?:анализ|проверк|разбор)|(?:^|\s)статически(?=$|[.,:;!?\s])|линт|\blint(?:ing|er)?\b|\bstatic(?:ally)?\s+(?:analy[sz]|check|inspect|pars)|\b(?:check|inspect|analy[sz]e)\s+statically\b/u;
const compileCheck = /компилируется|компилируются|\b(?:compiles|parses|will compile|can be compiled)\b/u;
const errors = /(?:провер|проверь|най[тд]|поищ|ищи)\p{L}*.*(?:на (?:наличие )?ошиб|ошибк\p{L}* (?:в |кода|скрипта))|\b(?:check|look|scan|inspect)\b.*\bfor errors\b/u;
const read = /(?:^|[\s,])(?:прочит|прочт|чита|показ|покаж|посмотр|выведи (?:текст|исход|содержим)|просмотр|открой|read\b|show\b|display\b|inspect\b|print (?:source|contents))/u;
const noRun = /(?:не|без)\s+(?:(?:его|ее|самого|их)\s+)?(?:запус|выполн|испол|компил)|как текст|\b(?:as text|without (?:running|executing|compiling)|(?:never|not|don't) (?:run|execute|compile))\b/u;
const plainRequest = /(?:только|лишь|просто)\s+(?:прочит|покаж|вывед|прочт)|\b(?:only|just) (?:show|read|display)\b|как (?:обычн\p{L}* )?текст|\bas (?:plain )?text\b/u;
const nonCode = new Set(['csv','json','jsonc','toml','yaml','html','css','xml','markdown']);
const clarify = input=>({route:{route:'clarify',input},operations:{}});
const textOnly = hint=>({field:{name:'code',sourceText:true,hint},operations:{}});
const readText = 'Прочитайте исходник как текст без импорта и исполнения. Оставьте script_path пустым.';

const formatting = /(?:^|\s)(?:отформатир|форматировать|форматируй|выровняй отступы|format\b|pretty[- ]?print\b)/u;
const imports = /(?:разбер|най[тд]|определ|какие|перечисл|прове|покаж|проанализ|извлек|\b(?:list|find|extract|inspect|check|which))\p{L}*.*(?:импорт[а-я]*|\bimports\b)/u;
const types = /(?:ошибк\p{L}* (?:типов|typescript)|провер\p{L}* (?:типы|типов)|\btype[- ]?check|\bcheck(?:ing)? (?:the )?types\b|\btype errors?\b)/u;
const unused = /неиспользуем\p{L}* импорт|лишн\p{L}* импорт|\bunused imports?\b/u;
const unusedLocal = /неиспользуем\p{L}* (?:локальн\p{L}* )?переменн|\bunused (?:local )?variables?\b/u;
const detectDialect = /(?:определ|распозна|выясни|узна|како\p{L}*|\b(?:detect|identify|guess|infer|which|what)\b).{0,78}(?:диалект|\bdialect\b)/u;
const splitSql = /(?:разби[тй]|раздел|разбер|разобра|разлож|выдел|\bsplit\b).*(?:отдельн|выражен|оператор|запрос|statements?|queries)|\b(?:parse|tokenize)\b.*\bsql\b/u;
const convertSql = /(?:преобраз|транспил|конверт|переве|перевод|\b(?:transpil\w*|translate|convert)\b).*(?:диалект|postgres|duckdb|mysql|sqlite|clickhouse|tsql|bigquery|oracle|snowflake|spark|dialect)/u;
const signature = /подпис[ьи]|сертификат|\b(?:signature|certificate|authenticode)\b/u;
const compare = /(?:^|\s)(?:сравн|сопостав|найди различ|compare\b|diff\b)/u;
const bareCheck = /^(?:проверь(?:те)?|проверить|check|inspect)(?:\s+(?:файл|скрипт|file|script))?[.!?]*$/u;
const rawText = /(?:как (?:обычн\p{L}* )?текст|исходн\p{L}* текст|без (?:разбора|парсинга)|\bas (?:plain )?text\b|\braw (?:text|source)\b)/u;
const hostWords = /(?<![\p{L}\p{N}_])(?:на|через|при помощи|с помощью|в среде|в|для|using|with|via|in|on|under)\s+(python(?:3)?|node(?:\.?js)?|bun|powershell|pwsh)\b(?![.][\w-])/gu;
function requestedHosts(flags){
  const hosts=new Set();
  for(const [,name] of flags.matchAll(hostWords)){
    hosts.add(name.startsWith('node')?'node':name.startsWith('python')?'python':name==='pwsh'?'powershell':name);
  }
  return hosts;
}

export function inspectSource(q,p,{run,editing}){
  const sql=/\bsql\b/u.test(q)&&!run&&!/(?:\b(?:csv|parquet|excel|xlsx|json|dataframe|result|table)\b|таблиц|результат|выполни и)/u.test(q);
  const sqlAction=sql&&(convertSql.test(q)?'transpile':detectDialect.test(q)?'dialect':splitSql.test(q)?'split':null);
  if(!syntax.test(q)&&!lint.test(q)&&!errors.test(q)&&!read.test(q)&&!noRun.test(q)&&
     !sqlAction&&!unused.test(q)&&!unusedLocal.test(q)&&!compileCheck.test(q)&&
     !formatting.test(q)&&!types.test(q)&&!compare.test(q)&&!signature.test(q)&&
     !/провер|псевдоним|алиас|импорт|статич|валидн|\b(?:check|inspect|validate|aliases|imports|psscriptanalyzer)\b/u.test(q))return;
  const targets=new Set(), extensions=new Set();
  // Do not interpret the basename (report, run, edit, index, job_id...) as an intent.
  const prose=q.replace(suffix,(part,ext)=>{
    if(!formats.has(ext)||part==='node.js')return part;
    targets.add(formats.get(ext));
    extensions.add(ext);
    return ' ';
  });
  if(editing()||/(?:^|\s)(?:fix\b|исправь|перепиш)/u.test(prose))return;
  if(compare.test(prose)){
    if(!run&&/(?:скрипт|исходник|\bscripts?\b)/u.test(prose)&&rawText.test(prose))
      return textOnly('Сравните содержимое обоих исходников как текст без выполнения. Оставьте script_path пустым.');
    return;
  }
  if(/(?:результат|вывод|журнал|архив|\b(?:output|result|logs?|archive)\b)/u.test(prose)&&
     /(?:прошл|завершенн|последн|предыдущ|job_id|\b(?:previous|last|completed)\b)/u.test(prose))return;
  const flags=prose.replace(/(?:без|кроме|не (?:используй|используя)|avoid|without|except|do not use|not using|no)\s+(?:(?:его|ее|их|(?:пакет|модул|библиотек)\p{L}*)\s+)?[а-яa-z@][\wа-я@./+-]*/gu,' ');
  const python=targets.has('python')||!targets.size&&(/\bpython\b/u.test(flags)||p.language==='python');
  const ts=targets.has('typescript')||!targets.size&&/\b(?:typescript|tsx|ts)\b/u.test(flags);
  const kind=types.test(flags)&&ts?'types':
    formatting.test(flags)&&(targets.size||/\b(?:powershell|typescript|javascript|python|sql)\b/u.test(flags))?'format':
    sqlAction&&!syntax.test(flags)?sqlAction:python&&(unused.test(flags)||unusedLocal.test(flags))?'lint':
    python&&compileCheck.test(flags)?'syntax':
    syntax.test(flags)?'syntax':lint.test(flags)||/статическ\p{L}* ошибк/u.test(flags)?'lint':
    imports.test(flags)?'imports':errors.test(flags)||/валидност\p{L}* (?:модуля|кода|скрипта)/u.test(flags)?'syntax':
    signature.test(flags)&&targets.has('powershell')&&!run?'signature':null;
  const explicitRead=targets.size&&read.test(prose)&&!run;
  const psAliases=(targets.has('powershell')||/\b(?:powershell|pwsh)\b/u.test(prose))&&
    /псевдоним|алиас|\b(?:aliases|psscriptanalyzer)\b/u.test(flags)&&
    /провер|проанализ|разбер|отчет|найди|найти|есть ли|опасн|\b(?:check|inspect|audit|lint|analy[sz]e|are there)\b/u.test(prose);
  if(!kind&&!psAliases){
    if(targets.size===1&&nonCode.has([...targets][0])&&explicitRead&&
       (rawText.test(prose)||plainRequest.test(prose)&&!/(?:ключ|пол[ея]|данн|столб|строк|\b(?:data|columns?|keys?|fields?)\b)/u.test(prose)))
      return textOnly(readText);
    if(targets.size===1&&!nonCode.has([...targets][0])&&!run&&
       (explicitRead||noRun.test(prose)||bareCheck.test(prose.trim()))&&
       !/(?:пакет|подпис|сертификат|размер|контрольн|хеш|хэш|верси|метаданн|библиотек|изменени|зависимост|\b(?:hash|size|version|package|signature|metadata|dependencies)\b)/u.test(prose))return textOnly(readText);
    return;
  }
  if(rawText.test(prose)&&explicitRead&&!kind)return textOnly(readText);
  if(!targets.size){
    const subject=flags.replace(hostWords,' ');
    for(const [target,pattern] of names)if(pattern.test(subject))targets.add(target);
    if(!targets.size)for(const [target,pattern] of names)if(pattern.test(flags))targets.add(target);
    if(!targets.size&&p.language)targets.add(({node:'javascript',js:'javascript',bun:'typescript',ts:'typescript'})[p.language]||p.language);
  }
  if(!targets.size)return syntax.test(prose)&&/\.[a-z0-9]{1,10}\b/u.test(prose)?
    clarify('Уточните язык и формат для проверки синтаксиса. Не исполняйте файл.'):undefined;
  if(targets.size>1)return {route:{route:'code_mode',input:'Разделите проверки по форматам в inputs.queries. Для каждой ветки прочитайте текст без выполнения исходника.'},operations:{}};
  let [target]=targets;
  if(target==='m'){
    const env=['matlab','octave'].filter(x=>flags.includes(x)||p.language===x);
    if(env.length!==1)return clarify('Уточните язык исходника .m перед статической проверкой. Не исполняйте файл.');
    [target]=env;
  }
  if(target==='json'&&/json[ -]?schema|по схем|соответств\p{L}* схем/u.test(prose))return;
  if(kind==='format'&&!['python','powershell','typescript','javascript','json','jsonc','html','yaml','css','markdown','sql'].includes(target))return;
  const action=kind||'lint';
  const wanted=requestedTools(prose.replace(/(?:отсутствующ\p{L}*|неустановленн\p{L}*|missing|unavailable)\s+(?=(?:пакет|модул|библиотек|package|module|library))/gu,''));
  const excluded=excludedTools(prose);
  const excludes=name=>excluded.has(name.toLowerCase());
  const standard=blocked.test(prose);
  const hosts=requestedHosts(flags);
  const [host]=hosts;
  const selected=analyzer(target,action,extensions,flags,host&&!p.language?{...p,language:host}:p,excludes,wanted);
  const boundary='Исходник служит данными. Не исполняйте его и не передавайте в script_path.';
  if(hosts.size>1||host&&selected&&host!==selected.language)
    return textOnly('Сверьте указанную среду с форматом и возможностями анализатора. '+boundary);
  if(!selected)return textOnly('Для статической проверки нужен совместимый анализатор. Уточните среду и диалект. '+boundary);
  const {name,language,method,fallback,source_type,check,preflight}=selected;
  if(wanted.size&&(!name||wanted.size!==1||!wanted.has(name.toLowerCase()))&&!wanted.has(method.toLowerCase())&&
     ![...wanted].every(n=>[language,target,'tree-sitter','ast','parser'].includes(n)))
    return textOnly('Сверьте запрошенный анализатор и его совместимость с форматом. '+boundary);
  if(excludes(language)||language==='node'&&excludes('node.js'))return textOnly(boundary);
  if(name&&(standard||excludes(name))&&!fallback)return textOnly('Запрошенное ограничение исключает этот анализатор. '+boundary);
  const analysis={kind:action,target,execute:false};
  const advice=method+' '+boundary;
  const field=textOnly(advice);
  return {...field,inspection:{analysis,language,name,advice,source_type,check,preflight,
    builtinOnly:standard||!!(name&&excludes(name)),fallback:fallback&&fallback+' '+boundary}};
}

function analyzer(target,kind,ext,q,p,excluded,wanted){
  const use=(language,name,method,extra)=>({language,name,method,...extra});
  const core=(language,method,extra)=>use(language,null,method,extra);
  const guest=(language,method)=>core(language,'Проверьте среду через op:"doctor". '+method,{check:'doctor'});
  const js=p.language==='node'||p.language==='js'||p.language==='javascript'?'node':
    p.language==='bun'||p.language==='ts'||p.language==='typescript'||/\bbun\b/u.test(q)?'bun':null;
  const py=p.language==='python'||/\bpython\b/u.test(q);
  const jsRuntime=js||(target==='typescript'&&!excluded('bun')||excluded('node')||excluded('node.js')?'bun':'node');
  const dialect=target==='typescript'&&jsRuntime==='bun'?{source_type:'typescript'}:{};
  if(kind==='signature')return core('powershell','Проверьте подпись через Get-AuthenticodeSignature -LiteralPath. Сверьте Status и издателя.');
  if(kind==='format'){
    if(target==='sql')return use('python','sqlparse','Используйте sqlparse.format с reindent=True, indent_width=4. Сравните результат с исходником без обращения к СУБД.');
    if(target==='powershell')return use('powershell','PSScriptAnalyzer','Используйте Invoke-Formatter -ScriptDefinition. Сначала сравните полученный текст с исходным.');
    if(target==='python')return use('python','ruff','Используйте команду Ruff из этой среды с format --isolated - через stdin. Верните результат без записи поверх исходника.');
    const parser=({javascript:'babel',typescript:'typescript',jsonc:'json'})[target]||target;
    return use(jsRuntime,'prettier','Вызовите prettier.format с parser="'+parser+'" без загрузки настроек или плагинов проекта. Сначала проверьте результат.',dialect);
  }
  switch(target){
  case 'powershell':{
    const fallback='Вызовите [System.Management.Automation.Language.Parser]::ParseInput и проверьте массив ошибок.';
    if(/\bparseinput\b/u.test(q))return core('powershell',fallback);
    return use('powershell','PSScriptAnalyzer','Проверьте Invoke-ScriptAnalyzer -ScriptDefinition и диагностику ParseError. Для проверки грамматики также доступен Parser::ParseInput.',{fallback});
  }
  case 'python':
    if(kind==='lint'&&unusedLocal.test(q)){
      const codes=unused.test(q)?'F401,F841':'F841';
      return use('python','ruff','Для локальных переменных используйте Ruff check --select '+codes+' --isolated --no-fix. F841 покрывает присваивания в функциях, не все неиспользуемые имена.');
    }
    if(kind==='lint'&&unused.test(q))return use('python','ruff','Для неиспользуемых импортов проверьте F401 через Ruff check --select F401 --isolated --no-fix. Не удаляйте экспортируемые символы автоматически.');
    if(kind==='lint'||wanted.has('ruff'))return use('python','ruff','Проверьте Ruff в режиме check --no-fix --isolated. Не применяйте исправления автоматически.',{fallback:'Для проверки только синтаксиса используйте ast.parse.'});
    return core('python',kind==='imports'?'Постройте ast.parse и прочитайте узлы Import и ImportFrom.':'Используйте ast.parse и compile в режиме exec только для проверки. Обработайте SyntaxError без вызова exec или eval.');
  case 'typescript':
  case 'javascript':{
    const ts=target==='typescript', jsx=ext.has('jsx')||ext.has('tsx')||/\b(?:jsx|tsx)\b/u.test(q);
    const language=jsRuntime;
    if(py&&!ts&&!jsx&&!excluded('tree-sitter'))
      return use('python','tree-sitter-javascript','Вместе с tree-sitter проверьте root_node.has_error без исполнения JavaScript.');
    const plugins=[...(ts?['typescript']:[]),...(jsx?['jsx']:[])];
    const meta=ts&&language==='bun'?{source_type:'typescript'}:{};
    if(!ts&&!jsx&&!excluded('acorn')&&(wanted.has('acorn')||/\bacorn\b/u.test(q)||excluded('@babel/parser')))
      return use(language,'acorn','Разберите текст через parse с подходящими ecmaVersion и sourceType.',meta);
    if(ts&&(kind==='types'||wanted.has('typescript')||/(?:с помощью|через|использу[йя]|using|via)\s+typescript\b/u.test(q)||excluded('@babel/parser')))return use(language,'typescript',
      'Проверьте API установленного TypeScript и включите noEmit.',meta);
    return use(language,'@babel/parser','Используйте parse с sourceType по формату модуля'+(plugins.length?' и plugins '+plugins.join(', '):'')+'. Синтаксис и проверка типов различаются.',meta);
  }
  case 'sql':
    if(kind==='dialect')return use('python','sqlglot','Сначала проверьте настройки и сведения об источнике. Сравните разбор через sqlglot.parse с явно указанными диалектами read. Успешный разбор бывает неоднозначным. Не угадывайте диалект и не выполняйте запрос.');
    if(kind==='split')return use('python','sqlparse','Примените sqlparse.split к тексту. Проверьте границы строк и комментариев. Не передавайте выражения на исполнение.');
    if(kind==='transpile')return use('python','sqlglot','Сверьте read и write для sqlglot.transpile. Отдельно проверьте предупреждения и неподдерживаемые выражения. Не подключайтесь к СУБД.');
    return use('python','sqlglot','Укажите диалект SQL, разберите все выражения через sqlglot.parse. Отдельно проверьте неподдерживаемые конструкции. Не отправляйте запрос в СУБД.');
  case 'c': case 'cpp': case 'csharp': case 'rust':{
    const grammar='tree-sitter-'+(target==='csharp'?'c-sharp':target);
    if(excluded('tree-sitter'))return;
    return use('python',grammar,'Сверьте наличие tree-sitter и грамматики '+grammar+'. Проверьте root_node.has_error и пропущенные узлы. Разбор не заменяет компиляцию.');
  }
  case 'julia':return guest('julia','Используйте Meta.parseall. Проверьте узлы :error и :incomplete без eval.');
  case 'r':return guest('r','Используйте parse(text=...) без source и eval.');
  case 'matlab':return guest('matlab','Используйте checkcode для проверенного пути к исходнику. Проверьте сообщения анализатора.');
  case 'octave':return guest('octave','Проверьте наличие встроенной __parse_file__. Если она доступна, используйте __parse_file__(путь, false) без source.');
  case 'lua':return guest('lua','Проверьте load с mode="t" и пустым окружением. Проверяйте ошибку разбора, не вызывайте возвращённую функцию.');
  case 'wasm':return core('node','Через op:"doctor" проверьте wasm и node_packages. Загрузите WABT из проверенной папки и вызовите parseWat, resolveNames и validate без создания экземпляра. Освободите модуль через destroy.',
    {check:'doctor',preflight:{op:'doctor',inputs:{languages:['wasm','node']}}});
  case 'json':return py?core('python','Используйте json.loads с запретом NaN и Infinity.'):core(js||'node','Используйте JSON.parse без reviver.');
  case 'jsonc':return use(js||'node','jsonc-parser','Используйте parse с массивом ошибок и явным режимом комментариев.');
  case 'yaml':return py?use('python','pyyaml','Используйте yaml.safe_load_all. Не создавайте объекты из тегов.'):use(js||'node','yaml','Используйте parseAllDocuments и проверьте errors каждого документа.');
  case 'toml':return core('python','Используйте tomllib.loads. Перехватите TOMLDecodeError.');
  case 'xml':return core('python','Используйте ElementTree.fromstring без подключения внешних ресурсов.');
  case 'html':return use('python','html5lib','Используйте HTMLParser с проверкой errors. Не открывайте страницу в браузере.');
  case 'css':return use(js||'node','postcss','Используйте postcss.parse без подключения плагинов.');
  case 'csv':return core('python','Прочитайте csv.reader в режиме strict=True. Сверьте разделитель и число полей.');
  }
}

// Adapt *after* selection. A project may override a modern shared TypeScript
// with a legacy release (or vice versa). Lookup never imports either one.
export function versionedAnalysis(pick){
  if(pick.name!=='typescript'||pick.analysis?.target!=='typescript')return pick;
  const major=Number(/^(\d+)\./u.exec(pick.version)?.[1]);
  const types=pick.analysis.kind==='types';
  const boundary=' Исходник служит данными. Не исполняйте его и не передавайте в script_path.';
  if(major===7){
    const usage=pick.usage?.includes('Bun.resolveSync("typescript",')?
      pick.usage.replace('Bun.resolveSync("typescript",','Bun.resolveSync("typescript/sync",'):
      'await import("typescript/sync")';
    const diagnostics=types?'getSyntacticDiagnostics и getSemanticDiagnostics':'getSyntacticDiagnostics';
    return {...pick,usage,advice:'TypeScript 7. Импортируйте API из typescript/sync. Создайте new API(), затем api.createProgram([путь], {noEmit:true}). Проверьте '+diagnostics+'. В finally вызовите program.dispose() и api.close().'+boundary};
  }
  if(major>=3&&major<7){
    const method=types?'Используйте createProgram с noEmit:true без плагинов и getPreEmitDiagnostics.':
      'Используйте createProgram с noEmit:true и проверьте getSyntacticDiagnostics.';
    return {...pick,advice:method+boundary};
  }
  return {...pick,advice:'Сверьте версию TypeScript и доступные API. Используйте только диагностику с noEmit.'+boundary};
}

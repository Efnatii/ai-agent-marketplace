// Search terms only. No source, argv, paths or installation requests are
// rewritten. Prefer a conjunction of domain signals to one generic keyword.
const aliases=new Map(Object.entries({
  пдф:'pdf', ворд:'word', ворда:'word', ворде:'word', вордовский:'word',
  иксэль:'excel', эксель:'excel', экселе:'excel', экселя:'excel',
  ямл:'yaml', ямла:'yaml', ямле:'yaml', джейсон:'json', жсон:'json',
  хтмл:'html', хмл:'xml', свг:'svg', маркдаун:'markdown', маркдауна:'markdown',
  зип:'zip', дхф:'dxf', стэп:'step', степ:'step', стл:'stl',
  тайпскрипт:'typescript', тайпскрипте:'typescript', тайпскрипта:'typescript',
  джаваскрипт:'javascript', пауэршелл:'powershell', повершелл:'powershell',
  пайтон:'python', питон:'python', бун:'bun',
}));
export const lookupNoise=new Set(('файл файла файлов папки каталог текст языка библиотека библиотеки библиотеку '+
  'пакет пакета модуль модуля установить найти импорт импортировать считать вывести '+
  'получить проверить извлечь разобрать python javascript typescript powershell node '+
  'library package module tool tools with from that this read write data file files').split(' '));
// Distinguish rendering a page from extracting its article, inspecting markup,
// or reading a script. Never infer a local launch from an explicit restriction.
export function protocolBrowserTest(label){
  const q=label.toLowerCase();
  return /\b(?:mcp|json-rpc|stdio)\b/u.test(q)&&/\b(?:browser|msedge|edge|chromium)\b|браузер/u.test(q)&&
    /(?:тестир|протест|разработ|\b(?:test|testing|develop|integration|e2e)\b)/u.test(q)&&
    !/открыт\p{L}* вкладк|жив\p{L}* подключен|подключенн\p{L}* окн|\b(?:attached|connected|existing|active tab|live session)\b/u.test(q);
}
export function moduleIntent(label){
  const q=label.toLowerCase().replaceAll('ё','е');
  if(/\bacorn\b/u.test(q)&&/\b(?:ast|javascript|ecmascript|js)\b/u.test(q)&&
    !/(?:без|не использ\p{L}*|without|avoid|not)\s+(?:\S+\s+)?acorn\b/u.test(q))return 'acorn';
  const bounds=/\b(?:getboundingclientrect|offsetwidth|offsetheight|clientwidth|clientheight)\b/u.test(q);
  const page=/\b(?:webpage|web page)\b|веб-?страниц|страниц\p{L}* сайт|(?:локальн\p{L}*|адаптивн\p{L}*) страниц/u.test(q)||
    /\b(?:main|div|body|header|footer)\b/u.test(q)&&/отрисов\p{L}* страниц|страниц\p{L}*.{0,28}отрисов|\brendered page\b/u.test(q)&&
    /пиксел|ширин|высот|\b(?:width|height|pixels?)\b/u.test(q);
  if(!page&&!bounds&&!/\b(?:playwright|puppeteer|headless|chromium|browser|viewport|screenshot|responsive|dom|html|css|layout)\b|браузер|верстк|скриншот|адаптивн/u.test(q))return;
  if(/(?:без|никак\p{L}*|не|нельзя|запрещ\p{L}*|without|no|never|avoid|do not|don't)\s+(?:(?:запуск\p{L}*|откры\p{L}*|исполн\p{L}*|выполн\p{L}*|использ\p{L}*|включ\p{L}*|фреймворк\p{L}*|библиотек\p{L}*|пакет\p{L}*|launch\w*|run\w*|execut\w*|open\w*|the|a|use|using|люб\p{L}*)\s+){0,4}(?:браузер|скрипт|сценари|javascript\b|js\b|playwright\b|puppeteer\b|chromium\b|browser|scripts?)/u.test(q)||
    /только (?:текст|исходник|прочит|статическ)|статическ\p{L}* анализ|(?:read|inspect) (?:the )?(?:source|markup)|\b(?:jsdom|selenium|cheerio|webdriver|cypress|webview|playwright-core|puppeteer-core)\b|@playwright\/|(?:\.|\/)(?:[cm]?[jt]sx?|py|ps1)\b/u.test(q.replace(/\bnode\.js\b/gu,'nodejs')))return;
  if(protocolBrowserTest(q))return 'playwright';
  const explicit=q.match(/(?:^|[^@a-z0-9_./-])(playwright|puppeteer)(?![a-z0-9_./-])/u)?.[1];
  if(explicit)return explicit;
  const engine=/браузер|\b(?:chromium|headless|browser|viewport)\b/u.test(q);
  const rendered=/скриншот|снимок экран|верстк|адаптивн|отрисов|отрендер|рендеринг|после выполнени\p{L}* (?:js|javascript)|\b(?:responsive|render(?:ed|ing)?|screenshot|layout|viewport)\b/u.test(q);
  const dimension=bounds||/высот|ширин|размер\p{L}*.{0,32}пиксел|\b(?:width|height|pixel size)\b/u.test(q);
  const markup=/\b(?:html|dom)\b/u.test(q);
  if(markup&&/\bpdf\b/u.test(q)&&!/\b(?:weasyprint|wkhtmltopdf|pdfkit|jspdf|firefox|webkit)\b/u.test(q)&&
      /(?:\bhtml?\b.{0,60}(?:в|как|to|as|into|->|→)\s+(?:формат\p{L}* )?\.?pdf\b|\bpdf\b.{0,32}(?:из|from)\s+\.?html?\b)/u.test(q))return 'playwright';
  if(!engine&&!markup&&!bounds&&/\b(?:pdf|docx?|pptx?|xlsx?|svg|png|jpeg|webgl)\b/u.test(q))return;
  if(!engine&&!bounds&&/(?:разобра|прочит|извлеч|изуч|парс)\p{L}*.{0,26}(?:исходн|размет|атрибут|стил|тег|css)|\b(?:parse|inspect|extract)\b.{0,22}\b(?:markup|style|attribute|css|tag|source)/u.test(q))return;
  if((bounds||engine&&(rendered||dimension||markup&&/провер|откро|откры|check|open/u.test(q))||
     (rendered||dimension)&&(page||markup)||rendered&&/\bcss\b/u.test(q)&&dimension)&&
     !/стать[юия]|извлеч\p{L}* текст|\b(?:markdown|extract article|article text|html to text)\b/u.test(q))return 'playwright';
}
// Detect an explicit package constraint, including a module that was added
// after the release. Do not infer a library from every file type or acronym.
// Shared limits for free catalog searches and specialized source checks.
export const blocked=/(?:никаких|без) (?:(?:внешн|дополнительн)\p{L}* (?:библиотек|пакет|модул|зависимост)|сторонн|библиотек|зависимост|пакет|модул)|(?:только|чист\p{L}*) (?:стандартн|встроенн)|\bstdlib(?: only)?|(?:using |only )?(?:the )?built[ -]?in (?:functions?|libraries|methods?)|standard library only|no (?:third.party|dependencies)|without (?:dependencies|packages|libraries|external|third.party)/u;
export function excludedTools(q){
  const negated=/\b(?:without|except|do not use|avoid|not using)\b|(?:^|\s)(?:без|кроме|исключая|не (?:используя|используй|использовать|применяя|применять))\s/u;
  const exclude=new Set();
  for(const token of q.split(negated).slice(1)){
    const group=token.trim().replace(/^(?:(?:использовани[яе]|применени[яе]|using|the|библиотек\p{L}*|модул\p{L}*|пакет\p{L}*|library|module|package)\s+){1,4}/u,'');
    const ids=group.match(/^[@a-z0-9_][@a-z0-9_./-]*(?:(?:\s*,\s*|\s+(?:и|или|and|or)\s+)[@a-z0-9_][@a-z0-9_./-]*)*/u)?.[0];
    for(const id of ids?.split(/\s*,\s*|\s+(?:и|или|and|or)\s+/u)??[])exclude.add(id.replace(/\.+$/u,''));
  }
  // Backend and distribution names can differ. Carry exclusions across the
  // alias as well. Keep identifiers in scripts, CLI and install commands literal.
  if(exclude.has('or-tools')||exclude.has('cp-sat'))exclude.add('ortools');
  if(exclude.has('tesseract')){exclude.add('tesserocr');exclude.add('pytesseract')}
  return exclude;
}

export function requestedTools(label){
  const q=label.normalize('NFKC').toLowerCase().replaceAll('ё','е');
  const ask=/(?:^|[\s,(])(?:с помощью|при помощи|использу[йя]|средствами|через|using|via|with the help of)\s+(?:(?:библиотек\p{L}*|модул\p{L}*|пакет\p{L}*|library|package|module)\s+)?[«"']?(@?[a-z][a-z0-9_-]*(?:[./][a-z0-9_-]+)*)(?![\p{L}\p{N}+#_-])/gu;
  const names=new Set();
  for(const m of q.matchAll(ask)){
    const n=m[1]==='papa'&&/^\s+parse\b/u.test(q.slice(m.index+m[0].length))?'papaparse':m[1];
    if(n.length<3||lookupNoise.has(n)||/^(?:bun|nodejs|node\.js|pwsh|sql|duckdb|mcp|code|native|excel|word|windows|pdf|csv|json|ocr|xml|xlsx|cli|api|the|this|that|only|pure|git|shell)$/u.test(n)||
       /(?:не|not|without|never|don't|do not|avoid)\s*$/u.test(q.slice(0,m.index))||n.length>128)continue;
    // A protocol or CAD kernel is not an instruction to install a namesake npm package.
    if(!/(?:пакет|модул|библиотек|\b(?:package|module|library)\b)/u.test(m[0])&&
       (/^(?:xpath|xslt|xsd)$/u.test(n)&&/\bxml\b|пространств\p{L}* имен|\bnamespaces?\b/u.test(q)||
        n==='com'&&/\b(?:excel|word|powerpoint|outlook|comobject)\b/u.test(q)||
        n==='cim'&&/\bwin32_\w+|powershell/u.test(q)||
        n==='chromium'&&/\b(?:html|pdf|browser|website|screenshot|layout|viewport)\b|скриншот|рендер|верстк|браузер|страниц/u.test(q)||
        /^(?:opencascade|occt|occ)$/u.test(n)&&/\b(?:step|iges|igs|stp|brep)\b/u.test(q)))continue;
    names.add(n);
  }
  return names;
}
export function normalizeTask(value){
  return value.normalize('NFKC').toLowerCase().replaceAll('ё','е')
    .replace(/[а-я]+/gu,(word,at,s)=>/[a-z0-9_]/u.test((s[at-1]||'')+(s[at+word.length]||''))?word:aliases.get(word)??word);
}

const domains=[
  [/пут[ьяеи]|маршрут|обход|граф[аеу]? (?:цеп|соедин|зависим)|тополог|обесточ|достижим|разрыв|мост[ыа]|ребр\p{L}* связ|reachab|route|shortest|centrality/u,
   /вершин|ребр|узл|граф(?:[ауе]|ом)?(?![а-я])|дуг[аеуи]|\b(?:vertices|nodes?|edges?|graphs?)\b/u,'networkx @dagrejs/graphlib'],
  [/псевд[ао]ним|нежелательн|линт|диагност|статич|провер\p{L}* правил|правил\p{L}* (?:кода|скрипта)|lint|alias|analy[sz]/u,
   /командлет|powershell|\bps[m1d]|сценари|скрипт|cmdlet/u,'psscriptanalyzer'],
  [/юнит|модульн\p{L}* тест|тестир|мок(?:и|ов|ами)?\b|подмен\p{L}* команд|unit tests?|mocks?|assertions?|test suite/u,
   /powershell|командлет|cmdlet|\.ps(?:1|m1)/u,'pester'],
  [/сборк|сборочн|build/u,/powershell|командлет|cmdlet|\.ps(?:1|m1)/u,'invokebuild'],
  [/поток|thread/u,/powershell|cmdlet|командлет/u,'microsoft.powershell.threadjob'],
  [/форматир|форматтер|отступ|причес|выравнив|привести в порядок|pretty.?print|formatt?|beautif/u,/\b(?:ts|tsx|javascript|jsx|typescript|css|html|json|scss)\b/u,'prettier'],
  [/форматир|отступ|линт|formatt?|lint/u,/\bpython\b/u,'ruff'],
  [/карта|карты|карте|карто[ий]|mapping|map[s]?\b/u,/исходник|исходн\p{L}* код|\bsource[ -]?maps?\b/u,'source-map'],
  [/совместим|верси|зависим|диапазон|versions?|satisfies|range/u,/\b(?:npm|semver|semver\.org|semantic version)|семантическ\p{L}* верси/u,'semver'],
  [/комментари|коментари|comments?|сохрани\p{L}* отступ/u,/\bjsonc?\b/u,'jsonc-parser'],
  [/стать[яиюе]|публикац|основн\p{L}* (?:текст|содерж)|article|readab/u,/сайт|страниц|веб|меню|реклам|\b(?:html|web|page)\b/u,'@mozilla/readability trafilatura'],
  [/сравн|сопостав|различи|разниц|отличи|compar|diff/u,/вложенн\p{L}* (?:словар|списк|структур|объект)|игнорир\p{L}* поряд|nested (?:dict|object|list)/u,'deepdiff jsondiffpatch'],
  [/памят|потреблен|поток|ресурс|нагрузк|дерев|монитор|процессор|дескриптор|использовани|memory|usage|tree|thread|cpu\b|rss\b/u,/процесс(?:а|ы|у|ов|ами)?(?![а-я])|\bpid\b|\bprocess(?:es)?\b/u,'psutil'],
  [/кодировк|моджибак|кракозябр|кодировочн|encoding|charset/u,/определ|авто|угада|детект|неизвестн|detect|guess/u,'charset-normalizer chardet'],
  [/кодировк|моджибак|кракозябр|mojibake/u,/исправ|восстанов|убрат|искажен|repair|fix/u,'ftfy'],
  [/иконк|пиксел|цвет|налож|фото|поворот|прозрач|ресайз|поворот|resize|crop/u,/\b(?:bmp|jpeg|jpg|png|webp|gif|jpg)\b|изображени|картинк/u,'pillow pngjs'],
  [/считыв|считат|декод|извлеч|распозна|прочит|дешифр|read|decode/u,/штрих.?код|баркод|\b(?:data.?matrix|barcode|ean[ -]?13)\b/u,'zxing-cpp'],
  [/длительност|метаданн|исполните|теги|duration|tags/u,/\b(?:mp3|ogg|wav|аудио|flac|m4a|opus|audio)\b/u,'mutagen music-metadata'],
  [/обход|маск|рекурс|поиск|найти|glob\b/u,/шаблон|\.gitignore|вложенн\p{L}* пап|расширен|wildcard|файл\p{L}* по маск/u,'fast-glob pathspec'],
  [/огранич|лимит|пул|concurren|limit/u,/обещаний|промис|асинхронн\p{L}* (?:запрос|задач)|promises?|in.?flight/u,'p-limit'],
  [/(?:у|рас|за|пере)пак|разархив|сжати|архивац|содержим|извлеч|поток|compress|pack|архив|extract|archive/u,/\b(?:zip|unzip)\b/u,'fflate'],
  [/сохра|декод|цикл|унифицир|обмен|сериализ|бинар|pack|serializ/u,/\b(?:msgpack|messagepack)\b/u,'msgpack @msgpack/msgpack'],
];
const physical=/(?:^|[^\p{L}\p{N}])(?:кило|милли|микро|санти|мега|деци)?(?:вольт|ампер|ватт|ом|метр|дюйм|фут|бар|паскал|градус)(?:а|ах|ов|ы|е|у|я|ей|и|ях)?(?![\p{L}])|(?:^|[^\p{L}\p{N}])(?:квт|мвт|ма|вт|ква|мпа|мм|см|кг|кв|kw|mm|inch|feet|ft|volts?|amps?|watt[s]?)(?![\p{L}])/gu;
// A dependency constraint is distinct from the version of an OS, a report
// or a compiler. Do not infer the ecosystem from an isolated version string.
function dependencyRange(q,lang) {
  if(lang && lang!=='node' && lang!=='bun')return false;
  if(!lang && !/\b(?:node(?:\.?js)?|bun|javascript|typescript|tsx|npm|yarn|pnpm)\b/u.test(q))return false;
  const subject=/зависимост|пакет|библиотек|\b(?:packages?|dependenc(?:y|ies)|libraries|library)\b/u.test(q);
  const version=/верси|\b(?:versions?|prerelease)\b/u.test(q);
  const relation=/удовлетвор|совместим|допустим|подход|ограничен|диапазон|\b(?:ranges?|satisf(?:y|ies)|compatib\w*|constraints?)\b/u.test(q);
  const constraint=/(?:^|[\s('"=:])(?:[~^]|[<>]=?)\s*v?\d{1,8}\.(?:\d+|x|\*)(?:\.(?:\d+|x|\*))?(?![\d.]\d)/u.test(q);
  return (subject && version && relation) ||
    (constraint && (subject || version || relation) && !/температур|напряжени|прошивк|верси\p{L}* (?:документ|расчет)/u.test(q));
}
// An installed Blender Python module is separate from the desktop app.
export function needsBlenderModule(q,lang) {
  if(lang&&lang!=='python')return false;
  if(!/\b(?:bpy|blender)\b|блендер|\.blend\b/u.test(q))return false;
  if(/\bmcp\b|открыт\p{L}*\s+(?:окн|blender|блендер)|активн\p{L}*\s+сцен|запущенн|текущ\p{L}*\s+сцен|\b(?:running|active|live)\s+blender\b|индекс|х[эе]ш|контрольн\p{L}* сумм|\b(?:hash|sha-?\d+|md5|git|rg|powershell|node|bun)\b/u.test(q))return false;
  if(/(?:без|не использ\p{L}*|без использования|\bwithout|\bno|\bavoid|\bdo not use)\s+(?:\p{L}+\s+)?(?:bpy|python|библиотек|модул|пакет)|(?:только|лишь)\s+стандартн/u.test(q))return false;
  return /\bbpy\b|сцен|рендер|визуализац|скульпт|модул|материал|геометри|шейдер|анимаци|моделир|\b(?:render\w*|scenes?|cycles|eevee|mesh|shader|module)\b|\.blend\b/u.test(q);
}
export function addDomains(q,lang,add) {
  if((!lang||lang==='python')&&/\b(?:hdf5|h5|mat73)\b|\b(?:matlab|mat)\s+v?7\.3\b/u.test(q)&&
      /прочит|откр|извле|массив|структур|групп|\b(?:read|load|extract|dataset|arrays?)\b/u.test(q)){
    if(/\b(?:matlab|mat|mat73)\b/u.test(q)&&!/(?:запи|созда|допис|\b(?:write|save)\b)/u.test(q))add('mat73 h5py',2270);
    else add('h5py',2270);
  }
  const ps=lang==='powershell'&&!q.includes('powershell')?q+' powershell':q;
  if(dependencyRange(q,lang))add('semver',2100);
  if(needsBlenderModule(q,lang))add('bpy',2200);
  // Direction matters: a parser for the requested output does not convert a slide deck.
  if(/\b(?:pptx|docx|xlsx|powerpoint)\b|презентац/u.test(q)&&
      /(?:в|виде|формат\p{L}*|to|into|as)\s+\.?(?:md|markdown)\b/u.test(q)&&
      !/(?:из|from)\s+\.?(?:md|markdown)\b/u.test(q))add('markitdown',2300);
  if(/целочисленн|целыми переменн|\b(?:mixed[ -]integer|integer programming|milp)\b/u.test(q)&&
     /миним|максим|ограничен|оптимиз|программирован|\b(?:minimi[sz]e|maximi[sz]e|optimi[sz]\w*|constraints?|milp)\b/u.test(q))
    add('scipy ortools',2220);
  if(/\bffmpeg\b/u.test(q)&&/кадр|ролик|видео|аудио|\b(?:video|frames?|audio|mp4)\b/u.test(q)&&
      !/(?:без|кроме|не использ\p{L}*|without|not using|avoid)\s+ffmpeg\b|библиотек|пакет|\b(?:module|library|package|cli)\b/u.test(q))
    add('imageio-ffmpeg',2220);
  for(const [a,b,names] of domains){
    const label=names.startsWith('microsoft.')||names==='pester'||names==='invokebuild'||names==='psscriptanalyzer'?ps:q;
    if(!a.test(label)||!b.test(label))continue;
    if(names==='fflate'&&(lang==='python'||lang==='powershell'||/\bzip[ -]?(?:codes?|postal)\b|почтов\p{L}* индекс|\b(?:gzip|7zip|7z|zip64|encrypted|password)\b|парол|шифров/u.test(q)))continue;
    if(names==='networkx @dagrejs/graphlib'&&/график|полиграф|географ|типограф/u.test(q))continue;
    add(names,1910);
  }
  if(/\bjsonc\b/u.test(q))add('jsonc-parser',1970);
  if(/\bpdf\b/u.test(q)&&/\bmarkdown\b|\bmd\b|для (?:нейросети|ллм|ии)|\bllm\b/u.test(q)&&
      !/из (?:markdown|md)\b|(?:markdown|md) (?:в |to )?pdf\b/u.test(q))
    add('pymupdf4llm markitdown',2140);
  if(/вырази|приве[сд]|перев|конверт|преобраз|сопостав|эквивал|соответств|пересч|сравни|convert/u.test(q)&&
     new Set((q.match(physical)||[]).map(s=>s.trim())).size>=2)add('pint',1960);
}

// At most one inserted, deleted, substituted or transposed character. Used
// exclusively against installed names, never against installable packages.
export function closeName(a,b){
  if(!a||!b||Math.abs(a.length-b.length)>1||a===b)return false;
  if(a.length>b.length)[a,b]=[b,a];
  let i=0;
  while(i<a.length&&a[i]===b[i])i++;
  if(a.length!==b.length)return a.slice(i)===b.slice(i+1);
  return a.slice(i+1)===b.slice(i+1)||
    a[i]===b[i+1]&&a[i+1]===b[i]&&a.slice(i+2)===b.slice(i+2);
}
export function possibleTypo(label,task){
  if(task.lang==='program'||task.scope.size||task.disable||task.unsupported||task.exclude.size)return;
  const v=label.trim().toLowerCase().replace(/^(?:(?:пакет|модуль|библиотек[ау]|library|module|package)\s+)/u,'');
  if(!/^[a-z][a-z\d._-]{4,66}$/u.test(v)||/^(?:windows|javascript|python|nodejs|powershell|typescript|localhost|native|default|version|runtime)$/u.test(v))return;
  return v;
}

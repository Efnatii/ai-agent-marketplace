// Task interpretation is local and deterministic. A rule can only nominate a
// package, never assert that it is installed or run its code. The catalog
// intersects these preferences with the current environment before ranking.
import {normalizeTask,addDomains,lookupNoise as noise,requestedTools,moduleIntent,blocked,excludedTools} from './native-search-language.mjs';
import {querySignals} from './native-package-signals.mjs';
import {versionedAnalysis} from './native-source-inspection.mjs';
import {extraLanguages,nativeScriptLanguage,guestLanguage} from './native-inline-routing.mjs';
const words=s=>s.normalize('NFKC').toLowerCase().replaceAll('ё','е').match(/[a-zа-я0-9]+/gu)||[];
const langPatterns=[
  ['powershell',/(?:^|[^\w-])(?:powershell|pwsh|cmdlets?)(?![\w-])|командлет/u],
  ['python',/(?:^|[^\w-])(?:python(?:3)?|py)(?![\w-])|питон[ае]?|пайтон[ае]?/u],
  ['bun',/(?:^|[^\w-])bun(?![\w-])/u],
  ['node',/(?:^|[^\w-])(?:node(?:\.?js)?)(?![\w-])/u],
];
export function taskTerms(s){
  return words(s).filter(w=>w.length>=4&&!noise.has(w)&&w.length<=48);
}


// Order matters within one family. Independent features accumulate, so e.g.
// coordinates + PDF and styles + XLSX outrank simpler readers.
const features=[
  [/\b(?:xlsx|xlsm|excel|spreadsheet|workbook)\b|эксел|электронн\p{L}* таблиц/u,
    'openpyxl importexcel python-calamine read-excel-file write-excel-file xlsxwriter'],
  [/\b(?:xlsb)\b/u,'pyxlsb python-calamine'],
  [/\b(?:ods|xls)\b/u,'python-calamine xlrd'],
  [/\b(?:docx|word)\b/u,'python-docx mammoth docx'],
  [/\b(?:pptx|powerpoint)\b|слайд/u,'python-pptx'],
  [/\b(?:pdf)\b/u,'pymupdf pdfplumber pypdf pdf-lib unpdf pikepdf'],
  [/\b(?:ocr|scanned)\b|скан(?:а|ов|ирова|е|ы|у| )|скан$|распозна\p{L}* (?:текст|таблиц|надпис)/u,'native-documents rapidocr tesserocr'],
  [/\b(?:csv|tsv)\b/u,'papaparse csv-parse csv-stringify polars pandas d3-dsv'],
  [/\b(?:parquet|arrow|feather)\b/u,'pyarrow polars duckdb'],
  [/\b(?:xml|xpath|xslt|xsd)\b/u,'lxml fast-xml-parser @xmldom/xmldom'],
  [/\b(?:yaml|yml)\b/u,'yaml pyyaml powershell-yaml'],
  [/\b(?:toml)\b/u,'tomlkit smol-toml'],
  [/\bini\b/u,'psini ini'],
  [/\b(?:jsonl|ndjson|json)\b/u,'ijson polars'],
  [/\b(?:html?|webpage)\b/u,'beautifulsoup4 selectolax powerhtml @mozilla/readability'],
  [/\b(?:markdown|md)\b/u,'markdown-it markdown-it-py marked turndown markdownify'],
  [/\b(?:svg)\b/u,'svgpathtools svg-path-parser svgwrite'],
  [/\b(?:png|jpeg|jpg|webp|raster)\b|изображени|картинк|фотограф|растров/u,'pillow imageio pngjs jpeg-js'],
  [/\btiff?\b/u,'tifffile pillow'],
  [/\b(?:qr|qrcode)\b/u,'segno qrcode zxing-cpp jsqr'],
  [/\b(?:wav|flac|ogg)\b|аудио/u,'soundfile av'],
  [/\b(?:stp|step|iges|igs|brep)\b/u,'cadquery-ocp-novtk'],
  [/\b(?:stl|obj|glb|gltf)\b/u,'trimesh meshio'],
  [/\bdxf\b/u,'ezdxf dxf-parser'],
  [/\b(?:ifc|bim)\b/u,'ifcopenshell'],
  [/\b(?:kicad|kicad_pcb|kicad_sch)\b/u,'kiutils'],
  [/\b(?:tdms)\b/u,'nptdms'],
  [/\b(?:dbc|arxml)\b/u,'cantools'],
  [/\b(?:touchstone|s\d+p)\b|s-параметр/u,'scikit-rf'],
  [/\b(?:modbus)\b/u,'pymodbus'],
  [/\b(?:rs232|rs485|uart)\b|последовательн\p{L}* порт/u,'pyserial'],
  [/\b(?:7z|7zip)\b/u,'py7zr'],
  [/\b(?:rar)\b/u,'rarfile'],
  [/\b(?:msg|outlook)\b/u,'msg-parser'],
  [/\b(?:psd1|psm1|ps1)\b/u,'psscriptanalyzer'],
];
const qualified=[
  [/формул|стил[яеи]|форматирован|объединенн\p{L}* яче|formula|styles?|merged/u, /\b(?:xls\w*|excel|workbook)\b|ячейк|лист[аеы]|книг/u,'openpyxl'],
  [/запис|созда|сформир|экспорт|выгруз|собра|новую книг|новый|generat|writ|export|creat/u,/\b(?:xlsx|excel)\b/u,'xlsxwriter write-excel-file openpyxl importexcel'],
  [/координат|границ|рамк|слов[аоу]? |bbox|words?|bounding/u,/\bpdf\b/u,'pdfplumber pymupdf'],
  [/рисунк|изображени|логотип|png|рендер|растров|raster|render|images?/u,/\bpdf\b/u,'pymupdf'],
  [/таблиц|tables?/u,/\bpdf\b/u,'pdfplumber'],
  [/созда|генерир|generate|creat/u,/\bpdf\b/u,'reportlab pdf-lib'],
  [/парол|шифрован|страниц\p{L}* местам|местам\p{L}* страниц|перестав\p{L}* страниц|порядок страниц|объедин|merge|split/u,/\bpdf\b/u,'pypdf pikepdf pdf-lib'],
  [/сводн|сгрупп|группир|агрег|сумм|ленив|группам|group|aggregat|summar|lazy/u,/\b(?:csv|parquet|arrow|feather)\b/u,'polars duckdb'],
  [/\barrow\b/u,/\bparquet\b/u,'pyarrow'],
  [/поточ|без загрузки|по строк|построч|stream/u,/\bcsv\b/u,'csv-parse'],
  [/поточ|без загрузки|по строк|построч|огромн|большо|stream|large/u,/\b(?:jsonl?|ndjson)\b/u,'ijson'],
  [/заголов|разделител|header|delimit/u,/\bcsv\b/u,'papaparse csv-parse'],
  [/xpath|xslt|xsd|пространств\p{L}* имен/u,/\b(?:xml|xpath|xslt|xsd)\b/u,'lxml'],
  [/схем|валид|validat|schema/u,/\bjson\b/u,'ajv pydantic'],
  [/сравн|различи|разниц|diff|compar/u,/\bjson\b/u,'jsondiffpatch deepdiff'],
  [/стать[яию]|стате[йь]|основн\p{L}* текст|article|readab/u,/\b(?:html?|webpage)\b/u,'@mozilla/readability trafilatura'],
  [/ближайш|сходств|редакционн\p{L}* расстоян|неточн\p{L}* совпад|похож|нечетк|опечат|левенш|similar|fuzzy|approximate|levenshtein/u,/имен|позиц|назван|номенклат|строк|артикул|текст|товар|совпад|fuzzy|name|text|string|match/u,'rapidfuzz fast-fuzzy fuse.js fast-levenshtein'],
  [/единиц|размерност|миллимет|киловат|\bunits?\b/u,/перев|измерен|преобраз|конверт|мощност|convert|dimens/u,'pint'],
  [/размерност|физическ\p{L}* единиц|\b(?:dimensional|units?)\b/u,/совместим|согласован|равнознач|эквивалент|сопостав|проверк\p{L}* (?:единиц|размерност)|единиц\p{L}* измерени|equivalen|compatib|conversion/u,'pint'],
  [/погрешн|неопределенност|uncertaint/u,/измерен|вычисл|расч|сумм|propagat|measur/u,'uncertainties'],
  [/символьн|аналитическ|symbolic/u,/формул|математ|уравнен|интеграл|производн|выражен|equation|math|integral|deriv/u,'sympy'],
  [/разреж|sparse/u,/матриц|систем|уравнен|matrix|matrices|solv/u,'scipy'],
  [/собственн\p{L}* значени|линейн|систем|умнож|eigen|linear|multip/u,/матриц|уравнен|матри[цч]|matrix|matrices|equation/u,'numpy scipy ml-matrix'],
  [/массив|вектор|выборк|vector|array/u,/скалярн|поэлементн|векториз|норм[ауы]|сумм\p{L}* квадрат|dot.product|elementwise|vectoriz/u,'numpy'],
  [/многоуголь|полигон|контур|polygon|geometry/u,/пересеч|пересека|площад|объедин|внутри|буфер|геометр|intersect|area|union|within|buffer/u,'shapely polygon-clipping @flatten-js/core'],
  [/путь|пути|маршрут|связност|цикл|дерев|тополог|path|cycle|connected|topolog/u,/(?:^|[^\p{L}\p{N}_])граф(?:[аеоуы]|ом|ов|ах|ами)?(?![\p{L}\p{N}_])|кратчайш|взвешен|дейкстр|\bgraphs?\b|shortest|dijkstra/u,'networkx @dagrejs/graphlib'],
  [/компонент\p{L}* (?:сильн\p{L}* |слаб\p{L}* )?связност|\bconnected components?\b/u,/ребр|вершин|узл|граф|соединен|сет[ьи]|graph|edges|nodes|network/u,'networkx @dagrejs/graphlib'],
  [/передаточн|регулятор|transfer function|устойчив/u,/боде|устойчив|систем|запас|передаточн|bode|stabil/u,'control'],
  [/разниц|сравн|расхожд|отличи|compare|diff/u,/png|пиксел|pixels?/u,'pixelmatch'],
  [/обрез|измен|сжа[ть]|ширин|масштаб|прозрач|resize|crop|scal|alpha/u,/png|jpeg|webp|изображен|картин|images?/u,'pillow'],
  [/распозна|проч[иет]|decode|счита|читат|скан/u,/\b(?:qr|qrcode)\b/u,'zxing-cpp jsqr'],
  [/найти|обнаруж|контур|границ|сегмент|перспектив|detect|segment|perspect/u,/фотограф|изображен|images?|opencv/u,'opencv-python-headless'],
  [/синтакс|парс|дерев|\bast\b|parse/u,/\b(?:javascript|jsx|typescript|tsx)\b/u,'@babel/parser acorn typescript'],
  [/синтакс|парс|дерев|\bast\b|parse/u,/\bc\+\+/u,'tree-sitter-cpp'],
  [/синтакс|парс|дерев|\bast\b|parse/u,/\bpython\b/u,'tree-sitter-python'],
  [/провер\p{L}* (?:синтаксис|код|скрипт|файл|типы|typescript\b)|ошибк\p{L}* (?:в коде|компиляц|тип)|тип[ыао]|компил|type.?check|types?\b|diagnos/u,/\b(?:typescript|tsx|tsc)\b/u,'typescript'],
  // Exact decimal calculations are resolved below, separately from display formatting.
  [/статическ|анализ кода|ошибк\p{L}* (?:в |из )?(?:скрипт|сценар)|форматиров|lint|static analy/u,/скрипт|сценари|\.ps[m1d]|powershell/u,'psscriptanalyzer'],
];

const actions={
  query:/\b(?:sql|duckdb)\b/u,
  tableCheck:/(?:дубл|провер\p{L}* (?:единиц|полнот|пропуск)|duplicat|missing rows)/u,
  tableDiff:/сравн|сопостав|compare|diff/u,
  docRead:/извле|прочит|разобра|распозна|откры|разбор|получи|text|extract|read|ocr/u,
};
const essential=/\b(?:dwg|dwf|rvt|sldprt|cdw|m3d|dgn|max|psd|xlsb|xls|xlsx|xlsm|ods|docx|pptx|step|pdf|ifc|dxf|parquet|kicad|png|webp|jpg|jsonl?|yaml|toml|csv|xml|xlsx|stl|sqlite)\b/u;
// Search aliases are resolved only in help and catalog. Execution still uses
// the explicit Native runtime names and source_type advertised by the bridge.
export const packageRuntime=s=>s==='typescript'||s==='ts'?'bun':s==='javascript'||s==='js'?'node':s;
const coreRuntimes=['node','python','bun','powershell','program'];
export const validSearchRuntime=v=>coreRuntimes.includes(packageRuntime(v))||extraLanguages.includes(v);
// A language name in an input path, unit, module search, migration or negation
// is not sufficient evidence for executing that language. Never run doctor here.
const namedTools=[
  ['cpp',/(?:^|[^\p{L}\p{N}_])(?:c\+\+|cpp|cxx)(?:\d+)?(?![\p{L}\p{N}_+])/u],
  ['csharp',/(?:^|[^\p{L}\p{N}_])(?:c#|csharp|c sharp)(?![\p{L}\p{N}_])/u],
  ['rust',/\brust(?:lang)?\b/u],['lua',/\blua\b/u],['julia',/\bjulia\b/u],
  ['wasm',/\b(?:webassembly|wasm|wat)\b/u],['matlab',/\b(?:matlab|simulink)\b/u],['octave',/\boctave\b/u],
  ['c',/(?:\bstdio\.h\b|(?:на|язык(?:е|а)?|код|программ\p{L}*|запуск|компиляц\p{L}*|in|compile|run)\s+c(?![:/\\+#\p{L}\p{N}_]))/u],
  ['r',/(?:\brscript\b|(?:в|на|язык(?:е|а)?|код|запуск|in|run)\s+r(?![:/\\\p{L}\p{N}_]))/u]
];
// Resolve a source hint only for a calculation or build. A filename never
// authorises reading or executing that file. Use the same suffixes for file requests.
const requestRun=/(?:^|[^\p{L}\p{N}_])(?:выполн|вычисл|запуст|запуск|исполн|компил|скомпил|собрать|собери|прове(?:рь|рить|рка)|посчитай|посчитать|рассчит|реши|run\b|calculate\b|compile\b|build\b|compute\b|solve\b|evaluate\b|execute\b|test\b)/u;
const noRuntime=/(?:^|[^\p{L}\p{N}_])(?:без |кроме |не |вместо |запрет|никогда |исключая |установ|пакет|библиотек|доступн|перен[ео]|миграц|сравн|найти файл|найди файл|пров(?:ерить|ерь)\p{L}* сред|размер файл|цифров\p{L}* подпис|подпись файл|просмотр|как текст|поиск файл|сохрани|открыть файл|никак\p{L}* запуск)|\b(?:install\w*|packages?|libraries|library|without|available|not|no|never|instead|exclude|except|avoid|read only|migrat\w*|compare|diff|convert|signature|save|do not)\b/u;
// Distinct syntax markers are hints only. One ambiguous word, function call,
// suffix or file name never authorises inspection, import or execution.
const syntaxHints=[
  ['cpp',/\bstd::(?:cout|cerr|vector|array|sort|accumulate)\b/u,/\b(?:int|auto)\s+main\s*\(|#\s*include\s*<(?:iostream|vector|algorithm)>/u],
  ['c',/#\s*include\s*<stdio\.h>/u,/\b(?:int\s+main|printf|puts)\s*\(/u],
  ['csharp',/\bconsole\.write(?:line)?\s*\(/u,/\busing\s+system\b|\b(?:decimal|string|var|int)\s+\w+\s*=|\bmath\.\w+\s*\(|\d(?:\.\d+)?m\b/u],
  ['rust',/\bfn\s+main\s*\(/u,/\b(?:println!|print!|eprintln!|vec!|let\s+(?:mut\s+)?\w+\s*[:=]|std::)/u],
  ['r',/(?:<-|=)\s*(?:lm|glm|aov)\s*\(/u,/~[^;]{1,100}\)|\b(?:coef|predict|summary|residuals)\s*\(/u],
  ['r',/\b[a-z][\w.]*\s*<-\s*(?:c|seq|rep|matrix|data\.frame|read\.csv)\s*\(/u,/\b(?:cat|print|summary|tapply|sapply|median)\s*\(/u],
  ['julia',/\busing\s+(?:linearalgebra|dataframes|sparsearrays|statistics|differentialequations|fftw)\b|\bimport\s+(?:linearalgebra|sparsearrays|differentialequations)\b/u,/\b(?:eigvals|eigen|norm|println|sparse|svd|mean|dataframe|fft)\s*\(/u],
  ['lua',/\blocal\s+[\w, ]+\s*=/u,/\b(?:i?pairs|table\.(?:concat|insert)|string\.format)\s*\(/u],
  ['octave',/\b(?:octave_version|endfunction|endif|endfor|endwhile|end_try_catch)\b/u,/\b(?:disp|printf)\s*\(|\bfunction\s+\w+\s*=/u],
  ['matlab',/\b(?:table|array2table|cell2table|readtable)\s*\(/u,/['"]variablenames['"]\s*,|\b(?:writetable|table2array|summary)\s*\(/u],
  ['python',/\bfrom\s+[\w.]+\s+import\s+\w+|\bdef\s+\w+\s*\([^)]*\)\s*(?:->[^:]+)?\s*:/u,/\b(?:print|len|range|enumerate|isinstance)\s*\(|\breturn\s+[^;{}]+$/u],
  ['powershell',/\$(?:[\w:]+|\{[\w:]+\})\s*=|\$_\b|\$env:\w+/u,/\b(?:get|where|set|select|sort|measure|group|new|write|convertto|convertfrom|forEach)-[a-z][a-z0-9]*\b|\[(?:system\.)?console\]::write(?:line)?\s*\(/iu],
  ['typescript',/\b(?:type\s+\w+\s*=\s*\{|interface\s+\w+\s*\{|(?:const|let|var)\s+\w+\s*:\s*(?:string|number|boolean|bigint|readonly|array|record)\b)/u,/\b(?:console\.(?:log|info)|bun\.write)\s*\(|\)\s*:\s*(?:number|string|boolean)\s*=>/u],
  ['node',/\b(?:const|let|var)\s+[\w$]+\s*=|\b(?:require\s*\(\s*["']node:|process\.argv\b)/u,/\b(?:console\.(?:log|info)|process\.stdout\.write|noderepl\.write)\s*\(/u],
  ['matlab',/\bmatlab\.(?:lang|io|unittest|net|graphics)\.\w+\s*\(/u,/\b(?:disp|fprintf|classdef)\b|[a-z]\w*\s*=/u],
  ['wasm',/\(\s*module\b.{0,100}\(\s*func\b/u,/\b(?:i32|i64|f32|f64)\.[a-z_]+\b/u],
  ['query',/\bselect\s+(?!from\b).{1,160}\s+from\s+[\w"]/u,/\bgroup\s+by\b|\border\s+by\b|\b(?:count|sum|avg|min|max)\s*\(/u],
];
function syntaxChoice(query){
  const q=normalizeTask(query).replace(/\s+/gu,' ').replace(/(?:^| )в пакетном режиме(?: |$)/gu,' ');
  const asksResult=/(?:^|\s)(?:оцени(?:ть)?\s+(?:наклон|модель|результат|выражение)|что\s+(?:вернет|выведет|даст|напечатает))(?=\s|[?:])|\bwhat (?:does|will) .{0,48}\b(?:print|return|output)\b/u.test(q);
  if(!(requestRun.test(q)||asksResult)||noRuntime.test(q)||
    /(?:^|\s)(?:не\s+запус|запуск\s+запрещ|в\s+браузере)|\b(?:window\.|document\.|navigator\.|browser|deno\.|do not run)\b/u.test(q)||
    /поиск|най[тд]|число вхожден|количество строк|документац|проанализ|прочита|перепиш|переве[дс]|объясни|объяснен|синтаксис|опиши|текстов|покажи исход|проверь текст|\b(?:javascript|typescript|source|documentation|translate|locate|search|text|rewrite|inspect|explain|count occurrences|syntax|parse|review|lint|job_id)\b/u.test(q))return;
  let only;
  for(const [name,marker,context]of syntaxHints){
    if(!marker.test(q)||!context.test(q))continue;
    // TypeScript can contain ordinary JS, and a program can have several markers.
    if(only===name||only==='typescript'&&name==='node')continue;
    if(only)return;
    only=name;
  }
  // A prose wrapper can mention a different engine, e.g. "compile fn main
  // using PowerShell". Never convert that into a recommendation to execute it.
  if(only&&langPatterns.some(([k,rx])=>rx.test(q)&&k!==packageRuntime(only)))return 'conflict';
  return only;
}
const statsTask=q=>{
  if(/(?:^|\s)(?:bootstrap\s*(?:[345]\b|css|ci pipeline)|css\b|html\b)|(?:интерфейс|страниц|загрузчик|стил|верстк|веб-сайт)|\b(?:frontend|webpack|html|stylesheet|web page|pipeline|docker|npm)\b/u.test(q))return;
  const statistic=/квантил|перцентил|процентил|медиан|дисперси|корреляц|отклонени|статист|выборк|доверительн\p{L}* интервал|\b(?:statistics?|quantiles?|percentiles?|median|confidence interval|sample|correlation|variance|standard deviation)\b/u.test(q);
  const tail=/\bp(?:50|75|90|95|99)(?:\.9)?\b/u.test(q)&&/задерж|врем[яе]|выборк|измерен|латентност|latenc|response time|timings?|samples?/u.test(q);
  if(/(?:\bscipy\.stats\.\w+|\bbootstrap\b|бутстр[аэ]п)/u.test(q)&&
     (statistic||tail||/парн\p{L}* оцен|повторн\p{L}* (?:выб|отбор)|\bscipy\.stats\.|\bpaired\b/u.test(q)))return 'interval';
  if(/спирмен|стьюдент|манна[ –—-]уитни|уилкоксон|\b(?:spearman|wilcoxon|mann[- ]whitney|t[- ]test)\b/u.test(q)&&
     (statistic||/тест|критерий|\btest\b/u.test(q)))return 'test';
  if(tail||/(?:квантил|перцентил|процентил|\bquantiles?\b|\bpercentiles?\b)/u.test(q)&&statistic)return 'quantile';
  if(statistic&&/дисперси|линейн\p{L}* корреляц|стандартн\p{L}* отклонен|\b(?:variance|standard deviation)\b/u.test(q)&&
     /медиан|выборк|массив|отклонен|измерен|данных|выборочн|значени|наблюден|\b(?:median|sample|standard deviation|data|array)\b/u.test(q))return 'moments';
};
// Resolve the suffix once for single and batched help. Never turn a file
// name into an executable argument. The caller still supplies script_path.
// Negating an edit does not negate execution. Remove the edit predicate
// only when the query names an existing script. Keep all separate constraints
// including "without Julia", "без установки Rust" and "не запускай".
const keepSourceRu=/(?:^|[\s,;])(?:без\s+(?:изменени[яй]|редактирования|правок|правки|перезаписи|переписывания)|не\s+(?:меняя|изменяя|редактируя|перезаписывая|переписывая|трогая|меняй|изменяй|редактируй|трогай|переписывай|менять|трогать|изменять))(?:\s+исходн\p{L}*\s+код\p{L}*)?(?=$|[\s,;:.!?])/gu;
const keepSourceEn=/\b(?:without\s+(?:edit(?:s|ing)?|modifying|changing|changes|overwriting|rewriting|touching)|(?:do not|don't|never)\s+(?:edit|modify|change|overwrite|rewrite|touch)|no\s+(?:(?:source|file|code)\s+)?(?:changes|edits))\b/gu;
function namedRuntime(query,files){
  const input=query.normalize('NFKC').toLowerCase()
    .replace(/(?:^|\s)без (?:сети|доступа к сети|изменения файлов|записи файлов|установки пакетов|смены (?:среды|языка))(?=$|[.,;:\s])|\b(?:without (?:network access|writing files|changing (?:languages?|environments?))|no network)\b/gu,' ');
  // A path ending in an archive extension or a path component is not a script.
  const prose=input.replace(/[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)*\.([a-z0-9]{1,10})(?=$|[^\p{L}\p{N}_-])/gu,(token,ext,i)=>{
    const rest=input.slice(i+token.length);
    if(/^\.[\p{L}\p{N}_-]|^[/\\]|^[?#](?=\S)/u.test(rest))return ' ';
    if(nativeScriptLanguage('entry.'+ext))files.add('script_path');
    const lang=guestLanguage('entry.'+ext);
    if(lang)files.add(lang);
    return ' ';
  });
  // Words in a filename such as read.lua or python.rs are not task directives.
  const q=files.size?prose.replace(keepSourceRu,' ').replace(keepSourceEn,' '):input;
  if(files.has('script_path')||files.size>1||/\bfrom\b.+\b(?:to|into)\b/u.test(q))return;
  if(noRuntime.test(q)||langPatterns.some(([,rx])=>rx.test(q))||
     /\b(?:ts|typescript|javascript|python|nodejs|script_path)\b/u.test(q)||
     (!files.has('sql')&&/\bsql\b/u.test(q)))return;
  if(!files.size&&/модул/u.test(q)&&!(requestRun.test(q)&&/\b(?:wasm|wat|webassembly|lua)\b/u.test(q)))return;
  const matches=new Set(namedTools.filter(([,rx])=>rx.test(prose)).map(([lang])=>lang));
  if(files.size){
    if(!(requestRun.test(q)||/пересчита[йть]/u.test(q))||/чтени|прочита|прочти|поиск|найти|найди|содержим|исходн\p{L}* код|зависимост|[a-z]+:\/\/|\b(?:read|locate|search|find|text|inspect|list)\b/u.test(q))return;
    if(files.has('m')){
      if(!matches.has('matlab')&&!matches.has('octave'))return;
    }else for(const lang of files)matches.add(lang);
  }
  const aggregate=matches.has('r')&&/группир|агрегир|сгруппир|медиан|объедин|регресси|\b(?:group|aggregate|merge|median|join|regression)\b/u.test(q);
  if(matches.size!==1||!(aggregate||requestRun.test(q)||/(?:код|язык|расч[её]т|фрагмент|программ|матриц|скрипт|прочита|модел|статист|\b(?:code|script|fit|matrix)\b)/u.test(q)))return;
  return matches.values().next().value;
}
export function runtimeAdvice(pick){
  if(pick.advice)return pick.advice;
  if(pick.program)return 'Проверьте доступность '+pick.program+'. Вызовите через execFile с массивом аргументов и shell:false.'+
    (pick.program==='rg'?' Укажите каталог и ограничьте объём вывода.':'');
  if(pick.check!=='doctor')return pick.file?'Используйте selection.launch с исходным script_path и args.':'Укажите language и исходник.';
  const target=pick.file?'script_path для файла':'code для ячейки или путь к готовому файлу';
  return 'Проверьте среду через op:"doctor". Затем language:"'+pick.language+'" и '+target+
    (pick.language==='sql'?' с inputs.tables для входных таблиц.':'.')+
    (pick.language==='matlab'||pick.language==='octave'?' Фон — yield_after_ms и ожидание по job_id. Для отдельного процесса mode:"isolated".':'');
}
// A file format alone does not identify an operation. Distinguish validating
// against a schema from deriving a schema from an existing model.
const schemaInput=q=>/\bjson(?:[- ]?schema)?\b/u.test(q)&&
  /(?:\bjson[ -]?schema\b|\bschema\b|по (?:заданной |готовой |предоставленной )?схеме|провер\p{L}*\s+(?:саму\s+)?схему|draft[- ]?(?:0[467]|2019|2020)|against (?:a |the )?schema)/u.test(q)&&
  !/(?:созда|генер|состав)\p{L}*\s+(?:json\s+)?схем|(?:generate|derive|export)\s+(?:a |the )?(?:json[ -])?schema\b|\bpydantic\b/u.test(q);
const leastSquares=q=>/наименьш\p{L}*\s+квадрат|(?:^|[^\p{L}\p{N}])мнк(?![\p{L}\p{N}])|\b(?:nnls|lsq_linear|least[ -]squares?)\b|неотрицательн\p{L}*.{0,50}регресс|регресс.{0,50}неотрицательн/u.test(q);
const boundedFit=q=>/\b(?:nnls|lsq_linear|bound(?:s|ed)?|constrain\w*|non[ -]?negative)\b|неотрицательн|ограничени|границ/u.test(q);
// A request for decimal arithmetic can be phrased without currency or an
// amount. Do not treat a decimal separator, padding or radix as arithmetic.
function exactDecimal(q) {
  const currency=/денеж|деньг|стоимост|(?:^|[^\p{L}])цен[ауые]|сумм|валют|копе[ей]|смет[аыеу]|\b(?:money|prices?|currency|financial|cents?)\b/u.test(q);
  const decimal=/десятич|дробн|копе[ей]|\bdecimals?\b/u.test(q);
  const round=/округл|\bround(?:ing|ed)?\b/u.test(q);
  const numeric=/арифмети|вычисл|рассчита|расчет|сложи|сумм|умнож|погрешн|значащ|\b(?:arithmetic|calculat\w*|precision|accurac\w*|exact|sum|multiply)\b/u.test(q);
  const precision=/точн(?:ы[йехм]|ая|ое|ой|ую|ого|ее|ых|ыми|ость|ост[иью])|высокоточн|произвольн\p{L}* точност|\b(?:precise|precision|accurate|exact)\b/u.test(q);
  // A precision requirement plus a monetary calculation is enough. An
  // arbitrary sum, a price column or the display of a currency is not.
  const financial=/денеж|деньг|рубл|копе[ей]|стоимост|(?:^|[^\p{L}])цен(?:а|ы|у|е|ой|ам|ах)?(?!\p{L})|\b(?:money|monetary|financial|prices?|amounts?|currency|cents?|dollars?)\b/u.test(q);
  const decimalRisk=/двоичн|плавающ\p{L}*\s+(?:точк|запят)|\b(?:ieee[ -]?754|binary|floating[ -]point)\b/u.test(q);
  if(financial&&numeric&&(precision||decimalRisk||/(?:^|\s)точно(?=$|\s)/u.test(q))&&
     !/форматир|отобраз|подсвет|провер\p{L}*\s+формат|\b(?:format(?:ting)?|display)\b/u.test(q))return true;
  if(!currency&&!decimal)return precision&&round&&
    !/(?:угол|координат|радиус|формат|пиксел|геометр|градус|времен|дат[ауы]|датчик|шрифт|\b(?:angles?|timestamps?|geometry|dates?|css|pixels?|fonts?)\b)/u.test(q);
  if(!round&&!numeric&&/разделител|форматир|систем[ауые] счисления|запятую|после точки|кодировк|шрифт|\b(?:separator|radix|format(?:ting)?|base[ -]?10)\b/u.test(q))return false;
  return currency&&(round||decimal&&numeric||precision&&/копе[ей]|\bcents?\b/u.test(q))||
    decimal&&(numeric||precision&&round||currency);
}

export function taskPlan(label,filter){
  const q=normalizeTask(label);
  const langs=langPatterns.filter(([,rx])=>rx.test(q)).map(([a])=>a);
  const ts=filter==='typescript'||filter==='ts'||/\b(?:typescript|tsx)\b/u.test(q);
  const js=!ts&&!langs.length&&/(?:^|\s)(?:на|в|для|через|using|with|in|for|via)\s+(?:javascript|js)\b|^(?:javascript|js)\s*[:.,–—-]/u.test(q);
  const wantsCLI=/\bcli\b|утилит[ауые]|консольн\p{L}* (?:программ|команд)|программ\p{L}* командной строки/u.test(q);
  let lang=packageRuntime(filter)??(wantsCLI&&!langs.length?'program':langs.length===1?langs[0]:ts&&!langs.length?'bun':js?'node':undefined);
  const scope=new Map();
  const add=(names,base)=>{
    let i=0;
    for(const name of names.split(' ')){
      const score=base-i++*35;
      scope.set(name,Math.max(scope.get(name)||0,score));
    }
  };
  const plain=words(q);
  const exclude=excludedTools(q);
  const multi=plain.length>1;
  const disable=blocked.test(q);
  const unsupported=/\b(?:dwg|dwf|rvt|sldprt|cdw|m3d|dgn|psd)\b/u.test(q);
  if(multi&&!disable&&!unsupported) {
    for(const [feature,order]of features)if(feature.test(q))add(order,1150);
    for(const [a,b,order]of qualified)if(a.test(q)&&b.test(q))add(order,1850);
    addDomains(q,lang,add);
    if(/\bsvg\b/u.test(q)){
      if(/\b(?:png|jpe?g|pdf|raster|render)\b|растров|рендер|растриз/u.test(q)&&
         !/\b(?:pdf|png|jpe?g)\s+(?:в|to|into)\s+svg\b/u.test(q))add('pymupdf',2320);
      else if(/постро|нарис|созда|сформир|сгенерир|векторн|\b(?:draw|creat\w*|generat\w*|export|write)\b/u.test(q)&&
              !/анализ|разобра|измер|длин|крив|пут[ьи]|\b(?:analy[sz]\w*|paths?|length|parse)\b/u.test(q))add('svgwrite',2150);
    }
    if(/\b(?:qr|qrcode)\b/u.test(q)){
      const decode=/распозна|проч[иет]|декод|извле[кч]|считат|читат|скан|\b(?:read|decode|scan|extract)\b/u.test(q);
      if(decode)add('zxing-cpp jsqr',2320);
      else if(/созда|сгенери|сдела|постро|получи|маркиров|\b(?:generate|make|create|encode|render)\b/u.test(q))
        add('qrcode segno',2170);
    }
    // A format name in a path, a ZIP code, or an OS version alone is not a task.
    // Respect the existing language filter, package exclusions and installed inventory.
    if(!lang||lang==='node'||lang==='bun'){
      const archive=/\b(?:unzip|zip)\b/u.test(q)&&
        (/распак|разархив|извлеч|сжать|упаков|упаковат|заархив|архив|содержим|собра\p{L}* zip|\b(?:pack|unpack|archive|extract|compress|decompress|unzip)\b/u.test(q)||
          /\bzip\b\s+(?:в памяти|in memory)|\bin.memory\s+zip\b/u.test(q))&&
        !/\bzip[ -]?(?:codes?|postal)\b|почтов\p{L}* индекс|\b(?:gzip|7zip|7z|zip64|encrypted|password)\b|парол|шифров/u.test(q);
      const legacy=/\b(?:(?:win(?:dows)?|cp)[ _-]?(?:125[0-8]|866)|koi8[ -]?[ru]|shift[ _-]?jis|iso[ _-]?8859[ -]?\d{1,2})\b/u.test(q)&&
        (/преобраз|кодиров|декод|перекод|прочит|текст|байт|\b(?:decode|encode|encoding|convert|transcode|bytes?|text)\b/u.test(q)||
          /^(?:node(?:\.?js)?|bun|typescript)\s+(?:(?:win(?:dows)?|cp)[ _-]?(?:125[0-8]|866)|koi8[ -]?[ru]|shift[ _-]?jis|iso[ _-]?8859[ -]?\d{1,2})$/u.test(q.trim()));
      if(archive)add('fflate',2030);
      if(legacy)add('iconv-lite',2020);
    }
    if(scope.has('xlsxwriter')&&/стил|сохрани\p{L}* формул|измен|правк|редактир|existing/u.test(q))add('openpyxl',2010);
    if(/(?:прочита|откры|read\b|load\b)/u.test(q)&&!/(?:стил|формул|измен|ячей|formula|style|cell)/u.test(q)&&scope.has('openpyxl'))add('python-calamine read-excel-file',1320);
    if(scope.has('scipy')&&/sparse|разреж/u.test(q))add('scipy',2070);
    if(leastSquares(q))add(boundedFit(q)?'scipy':'scipy numpy',2210);
    const stats=statsTask(q);
    if(stats&&(!lang||lang==='python'||lang==='bun'||lang==='node')){
      if(lang==='node'||lang==='bun'){
        if(stats==='moments')add('simple-statistics',2250);
        if(stats==='quantile')add('d3-array',2250);
      }else if(stats==='interval'||stats==='test')add('scipy',2250);
      else add('numpy',2250);
    }
    if(schemaInput(q)){
      // A data model or a generic JSON parser cannot validate an arbitrary schema.
      for(const k of ['pydantic','ijson','polars'])scope.delete(k);
      add('ajv jsonschema',2210);
    }
    // Keep the original file format and the requested operation. A geometry
    // algorithm alone cannot extract entities from an engineering drawing.
    if(scope.has('ezdxf')&&scope.has('shapely'))add('ezdxf dxf-parser',2170);
    if(/размерност|единиц\p{L}* измерен|единиц\p{L}*.{0,50}(?:^|[^\p{L}])(?:[кмг]?вт|[км]?па|кг|мм|кв|кгц|м[аa]|[kmg]?w|kg|hz)(?![\p{L}])/u.test(q)&&
       /конверт|пересчит|перев[ео]|провер|совместим|согласу|согласован|эквивалент|вырази/u.test(q))add('pint',1850);
    if(/powershell|pwsh|\bps[1md]\b/u.test(q)&&/скрипт|сценари|код|script|\.ps[m1d]|файл\p{L}*\s+powershell|powershell\s+file/u.test(q)&&
       !/подпис|сертификат|доверен|signature|certificate/u.test(q)&&
       /ошиб|синтакси|анализ|диагностик|провер|lint|syntax|errors?|check|analy[sz]e/u.test(q))add('psscriptanalyzer',1950);
    if(/\b(?:xls|ods)\b/u.test(q)&&!/\b(?:xlsx|xlsm)\b/u.test(q))add('python-calamine xlrd',2040);
    if(exactDecimal(q)&&!/(?:компиляц|ошибк\p{L}* типов|\btype.?check)/u.test(q))add('decimal.js',2100);
  }
  const queryWords=new Set(q.match(/@?[a-z0-9_]+[a-z0-9./_-]*/g)||[]);
  // TypeScript can name both a runtime dialect and a package. A request to
  // report the algorithm's version is not a request to install a compiler.
  if(multi&&ts&&!scope.has('typescript')&&!/(?:верси\p{L}*|пакет\p{L}*|библиотек\p{L}*|установ\p{L}*|version(?: of)?|package|install)\s+(?:пакет\p{L}* )?typescript\b|\btypescript\s+(?:package|version|верси\p{L}*)/u.test(q))
    queryWords.delete('typescript');
  const metadataTerms=new Set(taskTerms(q));
  const discovery=/библиотек|установлен\p{L}* (?:модул|команд|расширен|пакет|программ)|каким расширен|какой пакет|найди (?:модул|пакет|расширени)|(?:library|packages?|module|plugin|extension|installed|cli)\b/u.test(q);
  const requested=multi&&!disable&&!unsupported?requestedTools(label):undefined;
  let named=requested?.size===1?requested.values().next().value:undefined;
  // "через Python openpyxl" includes both the interpreter and a specific
  // package. A faster reader is a fallback only when the caller left it open.
  if(!named && !requested?.size && multi && !disable && !unsupported && !wantsCLI){
    const distinct=new Set();
    const via=/(?:^|\s)(?:через|с помощью|использу[йя]|via|using|use)\s+(?:python(?:3(?:\.\d+)?)?|node(?:\.js)?|bun|powershell|pwsh)\s*[:·-]?\s+[«"']?(@?[a-z0-9_]+[a-z0-9./_-]*)/gu;
    for(const m of q.matchAll(via)){
      const id=m[1].replace(/\.+$/u,'');
      if(!scope.has(id)||exclude.has(id)||noise.has(id)||/^(?:xlsx?|docx?|pdf|json|csv|xml|word|excel|com|html|sql|cli|windows)$/u.test(id))continue;
      if(/(?:не|not|without|never|avoid)\s*$/u.test(q.slice(0,m.index)))continue;
      distinct.add(id);
    }
    if(distinct.size===1)named=distinct.values().next().value;
  }
  const target=!disable&&!unsupported&&!wantsCLI&&!requested?.size&&
    (q==='acorn'&&lang==='node'?'acorn':moduleIntent(q));
  if(target&&!exclude.has(target)&&(!lang||['node','bun'].includes(lang)||lang==='python'&&target==='playwright')){
    named=target;
    if(!lang&&!langs.length)lang='node';
    scope.clear();
    add(target,3200);
  }
  // A request for FFmpeg frames names its binary, not the unrelated npm package.
  if(named==='ffmpeg'&&scope.has('imageio-ffmpeg'))named=undefined;
  if(multi&&!disable&&!unsupported&&!wantsCLI&&(!lang||lang==='python')&&
     !/(?:пакет|модул|установ|инсталл|удалить|\b(?:package|install|import|uninstall|module)\b)/u.test(q)){
    const solver=/\b(?:or-tools|cp-sat)\b(?![./-]\w)/u.test(q)&&!exclude.has('ortools');
    const ocr=/\btesseract\b(?![./-]\w)/u.test(q)&&!exclude.has('tesserocr');
    if(solver&&!ocr&&(!named||named==='or-tools'||named==='cp-sat'))named='ortools';
    if(ocr&&!solver&&(!named||named==='tesseract')&&
      /распоз|текст|изображен|цифр|скан|\b(?:ocr|images?|scann\w*|digits?|recogn\w*|text)\b/u.test(q))named='tesserocr';
  }
  const render=target==='playwright'||target==='puppeteer';
  if(render)for(const parser of ['powerhtml','beautifulsoup4','selectolax','@mozilla/readability','cheerio','jsdom'])exclude.add(parser);
  return {q,lang,ts,discovery,scope,queryWords,exclude,metadataTerms,disable,unsupported,multi,signals:querySignals(q),essential:q.match(essential)?.[0],named};
}
export function taskScore(task,name,usage,hint,rank) {
  const n=name.toLowerCase();
  if(rank===10000)return rank;
  if(task.disable||task.exclude.has(n)||usage&&task.exclude.has(usage.replace(/^import /,'').toLowerCase()))return -1;
  if(task.named===n)return Math.max(4500,rank);
  if(task.named&&['playwright','puppeteer','acorn'].includes(task.named))return -1;
  if(task.scope.has('jsonschema')&&['ijson','polars','pydantic','ajv-formats','ajv-errors','ajv-keywords'].includes(n))return -1;
  if(n==='jsonschema'&&task.scope.has(n)&&usage)return Math.max(rank,task.scope.get(n));
  if(task.queryWords.has(n)&&(n.length>2||n==='av')&&!noise.has(n)&&!task.scope.has(n)&&!task.unsupported)return Math.max(3000,rank);
  const pref=task.scope.get(n);
  if(!pref||!usage||!hint)return rank;
  return Math.max(rank,pref);
}

// Resolve explicit tasks before generic words such as "проверить" or "файл".
// "Version of the calculation" is often a property of the requested result.
// Keep explicit operations and references ahead of any third-party metadata.
// Only relax ranking for inferred workflow operations in a method request.
function ambiguousOperation(t,op){
  if(t.disable||t.unsupported||t.scope.size||t.signals.size<2||!t.multi)return false;
  if(!/^(?:object\.|checkpoint\.|table\.check$|engineering\.|calc\.|index\.)/u.test(op))return false;
  const q=t.q;
  if(q===op||/(?:^|[^\p{L}\p{N}_])(?:индекс\p{L}*|рецепт\p{L}*|макрос\p{L}*|объект\p{L}*|снимок|снимка|истори\p{L}*|(?:id|ref|recipe|checkpoint|snapshot|object|history|index)\b)/u.test(q))return false;
  if(/контрольн\p{L}* точк/u.test(q)&&/восстанов|сохран|загру|откр|возобнов|продолж|пере[йх]|удал/u.test(q))return false;
  if(/таблиц|по ключ|смет|итогов|полнот|происхождени|верси\p{L}* данных|дубл|дубликат|повторяющ|уникальн|пропуск|недостающ|\b(?:table|duplicate|missing|unique)\b/u.test(q))return false;
  return true;
}
function describesMethod(q){
  return /методик|алгоритм|метод\p{L}* расчет|верси\p{L}* (?:расчет|вычислен|формул|модел)|\b(?:algorithm|methodology|calculation version|method version)\b/u.test(q);
}
// A pure request to run a language has no package to discover. Use a closed
// vocabulary so that any new module, task verb or file returns to discovery.
// Do not cache queries, module metadata or the result of a previous choice.
const runWord=/^(?:выполни(?:ть|те)?|запус(?:к|ти(?:ть|те)?)|исполни(?:ть|те)?|вычисли(?:ть|те)?|посчита(?:й|ть|йте)|run|execute|evaluate|calculate|compute)$/u;
const runGlue=/^(?:код|кода|фрагмент|выражение|выражения|скрипт|пример|ячейку|в|на|для|через|используя|in|on|using|the|code|script|snippet|expression|inline)$/u;
// Extra words are allowed only for in-memory scalar/sequence operations.
// A domain, module name, format or unrecognised token still reaches the catalog.
const scalarVerb=/^(?:длин[ауы]|количеств[оа]|сумм[ауые]|сложение|разност[ьи]|произведени[ея]|среднее|минимум|максимум|lengths?|count|sum|product|difference|average|minimum|maximum)$/u;
const scalarNoun=/^(?:строк[аиу]?|символ(?:ов|ы)?|элемент(?:ов|ы)?|слов[а]?|списк[аеу]?|список|массив[аеу]?|целых|целые|числа|чисел|число|значений|значения|strings?|characters?|lines?|items?|elements?|words?|lists?|arrays?|integers?|numbers?|values?)$/u;
const placement=/(?:^|\s)(?:один раз|в памяти|без (?:файл(?:ов|а)?(?: на диске)?|сохранения файла)|без записи на диск|in memory|once|without (?:files?|writing (?:to )?disk))(?=\s|[.!]?$)/gu;
function onlyRuntime(q,lang){
  let run=false,language=false,op=false,noun=false;
  // Strip only whole, affirmative placement qualifiers. Never strip "не" or a package.
  const simple=q.replace(placement,' ').trim().replace(/[.!]$/,'');
  for(const token of simple.split(/\s+/u)){
    if(runWord.test(token))run=true;
    else if(scalarVerb.test(token))op=true;
    else if(scalarNoun.test(token))noun=true;
    else if(runGlue.test(token)||token==='из'||token==='of'||token==='a'||/^[0-9+\-*/().]+$/u.test(token))continue;
    else if(token===lang||lang==='bun'&&/^(?:ts|typescript|js|javascript)$/u.test(token)||
            lang==='node'&&/^(?:js|javascript|node\.?js)$/u.test(token)||
            lang==='python'&&/^(?:py|python3)$/u.test(token)||lang==='powershell'&&token==='pwsh')language=true;
    else return false;
  }
  return language&&run&&op===noun;
}
export function preferNative(t,field,ops){
  const {q,scope,lang,ts}=t;
  const first=Object.keys(ops)[0];
  const op=name=>({kind:'operation',op:name});
  const run=language=>({kind:'runtime',language,...(ts&&language==='bun'?{source_type:'typescript'}:{})});
  if(q===first)return op(first);
  // Comparing run times is not a request to reload an object or checkpoint.
  if((first==='object.list'||first==='checkpoint.get')&&
     /времен|врем[яе]|задерж|производительн|ускорен|\b(?:runtime|latency|benchmark|timings?)\b/u.test(q)&&
     !/контрольн\p{L}* точк|объект|истори\p{L}* верси|верси\p{L}* данных|\b(?:object|checkpoint|history|snapshot|id)\b/u.test(q))
    return null;
  // Package versions are not the impact of a change on an indexed project.
  // Leave selection to the catalog (including explicitly scoped projects).
  if(first?.startsWith('index.')&&/зависимост|пакет|библиотек|модул|\b(?:module|package|library|dependency|dependencies)\b/u.test(q)&&
     /верси|импорт|подключ|загруз|\b(?:version|import|load)\b/u.test(q)&&
     !/индекс|затрон|влиян|последств|\b(?:index|affected|impact)\b/u.test(q))return null;
  if(lang==='program'||t.discovery&&!t.disable)return null;
  if(!scope.has('decimal.js')&&(!lang||lang==='python')&&/сумм|сложи|произведен|средн|квадрат|multiply|sum\b/u.test(q)&&
     /небольш\p{L}* (?:спис|массив)|нескольк\p{L}* чис|пара чис|маленьк\p{L}* (?:спис|массив)|(?:^|\s)\d{1,2} (?:целых )?чис|short array|small list/u.test(q)&&
     !/\b(?:numpy|polars|csv|xlsx|pdf)\b|погрешн|денеж|точност/u.test(q))return run(lang||'node');
  if(lang==='powershell'&&field?.name==='language'&&/\b(?:get|test|select|set|out|new|add|remove|write|read|start|stop|measure|convert(?:to|from)?)-[a-z]+\b/u.test(q)&&
     /(?:выполн|запусти|(?:^|\s)(?:run|execute)\b)/u.test(q)&&
     !/статическ|псевдоним|скрипт|синтаксис|не (?:выполн|запус)|без (?:запуска|выполнения)|without (?:running|executing)|lint|script|alias|syntax|analy[sz]/u.test(q))
    return run(lang);
  if(scope.has('psscriptanalyzer')&&/псевд[ао]ним|статическ|не (?:запуская|выполняя)|без (?:запуска|выполнения|исполнения)|without (?:running|executing)|lint|alias|синтаксис|syntax/u.test(q))return null;
  if(scope.has('microsoft.powershell.threadjob')&&!/job_id|идентификатор|дождат|ожидан|получить вывод/u.test(q))return null;
  if(field&&!['catalog','language','code','script_path'].includes(field.name))return {kind:'field',name:field.name};
  if(field?.name==='script_path'&&(!scope.has('psscriptanalyzer')||/запуст|выполн|run |execute /u.test(q)))return {kind:'field',name:field.name};
  if((!lang||lang==='node')&&!/индекс|рецепт|\b(?:index|recipe)\b/u.test(q)){
    const git=/\bgit\b/u.test(q)&&field?.name==='code';
    const rg=/\b(?:rg|ripgrep)\b/u.test(q)&&field?.name==='code'||
      /поиска|най[дт]|ищи|\b(?:search|find)\b/u.test(q)&&/буквальн|строк\p{L}* текст|регулярн\p{L}* выражен|\b(?:literal|regex)\b/u.test(q)&&
      /(?:исходн|нескольк|тысяч|множест|всех|дерев)|\b(?:source files|many files|directory)\b/u.test(q)&&
      /файл|каталог|папк|\b(?:files|directory)\b/u.test(q);
    if(git!==rg&&(git||rg)&&!/не использ|(?:^|\s)(?:без|кроме|avoid|without)\s+(?:git|rg|ripgrep)\b/u.test(q))
      return {...run('node'),program:git?'git':'rg'};
  }
  if((!lang||lang==='powershell')&&/\b(?:cim|wmi)\b/u.test(q)&&/\bwin32_[a-z0-9_]+\b/u.test(q)&&
     /получ|уточн|прочи|узна|покаж|провер|\b(?:get|query|read|show|fetch|list)\b/u.test(q)&&
     !/(?:^|\s)(?:без|кроме|не|нельзя|запрещ|without|except|avoid|not|no|never)\s/u.test(q))return run('powershell');
  if((!lang||lang==='powershell')&&field?.name==='language'&&/\bcom\b/u.test(q)&&
      /\b(?:excel|word|outlook|powerpoint|comobject)\b/u.test(q))return run('powershell');
  if(t.disable)return run(lang||'node');
  if(lang&&!scope.size&&!t.named&&!t.unsupported&&onlyRuntime(q,lang))return run(lang);
  if(/\bjson\b/u.test(q)&&!/^\s*json\s*$/u.test(q)&&field?.name!=='catalog'&&
     !/схем|валид|сравн|разниц|различи|diff|schema|stream|поточ|больш|огромн|jsonl|ndjson|построч|памят|гигабайт|[гg][бb]\b/u.test(q)&&
     /маленьк|небольш|прост\p{L}* |из строки|в строку|сериализ|строк\p{L}* json|из словаря|объект|small|stringify/u.test(q))
    return run(lang||'node');
  if(/\b(?:git|rg|ripgrep)\b/u.test(q)&&field?.name==='code')return run(lang||'node');
  if(first==='object.list'&&/истори\p{L}* верси|version history/u.test(q))return op(first);
  const topic=/индекс\p{L}* проект|в индекс|по индекс|рецепт|контрольн\p{L}* точк|(?:code mode|mcp|snapshot|checkpoint|recipe|index)\b|происхождени/u;
  const withoutMcp=/(?:без|не использ\p{L}*|без использования|without|avoid|do not use)\s+(?:(?:[\p{L}\p{N}._-]+)\s+){0,2}mcp\b/u;
  if(first&&topic.test(q)&&!withoutMcp.test(q))return op(first);
  if(scope.has('decimal.js')||scope.has('jsonschema')||scope.has('scipy')&&leastSquares(q))return null;
  if(!lang&&field?.name!=='catalog'){
    if(actions.query.test(q)&&!/форматир|линтер|синтакс|parse|format|валидац/u.test(q))return op('query');
    const tables=/\b(?:csv|xlsx?|tsv|excel|table|tables|rows?)\b|таблиц|строк\p{L}* по ключ/u.test(q);
    // Keyed comparisons are resolved once, in the same lookup for single and batch help.
    if(tables&&actions.tableDiff.test(q)&&!actions.tableCheck.test(q)&&
       /\b(?:before|after)\b/u.test(q)&&!/колон|столб|column|не сравн|without compar|нечетк|fuzzy/u.test(q))return op('table.diff');
    if(tables&&actions.tableCheck.test(q))return op('table.check');
    if(/^document\./.test(first)&&/(?:^|\s)(?:редакци\p{L}*|дв(?:а|е|ух|умя)\s+(?:верси|документ)|провер\p{L}* извлечени|verify|revisions?)/u.test(q))return op(first);
    const document=/\b(?:pdf|docx|xlsx|xls|pptx|document|ocr)\b|скан|документ/u.test(q);
    const complex=[...scope.values()].some(score=>score>=1560);
    if(document&&actions.docRead.test(q)&&!complex&&!/формул|стил|вложени|геометр|таблиц\p{L}* из pdf/u.test(q)&&!t.unsupported)return op('document.read');
    if(/\b(?:sha\d+|sha-\d+|md5|hash|checksum)\b|контрольн\p{L}* сумм|хеш\p{L}* файл/u.test(q))return run('node');
  }
  if(!scope.size&&lang==='powershell'&&field?.name==='language'&&/командлет|(?:^|\s)[a-z]+-[a-z]+/u.test(q))return run('powershell');
  if(!scope.size&&lang&&!t.unsupported&&(t.disable||field?.name!=='catalog')&&
     /встроенн|стандартн|командлет|node:|nodeRepl|без зависимостей|файл по пути|верси\p{L}* (?:python|node|bun|powershell)/iu.test(q))return run(lang);
  if(!scope.size&&first&&/^(?:profile|doctor|kit|api|view|(?:object|snapshot|checkpoint|recipe|index|engineering|calc)\.)/.test(first)&&
     /вызов|подключен|доктор|диагност|врем[яе]|сохраненн|объект|контрольн|верси[ию]|переменн|снимок|рецепт|обновить|пересчит|ведомост|смет|итог|показать|таблиц|код ячейк|^api$/u.test(q)&&field?.name!=='catalog')return op(first);
  return null;
}

// The result is advice, not a code generator. A caller with an existing
// source still supplies that source, its session and any output budget.
function planAdvice(root,p,match,topics){
  if(match.inspection){
    if(p.language!==undefined&&!validSearchRuntime(p.language))throw Error('Неизвестная среда для подбора. Сверьте language и список op:"doctor".');
    const {name,language,analysis,advice,fallback,check,preflight,source_type,builtinOnly}=match.inspection;
    const requested=packageRuntime(p.language);
    if(requested&&requested!==language&&requested!==analysis.target){
      match.field.hint='Уточните среду для статического разбора. Не исполняйте файл.';
      return;
    }
    const runtime=note=>({kind:'runtime',language,analysis,advice:note,...(check&&{check,preflight:preflight||{op:'doctor',language}})});
    if(!name)return runtime(advice);
    const unavailable=(probe=false)=>{
      // Keep a precise lookup on a catalog miss. A project may already have
      // the parser, but a near-name or a package for another host won't do.
      const desired=probe?{name,language,analysis,advice,...(source_type&&{source_type})}:undefined;
      if(fallback)return {...runtime(fallback),...(desired&&{projectCandidate:desired})};
      if(desired)match.field.projectCandidate=desired;
      match.field.hint='Доступность совместимого анализатора не подтверждена. Прочитайте исходник как текст без запуска.';
    };
    if(!root||builtinOnly)return unavailable();
    const task=taskPlan(name,language);
    return {lookup:{query:name,language},resolve:candidate=>{
      if(!candidate||candidate.kind==='install'||candidate.language!==language||
         candidate.name?.toLowerCase()!==name.toLowerCase())return unavailable(true);
      return versionedAnalysis({...finishAdvice(task,match,null,candidate),analysis,advice,...(source_type&&{source_type})});
    }};
  }
  if(!root||p.topic!=null||match.hostTool||match.route||match.field?.sourceText||match.field?.pathRequired||Object.hasOwn(topics,p.query))return;
  if(p.language!==undefined&&!validSearchRuntime(p.language))throw Error('Неизвестная среда для подбора. Сверьте language и список op:"doctor".');
  if(!/[a-zа-яё0-9]/iu.test(p.query)||/[\p{C}\u2028\u2029]/u.test(p.query))return;
  if(match.domain){
    const {language,name,advice}=match.domain;
    const runtime={kind:'runtime',language,advice};
    if(!name)return runtime;
    const task=taskPlan(name,language);
    return {lookup:{query:name,language},resolve:candidate=>{
      if(candidate?.name?.toLowerCase()===name&&candidate.kind!=='install'&&candidate.language===language)
        return {...finishAdvice(task,match,null,candidate),advice};
      // The project can have the requested tool even if the shared catalog
      // lacks it. Keep its exact distribution and host through the probe.
      match.field.projectCandidate={name,language,advice};
      if(name==='exceljs')return {...runtime,missing:name,advice:'ExcelJS не подтверждён в этой среде. Проверьте проект. Для обычной записи таблицы доступна table.write.'};
      return;
    }};
  }
  if(match.control)return match.intent?{kind:'operation',op:match.intent,...(match.shadow&&{shadow:true}),
    ...(match.versionOnly&&{versionOnly:true}),...(match.ocr&&{ocr:match.ocr})}:undefined;
  if(match.runtime)return match.runtime;
  // A mention of a script is not sufficient to choose a language.
  const inlineScript=match.field?.name==='script_path'&&
    !/\bscript_path\b/iu.test(p.query)&&requestRun.test(p.query.toLowerCase())&&
    !(p.query.match(/\.[a-z0-9]+(?=$|[^\p{L}\p{N}_])/giu)??[]).some(ext=>nativeScriptLanguage('entry'+ext));
  const localOnly=match.field?.name==='catalog'&&/(?:^|\s)без установки пакетов(?=$|[.,;:\s])/iu.test(p.query)&&
    !/\bcatalog\b|подбери|найди|библиотек|доступн/iu.test(p.query)&&requestRun.test(p.query.toLowerCase());
  if(!match.field||['language','code'].includes(match.field.name)||inlineScript||localOnly){
    const files=new Set();
    const named=p.language===undefined||p.query.includes('.')?namedRuntime(p.query,files):undefined;
    const runtime=p.language??named;
    if(files.size>1&&!files.has('script_path'))return;
    // The suffix alone cannot turn reading a SQL source into executing a query.
    if(files.has('sql')&&(named!=='sql'||runtime!=='sql'))return;
    // A query extracted from a script may be only one of many statements.
    // In this case the client must supply just the selected SQL text.
    if(files.has('sql')&&/(?:запрос\p{L}*\s+(?:из|в)\s+|\b(?:statement|query)\s+(?:in|from)\s+)/iu.test(p.query))
      return {kind:'operation',op:'query'};
    if(!files.size&&/\.sql(?:[./\\?#]|$)/iu.test(p.query)&&!named)return;
    const detected=p.language===undefined&&/[;(~|$]/u.test(p.query)?syntaxChoice(p.query):undefined;
    if(detected==='conflict')return;
    if(!p.language&&/(?:перев[ео](?:д|ст)|перепиш|перепис|портир|транслир|\b(?:rewrite|port|translate|transpile|convert)\b)/iu.test(p.query)&&
        /(?:^|\s)(?:с|из|from)\s+\S+.*\s(?:на|в|to|into)\s/iu.test(p.query))return;
    if(runtime&&detected&&runtime!==detected)return;
    const language=runtime??detected;
    // A bare .m could be Octave, MATLAB or Objective-C. Never map the
    // surrounding words to an unrelated package when the request is to run it.
    if(!language&&p.language===undefined&&/\.[mM](?![\p{L}\p{N}_.])/u.test(p.query)&&
       requestRun.test(p.query.toLowerCase())&&!langPatterns.some(([,rx])=>rx.test(p.query.toLowerCase())))return;
    if(language==='query')return {kind:'operation',op:'query'};
    if(detected==='typescript')return {kind:'runtime',language:'bun',source_type:'typescript'};
    if(detected&&['node','powershell','python'].includes(detected))return {kind:'runtime',language:detected};
    if(extraLanguages.includes(language)){
      const file=files.has(language)||files.has('m')&&['matlab','octave'].includes(language);
      return {kind:'runtime',language,check:'doctor',preflight:{op:'doctor',language},...(file&&{file:true})};
    }
  }
  if(match.explicit&&!p.language)return {kind:'operation',op:match.intent};
  const task=taskPlan(p.query,p.language);
  // A literal grammar name cannot be satisfied by a prefix match. In
  // particular, the JavaScript grammar does not parse Java.
  if(/^tree[-_]sitter[-_][a-z0-9_-]+$/iu.test(p.query.trim())){
    const name=p.query.trim().toLowerCase().replaceAll('_','-');
    return {lookup:{query:name,language:task.lang},resolve:candidate=>
      candidate?.name?.toLowerCase().replaceAll('_','-')===name?finishAdvice(task,match,null,candidate):undefined};
  }
  if(match.field?.name==='script_path'&&!task.unsupported&&!task.named&&
     /(?:^|\s)(?:выполн|запуст|запуск|исполни|run\b|execute\b)/iu.test(p.query)&&
     !/(?:не |без )(?:выполн|запус|испол)|\b(?:without(?!\s+(?:saving|writing|modifying|changing|editing|overwriting)\b)|never|not|don't)\b|(?:^|\s)(?:из|с(?! сохранением )|from) .{1,40} (?:на|в|to|into) /iu.test(p.query)){
    const suffixes=[...p.query.matchAll(/\.([a-z0-9]+)(?=$|[\s"»'’),;:!?])/giu)].map(m=>m[1].toLowerCase());
    const files=suffixes.filter(x=>nativeScriptLanguage('entry.'+x)||guestLanguage('entry.'+x));
    if(files.length===1){
      const ext=files[0], base=nativeScriptLanguage('entry.'+ext);
      const language=task.lang??base;
      if(base&&(language===base||base==='node'&&language==='bun'))
        return {kind:'runtime',language,file:true,...(base==='bun'&&{source_type:'typescript'})};
    }
  }
  if(!task.lang&&!task.named&&!task.discovery&&!task.scope.size&&
     /\bbootstrap\b/u.test(task.q)&&/\b(?:ci|pipeline|toolchain|build|frontend|css|html)\b/u.test(task.q))return;
  // A runtime named only in an exclusion is not a request for that runtime.
  if(task.lang&&[...task.exclude].some(v=>packageRuntime(v)===task.lang||
     langPatterns.some(([k,pattern])=>k===task.lang&&pattern.test(v))))return;
  if(task.named&&!task.exclude.has(task.named)&&!match.field?.name?.match(/^(?:edit|job_ids?|load_parts|save_as|save_source)$/u)){
    return {lookup:{query:task.named,language:task.lang},resolve:candidate=>
      candidate&&candidate.name?.toLowerCase()===task.named?finishAdvice(task,match,null,candidate):undefined};
  }
  const explicitLibrary=task.scope.has('bpy')||[...task.queryWords].some(v=>task.scope.has(v));
  if(match.intent&&!task.lang&&!task.disable&&!task.unsupported&&
     (!task.discovery||match.intent==='kit')&&!explicitLibrary)return {kind:'operation',op:match.intent,...(match.audit&&{audit:true})};
  const decision=preferNative(task,match.field,match.operations);
  if(decision?.kind==='field')return;
  if(decision&&!(decision.kind==='operation'&&ambiguousOperation(task,decision.op)))return decision;
  if(!task.q.trim())return;
  return {lookup:{query:p.query,language:task.lang},resolve:candidate=>finishAdvice(task,match,decision,candidate)};
}
function finishAdvice(task,match,decision,candidate){
  // An ambiguous workflow hint can be displaced by a real metadata match.
  // A similarity hit, an unrelated distribution or a single popular word cannot.
  if(decision&&candidate?.signal!=='metadata'){
    if(!describesMethod(task.q))return decision;
    candidate=undefined;
  }
  if(candidate?.kind==='install')return task.ts&&candidate.language==='bun'?{...candidate,source_type:'typescript'}:candidate;
  if(candidate){
    const {name,language,usage,version,mode,purpose,signal,relative_path,store,package:owner,interpreter}=candidate;
    return {kind:language==='program'?'program':'library',language,name,version,
      ...(language==='bun'&&task.ts?{source_type:'typescript'}:{}),
      ...(mode&&{mode}),...(usage&&{usage}),...(purpose&&{purpose}),
      ...(relative_path&&{relative_path,...(store&&{store}),...(owner&&{package:owner}),...(interpreter&&{interpreter})}),...(signal&&{signal})};
  }
  if(decision&&!task.lang)return null;
  if(!task.discovery&&task.lang&&task.lang!=='program'&&!task.unsupported&&!task.scope.size&&match.field?.name!=='catalog')
    return {kind:'runtime',language:task.lang,...(task.ts&&task.lang==='bun'?{source_type:'typescript'}:{})};
  return null;
}

// A caller can pass these typed routing arguments without constructing a
// command from usage strings. Never propagate package metadata as arguments.
function withLaunch(pick){
  if(!pick||pick.check)return pick;
  if(pick.kind==='operation'){
    if(pick.op==='document.read'&&['always','auto'].includes(pick.ocr))return {...pick,launch:{op:pick.op,inputs:{ocr:pick.ocr}}};
    if(pick.op==='table.diff'&&pick.audit)return {...pick,launch:{op:pick.op,inputs:{audit:true},yield_after_ms:15000}};
    if(pick.op==='profile'&&pick.versionOnly)return {...pick,launch:{op:'profile',inputs:{limit:0}}};
    if(pick.op==='doctor'&&pick.shadow)return {...pick,launch:{op:pick.op,inputs:{language:'python'}}};
    return {...pick,launch:{op:pick.op}};
  }
  if(!['runtime','library'].includes(pick.kind))return pick;
  const {language,source_type,mode}=pick;
  if(!['python','powershell','node','bun'].includes(language))return pick;
  return {...pick,launch:{language,...(language==='bun'&&source_type==='typescript'&&{source_type}),
    ...(mode==='isolated'&&{mode})}};
}
export async function chooseTasks(root,items,topics,onLibrary){
  const pending=new Map();
  const indices=[];
  const plans=items.map(({p,match},i)=>{
    const result=planAdvice(root,p,match,topics);
    if(result?.lookup){
      const k=JSON.stringify([result.lookup.query,result.lookup.language]);
      if(!pending.has(k))pending.set(k,{index:pending.size,request:result.lookup});
      indices[i]=pending.get(k).index;
    }
    return result;
  });
  if(!pending.size)return plans.map(withLaunch);
  const exact=x=>x.match.inspection||x.match.domain?.name;
  onLibrary?.(items.some(exact)?items.map((x,i)=>exact(x)&&plans[i]?.lookup||x.p):undefined);
  const {lookupTasks}=await import('./native-package-catalog.mjs');
  const matches=await lookupTasks(root,[...pending.values()].map(v=>v.request));
  return plans.map((entry,i)=>withLaunch(entry?.lookup?entry.resolve(matches[indices[i]]):entry));
}
export async function chooseTask(root,p,match,topics,group){
  const plan=planAdvice(root,p,match,topics);
  if(!plan?.lookup)return withLaunch(plan);
  const {lookupTasks}=await import('./native-package-catalog.mjs');
  const read=requests=>lookupTasks(root,requests);
  const candidate=group ? await group(plan.lookup,read) : (await read([plan.lookup]))[0];
  return withLaunch(plan.resolve(candidate));
}
// Only suggest inspection. Package metadata cannot supply runnable source or new instructions.
export function environmentAdvice(pick) {
  if(pick.kind!=='library'||!pick.version)return '';
  if(pick.language==='powershell'&&pick.name?.toLowerCase()==='importexcel')
    return 'Если загрузка ImportExcel требует реестр, проверьте командлеты и сам модуль отдельно. Для XLSX в памяти можно загрузить EPPlus.dll из ModuleBase проверенной версии и работать с ExcelPackage.';
  if(pick.language==='node'&&pick.mode==='isolated')return 'Сохраните mode:"isolated" из selection.launch. Используйте console.log и args. Проверьте импорт и версию до основной задачи.';
  if(pick.language==='node')return 'Для импорта используйте usage. Версия в каталоге. createRequire из рабочей папки может не найти модуль Native.';
  if(pick.language==='bun')return 'Используйте usage и версию из каталога. В REPL вместо import.meta — Bun.resolveSync с process.env.NODE_PATH.';
  return '';
}
export function usageAdvice(pick) {
  if(pick.advice)return pick.advice;
  if(pick.signal==='spelling')return 'Возможно, в запросе опечатка. Это установленный пакет с похожим именем. Сверьте назначение перед импортом. Не используйте совпадение для установки.';
  if(pick.kind!=='library'||pick.signal!=='metadata')return '';
  const probe={node:'экспорты модуля',bun:'экспорты модуля',python:'открытые функции и сигнатуры',powershell:'экспортируемые команды и параметры'}[pick.language];
  return probe?'Совпадение по описанию. Следующий вызов Native — language="'+pick.language+'". Проверьте импорт, '+probe+'. Если подходит, используйте модуль и укажите проверенную версию.':'';
}

export function choiceText(x,topics) {
  if(x.kind==='operation'&&x.op==='document.read'&&x.ocr)return 'document.read — добавьте path и нужные страницы к selection.launch.inputs. Сохраните ocr="'+x.ocr+'". Сверьте issues, координаты и уверенность распознавания. Строки OCR не задают структуру таблицы.';
  if(x.kind==='install')return 'В каталоге совпадений нет. Есть кандидат в описи · '+x.language+' · '+x.name+' '+x.version+
    '. Если установка разрешена, проверьте менеджер. В следующем вызове передайте title и поле catalog (query="'+x.name+'", language="'+x.language+'", manager=true) без op и code.';
  if(x.kind==='operation'&&x.shadow)return 'doctor — сохраните inputs.language="python". Проверьте languages.python.local_files без импорта файлов проекта.';
  if(x.kind==='operation'&&x.versionOnly)return 'profile — передайте inputs:{limit:0}. Сравните connection.active и connection.installed.';
  if(x.kind==='operation'&&x.audit)return x.op+' — добавьте before, after и key к selection.launch.inputs. Сохраните audit:true, проверьте ok и issues.';
  if(x.kind==='operation')return x.op+' — '+topics[x.op];
  const value=x.language+(x.source_type?' · '+x.source_type:'')+(x.mode?' · '+x.mode:'');
  if(x.kind==='runtime')return 'Среда · '+value+(x.check||x.file||x.program||x.advice?'\n'+runtimeAdvice(x):'');
  return [value+' · '+x.name+(x.version?' '+x.version:'')+(x.purpose?' — '+x.purpose:''),
    x.usage??x.relative_path,usageAdvice(x)||(x.signal?'Совпали термины описания. Проверьте назначение и импорт перед применением.':''),environmentAdvice(x)].filter(Boolean).join('\n');
}

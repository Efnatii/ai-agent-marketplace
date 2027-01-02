// Resolve the object before taking a generic action such as "show", "list"
// or "read". No query fragment becomes a path, script or shell argument.
import {blocked,excludedTools,requestedTools,moduleIntent} from './native-search-language.mjs';

const field = hint=>({control:true,field:{name:'catalog',hint},operations:{}});
const queryVerb=/посмот|показ|покаж|выве|выво|получ|список|перечисл|провер|проверь|най[тд]|прочит|узна|определ|считат|сведен|сколько|занима|запущен|\b(?:read|check|show|get|find|list|enumerate|inspect|which|running|display)\b/u;
const windowsVerb=/останов|отключ|удал|перезапус|перезапуст|заверш|обнови|изменить|изменяй|установи|очисти|включи|\b(?:kill|stop|restart|disable|delete|remove|modify|set|enable|clear|install)\b/u;
const artifact=/\.(?:json|csv|xml|txt|md|html?|log|xlsx?|pdf|ps1|py|sql)\b|таблиц|из (?:файла|документа|записи)|исходни[кч]|\b(?:from (?:the )?(?:file|document|table)|source code)\b/u;
const systemQueries=[
    [/(?:служб|сервис\p{L}* windows|\bservices?\b)/u,
        'Get-Service для состояния служб. Для PID читайте Win32_Service через Get-CimInstance (ProcessId).'],
    [/\b(?:usb|pnp)\b|usb-устройств/u,
        'Сверьте наличие Get-PnpDevice и фильтруйте подключённые устройства по InstanceId.'],
    [/журнал\p{L}* (?:событи|windows)|событи\p{L}* (?:из )?(?:журнал|windows)|\b(?:event logs?|event viewer|windows events?)\b/u,
        'Get-WinEvent с FilterHashtable, диапазоном времени и ограничением числа записей.'],
    [/\b(?:hklm|hkcu|hkcr|hku|hkcc|hkey_\w+)\b|реестр|\bregistry\b/u,
        'Для чтения используйте Get-ItemProperty -LiteralPath или Get-ChildItem. Проверьте ветвь, разрядность и наличие ключа.'],
    [/(?:занима|слуша|использу|процесс|соединен|подключен|открыт|кто|\b(?:listen\w*|using|uses|process|bound|connections?)\b).*(?:порт|\bports?\b)|\b(?:tcp|udp)\b.*(?:порт|\bports?\b)|(?:порт|\bport\b)\s*\d+.*(?:зан|слуша|процесс|\b(?:used|owner|process)\b)/u,
        'Get-NetTCPConnection или Get-NetUDPEndpoint по протоколу и локальному порту. Сверьте OwningProcess с Get-Process.'],
    [/(?:процесс|рабоч\p{L}* набор|\b(?:process(?:es)?|pid|working set)\b)/u,
        'Get-Process по имени или Id. Для памяти используйте WorkingSet64 и явно укажите единицы.']
];

const media=/\b(?:mp4|m4v|mkv|avi|mov|webm|video|videos)\b|виде[оа]|ролик/u;
const metadata=/метаданн|длительност|продолжительност|разрешени[ея]|частот\p{L}* кадр|размер\p{L}* (?:кадра|видео)|кодек|\b(?:metadata|fps|resolution|frame rate|duration|video codec|dimensions)\b/u;
const pdfFromHtml=/(?:\bhtml?\b|веб-страниц\p{L}*).{0,60}(?:(?:в|как|to|into|as|->|→)\s+(?:формат\p{L}* )?\.?pdf\b)|\bpdf\b.{0,32}(?:из|from)\s+\.?(?:html?\b|веб-страниц)/u;
const scan=/(?:^|[\s/.-])скан(?:[аоуеы]|ирован|[,.?!\s]|$)|\b(?:ocr|scan(?:ned|s)?)\b|распозна\p{L}* (?:текст|таблиц|надпис|(?:все )?страниц|pdf\b)/u;
const extraction=/извлек|извлеч|счита|прочит|прочт|разобра|распозна|получи|нужен ocr|таблиц|текст|\b(?:ocr|read|extract|recognize|parse|table|text)\b/u;
export function localTask(q,p,topics){
    if(!/\b(?:windows|win32|win10|win11|powershell|pwsh|pid|hklm|hkcu|hkcr|hku|hkcc|hkey_\w+|mp4|m4v|mkv|avi|mov|webm|video|videos|pdf|ocr|authenticode)\b|виндовс|реестр|видео|ролик|подпис/u.test(q))return;
    if(/\b(?:mcp|native|code_ref|job_id|session_id|recipe|profile|snapshot|checkpoint|api|docs)\b|повтор\p{L}* (?:запуск|вызов)|справк\p{L}* по|открыт\p{L}* вкладк|подключенн\p{L}* окн/u.test(q))return;
    const host=({javascript:'node',js:'node',ts:'bun',typescript:'bun'})[p.language]??p.language;
    if(/синтакс|статическ\p{L}* анализ|линтер|псевдоним|\b(?:syntax|lint|ast|psscriptanalyzer|static analysis|aliases)\b/u.test(q))return;
    const excluded=excludedTools(q),requested=requestedTools(q);
    const route=(language,name,advice)=>{
        if(host&&host!==language||requested.size&&!requested.has(name))return;
        if(excluded.has(language)||name&&(excluded.has(name)||blocked.test(q)))
            return field('Сверьте ограничения задачи и доступные средства. Установка не запрошена.');
        return {domain:{language,name,advice},field:{name:name?'catalog':'language',hint:advice},operations:{}};
    };
    if(/\bpdf\b/u.test(q)){
        if(pdfFromHtml.test(q)&&!/\b(?:wkhtmltopdf|weasyprint|firefox|webkit|pdfkit|reportlab|jspdf)\b|без (?:запуска )?браузер|\bwithout (?:a )?browser\b/u.test(q)){
            const lib=moduleIntent(q);
            if(lib==='playwright'||lib==='puppeteer')return route(host==='python'||/\bpython\b/u.test(q)?'python':'node',lib,
                'Для печати HTML в PDF проверьте '+lib+' и Chromium, затем page.pdf. Сверьте формат листа, стили печати и загрузку шрифтов. Не открывайте вкладки пользователя.');
        }
        if(topics['document.read']&&!host&&!requested.size&&scan.test(q)&&extraction.test(q)&&
           !/сравн|сопостав|провер|качест|отчет о|различ|верифиц|пакет|библиотек|установ|без (?:использования )?(?:ocr|распозна)|не (?:распозна|использу)|\b(?:compare|verify|quality|check|without|no|disable|install|tesseract|rapidocr|pdfplumber|pymupdf|python|node|bun)\b/u.test(q)){
            const ocr=/принудительн|даже при наличии|все страниц|кажд\p{L}* страниц|\b(?:force|always|all pages|every page)\b/u.test(q)?'always':'auto';
            return {intent:'document.read',control:true,ocr,operations:{'document.read':topics['document.read']}};
        }
    }
    if(media.test(q)&&metadata.test(q)&&!/\b(?:ffprobe|ffmpeg|opencv|mediainfo|fluent-ffmpeg|javascript|node|bun|powershell|ts|typescript)\b|сравн|монтаж|перекодируй|изменить|размер файла|объем файла/u.test(q))
        return route('python','av','Считайте метаданные контейнера через av.open и streams.video. Проверьте duration, time_base, average_rate и размер кадра. Закройте контейнер. Отсутствующие значения не заменяйте нулями.');
    if(!(queryVerb.test(q)||/что (?:находится|содержится)|\bwhat(?:'s| is) in\b/u.test(q))||artifact.test(q)||windowsVerb.test(q.replace(/без изменени|не изменяй|without changing/gu,''))||
       /\b(?:python|cmd|wmic|javascript|node|bun|linux|macos|wsl|psutil|typescript|ssh|rest|csv|xlsx|sql|pdf)\b|написать скрипт|по документации|из выгрузки|сравн|поддержк/u.test(q))return;
    if((/цифров\p{L}* подпис|подпис[ьи]|\bauthenticode\b|\bdigital signature\b/u.test(q))&&
       /\.(?:exe|dll|msi|sys|cat|ocx)\b|\bauthenticode\b/u.test(q))
        return route('powershell',undefined,'Проверьте Get-AuthenticodeSignature -LiteralPath. Сверьте Status и издателя без запуска файла.');
    if(!/\b(?:windows|win32|win10|win11|powershell|pwsh|hklm|hkcu|hkcr|hku|hkcc|hkey_\w+)\b|виндовс/u.test(q))return;
    for(const [pattern,advice] of systemQueries)if(pattern.test(q))return route('powershell',undefined,advice);
}

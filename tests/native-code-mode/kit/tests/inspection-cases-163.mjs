// Preserve the 1.0.62 corpus. The additional requests are synthetic and never opened.
import {checks as baseline, verdict as previousVerdict, key} from './inspection-cases-162.mjs';
export const checks=[...baseline];
const ocr=['document.read',null,null,null,'"ocr":"auto"'];
const ps=['PSScriptAnalyzer','powershell','syntax'];
const ts=['typescript','typescript','types',null,'noEmit'];
function add(area,items){
    for(const [i,[query,key,target,kind,language,require]] of items.entries())
        checks.push({id:area+'-'+(i+1),query,key,target,kind,language,require});
}
add('diagnostic',[
    ['Скрипт не запускай. Только покажи синтаксические ошибки в module.psm1.',...ps],
    ['Не запускай файл, проведи проверку синтаксиса a.ps1',...ps],
    ['Check ps.ps1 for syntax errors without running the script',...ps],
    ['Do not run x.ps1, just show syntax errors.',...ps],
    ['Проверь синтаксические ошибки в src.ts без запуска','@babel/parser','typescript','syntax'],
    ['Проверь, есть ли ошибки в report.js без запуска','@babel/parser','javascript','syntax'],
    ['Проверь, что total.py компилируется, ничего не запускай','python','python','syntax',null,'compile'],
    ['Подтверди, что script.py компилируется без импорта и исполнения','python','python','syntax',null,'compile'],
    ['Check that module.py compiles without running it','python','python','syntax'],
    ['Проверь статически мой build.ps1, без запуска','PSScriptAnalyzer','powershell','lint'],
    ['Не запускай приложение. Проанализируй статически скрипт build.ps1','PSScriptAnalyzer','powershell','lint'],
    ['Статически проанализируй Python код server.py без запуска','ruff','python','lint'],
    ['Проверь статически JS и Python, без запуска','code_mode'],
    ['Проверь наличие синтаксических ошибок в plan.rs без запуска','tree-sitter-rust','rust','syntax'],
    ['Check app.cpp for syntax errors without running','tree-sitter-cpp','cpp','syntax'],
    ['Проверь ошибки типов, не запуская app.ts',...ts],
    ['Для Bun проведи проверку типов в file.ts',...ts],
    ['Выполни проверку типов для app.ts',...ts],
    ['Нужна проверка типов shared.tsx, без запуска',...ts],
    ['Check types in src.ts without emitting JS',...ts],
    ['Не запуская calc.py, найди неиспользуемые переменные','ruff','python','lint',null,'F841'],
    ['Определи диалект SQL-запроса в migration.sql','sqlglot','sql','dialect',null,'неоднознач'],
    ['Identify the SQL dialect in schema.sql without running it','sqlglot','sql','dialect'],
    ['Покажи исходник report.py без запуска','text'],
    ['Не запускай предыдущий файл x.ts','answer'],
    ['Не запускай test.ps1, только объясни словами как найти ошибки','answer'],
    ['Исправь синтаксическую ошибку в файле config.js без запуска','apply_patch'],
    ['Проверь синтаксис задания.sql без исполнения запроса','sqlglot','sql','syntax'],
]);
add('past',[
    ['Открой отчёт о прошлом запуске estimate.ps1','job_id'],
    ['Прочитай отчёт предыдущего запуска test.js','job_id'],
    ['Read report from last run of process.py','job_id'],
    ['Покажи ошибки из последнего запуска build.ps1, заново не запускай','job_id'],
    ['Открой синтаксические ошибки из журнала прошлого запуска a.py','job_id'],
    ['Read the syntax errors from the previous execution of script.py','job_id'],
    ['Прочитай отчёт последнего вызова build.ts','job_id'],
    ['Дочитай stderr предыдущего запуска тест.ps1, ничего не запускай','job_id'],
    ['Покажи исходный текст отчёта report.md','text'],
]);
add('raster',[
    ['Найти текст по фото, PNG распознать',...ocr],
    ['Распознай надпись с фотографии label.jpg',...ocr],
    ['Прочитай текст с изображения stamp.png',...ocr],
    ['Extract text from screenshot.png',...ocr],
    ['Read the text in scan.jpeg',...ocr],
    ['Распознай табличку на фото ввода.tif',...ocr],
    ['Распознай текст на фото счета',...ocr],
    ['Распознать текст на картинке WEBP',...ocr],
    ['Извлечь все надписи со скриншота',...ocr],
    ['Распознай текст в многостраничном TIFF на каждой странице','document.read',null,null,null,'"ocr":"always"'],
    ['Найти текст на фото без распознавания OCR','clarify'],
    ['Прочитай текст из label.png без OCR','clarify'],
]);
add('other-image',[
    ['Прочитать QR из фото на Node.js','jsqr'],
    ['Получить EXIF изображения photo.png','pillow'],
    ['Вывести цвет пикселя картинки PNG','pillow'],
    ['Достань текст с изображения в фото.png через Tesseract','tesserocr'],
    ['Декодируй QR код на PNG с подписью','zxing-cpp'],
    ['Распознай текст из QR-кода на фото photo.png','zxing-cpp'],
    ['Decode QR code on a PNG with Node.js','jsqr'],
    ['Прочитать QR-код с фотографии с помощью Bun','jsqr'],
    ['Создай QR-код в PNG на Python','qrcode|segno'],
    ['Нужна проверка типов для акт.xlsx','openpyxl'],
    ['Сравни две ведомости XLSX по артикулу','table.diff'],
]);
add('host',[
    ['Проверь типы в file.ts через Node.js',...ts],
    ['Check types in a.ts using Node.js',...ts],
    ['Проверь синтаксис entry.ts на Node.js','@babel/parser','typescript','syntax'],
    ['Проверь типы в file.ts через Bun',...ts],
    ['Проверь типы в file.ts через Python','text'],
    ['Найди неиспользуемые переменные в a.py с помощью Node.js','text'],
    ['Проверь синтаксис Python через PowerShell','text'],
    ['Прочитай текст файла ./node.js без исполнения','text'],
    ['Сделай OCR на PNG без установки новых пакетов','document.read',null,null,null,'"ocr":"auto"'],
]);
export function verdict(c,row){
    const out=previousVerdict(c,row);
    if(c.id.startsWith('host-')&&c.target)
        out.ok=out.ok&&row.selection?.launch?.language===(c.query.includes('Bun')?'bun':'node');
    if(c.key==='typescript'&&c.kind==='types'&&row.selection?.version?.startsWith('7.'))
        out.ok=out.ok&&row.selection.usage?.includes('typescript/sync')===true&&
            row.selection.advice?.includes('getSemanticDiagnostics')===true;
    if(c.id.startsWith('raster-') && c.key==='document.read'){
        const expected=c.require.includes('always')?'always':'auto';
        out.ok=out.ok&&row.selection?.launch?.inputs?.ocr===expected;
    }
    return out;
}
export {key};

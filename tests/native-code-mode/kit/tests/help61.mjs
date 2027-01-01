// Against the user's installed package catalog. Build receipts contain IDs only.
import {readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const [dir,libs,home,output,privateCases]=process.argv.slice(2);
const load=name=>import(pathToFileURL(join(dir,name+'.mjs')));
const {workbench}=await load('native-workbench');
const {inspectProject}=await load('native-project-inspect');
const ctx={auth:{thread:'local',sessionScope:'local',state:{permissionProfile:{type:'disabled'}},cwd:resolve(home),launcher:process.execPath},
    codexHome:resolve(home),packages:{root:resolve(libs)},inspectEnvironment:(_,job)=>inspectProject(job)};
const ask=async inputs=>{
    const r=await workbench({op:'help',title:'Подобрать действие',output_format:'raw',inputs},ctx);
    assert(!r.params&&!r.result.isError);
    return r.result.structuredContent;
};
const key=x=>x.selection?.op||x.selection?.name||x.selection?.language||x.field?.name||x.route||x.hostTool||'-';
const sample=[
    ['Прочитать XLSX через Python openpyxl','openpyxl','python'],
    ['Проверить цепь графа с помощью Python NetworkX','networkx','python'],
    ['Извлечь из MAT v5 список переменных Python scipy.io.whosmat','scipy','python'],
    ['Прочитать MAT v7.3 в Python через h5py','h5py','python'],
    ['Проверить время работы Python cProfile pstats','python','python'],
    ['Уточнить список файлов snapshot в restic на Windows через PowerShell','powershell|restic','powershell'],
    ['Выгрузить XLSX через ExcelJS streaming writer Node.js','exceljs|node','node'],
    ['Протестировать HTML в Edge через Playwright на Node.js','playwright','node'],
    ['Проверить в Excel повторяющиеся ключи позиций','table.check'],
    ['Сравнить две таблицы CSV по ключу','table.diff'],
    ['Прочитать текст и номер страницы PDF','document.read|pymupdf|pdfplumber|pypdf'],
    ['Отредактировать строку кода предыдущей ячейки и перезапустить','edit'],
    ['Выполнить сценарий example.ts в TypeScript','bun|typescript|script_path'],
    ['Проверить синтаксис .ps1 через PSScriptAnalyzer','psscriptanalyzer|powershell'],
    ['Запустить готовый run.js через Node.js','node|script_path'],
    ['Повторить код прошлой ячейки с новыми параметрами','edit'],
    ['Найти компоненты связности с помощью NetworkX','networkx']
];
const negative=[
    ['Прочитать значения из XLSX без openpyxl','openpyxl'],
    ['Прочитать только исходный текст HTML без запуска браузера','playwright|puppeteer'],
    ['Проверить HTML без Playwright, только исходник','playwright|puppeteer'],
    ['Показать версию Native текущего подключения','python|scipy|exceljs'],
    ['Проверить значения в CSV, не менять файл','edit|table.write'],
    ['Сравнить две версии отчёта DOCX','edit'],
    ['Восстановить сохранённые переменные сеанса Native из снимка','restic|powershell'],
    ['Список библиотек, без установки пакетов','package.install'],
    ['Только объясни, как работает cProfile, без запуска','python'],
    ['Проверить только текст Node.js без запуска браузера','playwright'],
    ['Проверить HTML-форму на уже открытой вкладке Edge, без Playwright','playwright|puppeteer']
];
async function test(data,negativeCheck=false){
    const summary=[];
    for(let k=0;k<data.length;k+=8){
        const cases=data.slice(k,k+8);
        const multi=await ask({queries:cases.map(c=>c[0])});
        for(let i=0;i<cases.length;i++){
            const [query,expected,language]=cases[i];
            const solo=await ask({query});
            const answers=[multi.results[i],solo];
            if(language)answers.push(await ask({language,query}));
            const choices=answers.map(key);
            const good=choices.every(v=>expected.split('|').includes(v.toLowerCase())!==negativeCheck);
            if(negativeCheck)for(const a of answers)assert(!a.proposal);
            summary.push({id:k+i+1,choices,good});
        }
    }
    return summary;
}
const cases=privateCases?JSON.parse(await readFile(privateCases,'utf8')).rows.map(r=>[r.phrase,r.expected,r.language]):sample;
const ordinary=await test(cases),negativeResults=await test(negative,true);
const misses=ordinary.filter(x=>!x.good),bad=negativeResults.filter(x=>!x.good);
const receipt={source:privateCases?'audit':'synthetic',ordinary,negative:negativeResults};
await writeFile(output,JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({count:ordinary.length,misses,negative:negativeResults.length,bad}));
process.exitCode=Number(!!(misses.length||bad.length));

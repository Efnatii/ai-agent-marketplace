// Read the real shared catalog without changing the surrounding user's profile.
import {join,resolve} from 'node:path';
import {readFile,writeFile,readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const root=resolve(import.meta.dirname,'..');
const [packages,out]=process.argv.slice(2);
const engines=join(root,'plugins/native-code-mode/native-releases');
const [id,...rest]=await readdir(engines);
assert.equal(rest.length,0);
const {workbench}=await import(pathToFileURL(join(engines,id,'native-workbench.mjs')));
const summary={inventory:createHash('sha256').update(await readFile(join(root,'inventory.json'))).digest('hex'),engine:id};
for (const [query,name] of [['Разбить SQL на отдельные запросы без выполнения','sqlparse'],
                            ['Получить длительность файла film.mp4','av'],
                            ['Создай QR-код в PNG на Python','segno'],
                            ['Распознай текст из QR-кода на фото photo.png','zxing-cpp'],
                            ['Найди неиспользуемые переменные в sample.py без запуска','ruff'],
                            ['Определи диалект SQL в файле update.sql','sqlglot']]){
    const {result}=await workbench({op:'help',title:'Сверить доступный инструмент',output_format:'raw',
        inputs:{query,project:false}},{packages:{root:resolve(packages)}});
    assert(!result.isError);
    const c=result.structuredContent.selection;
    assert.equal(c?.name,name);
    assert(c.version);
    assert.deepEqual(c.launch,{language:'python'});
    if(['sqlparse','ruff','sqlglot'].includes(name))assert.equal(c.analysis.execute,false);
    if(name==='ruff')assert.match(c.advice,/F841/);
    if(name==='sqlglot')assert.equal(c.analysis.kind,'dialect');
    summary[name]={version:c.version,launch:c.launch};
}
await writeFile(out,JSON.stringify(summary,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(summary));

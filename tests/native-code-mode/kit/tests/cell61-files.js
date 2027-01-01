const actions=[
    ['Проверить проектный сценарий TypeScript','bun','line.ts',[]],
    ['Применить командлеты проекта','powershell','line.ps1',['17']],
    ['Выполнить модуль Node','node','line.js',['17']],
    ['Проверить сохранённый расчёт Python','python','parts.py',['6']]
];
const results=await f.batch(actions.map(([title,language,script_path,args])=>({title,language,script_path,args})));
assure(results.ok,JSON.stringify(results.issues).slice(0,420));
const values=results.results.map(x=>Number(asText(x.value)));
assure(values.join(',')==='51,51,51,12','files '+values);
text(['ACCEPT61',values]);

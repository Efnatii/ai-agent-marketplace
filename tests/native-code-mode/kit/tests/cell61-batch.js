const rows = Array.from({length:30},(_,i) => ({code:'print('+i+')',title:'Проверить порог для строки '+(i+1)}));
const result = await f.batch([...rows,{code:'print(42)',yield_after_ms:500,title:'Посчитать контрольную строку'}],{
    base:{language:'python',yield_after_ms:18000}
});
assure(result.issues.length===1 && result.issues[0].indices.length===30 &&
    asText(result.results[30].value).trim()==='42','batch');
const a = await f.native({
    language:'python',mode:'isolated',yield_after_ms:0,title:'Собрать длинный вывод для проверки последней строки',
    code:'import time,sys\ntime.sleep(0.35)\nsys.stdout.write("X"*83000 + "=42")'
},{timeout:65000});
const j=a.structuredContent.job_id;
const end=await f.stream(j,'stdout',{tailBytes:3,maxBytes:3});
assure(String.fromCharCode(...end.data)==='=42' && end.pages===1 && end.offset===83000,'tail');
let read=0;
const full=await f.stream(j,'stdout',{expectedSha256:end.sha256,onPart:buf=>{read+=buf.length}});
assure(read===83003 && full.pages===3,'full');
const split=await f.batch([
    {language:'python',mode:'isolated',code:'raise SystemExit(1)',title:'Проверить код завершения'},
    {language:'bun',source_type:'typescript',code:'const q: number = 3; console.log(q * 17);',title:'Посчитать в TypeScript'},
    {language:'python',mode:'isolated',code:'import time\ntime.sleep(0.3)\nprint(17)',title:'Дождаться второй позиции',yield_after_ms:0}
]);
assure(!split.results[0].ok && split.results[1].ok && split.results[2].ok,'mixed ' + JSON.stringify(split.issues).slice(0,240));
assure(asText(split.results[1].value).trim()==='51','typescript result');
text(['ACCEPT61',result.issues[0].indices.length,read,full.pages,split.issues[0].kind]);

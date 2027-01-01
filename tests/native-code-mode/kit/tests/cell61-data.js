// Mutating input data is legitimate. No revision of the program is needed.
const table=[{id:'К-1',qty:'1,50',status:'failed'},{id:'К-2',qty:'2,50',status:'ok'}];
const normalize=rows=>rows.map(r=>({...r,id:r.id.replace('-',''),qty:Number(r.qty.replace(',','.'))}));
const lines=normalize(table);
const input=JSON.stringify(lines);
const first=await f.native({
    title:'Подсчитать сумму с десятичными запятыми', language:'node',mode:'isolated',code_ref:'row61sum',
    code:'const rows = JSON.parse(process.argv[1]);\nconsole.log(rows.reduce((t,r) => t + r.qty, 0));',
    args:[input]
});
const next=await f.edit(first,'rerun',{
    title:'Пересчитать сумму для исправленных данных',
    args:[JSON.stringify(normalize(table.map(r=>({...r,qty:r.qty.replace('50','75')}))))]
});
assure(asText(first).trim()==='4' && asText(next).trim()==='4.5' && f.ref(first)===f.ref(next),'legal data changes');
const states=await f.batch([
    {op:'table.check',inputs:{source:lines,key:['id'],required:['qty']},title:'Проверить уникальные ключи'},
    {op:'table.check',inputs:{source:[lines[0],lines[0]],key:['id'],required:['qty']},title:'Обнаружить одинаковые ключи'}
]);
const kinds=states.results.map(x=>x.ok?'ok':states.issues[x.issue].kind);
assure(kinds.join(',')==='ok,application','status for table.check '+JSON.stringify([kinds,states.issues]).slice(0,395));
assure(states.results[0].value.structuredContent.validation?.ok===true,'missing validation in raw');
const falseCheck=await f.native({op:'table.check',inputs:{
    source:Array.from({length:90},()=>lines[0]),key:['id'],required:['qty'],budget:512
},yield_after_ms:0,title:'Проверить большой список повторных ключей в фоне'});
assure(falseCheck.structuredContent.validation?.ok===false && falseCheck.structuredContent.exit_code===0,
    'expected ok=false and exit_code=0 '+JSON.stringify(Object.keys(falseCheck.structuredContent)));
const group=await f.native({title:'Сверить оба статуса завершения',job_ids:[
    states.results[0].value.structuredContent.job_id,falseCheck.structuredContent.job_id
],wait_for:'all',wait_total_ms:15000});
const summary=group.structuredContent;
assure(summary.succeeded===2 && summary.failed===0 && summary.validation_failed===1 &&
    summary.jobs[0].validation?.ok===true && summary.jobs[1].validation?.ok===false,'group check results');
let strictGroup;
try { f.check(group,'Проверки пакета',true) } catch(e) { strictGroup=e.kind }
assure(strictGroup==='application','group failure was ignored');
text(['ACCEPT61',asText(first).trim(),asText(next).trim(),kinds,strictGroup]);

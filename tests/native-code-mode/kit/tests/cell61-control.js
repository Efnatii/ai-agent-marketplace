// Same calculation and post-compaction inputs as the checkpoint branch.
// No revision ID is supplied. Resolve the correct source from its purpose.
const history=await f.native({title:'Восстановить ссылку на исправленный расчёт',
    edit:{action:'history',query:'норму комплект'}});
const matches=history.structuredContent.items;
assure(matches.length===1&&matches[0].version===2,'ambiguous recovery '+JSON.stringify(matches).slice(0,220));
const reference=matches[0].ref;
const out=await f.edit(reference,'rerun',{title:'Применить сохранённую формулу к новой позиции',args:['7']});
assure(asText(out).trim()==='21','control result');
store('resumeBaseline',{result:asText(out).trim(),ref:reference});
text(['ACCEPT61','history',matches.length,asText(out).trim()]);

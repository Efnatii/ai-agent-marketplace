// Same tasks, same catalog, separate Node processes for each release.
import {workflows,languages,controls} from './intents-140.mjs';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import {writeFile} from 'node:fs/promises';
const [engine,root,out,strict] = process.argv.slice(2);
const {workbench}=await import(pathToFileURL(join(engine,'native-workbench.mjs')));
const context={packages:{root}};
const output={rows:[],groups:{}};
function key(r) {
  const s=r.selection;
  if(s?.file&&r.field?.name==='script_path'){
    assert(s.launch?.language&&s.launch.language===s.language);
    return r.field.name;
  }
  return String(s?.name??s?.op??s?.language??r.field?.name??r.hostTool?.name??r.hostTool??r.route??r.proposal?.kind??'none').toLowerCase();
}
for (const [group,list] of Object.entries({workflows,languages,controls})) {
  const g=output.groups[group]={pass:0,total:0};
  for (let start=0;start<list.length;start+=10){
    const rows=list.slice(start,start+10);
    const queries=rows.map(([,query,language])=>language?{query,language}:query);
    const lookup=async inputs=>(await workbench({op:'help',title:'Выбрать средство',inputs,output_format:'raw'},context)).result.structuredContent;
    const batch=await lookup({queries});
    assert.equal(batch.results.length,rows.length);
    for (const [i,[expected,query,language]] of rows.entries()) {
      const answer=batch.results[i], got=key(answer), wanted=expected.toLowerCase();
      const single=await lookup({query,...(language&&{language})});
      if(expected==='script_path'){
        const target=query.endsWith('.ps1')?'powershell':'python';
        for(const row of [answer,single])assert(row.selection?.file&&row.selection.launch?.language===target);
      }
      const ok=(wanted.startsWith('!')?got!==wanted.slice(1):wanted.split(' ').includes(got))&&got===key(single);
      const entry={group,expected,query,language,got,ok,...(got!==key(single)&&{single:key(single)})};
      if(!ok)entry.alternatives=Object.keys(answer.operations??{});
      output.rows.push(entry);
      g.total++;
      if(ok)g.pass++;
    }
  }
}
if(out)await writeFile(out,JSON.stringify(output,null,2)+'\n');
console.log(JSON.stringify(output.groups));
const failed=output.rows.filter(x=>!x.ok);
for (const v of failed) console.log(v.expected,'→',v.got,(v.single??''),v.alternatives.join(','),v.query.slice(0,32));
if(failed.length && strict)process.exitCode=1;


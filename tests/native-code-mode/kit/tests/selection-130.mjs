// Compare unmodified releases through the real workbench entry, using one package root.
// Never import a package from that root. Actual execution is tested separately.
import {readFile, realpath, readdir, writeFile} from 'node:fs/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {resolve,join} from 'node:path';
import {strict as assert} from 'node:assert';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
const file=async f=>JSON.parse(await readFile(f,'utf8'));
const cases=new URL(process.argv[5]==='variants'?'./selection-variants-130.json':'./selection-cases-130.json',import.meta.url);
const [base,root,out]=process.argv.slice(2);
assert(base&&root&&out);
const location=await realpath(resolve(base,'native-releases'));
const [tag,...other]=await readdir(location);
assert(/^native-[a-f0-9]{16}$/.test(tag)&&!other.length);
const {workbench}=await import(pathToFileURL(join(location,tag,'native-workbench.mjs')));
const {searchPackages}=await import(pathToFileURL(join(location,tag,'native-package-catalog.mjs')));
const packages={root:await realpath(root)};
const records=[],times=[],tasks=await file(cases);
const digest=x=>createHash('sha256').update(x).digest('hex');
const sha=digest(await readFile(fileURLToPath(cases)));
const label=o=>o?.kind==='library'?o.name:o?.kind==='operation'?'@'+o.op:o?'@'+(o.language??o.name):null;
const baseline=o=>o.hostTool?'@'+o.hostTool:o.route?'@'+o.route:o.field?
  (o.field.name==='language'?('@'+(/language:"(\w+)"/.exec(o.field.hint)?.[1]||'language')):o.field.name==='code'?'@node':'@'+o.field.name):
  Object.keys(o.operations||{}).length?'@'+Object.keys(o.operations)[0]:null;
const check=(target,out,language,expected)=>target.split(' ').includes(out)&&(!expected||expected===language);
for(const [query,want,lang]of tasks){
 const start=performance.now();
 const {result}=await workbench({op:'help',inputs:{query},title:'Выбрать инструмент',output_format:'raw'},{packages,auth:{cwd:process.cwd()}});
 const ms=performance.now()-start;
 const reply=result.structuredContent;
 const answer=reply.selection;
 const item=label(answer)??baseline(reply);
 const ok=check(want,item,answer?.language,lang);
 const row={query,want,lang,got:item,language:answer?.language,ok,help_ms:+ms.toFixed(3),bytes:Buffer.byteLength(JSON.stringify(reply))};
 if(!/^@[a-z_]+(?:\.[a-z_]+)?$/.test(want)){
  const s=performance.now();
  const catalog=(await searchPackages(packages.root,{catalog:{query,limit:3}})).data.items;
  row.catalog_ms=+(performance.now()-s).toFixed(3);
  row.packages=catalog.map(it=>it.language+'/'+it.name);
  row.top1=check(want,catalog[0]?.name,catalog[0]?.language,lang);
  row.top3=catalog.some(it=>check(want,it.name,it.language,lang));
 }
 records.push(row);times.push(ms);
}
const count=k=>records.filter(r=>r[k]).length;
const total=records.filter(r=>r.packages).length;
const v=(await file(join(base,'plugin.json'))).version;
const summary={tasks:tasks.length,help:count('ok'),libraries:total,top1:count('top1'),top3:count('top3')};
const failed=records.flatMap((r,i)=>r.ok&&(r.top1??true)?[]:[(i+1)+' '+(r.got||'-')+(r.packages?.length?' '+r.packages[0]:'')]);
const result={version:v,engine:tag,sha,summary,records};
await writeFile(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({summary,failed}));

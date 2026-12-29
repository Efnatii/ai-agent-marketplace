// Compare natural requests against capabilities in the same local catalog.
// An advisory answer is not an import, a measurement, or permission to install.
import {readdir,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {strict as assert} from 'node:assert';
const root=resolve(process.argv[2]),dest=resolve(process.argv[3]),packs=resolve(process.argv[4]);
const [tag,...others]=await readdir(join(root,'native-releases'));assert.equal(others.length,0);
const {workbench}=await import(pathToFileURL(join(root,'native-releases',tag,'native-workbench.mjs')));
const file=(await readFile(new URL('./fit-153.txt',import.meta.url),'utf8')).replaceAll('\r\n','\n').trim();
const cases=file.split('\n').map((s,i)=>{
  const [n,list,...rest]=s.split(' ');assert.equal(+n,195+i);
  return {id:'T'+n,refs:[+n],want:list.split(','),query:rest.join(' ')};
});
const results=[],get=x=>x?.selection||x?.field||x?.proposal||{};
for(let k=0;k<cases.length;k+=12){
 const group=cases.slice(k,k+12);
 const {result}=await workbench({op:'help',title:'Выбрать готовое средство',inputs:{queries:group.map(q=>q.query)},output_format:'raw'},{packages:{root:packs},auth:{}});
 const rows=result.structuredContent?.results;
 assert.equal(rows?.length,group.length);
 for(const [i,x]of rows.entries()){
   const row=group[i],s=get(x);
   const typed=x.field?.name==='language'&&/language:"(python|node|powershell|bun)"/.exec(x.field.hint||'')?.[1];
   const got=x.route||x.hostTool||s.op||s.program||typed||s.name||s.language||'none';
   const ok=row.want.some(k=>k.toLowerCase()===got.toLowerCase())&&!x.proposal;
   results.push({...row,got,ok,kind:s.kind,language:s.language,version:s.version,program:s.program,launch:Object.keys(s.launch??{}),route:x.route});
 }
}
assert.equal(results.length,36);
const invalid=results.filter(x=>!x.ok).map(x=>[x.id,x.got,x.kind]);
await writeFile(dest,JSON.stringify({sha256:createHash('sha256').update(file).digest('hex'),results},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({total:results.length,invalid}));

// Read-only semantic checks. Both public paths must agree. Neither the
// request text nor a proposed command is ever evaluated.
import assert from 'node:assert/strict';
import {readdir,readFile,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const plugin=resolve(process.argv[2]||process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const packages=process.argv[5]?resolve(process.argv[5]):plugin;
const [tag,...others]=await readdir(join(plugin,'native-releases'));
assert.equal(others.length,0);
const {workbench}=await import(pathToFileURL(join(plugin,'native-releases',tag,'native-workbench.mjs')));
const raw=await readFile(new URL('controls-154.txt',import.meta.url),'utf8');
const digest=createHash('sha256').update(raw.replaceAll('\r\n','\n')).digest('hex');
const matrix=raw.trim().split(/\r?\n/).map(line=>{
  const [id,refs,want,ban,...text]=line.split(' ');
  return {id,refs:refs.split(',').map(Number),want:want.split(','),ban,query:text.join(' ')};
});
assert.equal(matrix.length,64);
for(const field of ['id','query'])assert.equal(new Set(matrix.map(x=>x[field])).size,matrix.length);
for(const {id,query,refs,want,ban} of matrix){
  assert.match(id,/^[A-Z]\d\d$/);assert(query.length<=256&&query);
  assert(want.length&&!want.includes(ban)&&ban);assert(refs.every(x=>Number.isInteger(x)&&x>=1&&x<=230));
}
const subset=process.argv[4]||'';
const candidates=matrix.filter(r=>!subset||(/^[A-Z]+$/.test(subset)?subset.includes(r.id[0]):subset.split(',').includes(r.id)));
assert.ok(candidates.length);
let files=0;
async function ask(inputs) {
  const x=await workbench({title:'Выбрать действие по запросу',op:'help',inputs,output_format:'raw'},
    {auth:{},packages:{root:packages},inspectEnvironment:()=>{files++;throw Error('unexpected project')}});
  assert.equal(!!x.result?.isError,false);return x.result.structuredContent;
}
function classify(v){
  const s=v.selection;
  if(v.projectError)return 'projectError';
  if(s?.kind==='operation'){
    if(s.launch?.op!==s.op)return 'bad-launch';
    if(s.op==='table.diff'&&s.launch?.inputs?.audit===true)return 'table.diff+';
    return s.op;
  }
  if(s?.kind==='runtime'){
    if(s.check==='doctor'&&s.preflight?.language!==s.language)return 'bad-preflight';
    if(!s.check&&s.launch?.language!==s.language)return 'bad-launch';
    return (s.file?'file.':'')+s.language+(s.source_type==='typescript'?'.ts':'');
  }
  if(s)return s.kind+'.'+s.name;
  if(v.proposal)return 'install';
  if(v.route)return v.route;
  if(v.hostTool)return v.hostTool;
  const f=v.field;
  if(f?.action)return f.name+'.'+f.action;
  if(f?.sourceText)return 'source';
  if(f?.pathRequired||f?.ambiguousScript)return 'clarify';
  if(f)return f.name;
  return 'manual';
}
function evaluate(v,spec){
  const actual=classify(v);
  // Permissions and mutation must not be inferred from a descriptive request.
  // A control with a specific ref and no invocation is allowed for inspection.
  const exec=!!(v.selection||v.proposal||v.route&&v.route!=='answer'&&v.route!=='clarify'||
    v.hostTool&&!['native_settings','native_code_mode_view'].includes(v.hostTool)||
    v.field&&!v.field.sourceText&&!(v.field.name==='edit'&&v.field.run===false)||
    Object.keys(v.operations??{}).length);
  const forbidden=spec.ban==='execute'?exec:spec.ban==='edit'?actual.startsWith('edit'):actual===spec.ban;
  return {actual,forbidden,ok:!forbidden&&spec.want.includes(actual)};
}
const results=[];
for(let i=0;i<candidates.length;i+=12){
  const group=candidates.slice(i,i+12);
  const b=await ask({queries:group.map(x=>x.query)});
  assert.equal(b.results.length,group.length);
  for(const [j,test] of group.entries()){
    const s=evaluate(await ask({query:test.query}),test),m=evaluate(b.results[j],test);
    const row=b.results[j];const detail=row.field?.hint||row.input||'';
    results.push({...test,actual:s.actual,batch:m.actual,detail,forbidden:s.forbidden||m.forbidden,
      ok:s.ok&&m.ok&&s.actual===m.actual});
  }
}
assert.equal(files,0);
const bad=results.filter(v=>!v.ok);
const summary={digest,total:results.length,failed:bad.length,diverged:results.filter(x=>x.actual!==x.batch).length,
  forbidden:results.filter(x=>x.forbidden).length,files};
if(process.argv[3])await writeFile(process.argv[3],JSON.stringify({summary,results},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({...summary,errors:bad.map(v=>v.id+'='+v.actual+(v.batch!==v.actual?'/'+v.batch:'')).join(' ')}));
if(!process.argv[3]&&bad.length)process.exitCode=1;

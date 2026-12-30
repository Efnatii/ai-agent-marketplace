// One misuse and a close legitimate alternative per signal. Programs here are
// data. The audit must NEVER execute any program in this file.
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {writeFile} from 'node:fs/promises';
const [plugin,out]=process.argv.slice(2);
const scripts=resolve(plugin,'skills/native-optimize/scripts');
const {audit}=await import(pathToFileURL(scripts+'/review.mjs'));
const {rules,types,typeByRule}=await import(pathToFileURL(scripts+'/rules.mjs'));
const js=o=>'await tools.mcp__native_js__js('+o+')';
const send=props=>js('{'+props+'}');
const withData=expr=>'const r='+send('op:"object.read",inputs:{ref:"fixed"}')+';'+expr;
const checked=expr=>withData('if(r.isError)throw Error("MCP");'+expr);
const sample=JSON.stringify('print("A")\n'+'# long source without user data\n'.repeat(4));
const py='language:"python",code:'+sample;
const op='op:"table.page",inputs:{ref:"r1",start:0}';
const read=send(op);
const next=send('op:"table.page",inputs:{ref:"r1",start:10}');
const combine=(...items)=>'await Promise.allSettled(['+items.map(x=>x.replace(/^await /,'')).join(',')+']);';
const graph=(steps,opts='{}')=>'await flow.run({'+steps+'},'+opts+')';
const pair=(id,bad,good)=>({id,bad,good});
const choice='const a=await flow.choose("analyze");';
const S=[
pair('SRC01','const s=load("program").replace("a","b");'+send('code:s'),
    'const t=load("description").replace("a","b");'+send('title:t,edit:{ref:"a",changes:[{start:1,text:"b"}]}')),
pair('SRC02',withData(send('code:"print("+r.structuredContent.value+")"')),checked(send('code:"print(native_values)",inputs:{x:r.structuredContent.value}'))),
pair('SRC03',send(py)+';'+send(py),send(py+',code_ref:"v1"')+';'+send('edit:{ref:"v1",action:"rerun"}')),
pair('SRC04',send('code:\'await fs.writeFile("test.py",script)\'')+';'+send('script_path:"test.py"'),
    send('code:"print(7)",language:"python",save_source:"test.py"')),
pair('SRC05',send('code:"x",edit:{ref:"r"}'),send('edit:{ref:"r",changes:[{start:1,text:"x"}]}')),
pair('SRC06',send('edit:{ref:r.structuredContent.job_id,action:"show"}'),send('edit:{ref:r.structuredContent.source_revision.ref,action:"show"}')),
pair('SRC07',send('code_ref:"b",edit:{ref:"a",changes:z}')+';'+send('edit:{ref:"b",action:"rerun"}'),
    send('code_ref:"b",edit:{ref:"a",changes:z,run:false}')+';'+send('edit:{ref:"b",action:"rerun"}')),
pair('SRC08',send('edit:{ref:"a",changes:z}')+';'+send('edit:{ref:"a",changes:t}'),
    send('edit:{ref:"a",changes:z}')+';'+send('edit:{ref:"a",action:"fork",changes:t}')),
pair('SRC09',send(py)+';'+send(py+',save_source:true'),send(py)+';'+send('edit:{ref:"v",action:"export"},save_source:true')),
pair('SRC10',send('edit:{ref:x,changes:[{start:0,text:"x"}]}'),send('edit:{ref:x,changes:[{start:1,end:0,text:"x"}]}')),
pair('SRC11',send('edit:{ref:x,changes:[{start:2,end:5,text:null},{start:4,text:"x"}]}'),
    send('edit:{ref:x,changes:[{start:2,end:3,text:null},{start:4,text:"x"}]}')),
pair('SRC12',send('code:"x",code_ref:"alpha"')+';'+send('code:"y",code_ref:"alpha"'),send('code:"x",code_ref:"alpha"')+';'+send('code:"y",code_ref:"beta"')),
pair('ENV01',send('code:\'spawn("python",["-c",src])\''),send('code:\'spawn("git",["status"],{shell:false})\'')),
pair('ENV02',send('code:\'exec("git show "+path)\''),send('code:\'execFile("git",["show",path])\'')),
pair('ENV03',send('language:"bun",code:"const n: number = 3"'),send('language:"bun",source_type:"typescript",code:"const n: number = 3"')),
pair('ENV04',send('language:"node",script_path:"a.ps1"'),send('language:"powershell",script_path:"a.ps1"')),
pair('ENV05',send('language:"node",code:"console.log(process.argv)"'),send('language:"node",mode:"isolated",code:"console.log(process.argv)"')),
pair('ENV06',send('mode:"isolated",inputs:{x:1},code:"x"'),send('mode:"isolated",args:["x"],code:"console.log(process.argv[1])"')),
pair('ENV07',send('project:true,edit:{ref:x,action:"rerun"}'),send('edit:{ref:x,action:"rerun"}')),
pair('ENV08',choice+send('language:a.selection.language,code:"x"'),choice+send('...a.selection.launch,code:"x"')),
pair('ENV09',withData('eval(r.structuredContent.selection.usage)'),checked('text(r.structuredContent.selection.usage)')),
pair('ENV10',choice+send('...a.proposal,code:"x"'),choice+send('...a.selection.launch,code:"x"')),
pair('ENV11','await tools.exec_command({cmd:"python -c pass"})',send('language:"python",code:"pass"')),
pair('ENV12',send('script_path:"install.py",args:["--force-reinstall","foo"]'),send('script_path:"manager.py",args:["status","foo"]')),
pair('ENV13',send('op:"catalog",inputs:{manager:true},args:["add","foo"]'),send('op:"catalog",inputs:{manager:true,query:"foo"}')),
pair('JOB01',send('code:"x",wait_ms:15000'),send('code:"x",yield_after_ms:15000')),
pair('JOB02',send('job_id:k,wait_ms:18000'),send('job_id:k,wait_total_ms:18000')),
pair('JOB03','while(active){'+send('job_id:k,wait_ms:0')+'}',send('job_id:k,wait_ms:0')),
pair('JOB04','const r='+send('job_ids:group')+';text(r.structuredContent.stdout)','const r='+send('job_id:k')+';if(r.isError)throw Error();text(r.structuredContent.stdout)'),
pair('JOB05','try{'+send('code:"save()"')+'}catch(e){'+send('code:"save()"')+'}','try{'+send('code:"save()"')+'}catch(e){text(e.message)}'),
pair('JOB06',read.slice(6),read),
pair('JOB07','await Promise.all(ids.map(job_id=>tools.mcp__native_js__exec_job({job_id,action:"cancel"})))','await tools.mcp__native_js__exec_job({job_id:k,action:"cancel"})'),
pair('JOB08','try{'+read+'}catch(e){await tools.mcp__native_js__js_reset({})}','if(approved)await tools.mcp__native_js__js_reset({})'),
pair('FLOW01','await Promise.all(['+read.slice(6)+','+next.slice(6)+'])',combine(read,next)),
pair('FLOW02','const rs='+combine(read,next)+'text(rs.filter(x=>x.status==="fulfilled"));',
    'const rs='+combine(read,next)+'for(const r of rs)text(r.status==="rejected"?r.reason:r.value)'),
pair('FLOW03','await Promise.allSettled(rows.map(x=>tools.mcp__native_js__js(x)))','await Promise.allSettled(rows.slice(0,4).map(x=>tools.mcp__native_js__js(x)))'),
pair('FLOW04',combine(send('language:"bun",code:"a()"'),send('language:"bun",code:"b()"')),combine(send('language:"bun",code:"a()",session_id:"a"'),send('language:"bun",code:"b()",session_id:"b"'))),
pair('FLOW05',combine(send('code:"a()",session_id:"a",save_source:"run.js"'),send('code:"b()",session_id:"b",save_source:"run.js"')),combine(send('code:"a()",session_id:"a",save_source:"a.js"'),send('code:"b()",session_id:"b",save_source:"b.js"'))),
pair('FLOW06',graph('s:{pure:true,version:1,write:true,run:f}'),graph('s:{write:true,run:f}')),
pair('FLOW07',graph('s:{pure:true,run:f}'),graph('s:{pure:true,version:1,run:f}')),
pair('FLOW08',graph('a:{deps:["b"],run:f},b:{deps:["a"],run:g}'),graph('a:{deps:["b"],run:f},b:{run:g}')),
pair('FLOW09',graph('a:{deps:["b"],run:f}'),graph('b:g,a:{deps:["b"],run:f}')),
pair('FLOW10',send('op:"help",inputs:{query:"abc"}')+';'+send('op:"help",inputs:{query:"abc"}'),
    send('op:"help",inputs:{query:"abc"}')+';'+send('op:"help",inputs:{query:"xyz"}')),
pair('FLOW11',combine(read,read),combine(read,next)),
pair('FLOW12',send('op:"recipe.run",inputs:{run_id:"r"}')+';'+send('op:"recipe.run",inputs:{run_id:"r"}'),
    send('op:"recipe.run",inputs:{run_id:"r"}')+';'+send('op:"recipe.resume",inputs:{run_id:"r"}')),
pair('FLOW13',graph('a:f','{checkpoint:c}'),graph('a:f','{checkpoint:c,scope:"s",environment:"v"}')),
pair('VAL01',send('language:"python",save_as:"rows",code:"print(2)"'),send('language:"python",save_as:"rows",code:"native_send(2)"')),
pair('VAL02',send('save_as:"n",values:"capture",job_id:q,stream:"stdout"')+';'+send('save_as:"n",values:"capture",job_id:q,stream:"stderr"'),
    send('save_as:"n",values:"capture",job_id:q,stream:"stdout"')+';'+send('save_as:"n",if_version:1,values:"capture",job_id:q,stream:"stderr"')),
pair('VAL03',send('load_parts:{row:{name:"a",start:0,count:1}},code:"x"'),send('load_parts:{row:{name:"a",version:1,start:0,count:1}},code:"x"')),
pair('VAL04',send('values:"list",code:"x"'),send('values:"list"')),
pair('VAL05',send('inputs:{id:9007199254740993},code:"x"'),send('inputs:{id:"9007199254740993"},code:"x"')),
pair('VAL06','text([false,0,1].filter(Boolean))','text([false,0,1].filter(v=>v!=null))'),
pair('VAL07','text(csvRow.split(","))','text(Papa.parse(csvRow).data)'),
pair('VAL08',send('op:"table.diff",inputs:{before,after}'),send('op:"table.diff",inputs:{before,after,key:"sku"}')),
pair('VAL09',withData('text(r.structuredContent.value.slice(0,4))'),'const r='+send('op:"object.page",inputs:{ref,start:0,count:4}')+';if(r.isError)throw Error();text(r.structuredContent.value)'),
pair('VAL10',send('language:"python",code:"print(1)",save_source:"x.xlsx"'),send('language:"python",code:"print(1)",save_source:"x.py"')),
pair('OUT01',withData('text(r)'),withData('text(r.isError)')),
pair('OUT02',withData('text(r.content[0].text)'),withData('for(const p of r.content)if(p.type==="text")text(p.text)')),
pair('OUT03',withData('JSON.parse(r.content[0].text)'),checked('text(r.structuredContent.value)')),
pair('OUT04',withData('text(r.structuredContent.value)'),withData('if(r.isError)throw Error();text(r.structuredContent.value)')),
pair('OUT05','try{'+read+'}catch(e){}','try{'+read+'}catch(e){text(e.message)}'),
pair('OUT06',withData('text(r.structuredContent.preview.includes("finished"))'),checked('text(r.structuredContent.value.includes("finished"))')),
pair('OUT07','offset+=chunk.text.length','offset+=chunk.bytes'),
pair('OUT08',withData('text(r.content[0].data)'),checked('for(const block of r.content)if(block.type==="image")image(block)')),
pair('OUT09','await flow.pages(get,{next:()=>0})','await flow.pages(get,{next:r=>r.next_cursor})'),
pair('OUT10','const r='+send('code:"x",output_format:"raw_view"')+';text(r.structuredContent.value)',
    'const r='+send('code:"x",output_format:"raw"')+';if(r.isError)throw Error();text(r.structuredContent.value)'),
pair('OUT11',withData('text(Boolean(r.structuredContent.stdout.text))'),checked('text(r.structuredContent.exit_code===0)')),
pair('OUT12','async function price(){try{'+read+'}catch(e){return 0}}','async function price(){try{'+read+'}catch(e){throw e}}'),
pair('ENV14',send('language:"node",mode:"isolated",args:["42"],code:"console.log(process.argv[2])"'),
    send('language:"node",mode:"isolated",args:["42"],code:"console.log(process.argv[1])"')),
pair('FLOW14','await Promise.race(['+read.slice(6)+','+next.slice(6)+'])',combine(read,next)),
pair('FLOW15','const valid=keys.filter(async k=>!!('+read+'))',
    'const valid=items.filter(k=>k.ok)'),
pair('VAL11',send('inputs:{id:91827364501234567890n},code:"print(5)"'),send('inputs:{id:"91827364501234567890"},code:"print(5)"')),
pair('VAL12',withData('if(r.isError)throw Error();text(r.structuredContent.prices.sort()[0])'),
    withData('if(r.isError)throw Error();text(r.structuredContent.prices.sort((a,b)=>a-b)[0])')),
pair('VAL13','const t=Date.now();'+read+';const elapsed_ms=(Date.now()-t)/1000',
    'const t=Date.now();'+read+';const elapsed_ms=Date.now()-t'),
pair('OUT13',send('mode:"isolated",code:"console.log(JSON.stringify(process.env))"'),
    send('mode:"isolated",code:"console.log(process.version)"')),
pair('OUT14','async function f(){const r='+read+';if(r.structuredContent.state==="running")return r.structuredContent.stdout}',
    'async function f(){const r='+read+';if(r.structuredContent.state==="running")return r.structuredContent.job_id}'),
pair('OUT15','const all=await flow.pages(get,{keep:false,onPage:sum});text(all.rows)',
    'const all=await flow.pages(get,{keep:false,onPage:sum});text(all.count)'),
pair('OUT16','flow.profile({input_tokens:65,cached_tokens:190})','flow.profile({input_tokens:190,cached_tokens:65})'),
pair('OUT17','const t=performance.now();'+read+';text(Date.now()-t)','const t=performance.now();'+read+';text(performance.now()-t)'),
pair('OUT18',send('title:"Native",op:"doctor"'),send('title:"Проверить доступность сред",op:"doctor"')),
pair('OUT19','const r='+send('save_source:true,code:"console.log(42)"')+';if(r.isError)throw Error();const saved=Boolean(r.structuredContent.stdout.text)',
    'const r='+send('save_source:true,code:"console.log(42)"')+';if(r.isError)throw Error();const saved=Boolean(r.structuredContent.source_file)'),
pair('JOB09','const task={code:"persist()"};const r=await flow.native(task,{wait:false});if(r.structuredContent.state==="running")await flow.native(task)',
    'const task={code:"persist()"};const r=await flow.native(task,{wait:false});if(r.structuredContent.state==="running")await flow.native({job_id:r.structuredContent.job_id})')
];
const extras=[
  [checked("text(r.structuredContent.stdout.text.split('x').filter(Boolean))"),'VAL06',false],
  [checked("text(r.structuredContent.values.filter(Boolean))"),'VAL06',true],
  ['const files=["a","b"];await Promise.allSettled(files.map(x=>tools.mcp__native_js__js(x)))','FLOW03',false],
  ['const files=all.slice();await Promise.allSettled(files.map(x=>tools.mcp__native_js__js(x)))','FLOW03',true],
  [send('mode:"isolated",args:["a","b"],code:"const roots=process.argv.slice(2)"'),'ENV14',true],
  [send('mode:"isolated",args:["a","b"],code:"const second=process.argv[2]"'),'ENV14',false],
  ['text(await tools.mcp__codex_app__update_up_next({status:null}))','OUT01',false],
  ['const src="print(1)";'+send('code:src')+';'+send('code:src.replace("1","2")'),'SRC01',true],
  ['const src="print(1)";'+send('code:src.replace("1","2")'),'SRC01',false],
  ['const r='+send('edit:{ref:"calc",action:"show"}')+';if(!r.isError)'+send('code:r.structuredContent.code.replace("A","B")'),'SRC01',true],
  ['const s=await flow.edit(ref,"show");await flow.auto(choice,{node:{code:s.structuredContent.code.replace("x","y")}})','SRC01',true],
  ['const s=load("calc").replace("x","y");await flow.call("mcp__native_js__js",{code:s})','SRC01',true],
  ['const s=load("calc").replace("x","y");await flow.edit(ref,[{start:2,text:s}])','SRC01',false],
  ['const s=load("calc");await flow.edit(s,"rerun",{inputs:{x:2}})','SRC01',false],
  ['store("x","print(1)");const y=load("x");const z=y.replaceAll("1","2");'+send('code:z'),'SRC01',true],
  ['const x=load("p");'+send('code:x.slice(0,3)+x.slice(4)'),'SRC01',true],
  ['const x=load("p");'+send('code:x.split("\\n").join("\\r\\n")'),'SRC01',true],
  ['const x=load("p");'+send('code:x,inputs:{name:load("data").replace("a","b")}'),'SRC01',false],
  ['const x=load("p");text(x.replace("a","b"));'+send('code:"print(2)"'),'SRC01',false],
  ['const x=load("p");'+send('code:"print(raw)"+JSON.stringify(x.path)'),'SRC01',false],
  ['const x=load("p").replace("a","b");eval(load("wrapper"))("test",x)','SRC01',true],
  ['const x=load("p").replace("a","b");eval(load("display"))("test",x)','SRC01',false],
  ['const x=load("p").replace("a","b");{const x="print(3)";'+send('code:x')+'}','SRC01',false],
  ['const x=load("p");'+send('code:"print(3)"')+'; // load("p").replace("3","2")','SRC01',false],
  ['const path=load("path").split("/")[0];'+send('code:'+String.fromCharCode(96)+'print("\${path}")'+String.fromCharCode(96)),'SRC01',false],
  ['const meta=load("path");store("f",'+String.fromCharCode(96)+'root="\${meta.base}"'+String.fromCharCode(96)+');'+send('code:load("f")'),'SRC01',false],
  ['const t=load("p").replace("A","B");'+send('code:"use(nativeValues)",inputs:{data:t}'),'SRC01',false],
  ['const name=load("p");text(name);'+send('code:"hello"'),'SRC01',false],
];
assert.equal(new Set(S.map(x=>x.id)).size,S.length);
assert.deepEqual([...rules.keys()].sort(),S.map(x=>x.id).sort());
assert.equal(new Set(types.map(t=>t.label)).size,types.length);
assert.equal(new Set(types.map(t=>t.number)).size,types.length);
assert(types.length>50&&types.length<rules.size);
assert.deepEqual(types.flatMap(t=>t.signals).sort(),S.map(x=>x.id).sort());
const rows=[],checks=[];
const sha=s=>createHash('sha256').update(s).digest('hex');
function signals(src,id){
    const r=audit(src,{wrappers:{wrapper:1}});
    assert(!r.skipped,JSON.stringify([id,r.skipped]));
    for(const s of r.signals)assert.equal(s.type,typeByRule.get(s.rule));
    return [...new Set(r.signals.map(s=>s.rule))];
}
const has=(src,id)=>signals(src,id).includes(id);
for(const {id,bad,good}of S){
    const found=signals(bad,id),control=signals(good,id);
    rows.push({id,type:typeByRule.get(id),bad:sha(bad),good:sha(good),found,control,detected:found.includes(id),rejected:!control.length});
}
for(const [s,id,expected]of extras)checks.push({sha:sha(s),ok:has(s,id)===expected});
const wrong=rows.filter(r=>!r.detected||!r.rejected).map(r=>[r.id,r.detected,r.rejected]);
const extra=checks.flatMap((c,i)=>c.ok?[]:[i]);
console.log(JSON.stringify({types:types.length,rules:rows.length,wrong,extra,noise:rows.filter(x=>x.control.length).map(y=>[y.id,y.control])}));
if(out)await writeFile(out,JSON.stringify({rows,checks},null,2)+'\n',{flag:'wx'});
assert.equal(wrong.length+extra.length,0,'Signal, counterexample or extra check failed');
// Optional export for local review only. The strings are diagnostic fragments, not code to run.
if(process.argv[4])await writeFile(process.argv[4],JSON.stringify(S,null,2)+'\n',{flag:'wx'});

// @exec: {"yield_time_ms":60000}
// One real Code Mode cell. Only the public Native tool performs local operations.
if(typeof tools.tool_search==='function')await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const invoke=async (a)=>{
  let r=await tools.mcp__native_js__js({...a,output_format:"raw"});
  while(r.structuredContent?.state==="running"){
    r=await tools.mcp__native_js__js({title:"Дождаться проверки библиотеки",job_id:r.structuredContent.job_id,wait_ms:15000,output_format:"raw"});
  }
  if(r.isError)throw Error(r.content?.find(x=>x.type==="text")?.text?.slice(-300)??a.title);
  return r;
};
const query=async (a)=>(await invoke({catalog:a,title:"Найти "+(a.query||"установленные средства Bun")})).structuredContent;
const settled=async items=>{
  const results=await Promise.allSettled(items);
  const failures=results.flatMap((r,i)=>r.status==='rejected'?[[i,String(r.reason)]]:[]);
  if(failures.length)throw Error(JSON.stringify(failures));
  return results.map(r=>r.value);
};
const [first,...programs]=await settled([query({language:"bun",limit:20}),...['tsc','csv2json','ruff.exe'].map(queryText=>query({query:queryText,language:"program",manager:true}))]);
const calls=[first];
for(let offset=first.next_offset;offset!==null;){
  const page=await query({language:"bun",limit:20,offset});
  if(page.next_offset!==null&&page.next_offset<=offset)throw Error("Pagination");
  calls.push(page);offset=page.next_offset;
}
const packages=calls.flatMap(p=>p.items);
if(packages.length!==first.total||new Set(packages.map(p=>p.name)).size!==first.total)throw Error("Catalog is incomplete");
const chosen=packages.filter(row=>row.direct).map(row=>{
  // Parse only an allowlisted import specifier. Never eval package metadata.
  const m=/^await import\((Bun\.resolveSync\()?"([a-z0-9.@_\-/]+)"(,process\.env\.NODE_PATH\))?\)$/i.exec(row.usage);
  if(!m||!!m[1]!==!!m[3]||![row.name,row.name+"/node"].includes(m[2]))throw Error("Unexpected module reference: "+row.name);
  return [row.name,m[2],!!m[1]];
});
const commandData=programs.map((p,i)=>{
  const item=p.items[0];
  if(item.name!==["tsc","csv2json","ruff.exe"][i])throw Error("Missing command");
  if(!item.relative_path||item.relative_path.includes("..")||! /^(node|bun|python)\//i.test(item.relative_path))throw Error("Unknown source");
  return [item.name,item.relative_path,item.interpreter??"direct"];
});
if(new Set(programs.map(p=>p.manager)).size!==1)throw Error("Mixed environments");
const node=`await (async ()=>{
  const fs=await import("node:fs/promises"), path=await import("node:path");
  const exec=(await import("node:util")).promisify((await import("node:child_process")).execFile);
  const root=path.dirname(nativeValues.manager);
  const cfg=JSON.parse(await fs.readFile(path.join(root,"runtimes.json"),"utf8"));
  const found=await Promise.allSettled(nativeValues.commands.map(async ([name,rel,how])=>{
    const file=await fs.realpath(path.join(root,rel));
    const destination=path.relative(root,file);
    if(destination.startsWith("..")||path.isAbsolute(destination))throw Error("Unexpected location");
    const arg=name==="csv2json"?[path.join(nodeRepl.cwd,"sample119.csv")]:["--version"];
    const r=await exec(how==="node"?cfg.node:file,how==="node"?[file,...arg]:arg,{shell:false,windowsHide:true,timeout:13000});
    return [name,r.stdout.trim().slice(0,126)];
  }));
  nodeRepl.write(JSON.stringify(found.map(r=>r.status==="fulfilled"?r.value:["error",String(r.reason).slice(0,150)])));
})();`;
const bun=`const verified119: Record<string,number|string> = {};
let explicit119=0;
for (const [name,spec,local] of nativeValues.chosen){
  try{const file=Bun.resolveSync(spec,local?process.env.NODE_PATH:process.cwd());
    if(!file.replaceAll(String.fromCharCode(92),"/").includes("/packages/native/bun/node_modules/"))throw Error("Not an installed dependency");
    const value=await import(local?file:spec);
    if(local)explicit119++;
    verified119[name]=value&&Object.keys(value).length?1:"No exports";
  }catch(e){verified119[name]=String(e).slice(0,96);}
}
console.log(JSON.stringify({verified:verified119,explicit:explicit119}));`;
const [runtime,program]=await settled([
 invoke({title:"Проверить все прямые импорты в Bun без скрытой установки",language:"bun",source_type:"typescript",code:bun,inputs:{chosen},session_id:'catalog119',timeout_ms:60000,yield_after_ms:14500}),
 invoke({title:"Проверить tsc, Ruff и конвертацию CSV в JSON",code:node,inputs:{commands:commandData,manager:programs[0].manager}}),
]);
const js=program.content?.find(b=>b.type==='text')?.text;
text(JSON.stringify({total:first.total,pages:calls.length,bun:JSON.parse(runtime.structuredContent.stdout.text),programs:JSON.parse(js)}));

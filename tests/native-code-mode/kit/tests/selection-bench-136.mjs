// Compare direct catalog selection only. No model, terminal, Desktop, or network.
import {readFile,readdir} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
const [plugin,root]=process.argv.slice(2).map(s=>resolve(s));
const json=async path=>JSON.parse(await readFile(path,'utf8'));
const {version}=await json(join(plugin,'plugin.json'));
const groups=await Promise.all(['real-intents-133.json','decimal-queries-134.json','other-runtimes-136.json'].map(
 n=>json(new URL(n,import.meta.url))));
const rows=groups.flat();
const names=await readdir(join(plugin,'native-releases'));
if(names.length!==1||rows.length!==62)throw Error('Unexpected input');
const begin=performance.now();
const {workbench}=await import(pathToFileURL(join(plugin,'native-releases',names[0],'native-workbench.mjs')));
const load_ms=performance.now()-begin;
const run=async()=>{
 const result=[],start=performance.now();
 for (const [query,want,language] of rows){
   const inputs=language?{query,language}:{query};
   const t=performance.now();
   let r;
   try{({result:r}=await workbench({title:'Подобрать средство',op:'help',inputs,output_format:'raw'},{packages:{root},auth:{}}));}catch(e){
    if(result.length<41)throw e;
    result.push({ok:false,issue:'rejected',ms:performance.now()-t,bytes:0});
    continue;
   }
   const ms=performance.now()-t;
   if(r.isError&&result.length>=41){result.push({ok:false,issue:'rejected',ms,bytes:0});continue;}
   if(r.isError||!r.structuredContent||r.structuredContent.version!==version)throw Error('Unexpected selection response');
   const {selection:s,proposal:p}=r.structuredContent;
   const name=s?.name??s?.op??s?.language??'-';
   const bytes=Buffer.byteLength(JSON.stringify(r.structuredContent));
   result.push({name,language:s?.language,kind:s?.kind,version:s?.version,proposal:p?.name,
      ok:want.split('|').includes(name)&&(!language||!s?.language||s.language===language),ms,bytes});
 }
 return {wall_ms:performance.now()-start,rows:result};
};
const first=await run();
const warm=await run();
console.log(JSON.stringify({version,engine:names[0],load_ms,first,warm}));

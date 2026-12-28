// Run in actual Code Mode, with one distinct process and variable scope per chat.
async function checkPressure({chat,rounds}) {
 const out={attempts:0,done:0,failures:[],saved:[],ms:[],sequences:[],pids:[],reads:0};
 if(typeof tools.tool_search==='function')await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
 const exec=async opts=>{
  let x=await tools.mcp__native_js__js({...opts,output_format:'raw'});
  for(let i=0;!x.isError&&x.structuredContent?.state==='running'&&i<3;i++)
    x=await tools.mcp__native_js__js({title:'Дождаться текущего замера',job_id:x.structuredContent.job_id,wait_ms:15000,output_format:'raw'});
  return x;
 };
 for(let i=0;i<rounds;i++){
   const counter=out.done+1;
   const title='Проверить короткий вывод '+(i+1);
   const code='import os\n'+(out.done===0?'seq136 = 0\n':'')+'seq136+=1\nprint("'+chat+'",seq136,os.getpid(),"x"*1770)';
   const start=Date.now();
   const r=await exec({title,language:'python',session_id:'pressure',code});
   out.ms.push(Date.now()-start);out.attempts++;
   if(r.isError){
     const v=(r.content[0]?.text||'');
     out.failures.push({i,why:v.includes('Достигнут лимит запусков')?'quota':v.slice(-108)});
     if(out.failures.length>=9)break;
     continue;
   }
   const q=r.structuredContent,s=(q?.stdout?.text??'').trim().split(' ');
   if(s.length!==4||s[0]!==chat||s[1]!==String(counter)||s[3]!=='x'.repeat(1770)||!q?.job_id||q.exit_code!==0)throw Error('Result mismatch '+i);
   out.done++;out.sequences.push(+s[1]);if(!out.pids.includes(s[2]))out.pids.push(s[2]);
   if([0,16,32,rounds-1].includes(i))out.saved.push([q.job_id,s[1]]);
 }
 if(out.pids.length!==1)throw Error('Unexpected restart');
 for(const [job_id,n]of out.saved){
   const obs=await exec({title:'Дочитать предыдущий вывод',job_id,wait_ms:0});
   const text=obs.structuredContent?.stdout?.text??'';
   if(obs.isError||text.trim()!==chat+' '+n+' '+out.pids[0]+' '+'x'.repeat(1770))throw Error('Missing early output '+n+' '+String(obs.content?.[0]?.text).slice(-49));
   out.reads++;
 }
 out.saved=out.saved.length;
 return out;
}

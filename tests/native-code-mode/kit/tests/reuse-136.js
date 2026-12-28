// Verify actual operation results through the actual Code Mode tool. The test
// home is disposable. Print receipts only, never full source files or prompts.
async function nativeReuse(config) {
  const {group,root,version}=config, rows=[], facts={};
  const tool='mcp__native_js__js';
  if(typeof tools.tool_search==='function')await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
  const require=(test,msg)=>{if(!test)throw Error(msg)};
  const pretty=x=>JSON.stringify(x??null);
  async function raw(name,title,args,validate,asJson=false) {
    const time=Date.now();
    const r={name,ms:0,waits:0,ok:false};
    rows.push(r);
    try{
      let resp=await tools[tool]({title,...args,output_format:'raw'});
      while(!resp.isError&&['running','stopping'].includes(resp.structuredContent?.state)&&r.waits<20){
        const job_id=resp.structuredContent.job_id;
        require(!!job_id,'job id');
        resp=await tools[tool]({title:'Дождаться · '+title.slice(0,55),job_id,wait_ms:15000,output_format:'raw'});
        r.waits++;
      }
      const data=resp.structuredContent;
      const s=data?.stdout?.text??resp.content?.filter(c=>c.type==='text').map(c=>c.text).join('\n');
      if(resp.isError||data?.exit_code||['failed','running','stopping'].includes(data?.state))
        throw Error((data?.stderr?.text??s??'нет ответа').slice(-240));
      r.bytes=unescape(encodeURIComponent(pretty(data??s))).length;
      const val=asJson&&data?.stdout?JSON.parse(data.stdout.text):data??s;
      require(validate(val,s),'не пройдена проверка '+name+' · поля '+Object.keys(val??{}).slice(0,11).join(','));
      r.ok=true;
      return val;
    } catch(e){r.why=String(e).slice(-249);throw e}finally{r.ms=Date.now()-time}
  }
  const op=(action,title,inputs,check,options={})=>raw(action,title,{op:action,...(inputs?{inputs}:{}),...options},check,true);
  const same=(x,y)=>pretty(x)===pretty(y);
  const all=async calls=>{
    const items=await Promise.allSettled(calls);
    const errors=items.filter(x=>x.status==='rejected').map(x=>String(x.reason));
    if(errors.length)throw Error(errors.join(' / '));
    return items.map(x=>x.value);
  };
  // Identical integer reduction at each invocation. The marker is only for
  // process/variable continuity, never a shortcut to the expected answer.
  const round=config.round??0;
  const languages=['node','python','powershell','bun'];
  const codes=(language,session,first,add)=>{
    const init=first||!session;
    const cases={
     node:(init?'let calls136=0;\n':'')+'calls136++;'+(session?'nodeRepl.write':'console.log')+'(JSON.stringify([Array.from({length:256},(_,i)=>i+1).reduce((a,b)=>a+b,0)+'+add+',calls136,0]));',
     python:'import os,json\n'+(init?'calls136=0\n':'')+'calls136+=1\nprint(json.dumps([sum(range(1,257))+'+add+',calls136,os.getpid()]))',
     powershell:(init?'$calls136=0\n':'')+'$calls136++\n$s136=(1..256|Measure-Object -Sum).Sum+'+add+'\n[Console]::WriteLine((@($s136,$calls136,$PID)|ConvertTo-Json -Compress))',
     bun:(init?'globalThis.calls136=0;':'')+'globalThis.calls136++;console.log(JSON.stringify([Array.from({length:256},(_,i)=>i+1).reduce((a,b)=>a+b,0)+'+add+',globalThis.calls136,process.pid]));'
    };
    return cases[language];
  };
  const groups={async ab(){
    for(let k=0;k<4;k++){
      const language=languages[(k+round)%4];
      let pid;
      for(const phase of ['cold','warm']){
        const first=phase==='cold';
        const index=round+(first?0:1);
        const order=(index+languages.indexOf(language))%2?['session','isolated']:['isolated','session'];
        for(const mode of order){
          const session=mode==='session', id=language+'-'+phase+'-'+mode;
          const code=codes(language,session,first,index);
          const options=session?{session_id:'series136'}:{mode};
          await raw(id,(session?'Сеанс':'Отдельный запуск')+' · '+language+' · '+(first?'первый':'повторный')+' расчёт',{language,code,...options},(value,s)=>{
            let result;
            try{result=JSON.parse(s.trim())}catch{facts.error=s?.slice(-101);return false}
            if(result.length!==3||result[0]!==32896+index||result[1]!==(!first&&session?2:1))return false;
            if(language!=='node'){
              if(!Number.isInteger(result[2])||result[2]<=0)return false;
              if(session){if(!first&&pid!==result[2])return false;pid=result[2]}
              if(!session&&pid===result[2])return false;
            }
            facts[id]={output:result[0],count:result[1],pid:result[2]||null,inside:value?.elapsed_ms??null};
            return true;
          });
        }
      }
    }
  }};
  try{await groups[group]();return {ok:true,rows,facts}}catch(e){return {ok:false,rows,facts,why:String(e).slice(-240)}}
}

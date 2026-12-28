// Verify actual operation results through the actual Code Mode tool. The test
// home is disposable. Print receipts only, never full source files or prompts.
async function nativeExtended(config) {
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
  const decode=s=>{let a=0,n=0,b=[];for(const c of s){let x='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'.indexOf(c);if(x<0)break;a=a<<6|x;n+=6;if(n>=8){n-=8;b.push(a>>n&255)}}let u='';for(let k of b)u+='%'+k.toString(16).padStart(2,'0');return decodeURIComponent(u)};
  async function request(name,title,args,check,negative=false,kind=tool,fmt='raw'){
    const r={name,ok:false};rows.push(r);const t=Date.now();
    try{
      const x=await tools[kind]({title,...args,output_format:fmt});
      const link=x.content?.find(s=>s.type==='resource_link'&&s.uri.startsWith('data:application/json;base64,'));
      const q=link?JSON.parse(decode(link.uri.split(',')[1])):x.structuredContent;
      const s=x.content?.filter(y=>y.type==='text').map(y=>y.text).join('\n')??'';
      r.negative=negative;
      require(!!x.isError===negative&&check(q,s,x),name+' · '+pretty(q?Object.keys(q):[]).slice(-95)+' · '+s.slice(-127));
      r.ok=true;return q;
    }finally{r.ms=Date.now()-t}
  }
  const control=(a,n,e,p)=>raw('edit.'+a,n,{edit:{action:a,...e}},p);
  const groups={
    async versions(){
      const code='cost=14\ncount=2\nprint(count*cost)';
      await raw('source','Посчитать по исходной версии',{language:'python',code,code_ref:'refFirst'},(v,s)=>s.trim()==='28');
      await raw('edit.apply','Заменить две строки и пересчитать',{edit:{ref:'refFirst',changes:[{start:1,end:2,text:'cost=7\ncount=6'}]},code_ref:'refNext'},(v,s)=>s.trim()==='42');
      await request('conflict','Отклонить конфликт по старой версии',{edit:{ref:'refFirst',changes:[{start:2,text:'count=8'}]}},(v,s)=>s.length>0,true);
      await control('show','Проверить версию построчно',{ref:'refNext',start:2,end:3},x=>x.code==='count=6\nprint(count*cost)');
      await control('find','Проверить найденные строки',{ref:'refNext',query:'count'},x=>x.matches.length===2);
      await control('diff','Получить точные изменения',{ref:'refNext'},x=>x.changes.some(y=>y.text==='count=6')&&x.changes.some(y=>y.text==='cost=14'));
      await raw('edit.fork','Отвести отдельную ветку или эксперимент',{edit:{ref:'refFirst',action:'fork',changes:[{start:2,text:'count=4'}]},code_ref:'refFork'},x=>x.ref==='refFork');
      await raw('edit.rollback','Восстановить исходные строки',{edit:{ref:'refNext',action:'rollback',to:'refFirst'},code_ref:'refBack'},x=>x.ref==='refBack');
      for(const [ref,value]of [['refBack',28],['refFork',56],['refNext',42]])await raw('edit.rerun','Проверить независимый повтор '+ref,{edit:{ref,action:'rerun'}},(_,s)=>+s.trim()===value);
      await control('history','Сверить состав версий',{},x=>['refBack','refFork','refFirst','refNext'].every(ref=>x.items.some(y=>y.ref===ref)));
      facts.totals=[28,42,28,56,42];
    },
    async transfer(){
      const saved=v=>v?.transfer?.saved?.version>0;
      const x=await raw('values.put','Сохранить строки ведомости',{values:'put',inputs:{stock:{q:[1,4,6,13]}}},v=>Number.isSafeInteger(v.versions.stock)&&v.versions.stock>0);
      const py=await raw('handoff.python','Передать Python только две нужные строки',{language:'python',code:'native_send(sum(native_values["q"]))',save_as:'sumPy',load_parts:{q:{name:'stock',version:x.versions.stock,path:['q'],start:1,count:2}}},saved);
      await raw('handoff.bun','Рассчитать в TypeScript по зафиксированной версии',{language:'bun',source_type:'typescript',code:'const a136: number = nativeValues.sumPy; nativeSend(a136*4);',save_as:'sumTs',load_versions:{sumPy:py.transfer.saved.version}},saved);
      await raw('handoff.powershell','Скорректировать число в PowerShell',{language:'powershell',code:"$NativeExport = [int]$NativeValues['sumTs'] + 2",save_as:'sumPs',load_values:['sumTs']},saved);
      const nodeResult=await raw('handoff.node','Передать итог из Node',{language:'node',code:'nativeSend({value:nativeValues.sumPs,desc:"итог"})',save_as:'sumNode',load_values:['sumPs']},saved);
      await request('unpinned','Запретить чтение незафиксированной версии',{values:'read',load_values:['sumNode']},(v,s)=>s.includes('load_versions')&&s.includes('load_parts'),true);
      const r=await raw('values.read','Прочитать итог и описание',{values:'read',load_versions:{sumNode:nodeResult.transfer.saved.version}},v=>v.values.sumNode.value===42&&v.values.sumNode.desc==='итог');
      facts.final=r.values.sumNode.value;
      await raw('values.list','Проверить каталог версий переменных',{values:'list'},v=>v.values.length>=5);
      await request('conflict','Исключить затирание версии переменной',{values:'put',inputs:{stock:1},if_version:x.versions.stock+1},(v,s)=>!!s,true);
      await raw('values.drop','Снять временную версию исходника',{values:'drop',save_as:'stock',if_version:x.versions.stock},v=>v.dropped.name==='stock');
    },
    async pages(){
      const q=await raw('large','Получить длинную строку без возврата целиком в модель',{language:'python',code:'import sys\nsys.stdout.buffer.write(("Я"*10000+"END").encode("utf-8"))'},x=>x.streams.stdout.bytes===20003&&!!x.job_id);
      let bytes=0,offset=0,parts=0,whole='';
      do{
        const p=await request('page','Дочитать исходный вывод · часть '+(++parts),{job_id:q.job_id,stream:'stdout',offset,limit_bytes:4998},v=>v.offset===offset&&!!v.base64);
        whole+=decode(p.base64);bytes+=p.base64.length*3/4-(p.base64.endsWith('==')?2:p.base64.endsWith('=')?1:0);
        if(p.next_offset==null)break;
        require(p.next_offset===bytes&&p.next_offset>offset&&parts<10,'обрыв страницы');
        offset=p.next_offset;
      }while(true);
      facts.bytes=bytes;facts.parts=parts;
      require(whole==='Я'.repeat(10000)+'END'&&bytes===20003,'последний байт');
      const cap=await raw('values.capture','Передать двоичный поток без повторного запуска',{values:'capture',job_id:q.job_id,stream:'stdout',save_as:'origin'},v=>v.source?.bytes===bytes&&v.versions?.origin>0);
      await raw('roundtrip','Сверить все байты в отдельном процессе Python',{language:'python',session_id:'confirm',code:'print(native_values["origin"]==("Я"*10000+"END").encode("utf-8"))',load_versions:{origin:cap.versions.origin}},(_,s)=>s.trim()==='True');
    },
    async jobs(){
      const begin=(language,code,name)=>request('running','Запустить вычисление '+name,{language,code,yield_after_ms:10,session_id:name},x=>x.state==='running'&&x.job_id);
      const [a,b]=await all([begin('python','import time\ntime.sleep(.75)\nprint(42)','pidA'),begin('bun','await Bun.sleep(850);console.log(42);','pidB')]);
      require(a.job_id!==b.job_id,'разные задания');
      const job_ids=[a.job_id,b.job_id];
      await request('group.any','Дождаться первого завершения',{job_ids,wait_for:'any',wait_ms:15000},x=>x.succeeded>=1&&x.jobs.length===2);
      await request('group.all','Проверить все ветви',{job_ids,wait_for:'all',wait_ms:15000},x=>x.pending===0&&x.succeeded===2);
      for(const job_id of job_ids)await raw('wait','Дождаться запуска и получить итог',{job_id,wait_ms:0},(v,s)=>s.trim()==='42');
      const c=await begin('python','import time\ntime.sleep(7)','toCancel');
      const action='mcp__native_js__exec_job';
      if(typeof tools.tool_search==='function')await tools.tool_search({query:'native_js exec_job action cancel',limit:3});
      await request('stop','Отменить собственную тестовую задачу',{job_id:c.job_id,action:'cancel',wait_ms:8000},v=>v.state==='cancelled',false,action);
      await request('cancel.finished','Проверить, что завершение до отмены не сменилось на cancelled',{job_id:b.job_id,action:'cancel',wait_ms:250},v=>v?.state==='completed'&&v.exit_code===0&&v.stdout?.text.trim()==='42',false,action);
      await request('cancel.unavailable','Проверить отказ отмены недоступного задания',{job_id:'30b31f08-8aa4-40e1-aaed-aa589a87ce21',action:'cancel',wait_ms:250},(v,s)=>s.includes('недоступ'),true,action);
      await request('wait.cancelled','Отличить удачную отмену от прерванного задания',{job_id:c.job_id,wait_ms:0},v=>v?.state==='cancelled',true);
    },
    async signals(){
      await raw('empty','Проверить успешное выполнение без текста',{language:'python',code:'nothing136=6*7'},(v,s)=>v.state==='completed'&&v.streams?.stdout?.bytes===0);
      await request('stderr','Проверить возврат ошибки и потока stderr',{language:'python',code:'raise ValueError("проверка 136")'},v=>v.state==='failed'&&v.stderr?.text?.includes('проверка 136'),true);
      await request('timeout','Ограничить время только тестовой ячейки',{language:'python',session_id:'timer136',code:'import time\ntime.sleep(4)',timeout_ms:350,yield_after_ms:1200},(v,s)=>v?.state==='timed_out'||/время|таймаут/i.test(s),true);
      await raw('afterTimeout','Запустить проверку после таймаута',{language:'python',session_id:'timer136',code:'print(42)'},(v,s)=>s.trim()==='42');
      await request('miss','Исключить чтение несуществующего запуска',{job_id:'e474a5aa-7250-4825-9302-51a36347c39a',wait_ms:0},(x,s)=>s.includes('недоступ'),true);
      await request('report','Проверить разметку штатного отчёта',{language:'python',code:'print("отчёт 42")'},(x,s)=>s.includes('print')&&s.includes('отчёт 42'),false,tool,'report');
      await request('raw_view','Проверить код и JSON в дословном режиме',{language:'python',code:'print(\'{"value":42}\')'},(x,s)=>s.includes('print')&&s.includes('42'),false,tool,'raw_view');
    }
  };
  try{await groups[group]();return {ok:true,rows,facts}}catch(e){return {ok:false,rows,facts,why:String(e).slice(-240)}}
}

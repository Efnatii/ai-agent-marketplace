// Verify actual operation results through the actual Code Mode tool. The test
// home is disposable. Print receipts only, never full source files or prompts.
async function nativeRuntimes(config) {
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
  const queries={
  "sql": "Выбрать строки из таблицы с группировкой по артикулу",
  "csharp": "Программа C# с десятичным типом decimal для расчёта сумм",
  "cpp": "Компиляция C++ с std::vector",
  "rust": "Запуск фрагмента Rust с Vec",
  "julia": "Матрицы и собственные значения Julia",
  "r": "Статистическая модель в R",
  "matlab": "Прочитать массив измерений в MATLAB",
  "octave": "Расчёт матриц GNU Octave",
  "lua": "Прочитать таблицу Lua",
  "wasm": "Выполнить WebAssembly из WAT",
  "c": "Запуск C с заголовком stdio.h",
    node:'Вычислить произведение с помощью nodeRepl без зависимостей',
    python:'Вычислить произведение в Python без зависимостей',
    powershell:'Выполнить штатный командлет Measure-Object',
    bun:'Проверить результат умножения в Bun без зависимостей',
    typescript:'Вычислить произведение в TypeScript без зависимостей'
  };
  const program={
    node:'nodeRepl.write(String(21*2));',
    python:'print(21*2)',
    powershell:'Write-Output ((@(20,22) | Measure-Object -Sum).Sum)',
    bun:'console.log(21*2);',
    typescript:'const factor136:number=2;console.log(factor136*21);',
    sql:'select sum(qty*price) as total from (values(2,11),(1,20)) t(qty,price)',
    csharp:'Console.WriteLine(21*2);',
    c:'#include <stdio.h>\nint main(void){printf("%d\\n",6*7);return 0;}',
    cpp:'#include <iostream>\nint main() { std::cout << 6*7 << std::endl; }',
    rust:'fn main(){println!("{}", 21*2);}',
    r:'cat(21*2,"\\n")',
    lua:'print(7*6)',
    wasm:'(module (func (export "main") (result i32) i32.const 7 i32.const 6 i32.mul))',
    julia:'println(21*2)',
    matlab:"fprintf('Native result %d\\n',21*2);",
    octave:"fprintf('Native result %d\\n',21*2);"
  };
  async function run(id){
    const language=id==='typescript'?'bun':id;
    const h=await op('help','Найти средство · '+id,{query:queries[id],language:id},v=>v.version===version&&v.selection?.language===language);
    const chosen=h.selection;
    facts[id]={via:chosen.kind,language:chosen.language,ts:chosen.source_type};
    const core=['node','bun','powershell','python'].includes(language);
    const options=core?{session_id:'arith'+language}:{};
    if(id==='typescript')options.source_type='typescript';
    if(config.executables?.[id])options.inputs={executable:config.executables[id]};
    await raw(id,'Проверить вычисление · '+id,{language:chosen.language,...options,code:program[id]},(data,stdout)=>{
      let s=stdout?.trim();
      if(!core){
        let q;
        try{q=JSON.parse(s)}catch{}
        if(q&&language==='sql')s=String(q.rows?.[0]?.total);
        else if(q&&typeof q==='object'){
          if(typeof q.exit_code==='number'&&q.exit_code!==0)return false;
          s=String(q.stdout??q.output??'').trim();
        }
      }
      facts[id].value=s?.slice(-70);
      if(data?.session_id)facts[id].session=data.session_id;
      return /^(?:Native result )?42$/.test(s);
    });
  }
  const sets={core:['node','python','powershell','bun','typescript'],compiled:['c','cpp','rust','csharp','wasm'],numeric:['sql','r','julia','octave','lua'],matrix:['matlab']};
  const groups={[group]:async()=>{
    const key=group;
    const errors=[];
    for(const id of sets[key]||[key])try{await run(id)}catch(e){errors.push(id+': '+String(e).slice(-100))}
    if(errors.length)throw Error(errors.join('; '));
  }};
  try{await groups[group]();return {ok:true,rows,facts}}catch(e){return {ok:false,rows,facts,why:String(e).slice(-240)}}
}

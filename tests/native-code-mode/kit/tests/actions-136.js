// Exercise all workbench operations through the actual Code Mode tool. The test
// home is disposable. Print receipts only, never full source files or prompts.
async function nativeActions(config) {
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
  const a={tag:'QF1',unit:'шт',article:'A1',quantity:2,price:'11.50'},b={tag:'KM2',unit:'шт',article:'B2',quantity:1,price:'19.00'};
  const data=[a,b];
  const same=(x,y)=>pretty(x)===pretty(y);
  const all=async calls=>{
    const items=await Promise.allSettled(calls);
    const errors=items.filter(x=>x.status==='rejected').map(x=>String(x.reason));
    if(errors.length)throw Error(errors.join(' / '));
    return items.map(x=>x.value);
  };
  const groups={
    async discovery(){
      const [h,api,kit,profile]=await all([
        op('help','Найти способ проверки единиц',{query:'Проверить единицы в таблице по ключу'},x=>x.version===version&&!!x.operations['table.check']),
        op('api','Проверить адрес библиотеки обмена',null,x=>x.flow.endsWith('native-flow.mjs')&&x.tables.endsWith('native-data.mjs')),
        op('kit','Проверить код оркестратора',null,x=>x.version===version&&x.sha256===config.flow&&x.script.includes('createFlow')),
        op('profile','Проверить активный выпуск',{limit:2},x=>x.release===config.tag&&!!x.resources&&!!x.startup)
      ]);
      facts.startup=profile.startup;
      const doctor=await op('doctor','Найти дополнительные интерпретаторы',{},x=>x.state==='discovery'&&Object.keys(x.languages).length===11);
      facts.found=Object.keys(doctor.languages).filter(k=>doctor.languages[k].state==='found');
    },
    async tables(){
      const q=await op('query','Получить сумму ведомости DuckDB',{sql:'select sum(price::decimal(12,2)*quantity) as s from t where quantity >= ?',bind:[1],tables:{t:data}},r=>Number(r.rows[0].s)===42);
      const t=await op('table.write','Сохранить версию таблицы',{source:data,save:'mini'},r=>r.total===2&&!!r.object.ref);
      await op('table.page','Дочитать последнюю строку',{ref:t.object.ref,start:1,limit:1,columns:['tag']},r=>r.rows.length===1&&r.rows[0].tag===b.tag&&r.next===null);
      await op('table.check','Проверить количество, единицы и дубли',{source:data,key:'tag',expected:2,units:{unit:'шт'},bounds:{quantity:{min:0,integer:true}},sums:{quantity:3}},r=>r.ok&&Number(r.sums.quantity)===3);
      await op('table.diff','Установить единственное отличие',{key:'tag',before:data,after:[{...a,quantity:8},b]},r=>r.changed.length===1&&r.changed[0].fields.quantity.after===8);
      const plan={key:'tag',formulas:{cost:'quantity*price'},sums:['cost']};
      await op('calc.total','Посчитать два произведения',{...plan,source:data},r=>Number(r.totals.cost)===42);
      const c=await op('calc.update','Сохранить пересчёт',{name:'prices',...plan,source:data},r=>Number(r.totals.cost)===42&&r.calculated_rows===2);
      const i=await op('calc.update','Пересчитать одну строку',{name:'prices',...plan,if_version:c.version,changes:[{tag:b.tag,quantity:3}]},r=>Number(r.totals.cost)===80&&r.calculated_rows===1&&r.reused_rows===1);
      await op('calc.page','Раскрыть строку изменённой версии',{name:'prices',version:i.version,start:1,limit:1},r=>r.total===2&&r.rows.length===1);
      facts.total=q.rows[0].s;facts.changed=i.calculated_rows;facts.reused=i.reused_rows;
    },
    async engineering(){
      const requirements=data.map(v=>v.tag);
      await op('engineering.check','Сверить исходные строки с независимой копией',{source:data,evidence:[b,a],requirements,require_all:true},r=>r.ok&&Number(r.quoted_total)===42);
      const {unit,...missing}=b;
      const test=await op('engineering.check','Проверить выявление отсутствующей единицы',{source:data,evidence:[a,missing],compare:['article','unit']},r=>config.baseline?typeof r.ok==='boolean':!r.ok&&r.quoted_total===null&&r.issues.some(e=>e.field==='unit'&&e.type==='missing_field'));
      facts.missingUnitRejected=!test.ok;
      const before=root+'/a.md',after=root+'/b.md';
      const d=await op('document.read','Разобрать файл со схемой',{path:before,save:'scheme'},r=>r.complete&&!!r.object.ref&&r.records.length>=1);
      await op('document.verify','Проверить извлечение текста',{path:before},r=>r.complete&&r.hash===d.hash);
      await op('document.diff','Проверить смену уставки',{before:{ref:d.object.ref},after},r=>r.changed.length===1);
      const project={name:'circuit'};
      await op('index.update','Обновить индекс двух исходников',{...project,project:root,paths:['a.md','b.md']},r=>r.updated.length===2);
      const results=await op('index.search','Найти упоминания QF1',{...project,query:'QF1'},r=>r.matches.length>=2);
      await op('index.source','Вернуться в исходную запись',{...project,id:results.matches[0].id},r=>pretty(r).includes('QF1'));
      await op('index.impact','Найти документы для перепроверки',{...project,tags:['QF1']},r=>r.affected.length===2&&r.type==='review_required');
    },
    async objects(){
      const p=await op('object.put','Сохранить значение',{name:'value',value:42},r=>r.ref.version===1);
      const ref=p.ref;
      await op('object.info','Сверить хеш объекта',{ref},r=>r.ref.hash===ref.hash);
      await op('object.read','Прочитать исходное число',{ref},r=>r.value===42);
      await op('object.page','Проверить первый байт числа',{ref,start:0,count:1},r=>r.next===1&&r.base64==='NA==');
      const fork=await op('object.fork','Создать независимую ветку',{ref,name:'branch'},r=>r.ref.version===1&&r.ref.hash===ref.hash);
      await op('object.put','Сохранить замену',{name:'value',value:100,if_version:1},r=>r.ref.version===2);
      const back=await op('object.restore','Восстановить первое значение',{ref,name:'value',if_version:2},r=>r.ref.version===3&&r.ref.hash===ref.hash);
      await op('object.trace','Проверить происхождение',{ref:back.ref},r=>r.sources[1].ref.hash===ref.hash);
      await op('object.list','Сверить три версии',{name:'value',history:true},r=>r.objects.length===3);
      await op('checkpoint.put','Сохранить результат шага',{id:'proof',version:{rev:1},value:{amount:42}},r=>r.saved);
      await op('checkpoint.get','Восстановить результат шага',{id:'proof',version:{rev:1}},r=>r.hit&&r.value.amount===42);
      await op('checkpoint.get','Отбросить несовместимое состояние',{id:'proof',version:{rev:2}},r=>!r.hit&&r.reason==='changed');
      await op('view','Подготовить таблицу для просмотра',{kind:'table',data, title:'Контроль двух строк'},r=>r.kind==='table');
    },
    async snapshots(){
      const s=await op('snapshot.save','Запомнить данные Python',{name:'memory',values:{qty:[41,42]}},r=>r.saved.includes('qty'));
      await op('snapshot.load','Прочитать переменную из снимка',{ref:s.object.ref},r=>same(r.values.qty,[41,42]));
      await raw('python.create','Объявить переменную для наблюдения',{language:'python',session_id:'watch',code:'counter136=20\nprint(counter136)'},(_,s)=>s.trim()==='20');
      await op('snapshot.watch','Начать наблюдение за числом',{name:'auto',keys:['counter136']},r=>r.watching==='auto',{session_id:'watch'});
      await raw('python.advance','Изменить наблюдаемую переменную',{language:'python',session_id:'watch',code:'counter136+=22\nprint(counter136)'},(_,s)=>s.trim()==='42');
      await op('snapshot.unwatch','Закрыть наблюдение',{name:'auto'},r=>r.stopped,{session_id:'watch'});
      const list=await op('object.list','Найти итоговую версию снимка',{name:'auto',history:true},r=>r.objects.length>=2);
      const last=list.objects.reduce((a,b)=>a.ref.version>b.ref.version?a:b);
      await op('snapshot.load','Сверить сохранённое значение',{ref:last.ref},r=>r.values.counter136===42);
    },
    async recipes(){
      const def={name:'staged',description:'Проверка границы ведомости',steps:[
        {id:'cost',op:'value',inputs:{$param:'qty'}},
        {id:'guard',op:'require',inputs:{condition:{$param:'ok'},value:{$step:'cost'}}}],
        tests:[{params:{qty:42,ok:true},expected:42}]};
      const saved=await op('recipe.save','Записать проверенный рецепт',def,r=>r.object.ref.version===1);
      const ref='staged';
      await op('recipe.search','Найти рецепт по назначению',{query:'границы ведомости'},r=>r.count===1);
      await op('recipe.test','Выполнить пример рецепта',{ref},r=>r.ok);
      await op('recipe.plan','Получить план рецепта',{ref},r=>r.ref.version===1);
      await op('recipe.impact','Проверить обратные зависимости',{name:ref},r=>Array.isArray(r.affected));
      await op('recipe.run','Зафиксировать прерванный шаг',{ref,run_id:'boundary',params:{qty:42,ok:false}},r=>r.failed==='guard');
      await op('recipe.resume','Продолжить с проверенного шага',{ref,run_id:'boundary',params:{qty:42,ok:true}},r=>r.value===42&&r.trace.some(t=>t.reused));
      await op('recipe.parameters','Найти меняющиеся параметры',{before:{price:19},after:{price:21}},r=>same(r.locations.price,['price'])&&r.before.price===19&&r.after.price===21);
      const path=root+'/recipe.json';
      const v=await op('recipe.export','Перенести рецепт в файл',{ref,path},r=>r.sha256?.length===64);
      await op('recipe.import','Проверить импорт без повторной записи',{path,sha256:v.sha256},r=>r.installed.length===0);
    }
  };
  try{await groups[group]();return {ok:true,rows,facts}}catch(e){return {ok:false,rows,facts,why:String(e).slice(-240)}}
}

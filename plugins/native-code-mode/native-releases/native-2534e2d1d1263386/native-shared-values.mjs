import {decodeValue, encodeValue, VALUE_BYTES} from './native-value-codec.mjs';

import {nameForSession,validValueName as valid} from './native-inline-routing.mjs';

// Wire objects arrive as JSON. Keep arguments as data through all four
// kernels, and never store a caller's parameter values with the source.
function names(o,field) {
  if(o===undefined)return [];
  const keys=o && typeof o==='object' && !Array.isArray(o) &&
    [null,Object.prototype].includes(Object.getPrototypeOf(o)) && Object.keys(o);
  if(!keys || keys.length<1 || keys.length>16 || !keys.every(valid))
    throw Error('В '+field+' передайте объект с 1–16 допустимыми именами. Код не выполнялся.');
  return keys;
}

export function createValueStore() {
  // Same nested JSON object on preflight and dispatch, never shared across
  // RPCs. Re-check current snapshot versions when a queued request starts.
  const staged=new WeakMap();
  const scopes=new Map();
  const pending=new Map();
  const waiting=(scope,name)=>[...(pending.get(scope)?.values()??[])].filter(v=>name===undefined||v.name===name);
  let total=0, serial=0;
  const clean=(scope,values)=>{
    for(const v of values.values()) total-=v.bytes;
    scopes.delete(scope);
  };
  const describe=({name,version,bytes,type})=>({name,version,bytes,type});
  const conflict = (name,current) => Error('Версия «'+name+'» изменилась. Текущая версия '+(current?.version??0)+'. Данные не перезаписаны.');
  function metadata(scope,args) {
    if (!scope) throw Error('Не удалось определить область данных чата.');
    const values=scopes.get(scope);
    const {values:op,save_as:name,if_version:expected,title}=args;
    if (Object.keys(args).some(k=>!['values','save_as','if_version','title','output_format'].includes(k))||
        title!==undefined&&typeof title!=='string'||!['report','raw','raw_view',undefined].includes(args.output_format))
      throw Error('Для управления данными не передавайте код или параметры запуска.');
    if (op==='drop') {
      if (!valid(name)||!Number.isSafeInteger(expected)||expected<=0)throw Error('Укажите save_as и текущую версию if_version.');
      const value=values?.get(name);
      if (value?.version!==expected) throw conflict(name,value);
      total-=value.bytes;
      values.delete(name);
      if (!values.size) scopes.delete(scope);
      return {text:'Удалено значение «'+name+'» версии '+expected+'.',data:{dropped:describe(value)}};
    }
    if(op!=='list'||name!==undefined||expected!==undefined) throw Error('Для списка укажите только values: "list".');
    const entries=Array.from(values?.values()??[],describe);
    const running=waiting(scope);
    const rows=entries.map(x=>'«'+x.name+'» · версия '+x.version+' · '+x.bytes+' байт');
    for(const p of running)rows.push('Готовится «'+p.name+'» · запуск «'+p.job_id+'».');
    return {text:rows.join('\n')||'Сохранённых значений нет.',data:{values:entries,...(running.length&&{pending:running})}};
  }
  const owners=new Map();
  function authorize(scope,thread) {
    if(!scope||!thread) throw Error('Отсутствует проверенная область данных чата.');
    const prior=owners.get(thread);
    if (prior?.scope===scope) return prior;
    if (prior) {
      prior.active=false;
      pending.delete(prior.scope);
      if(scopes.has(prior.scope)) clean(prior.scope,scopes.get(prior.scope));
    }
    const guard={scope,active:true};
    owners.set(thread,guard);
    return guard;
  }
  function preflight(scope,thread,args) {
    // A stale binding must not advance the branch of an edited program.
    prepare(scope,thread,args,true);
  }
  function prepare(scope,thread,args,stage=false) {
    nameForSession(args);
    const owner=authorize(scope,thread);
    const {save_as:name,load_values:requested,if_version:expected=0,inputs,load_versions:pins}=args;
    if(name===undefined&&requested===undefined&&args.if_version===undefined&&inputs===undefined&&pins===undefined) return;
    const guards=names(pins,'load_versions');
    const direct=names(inputs,'inputs');
    const keys=requested===undefined && guards.length ? guards : requested;
    if((name!==undefined&&!valid(name))||(name===undefined&&args.if_version!==undefined)||!Number.isSafeInteger(expected)||expected<0)
      throw Error('Проверьте имя save_as и версию if_version. Код не выполнялся.');
    if(keys!==undefined&&(!Array.isArray(keys)||!keys.length||keys.length>16||!keys.every(valid)||new Set(keys).size!==keys.length))
      throw Error('В load_values передайте от 1 до 16 разных имён. Код не выполнялся.');
    if(guards.some(k=>!keys.includes(k)||!Number.isSafeInteger(pins[k])||pins[k]<1))
      throw Error('В load_versions нужны положительные целые версии запрошенных значений. Код не выполнялся.');
    if(direct.some(k=>keys?.includes(k)) || direct.length+(keys?.length??0)>16)
      throw Error('В inputs и загружаемых значениях укажите до 16 разных имён без совпадений. Код не выполнялся.');
    const values=scopes.get(scope);
    const current=values?.get(name);
    if(name && (current?.version??0)!==expected) throw Error(conflict(name,current).message+' Код не выполнялся.');
    const items=(keys??[]).map(key=>{
      const running=waiting(scope,key);
      if(running.length)throw Error('Значение «'+key+'» ещё готовится. Дождитесь запуска по job_id '+running.map(v=>v.job_id).join(', ')+'. Код чтения не выполнялся.');
      const obj=values?.get(key);
      if(!obj) throw Error('Значение «'+key+'» отсутствует в этом чате и подключении. Код не выполнялся.');
      if(pins && Object.hasOwn(pins,key) && pins[key]!==obj.version)
        throw Error('Для «'+key+'» запрошена версия '+pins[key]+', текущая '+obj.version+'. Код не выполнялся.');
      return obj;
    });
    const loaded=items.map(describe);
    const supplied=[];
    let bytes=items.reduce((s,v)=>s+v.bytes,0);
    const cached=stage?undefined:staged.get(inputs);
    if(cached) staged.delete(inputs);
    for(const key of direct) {
      let value;
      try { value=cached?.get(key)??encodeValue(inputs[key]); }
      catch(error) {throw Error('Параметр «'+key+'». '+error.message+' Код не выполнялся.');}
      const size=Buffer.byteLength(JSON.stringify(value));
      bytes+=size;
      if(bytes>VALUE_BYTES) break;
      supplied.push({name:key,type:value.t,bytes:size});
      items.push({name:key,value});
    }
    if(bytes>VALUE_BYTES) throw Error('Вход больше 256 КиБ. Запросите меньше значений или используйте файл.');
    if(stage && inputs) staged.set(inputs,new Map(items.slice(loaded.length).map(item=>[item.name,item.value])));
    const info=supplied.length ? {loaded,supplied} : {loaded};
    return {
      frame:{items:items.map(({name,value})=>({name,value})),save:!!name},
      loaded,
      track(job_id) {
        if(!name||!owner.active)return;
        const jobs=pending.get(scope)??new Map();
        pending.set(scope,jobs);
        jobs.set(job_id,{name,job_id});
        return ()=>{
          jobs.delete(job_id);
          if(!jobs.size&&pending.get(scope)===jobs)pending.delete(scope);
        };
      },
      finish(value) {
        if(!owner.active) throw Error('Область разрешений изменилась. Сохранение отменено.');
        if (!name) return info;
        if (!value) throw Error('Код завершился без значения для «'+name+'». Данные не изменены.');
        const data=scopes.get(scope)??new Map();
        const prior=data.get(name);
        if ((prior?.version??0)!==expected) throw conflict(name,prior);
        // Decode once on ingress. Never evaluate text or trust a worker's claimed size.
        decodeValue(value);
        const bytes=Buffer.byteLength(JSON.stringify(value));
        const delta=bytes-(prior?.bytes??0);
        if((!prior&&data.size>=128)||total+delta>16*1024*1024||
          Array.from(data.values()).reduce((s,x)=>s+x.bytes,0)+delta>4*1024*1024)
          throw Error('Недостаточно места в памяти обмена. Удалите ненужные значения или передайте файл.');
        const saved={name,version:++serial,bytes,type:value.t,value};
        data.set(name,saved);
        total+=delta;
        scopes.set(scope,data);
        return {...info,saved:describe(saved)};
      },
    };
  }
  return {authorize,metadata,prepare,preflight};
}

export function describeTransfer(info) {
  const lines=[];
  if(info?.supplied?.length) lines.push('Параметры '+info.supplied.map(x=>'«'+x.name+'»').join(', ')+'.');
  if(info?.loaded?.length) lines.push('Загружено '+info.loaded.map(x=>'«'+x.name+'» v'+x.version).join(', ')+'.');
  if(info?.saved) lines.push('Сохранено «'+info.saved.name+'» · версия '+info.saved.version+' · '+info.saved.bytes+' байт.');
  return lines.join('\n');
}

import {randomBytes} from 'node:crypto';
import {decodeValue, encodeMeasured, wireSize, validatedSize, VALUE_BYTES} from './native-value-codec.mjs';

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

const plain = o=>o!==null && typeof o==='object' && !Array.isArray(o) &&
  [null,Object.prototype].includes(Object.getPrototypeOf(o));
const natural = x=>Number.isSafeInteger(x) && x>=0;
const invalidPart = alias=>Error('Проверьте load_parts для «'+alias+'». Нужны имя, версия, существующий путь и точные границы. Код не выполнялся.');
const partFields=new Set(['name','version','path','start','count']);
function select(source,part,alias) {
  const {path=[],start,count}=part;
  if(!Array.isArray(path)||path.length>20||Object.keys(part).some(k=>!partFields.has(k)))
    throw invalidPart(alias);
  let node=source.value;
  for(const section of path) {
    if(node.t==='o' && typeof section==='string' && section.length<=VALUE_BYTES && section.isWellFormed()) {
      const key=Buffer.from(section).toString('base64');
      node=node.v.find(p=>p.k===key)?.v;
    } else if (node.t==='a' && natural(section)) node=node.v[section];
    else throw invalidPart(alias);
    if(!node) throw invalidPart(alias);
  }
  let span;
  if (start!==undefined || count!==undefined) {
    if(!natural(start)||!natural(count)||!['a','y'].includes(node.t)) throw invalidPart(alias);
    const data=node.t==='a'?node.v:Buffer.from(node.v,'base64');
    if (start>data.length || count>data.length-start) throw invalidPart(alias);
    span={start,count,total:data.length};
    node=node.t==='a'?{t:'a',v:data.slice(start,start+count)}:
      {t:'y',v:data.subarray(start,start+count).toString('base64')};
  }
  return {name:alias,from:source.name,version:source.version,type:node.t,value:node,
    bytes:node===source.value?source.bytes:wireSize(node),...span};
}

// Once validated, snapshot trees are private to the bridge. Pack common
// integer columns for transport only. Strings, byte arrays, large integers,
// floats (including -0) and mixed lists retain their original typed tags.
function compact(node) {
  const {t,v}=node;
  if(t==='a' && v.length>=64 && v.every(x=>x.t==='i'&&Number.isSafeInteger(Number(x.v))&&x.v!=='-0'))
    return {t:'ia',v:v.map(x=>Number(x.v))};
  if(t!=='a'&&t!=='o')return node;
  let packed;
  for (let i=0;i<v.length;i++) {
    const child=t==='a'?v[i]:v[i].v;
    if(child.t!=='a'&&child.t!=='o')continue;
    const slot=compact(child);
    if(slot!==child) {
      packed??=v.slice();
      packed[i]=t==='a'?slot:{k:v[i].k,v:slot};
    }
  }
  return packed?{t,v:packed}:node;
}

function encodeInput(name,x) {
  try {return {name,...encodeMeasured(x)};}
  catch(error) {throw Error('Параметр «'+name+'». '+error.message+' Код не выполнялся.');}
}
function checkBytes(bytes) {
  if(bytes>VALUE_BYTES) throw Error('Вход больше 256 КиБ. Запросите меньше значений или используйте файл.');
  return bytes;
}
function jsonForRead(item) {
  const value=decodeValue(item.value);
  // Never round big numbers, coerce a byte sequence to an object or drop a
  // sign at the JSON boundary. All of these still work on the kernel path.
  const check=x=>{
    if(typeof x==='bigint'||x instanceof Uint8Array||Object.is(x,-0)||
        typeof x==='number'&&Number.isInteger(x)&&!Number.isSafeInteger(x))
      throw Error('«'+item.name+'» нельзя передать без потерь как JSON. Используйте load_parts в среде языка.');
    if(x && typeof x==='object') for(const child of Object.values(x)) check(child);
  };
  check(value);
  return value;
}

export function createValueStore() {
  // Same nested JSON object on preflight and dispatch, never shared across
  // RPCs. Re-check current snapshot versions when a queued request starts.
  const staged=new WeakMap();
  const kernels=new WeakMap();
  function payload(item) {
    if(item.bytes<1024) return item.value;
    let packed=kernels.get(item.value);
    if(packed===undefined) {
      packed=compact(item.value);
      kernels.set(item.value,packed);
    }
    return packed;
  }
  const scopes=new Map();
  const pending=new Map();
  const waiting=(scope,name)=>[...(pending.get(scope)?.values()??[])].filter(v=>name===undefined||v.name===name);
  // Revision references can outlive this connection. Avoid rebinding the
  // previous connection's first version (formerly always 1) on reconnect.
  let total=0, serial=randomBytes(6).readUIntBE(0,6);
  const clean=(scope,values)=>{
    for(const v of values.values()) total-=v.bytes;
    scopes.delete(scope);
  };
  const describe=({name,version,bytes,type,from,start,count,total})=>({
    name,version,bytes,type,...(from!==undefined&&{from}),...(start!==undefined&&{start,count,total}),
  });
  const conflict = (name,current) => Error('Версия «'+name+'» изменилась. Текущая версия '+(current?.version??0)+'. Данные не перезаписаны.');
  function ready(scope,name) {
    const running=waiting(scope,name);
    if(running.length) throw Error('Значение «'+name+'» ещё готовится. Дождитесь запуска по job_id '+running.map(v=>v.job_id).join(', ')+'. Код чтения не выполнялся.');
  }
  function readItems(scope,args,direct=[]) {
    const {load_versions:pins,load_values:requested,load_parts:parts}=args;
    const guards=names(pins,'load_versions');
    const aliases=names(parts,'load_parts');
    const keys=requested===undefined ? guards : requested;
    if(requested!==undefined && (!Array.isArray(keys)||!keys.length||keys.length>16||!keys.every(valid)||new Set(keys).size!==keys.length))
      throw Error('В load_values передайте от 1 до 16 разных имён. Код не выполнялся.');
    if(guards.some(k=>!keys.includes(k)||!Number.isSafeInteger(pins[k])||pins[k]<1))
      throw Error('В load_versions нужны положительные целые версии запрошенных значений. Код не выполнялся.');
    const all=[...keys,...aliases,...direct];
    if(all.length>16 || new Set(all).size!==all.length)
      throw Error('В inputs и загружаемых значениях укажите до 16 разных имён без совпадений. Код не выполнялся.');
    const values=scopes.get(scope);
    const get=(key,version)=>{
      ready(scope,key);
      const obj=values?.get(key);
      if(!obj) throw Error('Значение «'+key+'» отсутствует в этом чате и подключении. Код не выполнялся.');
      if(version!==undefined && version!==obj.version)
        throw Error('Для «'+key+'» запрошена версия '+version+', текущая '+obj.version+'. Код не выполнялся.');
      return obj;
    };
    const items=keys.map(k=>get(k,pins&&Object.hasOwn(pins,k)?pins[k]:undefined));
    let bytes=checkBytes(items.reduce((s,v)=>s+v.bytes,0));
    for (const alias of aliases) {
      const part=parts[alias];
      if(!plain(part)||!valid(part.name)||!Number.isSafeInteger(part.version)||part.version<=0)
        throw invalidPart(alias);
      const item=select(get(part.name,part.version),part,alias);
      bytes=checkBytes(bytes+item.bytes);
      items.push(item);
    }
    return {items,bytes};
  }
  // All checks precede all writes. No callback or await between CAS and commit.
  function commit(scope,entries,expected) {
    const data=scopes.get(scope)??new Map();
    let delta=0, extra=0;
    for(const item of entries) {
      const prior=data.get(item.name);
      if((prior?.version??0)!==expected) throw conflict(item.name,prior);
      if(!prior) extra++;
      delta+=item.bytes-(prior?.bytes??0);
    }
    if(data.size+extra>128 || total+delta>16*1024*1024 ||
        Array.from(data.values()).reduce((s,x)=>s+x.bytes,0)+delta>4*1024*1024)
      throw Error('Недостаточно места в памяти обмена. Удалите ненужные значения или передайте файл.');
    const saved=entries.map(({name,value,bytes})=>({name,version:++serial,bytes,type:value.t,value}));
    for(const item of saved)data.set(item.name,item);
    total+=delta;
    scopes.set(scope,data);
    return saved.map(describe);
  }
  function checkControl(scope,args,fields) {
    if(!scope)throw Error('Не удалось определить область данных чата.');
    if(Object.keys(args).some(k=>!['values','title','output_format',...fields].includes(k))||
        args.title!==undefined&&typeof args.title!=='string'||!['report','raw','raw_view',undefined].includes(args.output_format))
      throw Error('Для управления данными не передавайте код или параметры запуска.');
  }
  function publication(scope,items,expected=0) {
    if(!natural(expected)||expected!==0&&items.length!==1)
      throw Error('Для замены одного значения укажите его текущую версию if_version. Для новых значений опустите if_version.');
    for(const item of items) ready(scope,item.name);
    const saved=commit(scope,items,expected);
    const versions=Object.fromEntries(saved.map(v=>[v.name,v.version]));
    const text=saved.map(v=>'Сохранено «'+v.name+'» · версия '+v.version+' · '+v.bytes+' байт.').join('\n');
    return {text,data:{saved,versions}};
  }
  async function capture(auth,args,read) {
    const scope=auth.sessionScope;
    checkControl(scope,args,['job_id','stream','save_as','if_version']);
    const name=args.save_as;
    const owner=authorize(scope,auth.thread);
    if(args.values!=='capture'||!valid(name)) throw Error('Укажите save_as для сохранения потока.');
    ready(scope,name);
    const {bytes,receipt}=await read(auth,args,Math.floor((VALUE_BYTES-16)/4)*3);
    if(!owner.active) throw Error('Область разрешений изменилась. Сохранение отменено.');
    const result=publication(scope,[encodeInput(name,bytes)],args.if_version);
    result.data.source=receipt;
    const exit=receipt.exit_code==null?receipt.state:'код завершения '+receipt.exit_code;
    result.text='Сохранено «'+name+'» · версия '+result.data.versions[name]+
      '.\n'+receipt.stream+' · '+receipt.bytes+' байт · '+exit+'.';
    return result;
  }
  function metadata(scope,args) {
    const {values:op,save_as:name,if_version:expected}=args;
    if(op==='put') {
      checkControl(scope,args,['inputs','if_version']);
      const keys=names(args.inputs,'inputs');
      if(!keys.length) throw Error('Для сохранения передайте inputs.');
      let bytes=0;
      const entries=keys.map(key=>{
        const item=encodeInput(key,args.inputs[key]);
        bytes=checkBytes(bytes+item.bytes);
        return item;
      });
      return publication(scope,entries,expected);
    }
    if(op==='read') {
      if(args.load_values!==undefined)
        throw Error('Для values:"read" укажите load_versions с версией из transfer.saved или values:"list". Для среза используйте load_parts. В ячейке с кодом допустим load_values.');
      checkControl(scope,args,['load_versions','load_parts']);
      const {items}=readItems(scope,args);
      if(!items.length) throw Error('Укажите load_versions или load_parts для чтения по версии.');
      const values=Object.fromEntries(items.map(item=>[item.name,jsonForRead(item)]));
      const json=JSON.stringify(values);
      if(Buffer.byteLength(json)>16*1024) throw Error('Больше 16 КиБ. Выберите нужные поля через load_parts или обработайте в среде языка.');
      const data={loaded:items.map(describe),values};
      return {text:describeTransfer(data)+(args.output_format==='raw'?'':'\n\n'+json),data};
    }
    checkControl(scope,args,['save_as','if_version']);
    const values=scopes.get(scope);
    if (op==='drop') {
      if (!valid(name)||!Number.isSafeInteger(expected)||expected<=0)throw Error('Укажите save_as и текущую версию if_version.');
      ready(scope,name);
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
    const {save_as:name,if_version:expected=0,inputs}=args;
    if(name===undefined&&args.load_values===undefined&&args.if_version===undefined&&inputs===undefined&&
        args.load_versions===undefined&&args.load_parts===undefined) return;
    if((name!==undefined&&!valid(name))||(name===undefined&&args.if_version!==undefined)||!natural(expected))
      throw Error('Проверьте имя save_as и версию if_version. Код не выполнялся.');
    const direct=names(inputs,'inputs');
    const current=scopes.get(scope)?.get(name);
    if(name && (current?.version??0)!==expected) throw Error(conflict(name,current).message+' Код не выполнялся.');
    let {items,bytes}=readItems(scope,args,direct);
    const loaded=items.map(describe);
    const supplied=[];
    const cached=stage?undefined:staged.get(inputs);
    if(cached) staged.delete(inputs);
    for(const key of direct) {
      const item=cached?.get(key)??encodeInput(key,inputs[key]);
      bytes=checkBytes(bytes+item.bytes);
      // The internal workbench packet is transported in the same frame as
      // user inputs. A user-supplied name in a regular cell stays visible.
      if(key!=='nativeLabControl'||!args[Symbol.for('native-execution/display-source')])
        supplied.push({name:key,type:item.value.t,bytes:item.bytes});
      items.push(item);
    }
    if(stage) {
      if(inputs) staged.set(inputs,new Map(items.slice(loaded.length).map(item=>[item.name,item])));
      return;
    }
    const info=supplied.length ? {loaded,supplied} : {loaded};
    return {
      frame:{items:items.map(item=>({name:item.name,value:payload(item)})),save:!!name},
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
        if (!value) {
          const send=args.language==='python'?'native_send(value)':
            args.language==='powershell'?(args.script_path?'$global:NativeExport = $value':'$NativeExport = $value'):'nativeSend(value)';
          throw Error('Код завершился без значения для «'+name+'». Данные не изменены. Для save_as нужен '+send+'. Проверьте эффект выполнения перед повтором и поле transfer.saved после записи.');
        }
        // Validate the worker's complete export once before admitting it.
        const [saved]=commit(scope,[{name,value,bytes:validatedSize(value)}],expected);
        return {...info,saved};
      },
    };
  }
  return {authorize,metadata,capture,prepare,preflight};
}

export function describeTransfer(info) {
  const lines=[];
  if(info?.supplied?.length) lines.push('Параметры '+info.supplied.map(x=>'«'+x.name+'»').join(', ')+'.');
  if(info?.loaded?.length) lines.push('Загружено '+info.loaded.map(x=>{
    const origin='«'+x.name+'»'+(x.from?' из «'+x.from+'»':'');
    if(x.start===undefined) return origin+' v'+x.version;
    // The API is zero-based. In the visible range the first item is 1.
    const unit=x.type==='y' ? (x.count===1?'байт':'байты') : (x.count===1?'элемент':'элементы');
    const range=x.count ? unit+' '+(x.start+1)+(x.count===1?'':'–'+(x.start+x.count)) : 'пустой срез';
    return origin+' · '+range+' из '+x.total+' · версия '+x.version;
  }).join(', ')+'.');
  if(info?.saved) lines.push('Сохранено «'+info.saved.name+'» · версия '+info.saved.version+' · '+info.saved.bytes+' байт.');
  return lines.join('\n');
}

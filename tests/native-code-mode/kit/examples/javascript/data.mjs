// Named data over an existing Native MCP connection. No new process or timer.
import {checked} from './pipeline.mjs';
const position=n=>Number.isSafeInteger(n)&&n>=0;
export function pin(name,version){
  if(typeof name!=='string'||!name||!Number.isSafeInteger(version)||version<=0)
    throw TypeError('Нужны имя и точная версия');
  return Object.freeze({name,version});
}
export function part(value,path=[],{start,count}={}){
  const item={...pin(value.name,value.version)};
  if(!Array.isArray(path)||path.some(x=>typeof x!=='string'&&!position(x)))throw TypeError('Некорректный путь');
  if(path.length)item.path=Object.freeze([...path]);
  if(start!==undefined||count!==undefined){
    if(!position(start)||!position(count))throw TypeError('Укажите start и count вместе');
    Object.assign(item,{start,count});
  }
  return Object.freeze(item);
}
function sameKeys(a,b){
  if(!a||!b||Object.keys(a).length!==Object.keys(b).length||Object.keys(a).some(k=>!Object.hasOwn(b,k)))
    throw Error('Состав квитанции изменился');
}
export function data(call){
  async function control(title,values,fields){
    const r=checked(await call({title,values,output_format:'raw',...fields}));
    if(!r.structuredContent)throw Error('Нет квитанции Native');
    return r.structuredContent;
  }
  return Object.freeze({
    async put(inputs,{replace}={}){
      const keys=Object.keys(inputs);
      if(replace!==undefined&&(keys.length!==1||keys[0]!==replace.name))
        throw TypeError('Заменить можно одно значение с тем же именем');
      const {versions}=await control('Сохранить данные для повторного использования','put',
        {inputs,...(replace===undefined?{}:{if_version:pin(replace.name,replace.version).version})});
      sameKeys(inputs,versions);
      return Object.fromEntries(keys.map(k=>[k,pin(k,versions[k])]));
    },
    async read(selection){
      const {values}=await control('Прочитать выбранные значения','read',{load_parts:selection});
      sameKeys(selection,values);
      return values;
    },
    async capture(job,name,stream='stdout'){
      if(!['stdout','stderr'].includes(stream))throw TypeError('Неверный поток');
      const {job_id,state,exit_code,streams}=job.structuredContent;
      const {source,versions}=await control('Сохранить поток без передачи страниц','capture',{job_id,stream,save_as:name});
      const expected=streams?.[stream]??{};
      if(source.stream!==stream||source.job_id!==job_id||source.state!==state||source.exit_code!==exit_code||
         ['sha256','bytes'].some(k=>k in expected&&expected[k]!==source[k]))throw Error('Изменилась задача или данные');
      return {pin:pin(name,versions[name]),source};
    },
    async drop(value){
      const {name,version}=pin(value.name,value.version);
      const {dropped}=await control('Освободить сохранённое значение','drop',{save_as:name,if_version:version});
      if(dropped.name!==name||dropped.version!==version)throw Error('Неверная версия удалённого значения');
    },
  });
}

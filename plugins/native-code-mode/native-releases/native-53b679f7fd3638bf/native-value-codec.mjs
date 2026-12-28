// JSON data, never source. Keys and strings use UTF-8/Base64 so PowerShell's
// legacy JSON reader cannot reinterpret dates, keys, or line endings.
export const VALUE_BYTES = 256 * 1024;
const bad = () => { throw Error('Значение не поддерживается. Передайте простые данные, конечные числа или байты.'); };
const bytes = text => {
  if (typeof text !== 'string' || text.length>VALUE_BYTES || !/^[A-Za-z0-9+/]*={0,2}$/.test(text)) bad();
  const b=Buffer.from(text,'base64');
  if (b.toString('base64')!==text) bad();
  return b;
};
const utf = text => {
  const buf=bytes(text), decoded=buf.toString('utf8');
  if (!Buffer.from(decoded).equals(buf)) bad();
  return decoded;
};
const packString = s => {
  if (s.length>VALUE_BYTES || !s.isWellFormed()) bad();
  return Buffer.from(s,'utf8').toString('base64');
};
export function wireSize(value) {
  const bytes=Buffer.byteLength(JSON.stringify(value));
  if (bytes>VALUE_BYTES) throw Error('Значение больше 256 КиБ в формате передачи. Используйте файл.');
  return bytes;
}
export function encodeValue(input) {
  return encodeMeasured(input).value;
}
export function encodeMeasured(input) {
  let nodes=0, left=VALUE_BYTES;
  const ancestors=new Set();
  function visit(x,depth) {
    if (depth>20 || ++nodes>8192 || left<0) bad();
    if (x===null) return {t:'n'};
    if (typeof x==='boolean') return {t:'b',v:x};
    if (typeof x==='string') {left-=x.length;return {t:'s',v:packString(x)};}
    if (typeof x==='bigint') {
      const v=String(x);
      if (v.length>1025) bad();
      left-=v.length;
      return {t:'i',v};
    }
    if (typeof x==='number') {
      if (!Number.isFinite(x) || (Number.isInteger(x)&&!Number.isSafeInteger(x))) bad();
      if (Object.is(x,-0)) return {t:'f',v:'-0'};
      return {t:Number.isInteger(x)?'i':'f',v:String(x)};
    }
    if (x instanceof Uint8Array || Object.prototype.toString.call(x)==='[object Uint8Array]') {
      if (x.byteLength>VALUE_BYTES) bad();
      left-=x.byteLength;
      return {t:'y',v:Buffer.from(x).toString('base64')};
    }
    if (!x || typeof x!=='object' || ancestors.has(x)) bad();
    ancestors.add(x);
    try {
      const a=Array.isArray(x);
      const proto=Object.getPrototypeOf(x);
      if (!a && proto!==null && (Object.getPrototypeOf(proto)!==null || Object.prototype.toString.call(x)!=='[object Object]')) bad();
      const keys=Reflect.ownKeys(x);
      if (a && (keys.length!==x.length+1 || !keys.includes('length'))) bad();
      const v=[];
      for(const key of keys) {
        if (a && key==='length') continue;
        const entry=Object.getOwnPropertyDescriptor(x,key);
        if(typeof key!=='string'||!entry?.enumerable||!('value'in entry)||a&&key!==String(v.length)) bad();
        left-=key.length;
        const child=visit(entry.value,depth+1);
        v.push(a ? child : {k:packString(key),v:child});
      }
      return {t:a?'a':'o',v};
    } finally { ancestors.delete(x); }
  }
  const value=visit(input,0);
  return {value,bytes:wireSize(value)};
}
// The compact tag is private to the one-way kernel input frame. Never
// accept it from a worker as a saved value, or use it to shrink a quota.
export function decodeValue(value) {
  return unpack(value,false).data;
}
export function validatedSize(value) {
  return unpack(value,false).bytes;
}
function unpack(value,worker) {
  let nodes=0;
  function read(x,depth) {
    if(depth>20||++nodes>8192||!x||typeof x!=='object'||!Object.hasOwn(x,'t')||
        Object.keys(x).length!==(x.t==='n'?1:2)) bad();
    const v=x.v;
    switch(x.t) {
      case 'n':return null;
      case 's':return utf(v);
      case 'b':if(typeof v==='boolean')return v;break;
      case 'i': {
        if(typeof v!=='string'||! /^-?(0|[1-9][0-9]{0,1023})$/.test(v)) bad();
        const n=Number(v);
        return Number.isSafeInteger(n)?n:BigInt(v);
      }
      case 'f': {
        if(typeof v!=='string'||! /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(v)||!Number.isFinite(Number(v))) bad();
        return Number(v);
      }
      case 'y':return bytes(v);
      case 'ia':
        if (!worker || !Array.isArray(v) || depth>=20 || (nodes+=v.length)>8192 ||
            !v.every(Number.isSafeInteger)) bad();
        return v.slice();
      case 'a':if(Array.isArray(v))return v.map(item=>read(item,depth+1));break;
      case 'o':{
        if(!Array.isArray(v))bad();
        const obj=Object.create(null);
        for(const pair of v) {
          if(!pair || Object.keys(pair).length!==2) bad();
          const key=utf(pair.k);
          if(Object.hasOwn(obj,key)) bad();
          obj[key]=read(pair.v,depth+1);
        }
        return obj;
      }
    }
    bad();
  }
  const data=read(value,0);
  return {data,bytes:wireSize(value)};
}
export function readNativeValues(transfer) {
  return Object.fromEntries((transfer?.items??[]).map(({name,value})=>[name,unpack(value,true).data]));
}
// Convenience alias for the request envelope. User bindings have priority.
// Read at access time so a persistent session never pins the previous frame.
export function exposeNativeInputs(target,read){
  if(Object.hasOwn(target,'inputs'))return;
  Object.defineProperty(target,'inputs',{configurable:true,
    get(){
      const values=read();
      return values&&Object.keys(values).length?values:undefined;
    },
    set(value){
      Object.defineProperty(target,'inputs',{value,configurable:true,writable:true,enumerable:true});
    }
  });
}
export function bindNativeExchange(transfer) {
  const nativeValues=readNativeValues(transfer);
  let published;
  return {nativeValues,
    nativeSend(value){
      if(!transfer?.save) throw Error('Для отправки значения укажите save_as.');
      if(published) throw Error('За один запуск можно передать одно значение. Объедините поля в объект.');
      published=encodeValue(value);
    },
    exported:()=>published,
  };
}

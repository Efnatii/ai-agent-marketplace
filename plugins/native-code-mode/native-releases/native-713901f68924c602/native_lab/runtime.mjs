// Runs in a child of the language sandbox. Only explicitly provided WAT exports
// and Lua source execute, without privilege-bearing imports.
import fs from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
const [, ,language,modules,file]=process.argv;
const require=createRequire(path.join(modules,'..','package.json'));
const source=(await fs.readFile(file,'utf8')).replace(/^\uFEFF/u,'');
let stdin='';
for await(const x of process.stdin)stdin+=x;
const options=JSON.parse(stdin);
function reportFailure(reason) {
  process.stderr.write(String(reason?.message??reason).trimEnd()+'\n');
  process.exitCode=1;
}
if(language==='wasm'){
  try{
  const wabt=await require('wabt')();
  const module=wabt.parseWat('native.wat',source);
  try{
    module.resolveNames();module.validate();
    const binary=module.toBinary({canonicalize_lebs:true}).buffer;
    const {instance}=await WebAssembly.instantiate(binary,{});
    const fn=instance.exports[options.export];
    if(typeof fn!=='function')throw Error('Функция не экспортирована.');
    const v=fn(...options.args.map(s=>{
      if(/^-?\d+n$/.test(s))return BigInt(s.slice(0,-1));
      const n=Number(s);if(!Number.isFinite(n))throw Error('Нужны числа.');return n;
    }));
    if(v!==undefined)console.log(typeof v==='bigint'?String(v):JSON.stringify(v,(_,x)=>typeof x==='bigint'?String(x):x));
  }finally{module.destroy()}
  }catch(error){reportFailure(error)}
}else if(language==='lua'){
  const {lua,lauxlib,lualib,to_luastring,to_jsstring}=require('fengari');
  const state=lauxlib.luaL_newstate();
  try{
    lualib.luaL_openlibs(state);
    lua.lua_pushstring(state,to_luastring(JSON.stringify(options.values)));lua.lua_setglobal(state,to_luastring('native_json'));
    lua.lua_createtable(state,options.args.length,1);
    lua.lua_pushstring(state,to_luastring(file));lua.lua_rawseti(state,-2,0);
    options.args.forEach((s,i)=>{lua.lua_pushstring(state,to_luastring(String(s)));lua.lua_rawseti(state,-2,i+1)});
    lua.lua_setglobal(state,to_luastring('arg'));
    const code=to_luastring(source);
    if(lauxlib.luaL_loadbuffer(state,code,code.length,to_luastring('@'+file))!==lua.LUA_OK||
      lua.lua_pcall(state,0,0,0)!==lua.LUA_OK){
      const message=lua.lua_tostring(state,-1);
      reportFailure(message?to_jsstring(message):'Lua вернул ошибку без текста.');
    }
  }finally{lua.lua_close(state)}
}else throw Error('Неподдерживаемая среда.');

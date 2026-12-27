// Run inside the same installed Bun build as the client. No installed user modules are loaded.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {mkdtemp,readFile,readdir,mkdir,realpath,rm,writeFile} from 'node:fs/promises';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {tmpdir} from 'node:os';
import {basename,dirname,join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';

const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...rest]=await readdir(join(plugin,'native-releases'));
assert.equal(rest.length,0);
const entry=name=>join(plugin,'native-releases',tag,name);
const bun=process.env.NATIVE_TEST_BUN;
assert.ok(bun,'Set NATIVE_TEST_BUN to the validated executable in the integration profile');
const parent=await realpath(tmpdir());
// Exercise fallback even on Bun builds which already honor NODE_PATH.
// A separate integration below runs with the normal environment intact.
async function run(t,body,advertise=false){
 const home=await mkdtemp(join(parent,'native-bun-channel-'));
 assert.equal(dirname(home),parent);
 t.after(async()=>{assert.equal(await realpath(home),home);assert.ok(basename(home).startsWith('native-bun-channel-'));await rm(home,{recursive:true,force:true});});
 const workspace=join(home,'Проект 1');
 const root=join(home,'Общий #1');
 const put=async(path,data)=>{await mkdir(dirname(path),{recursive:true});await writeFile(path,typeof data==='string'?data:JSON.stringify(data));};
 const module=async(name,text,dir=root)=>{
   await put(join(dir,'node_modules',name,'package.json'),{name,version:'1.0.0',type:'module',main:'main.js'});
   await put(join(dir,'node_modules',name,'main.js'),text);
 };
 await mkdir(workspace);
 await put(join(root,'package.json'),{dependencies:{nativecheck:'1.0.0','@scope/n-check':'1.0.0','std-codec':'1.0.0','fs':'1.0.0'}});
 await module('nativecheck','export const value = 31');
 await module('@scope/n-check','export const value = 17');
 await module('only-transitive','throw new Error("must not be loaded")');
 await module('fs','throw new Error("built-in shadowed")');
 const url=name=>JSON.stringify(pathToFileURL(entry(name)).href);
 const source="import {makeResolver} from "+url('native-bun-imports.mjs')+";\nimport * as lex from "+url('es-module-lexer.minimal.mjs')+";\n"+
  "import assert from 'node:assert/strict';import {writeFileSync,mkdirSync} from 'node:fs';\n"+
  "const resolve=await makeResolver(lex,process.env.NATIVE_TEST_ROOT);const input=\"await import('nativecheck')\";\n"+
  "const evaluate=src=>new (Object.getPrototypeOf(async()=>{}).constructor)('return '+src)();\n"+body+"\nconsole.log('VERIFIED')";
 const out=await promisify(execFile)(bun,['--no-install','--eval',source],{cwd:workspace,timeout:18000,shell:false,windowsHide:true,env:{...process.env,NODE_PATH:advertise?join(root,'node_modules'):'',NATIVE_TEST_ROOT:join(root,'node_modules'),BUN_INSTALL_CACHE_DIR:join(home,'cache')}});
 assert.equal(out.stdout.trim(),'VERIFIED');
}
test('Каталог уже доступен через NODE_PATH, импорт остаётся рабочим',t=>run(t,[
 "assert.equal((await evaluate(resolve(input))).value,31);",
 "const local='await import(\\'node:fs\\')';assert.equal(resolve(local),local);"
].join('\n'),true));
test('Парсер идентичен поставке и включает лицензию',async()=>{
 const data=await readFile(entry('es-module-lexer.minimal.mjs'));
 assert.equal(createHash('sha256').update(data).digest('hex'),'d456635313640997aca75b1aa8e53f732c909b3f510b18907d4bac2f5845afa2');
 assert.match(data.toString(),/MIT License.+Guy Bedford/s);
});
test('Обычный импорт и пакет с областью имён',t=>run(t,[
 "const out=resolve(input);assert.ok(out.includes('file:///'));assert.equal((await evaluate(out)).value,31);",
 "assert.equal((await evaluate(resolve(\"await import('@scope/n-check')\"))).value,17);",
 "assert.ok(resolve(\"import {value} from 'nativecheck'\").includes('file:///'));",
 "assert.ok(resolve('await import(\"nativecheck\")').includes('file:///'));"
].join('\n')));
test('Комментарии, текст и вычисляемые имена сохраняются',t=>run(t,[
 "const keep=['// '+input,'/*'+input+'*/',JSON.stringify(input),'const x = import(name)', 'import.meta.url', 'import(`na\${name}`)', \"import('native' + 'check')\"];",
 "for(const x of keep)assert.equal(resolve(x),x);",
 "const mixed=keep[1]+';'+input+';'+keep[2]+';'+input;assert.equal(resolve(mixed).split('file:///').length,3);"
].join('\n')));
test('Модули проекта сохраняют приоритет даже после удачного общего импорта',t=>run(t,[
 "assert.notEqual(resolve(input),input);mkdirSync('node_modules/nativecheck',{recursive:true});",
 "writeFileSync('node_modules/nativecheck/index.js','export const value = 99');",
 "assert.equal(resolve(input),input);assert.equal((await evaluate(input)).value,99);"
].join('\n')));
test('Объявленная зависимость проекта и ошибочный манифест не маскируются',t=>run(t,[
 "for(const part of ['dependencies','devDependencies','peerDependencies','optionalDependencies']){",
 "writeFileSync('package.json',JSON.stringify({[part]:{nativecheck:'2.0.0'}}));assert.equal(resolve(input),input)}",
 "writeFileSync('package.json','{bad');assert.equal(resolve(input),input);"
].join('\n')));
test('Встроенные, транзитивные, отсутствующие и файловые импорты не подменяются',t=>run(t,[
 "for(const k of ['fs','node:fs','bun','bun:ffi','only-transitive','std-codec','no-such-package','./nativecheck','../nativecheck','#nativecheck','nativecheck/../fs','nativecheck/not-found']){",
 "const src='await import('+JSON.stringify(k)+')';assert.equal(resolve(src),src)}",
 "const disabled=await makeResolver(lex,'relative');assert.equal(disabled(input),input);"
].join('\n')));

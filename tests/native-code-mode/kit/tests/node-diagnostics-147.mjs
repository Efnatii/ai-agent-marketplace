import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const base=join(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'),'native-releases');
const dirs=readdirSync(base);
assert.equal(dirs.length,1);
import {spawnSync} from 'node:child_process';
const mod=name=>import(pathToFileURL(join(base,dirs[0],name)).href);
const {layoutSource,nodeDiagnostic,outputLanguage,nativeViewPage,reportCodeBlock}=await mod('native-raw-view.mjs');
const {formatResultText}=await mod('native-repl-presentation.mjs');
const tag='Error: Превышен предел 24 А';
const src="const { parse } = require('node:path'); const load = Number(parse('29.txt').name); if (load > 24) throw new Error('Превышен предел 24 А');";
const ev=["[eval]:1",src," ".repeat(src.indexOf("throw"))+"^","",tag,"    at [eval]:1:105","    at runScriptInThisContext (node:internal/vm:219:10)","    at node:internal/process/execution:451:12","    at [eval]-wrapper:6:24","","Node.js v24.24.0",""].join("\r\n");
function exact(input) {
  const trace=nodeDiagnostic(input);
  assert.ok(trace);
  assert.equal(outputLanguage(input),'text');
  assert.equal(layoutSource(input,'javascript').text,input);
  assert.equal(layoutSource(input,'ts').text,input);
  assert.equal(formatResultText(input).replaceAll('\r\n','\n'),input.replaceAll('\r\n','\n'));
  assert.ok(reportCodeBlock(input,'javascript').includes(input.trimEnd()));
}
test('reported incident: retain CRLF, one-line code, caret and frames',()=>{
  exact(ev);
  assert.deepEqual(nodeDiagnostic(ev),{cause:tag,embedded:true});
});
for(const label of ['commonjs','module']){
  test('actual V8 exception, '+label,()=>{
    const code=label==='module'?src.replace("require('node:path')","await import('node:path')"):src;
    const r=spawnSync(process.execPath,['--input-type='+label,'-e',code],{encoding:'utf8',shell:false,windowsHide:true,timeout:15000});
    assert.equal(r.status,1);assert.ok(r.stderr.includes(tag));
    exact(r.stderr);
    assert.equal(nodeDiagnostic(r.stderr).cause,tag);
  });
}
for (const [name,trace] of [
    ['windows file',ev.replace('[eval]:1','C:\\work directory\\calc.cjs:12')],
    ['url and column',ev.replace('[eval]:1','file:///D:/samples/calc.mjs:12:6')],
    ['stdin',ev.replace('[eval]:1','[stdin]:4')],
    ['internal loader',"node:internal/modules/cjs/loader:1368\n  throw err;\n  ^\n\nError: Cannot find module 'x'\n    at Module._resolveFilename (node:internal/modules/cjs/loader:1365:15)"],
    ['without excerpt','TypeError: Missing data\n    at run (file:///C:/src/a.mjs:2:14)'],
    ['with error code','Error [ERR_MODULE_NOT_FOUND]: Missing package\n    at resolve (node:internal/esm/resolve:47:9)'],
    ['non-JSON log and JSON excerpt',ev.replace(src,'{"amount":153,"unit":"m"}')],
    ['long excerpt',ev.replace(src,src+' '.repeat(13600))],
    ['missing end of page',ev.slice(0,ev.indexOf(tag))],
])test(name,()=>exact(trace));
test('real code and strings that resemble a stack stay eligible for formatting',()=>{
  assert.equal(outputLanguage(src),'javascript');
  assert.ok(layoutSource(src,'javascript').text.includes('\n'));
  for(const s of [src,'const x = "Error: false";\nconst y = "at [eval]:1:9";','[eval]:1\nconst s = 5;','Error: A\nAn explanation','node:fs\nread()','[{"a":1}]\n',''])assert.equal(nodeDiagnostic(s),undefined);
});
test('source and minified clients share the diagnostic implementation',async()=>{
  const s=await nativeViewPage('raw');
  assert.ok(s.includes(nodeDiagnostic.toString()) && !s.includes('__RAW_VIEW_NODE_DIAGNOSTIC__'));
  const final=await nativeViewPage('raw','javascript',{compiled:true});
  assert.ok(final.length>20000&&!final.includes('__RAW_VIEW_NODE_DIAGNOSTIC__'));
});

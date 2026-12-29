// Public contracts only. Do not start a child process or a test session here.
import {test} from 'node:test';
import {strict as assert} from 'node:assert';
import {resolve,join} from 'node:path';
import {readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {randomUUID} from 'node:crypto';
const plugin=resolve(process.env.NATIVE_TEST_PLUGIN||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...other]=await readdir(join(plugin,'native-releases'));
assert(!other.length);
const load=name=>import(pathToFileURL(join(plugin,'native-releases',tag,'native-'+name+'.mjs')));
const {inlineServerInstructions,addInlineLanguageOptions}=await load('inline-routing');
const {executionTools}=await load('execution');
const {workbench}=await load('workbench');
const tools=['bun','python','powershell'].map(name=>({name}));
test('Surface a short project hint before discovery and preserve third-party instructions',()=>{
  const text=inlineServerInstructions(null,tools);
  assert.match(text,/op:"help"/);
  assert.match(text,/project:/);
  assert.match(text,/selection\.launch/);
  assert.match(text,/table\.diff/);
  assert.match(text,/audit:true/);
  assert.ok(text.length<420);
  assert.equal(inlineServerInstructions(text,tools),text);
  assert.equal(inlineServerInstructions('custom',tools.slice(1)),'custom');
  assert.equal(inlineServerInstructions('custom',tools),text+'\ncustom');
});
test('Expose the one-call comparison and distinguish a single wait from status-only waits',()=>{
  const t={inputSchema:{properties:{code:{},output_format:{description:''}},required:['code']}};
  addInlineLanguageOptions(t,executionTools);
  assert.match(t.description,/audit:true/);
  assert.match(t.description,/project:true/);
  assert.match(t.description,/job_ids для статусов/);
  assert.ok(t.description.indexOf('project:true')<250);
});
test('Keep checks for single datasets and a comparison for two versions',async()=>{
  for(const [query,name]of [
     ['Проверить дубли в таблице по коду','table.check'],
     ['Сравни две таблицы по ключу ID, найди изменения и дубли','table.diff'],
     ['Compare two tables by key, find changed rows and duplicate keys','table.diff']
  ]){
    const o=(await workbench({title:'Выбрать операцию проверки ключей',op:'help',inputs:{query},output_format:'raw'},{auth:{},packages:{root:plugin}})).result.structuredContent;
    assert.equal(o.selection?.op,name,query)
  }
});

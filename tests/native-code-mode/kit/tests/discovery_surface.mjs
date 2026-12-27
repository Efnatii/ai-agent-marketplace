// Inspect the discoverable portion of js without loading a user profile or starting a worker.
import {readdir} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';
const plugin=path.resolve(process.argv[2]);
const roots=await readdir(path.join(plugin,'native-releases'));
assert.equal(roots.length,1);
const load=name=>import(pathToFileURL(path.join(plugin,'native-releases',roots[0],name+'.mjs')));
const {addInlineLanguageOptions}=await load('native-inline-routing');
const {executionTools}=await load('native-execution');
const input={name:'js',description:'',inputSchema:{type:'object',properties:{title:{},code:{},output_format:{description:''}},required:['code']}};
assert.deepEqual(addInlineLanguageOptions(input,executionTools),['python','powershell','bun']);
const {properties:p}=input.inputSchema;
console.log(JSON.stringify({description:input.description.split('Node.js only:')[0].trim(),op:p.op.description,languages:p.language.enum,parameters:Object.keys(p)}));

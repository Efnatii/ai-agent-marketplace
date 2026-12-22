import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,writeFile} from 'node:fs/promises';
const scratch=path.join(import.meta.dirname,'../build');
const data=JSON.parse(await readFile(path.join(scratch,'widget-input.json'),'utf8'));
assert(/^[a-f0-9]{64}$/.test(data.source)&&data.name==='browser-'+data.source+'.js');
const input=path.join(scratch,data.name);
const hash=d=>createHash('sha256').update(d).digest('hex');
assert.equal(hash(await readFile(input)),data.source);
const compilation=await Bun.build({entrypoints:[input],target:'browser',format:'esm',
  minify:{whitespace:true,identifiers:true,syntax:false},sourcemap:'none',throw:true});
assert(compilation.success&&compilation.outputs.length===1);
const result=await compilation.outputs[0].text();
await writeFile(input+'.min.js',result);
await writeFile(path.join(scratch,'widget-output.json'),JSON.stringify({
  source:data.source,bun:Bun.version,sha256:hash(result)
}));

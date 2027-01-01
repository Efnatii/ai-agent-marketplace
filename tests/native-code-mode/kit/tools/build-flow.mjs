// bun tools/build-flow.mjs. Emit a closure-free portable factory.
import {readFile,readdir,writeFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=resolve(import.meta.dirname,'..');
const directory=join(root,'plugins/native-code-mode/native-releases');
const tags=await readdir(directory);
assert.equal(tags.length,1);
assert.match(tags[0],/^native-[a-f\d]+$/);
const source=join(root,'tools/native-flow-source.mjs');
const out=join(directory,tags[0],'native-flow.mjs');
const hash=d=>createHash('sha256').update(d).digest('hex');
const build=await Bun.build({entrypoints:[source],target:'browser',format:'esm',
    minify:{whitespace:true,identifiers:true,syntax:false},sourcemap:'none',throw:true});
assert(build.success&&build.outputs.length===1);
const generated=await build.outputs[0].text();
assert(generated.includes('createFlow')&&Buffer.byteLength(generated)<60000);
const banner='// Built by tools/build-flow.mjs from tools/native-flow-source.mjs.\n';
await writeFile(out,banner+generated);
console.log(JSON.stringify({input_sha256:hash(await readFile(source)),output_sha256:hash(banner+generated),
    bytes:Buffer.byteLength(generated),bun:Bun.version}));

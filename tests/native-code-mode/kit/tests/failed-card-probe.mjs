// Isolated protocol comparison only. Keep MCP failures and their data intact.
// No call is created here. The real server executes the four fixed test inputs.
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import {createInterface} from 'node:readline';
import assert from 'node:assert/strict';
const profile=path.resolve(import.meta.dirname,'../work/desktop-plugin/codex');
assert.equal(path.resolve(process.env.CODEX_HOME),profile);
assert(!fs.existsSync(path.join(profile,'auth.json')));
const marker=JSON.parse(fs.readFileSync(path.join(profile,'code-mode/native-plugin/current.json'),'utf8'));
const server=path.join(marker.installed,'server.mjs');
assert(server.startsWith(path.join(profile,'plugins/cache/native-local/native-code-mode')+path.sep));
const child=spawn(process.execPath,[server],{stdio:['pipe','pipe','inherit'],windowsHide:true,shell:false});
process.stdin.pipe(child.stdin);
const lines=createInterface({input:child.stdout,crlfDelay:Infinity});
for await(const line of lines){
  const msg=JSON.parse(line);
  if(msg.result?.isError===true&&Array.isArray(msg.result.content)){
    const meta=msg.result._meta??={};
    meta.ui={resourceUri:'ui://native-execution/v5/latest.html'};
    meta['native-execution/is-error']=true;
  }
  process.stdout.write(JSON.stringify(msg)+'\n');
}

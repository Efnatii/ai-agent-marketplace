// Test only the package under this directory. No user home or running host.
import {mkdirSync,mkdtempSync,realpathSync,rmSync,lstatSync,readdirSync,readFileSync} from 'node:fs';
import {resolve,dirname,join,basename} from 'node:path';
import {pathToFileURL} from 'node:url';
import {randomUUID} from 'node:crypto';
import assert from 'node:assert/strict';

export const base = resolve(import.meta.dirname,'..');
export const plugin = join(base,'plugins/native-code-mode');
const engines = readdirSync(join(plugin,'native-releases'));
assert.equal(engines.length,1);
export const engine = engines[0];
export const core = join(plugin,'native-releases',engine);
export const load = name => import(pathToFileURL(join(core,'native-' + name + '.mjs')));
export const template = readFileSync(join(plugin,'skills/native-execution/references/agents-fragment.md'),'utf8').trim();
const {nativeSettings} = await load('settings');
const {latestExecutionViews} = await load('latest-view');
const {beginExecutionView,codeBlock} = await load('raw-view');

export function home() {
  const parent = join(base,'build');
  mkdirSync(parent,{recursive:true});
  assert.equal(realpathSync(parent),parent);
  const dir = mkdtempSync(join(parent,'rules-'));
  mkdirSync(join(dir,'code-mode'));
  return {dir, close() {
    assert.equal(dirname(dir),parent);
    assert.match(basename(dir),/^rules-[a-zA-Z0-9]{6}$/);
    assert.equal(realpathSync(dir),dir);
    assert(lstatSync(dir).isDirectory());
    rmSync(dir,{recursive:true});
  }};
}
export function connection(dir) {
  const settings = nativeSettings(dir,{recentRaw:()=>[]},engine);
  const threadId = randomUUID();
  const views = latestExecutionViews(undefined,undefined,()=>undefined,()=>true,settings.firstRulesNotice);
  let id = 0;
  return {
    notice:settings.firstRulesNotice,
    panel(name='native_settings') {
      return settings.call({id:++id,method:'tools/call',params:{name,arguments:{},_meta:{threadId}}});
    },
    call({failed=false, output='42'}={}) {
      const input={title:'Проверить количество позиций',code:output==='43'?'print(6 * 7 + 1)':'print(6 * 7)',language:'python'};
      const meta={threadId};
      const order=beginExecutionView(meta).order;
      views.begin({id:++id,method:'tools/call',params:{name:'js',arguments:input,_meta:meta}},order);
      const result={content:[{type:'text',text:codeBlock(input.code,'python')},{type:'text',text:output}],
        _meta:{'native-execution/title':input.title,'native-execution/output':{text:output,language:'text'}},
        ...(failed && {isError:true})};
      const wire=Buffer.from(JSON.stringify({id,jsonrpc:'2.0',result})+'\n');
      const reply=JSON.parse(views.finish(id,wire).toString('utf8')).result;
      assert.deepEqual(reply.content,result.content);
      return {input,result:reply};
    }
  };
}

// Exercise the exact predicate used by the recorded-tab renderer.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {runInNewContext} from 'node:vm';
const base = join(process.env.NATIVE_TEST_PLUGIN || join(import.meta.dirname, '../plugins/native-code-mode'), 'native-releases');
const releases=readdirSync(base);
assert.equal(releases.length,1);
const source=readFileSync(join(base,releases[0],'native-code-mode-link-ui.js'),'utf8');
const start=source.indexOf('function isRecordedVersionReceipt(');
const end=source.indexOf('\n}',start);
assert(start!==-1 && end>start);
const receipt=runInNewContext('('+source.slice(start,end+2)+')',{}, {timeout:200});
const rev=Object.freeze({ref:'invoice',version:7,lines:2});
const part=data=>Object.freeze({type:'text',label:'Данные',text:JSON.stringify(data)});
const good=part({source_revision:rev});
test('Exact native receipt recognises the already loaded version without mutating the payload',()=>{
  const before=JSON.stringify(good);
  assert.equal(receipt(good,rev),true);
  assert.equal(JSON.stringify(good),before);
  assert.match(source,/inline && sourceLoaded && !following && !number &&\s+parts\.find\(part => isRecordedVersionReceipt/);
});
const negative={
 'ordinary output':[{...good,label:'Вывод'},rev],
 'not a data record':[{...good,label:undefined},rev],
 'user JSON with additional data':[part({source_revision:rev,value:0}),rev],
 'unknown revision property':[part({source_revision:{...rev,units:'г'}}),rev],
 'other row':[good,{...rev,ref:'another'}],
 'edited version':[good,{...rev,version:8}],
 'different line count':[good,{...rev,lines:3}],
 'invalid numeric fields':[part({source_revision:{...rev,version:'7'}}),rev],
 'missing original':[good,undefined],
 'image':[{...good,type:'image'},rev],
 'incomplete JSON':[{...good,text:good.text.slice(0,-1)},rev],
 'long data field':[{...good,text:good.text.padStart(1025)},rev],
 'empty row':[part({source_revision:{}}),rev],
 'empty text':[{...good,text:''},rev],
 'null':[part(null),rev]
};
for(const [name,args] of Object.entries(negative))test('Preserves '+name,()=>assert.equal(receipt(...args),false));

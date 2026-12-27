import test from 'node:test';
import assert from 'node:assert/strict';
import {resolve,join} from 'node:path';
import {evaluate,examples} from './guidance_127.mjs';
const root=resolve(process.env.NATIVE_TEST_PLUGIN??join(import.meta.dirname,'../plugins/native-code-mode'));
const actions=await evaluate(root);
assert.equal(actions.length,examples.length);
for(const item of actions) test('Выбор операции · '+item.query,()=>{
 assert.equal(item.first,item.expected,JSON.stringify(item.choices));
 assert.equal(item.rank,1);
});

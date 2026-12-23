import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { fromSdk } from './resolve_api7.mjs'

const sha=s=>createHash('sha256').update(s,'utf8').digest('hex')
const lines=['root = cast(document, "IDocument").MainBody','collection = cast(part.Members, "IMembers")','child = collection.Pick(i)']
const checksum=sha(lines.join('\n')+'\n')
const id='template.alternative'
const render=(text,i)=>
  '- `'+id+'` · revision 5 · `catalog_source_page` · source SHA-256 `'+checksum+'`.\n'+
  '  Символ `<module>` · строки области 1-3 из 3; offset='+i+'; limit=1; показано=1/3; visible_chars='+text.length+
  '; max_chars=1000; next_offset='+(i===2?'None':i+1)+'; complete_scope=False; end_reached='+(i===2?'True':'False')+'.\n'+
  '```python\n'+text+'\n\n```'
const parts=lines.map(render)
const make=pieces=>'\n'+pieces.join('\n')
const inputs={id,owner:'IParent.Members / IMembers.Pick',revision:5,pages:make(parts)}
const expected={top:'MainBody',children:'Members',item:'Pick',source:id}
assert.deepEqual(await fromSdk(inputs,sha),expected)
assert.deepEqual(await fromSdk({...inputs,pages:inputs.pages.replaceAll('\n','\r\n')},sha),expected)
const faults=[
  {id:'template.another'}, {revision:7}, {owner:'IParent.Members'}, {owner:'IParent.Members / IMembers.Remove'},
  {pages:make([parts[0],parts[2]])}, {pages:make([parts[0],parts[0],parts[2]])}, {pages:make(parts.slice(0,2))},
  {pages:inputs.pages.replace('next_offset=1','next_offset=2')}, {pages:inputs.pages.replace('MainBody','OldBody')},
  {pages:inputs.pages.replace('end_reached=True','end_reached=False')}, {pages:inputs.pages.replace('показано=1/3','показано=1/4')},
  {pages:inputs.pages.replace('offset=1; limit','offset=0; limit')}, {pages:''}
]
for(const alt of faults)await assert.rejects(()=>fromSdk({...inputs,...alt},sha))
console.log('Проверены два типа переноса и',faults.length,'нарушений привязки и полноты')

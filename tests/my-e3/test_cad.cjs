/* Run with node --test tests/my-e3/test_cad.cjs. No browser or user data needed. */
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const src=f=>fs.readFileSync(path.join(__dirname,'../../plugins/my-e3/ui',f+'.js'),'utf8');
const env=vm.createContext({uniq:a=>[...new Set(a)],rowsByKey:{}});
const {spec}=vm.runInContext(src('cad-resources')+'\ncadResources',env);
const cad=vm.runInContext(src('cad-tools')+'\n'+src('cad-observation')+'\ncadObservation',env);
const syms=Object.fromEntries(['g755_no','g755_co','g755_nc','breaker','g767_q_diff'].map(k=>[k,{draw:[[]],box:[0,0,1,1]}]));
test('A matching article may name several roles and forms',()=>{
  const cards=[{id:'alt',kind:'OTHER',article:'1',related:['g755_no']},
       {id:'q',kind:'BREAKER',article:'1',related:['breaker']},
       {id:'s',kind:'AUX_CONTACT',article:'1',related:['g755_no','g755_nc','g755_co']}];
  const model={id:'GROUP',article:'1',category:'feedback',require:{kind:'open'}};
  const data={input_mechanisms:[{card:'GROUP',slots:[{kind:'co',pins:['11','12','14']}]}]};
  assert.equal(spec(model,data,cards,syms).glyph,'g755_co');
  assert.equal(spec(model,{},cards,syms).unresolved,true);
  assert.equal(spec({...model,category:'breaker_setting'},data,cards,syms).glyph,'breaker');
  assert.equal(spec({...model,category:'output_pair'},{},[],{}).marks.length,2);
  assert.deepEqual([...spec({category:'drive'},{},[],{}).marks],[...spec({category:'motor_drive'},{},[],{}).marks]);
  assert.equal(spec({category:'unknown'},{},[],{}).origin,'missing');
});

test('Electrical captions coexist with decision labels in the assembled viewer',()=>{
  const code=['panel','evidence','power-graph','pole-view','operating'].map(src).join('\n');
  assert.doesNotThrow(()=>new vm.Script(code));
});
test('A verified converter label never replaces the limiter or an unrelated device',()=>{
  const mod={M:{dc_names:[{duty:'POWER',device:'POWER.REG',converter_tag:'G1',limiter_tag:'R1',limiter_device:'POWER.LIMIT'}]}};
  const display=vm.runInNewContext(src('power-graph')+'\n;({powerName,powerDutyCaption})',mod);
  const converter={id:'POWER.REG',label:'Power supply'};
  const branch={id:'POWER',tag:'R1'};
  assert.equal(display.powerName(converter),'G1');
  assert.equal(display.powerName({id:'POWER.LIMIT',label:'R1'}),'R1');
  assert.equal(display.powerDutyCaption(branch),'R1 → G1');
  assert.equal(display.powerName({id:'A',label:'Some device'}),'Some device');
  mod.M={};
  assert.equal(display.powerName(converter),'Power supply');
  assert.equal(display.powerDutyCaption(branch),'R1');
});

test('A mirror contact can assert an active-high input at rest',()=>{
 const h=spec({id:'cut',category:'feedback',require:{kind:'main_open'},contact_sets:[{common:'21',nc:'22'}]},
   {input_mechanisms:[{card:'cut',slots:[{number:1,kind:'no',pins:['21',null,'22']}],
    pickup:{number:1,gate:'no',pins:['21',null,'22']}}]},[],syms);
 assert.equal(h.glyph,'g755_nc');
 assert.equal(h.status,'НЗ · 21–22');
 assert.equal(h.group[0].released,true);
 assert.deepEqual([...h.group[0].taps],['21','22']);
 const pair=spec({id:'xy',category:'output_pair'},{network:{devices:[{id:'p',resource:'xy'},{id:'r',resource:'xy'}]}},[],syms);
 assert.deepEqual([...pair.destinations].map(x=>x.id),['p','r']);
});
test('Switch, protection and timer polarity are checked against the rendered stencil',()=>{
  const make=vm.runInContext(src('cad-ink')+'\ncadInk',env);
  const ink=make(()=>({draw:[['C',0,0,1]]}),v=>v);
  const validate=(role,actual)=>ink.validate(role,ink.figure(actual,10,20));
  for(const [role,inverse] of [['onDelay','offDelay'],['open','closed'],['rcd','breaker']]){
    assert.ok(validate(role,role));
    assert.throws(()=>validate(role,inverse),/УГО/);
  }
  assert.throws(()=>ink.validate('rcd','<g data-glyph="g755_switch"/>'),/УГО/);
});
test('Two signals may be off or on simultaneously. A filter cannot command either',()=>{
  assert.equal(cad.matches('opposite',{level:0,opposite:0}),false);
  assert.equal(cad.matches('idle',{level:0,opposite:0}),true);
  assert.equal(cad.matches('both',{level:1,opposite:1}),true);
  assert.equal(cad.matches('0',{level:null}),false);
  assert.equal(cad.matches('unpowered',{level:0,supply:1}),false);
});
test('Neighbour lookup keeps the experiment and the event position',()=>{
  const frames=['00','01','00'].map((flags,i)=>({seq:i+1,scenario:'X',t:i,flags}));
  env.D={frame_signals:['OUT'],frames,logic:{}};
  env.M={sample_index:{A:{steps:[[0,1],[9,2],[9,3]]},B:{steps:[[1,2]]}}};
  const q=cad.related({signal:'OUT'}),a=cad.source().runs.get('A'),b=cad.source().runs.get('B');
  assert.equal(cad.around(a[1],q,'0').previous.seq,1);
  assert.equal(cad.around(a[1],q,'0').next.seq,3);
  assert.equal(cad.around(b[0],q,'0').rows.length,0);
  assert.equal(cad.tracePoint('OUT',3,'run~A~2').at,9);
  assert.equal(cad.tracePoint('OUT',3,'run~B~0'),null);
});

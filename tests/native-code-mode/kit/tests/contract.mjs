// Load the exact same functions shipped in the human-readable UI and the verified build.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import path from 'node:path';
import {readFile,readdir,mkdir,writeFile,mkdtemp} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import vm from 'node:vm';
const folder=path.resolve(import.meta.dirname,'..');
const plugin=process.env.NATIVE_TEST_PLUGIN||path.join(folder,'plugins/native-code-mode');
const releases=await readdir(path.join(plugin,'native-releases'));
assert.equal(releases.length,1);
const root=path.join(plugin,'native-releases',releases[0]);
const load=f=>import(pathToFileURL(path.join(root,f+'.mjs')));
const hash=data=>createHash('sha256').update(data).digest('hex');
const {distinctRoots}=await load('agent-permissions');
const {installedRelease}=await load('native-settings');
const {nativeWidgetScript,nativeViewPage,latestViewUri,rawViewResource}=await load('native-raw-view');
test('session rules in the advertised tool include cwd, interpreter and script limits',async()=>{
  const {executionTools}=await load('native-execution');
  const {addInlineLanguageOptions}=await load('native-inline-routing');
  const input={name:'js',description:'',inputSchema:{type:'object',properties:{title:{},code:{},output_format:{description:''}},required:['code']}};
  assert.deepEqual(addInlineLanguageOptions(input,executionTools),['python','powershell','bun']);
  const {properties}=input.inputSchema;
  assert.deepEqual(properties.mode.enum,['session','isolated','detached']);
  for(const key of ['cwd','interpreter']){
    assert(properties[key]);
    assert(properties.mode.description.includes(key));
  }
  assert.match(input.description,/interpreter.*300 idle seconds.*restart.*warning.*mode: detached/i);
  assert.match(properties.args.description,/separate Node modules/);
  assert.match(properties.yield_after_ms.description,/script files, separate Node modules/);
  assert.match(properties.mode.description,/default session.*chat.*permissions.*300 s idle/i);
  assert.match(properties.mode.description,/detached.*job_id.*cancellation.*disconnect/i);
  assert.match(properties.script_path.description,/chat session.*separate worker/i);
  assert.equal(properties.wait_ms.maximum,15000);
  assert.equal(properties.wait_ms.minimum,0);
  assert.match(properties.title.description,/including waits and reads/);
});

test('Жизненный цикл · исход отмены отделён от результата отменённого процесса',async()=>{
  const {executionCallFailed}=await load('native-execution');
  for(const action of [undefined,'wait','status','cancel']){
    for(const state of ['running','stopping','completed','no_matches'])assert.equal(executionCallFailed(state,action),false);
    for(const state of ['failed','error','timeout','unknown','unavailable'])assert.equal(executionCallFailed(state,action),true);
    assert.equal(executionCallFailed('cancelled',action),action!=='cancel');
  }
});
test('12 · separate external homes, mixed case, same prefix, dot prefix and roots',()=>{
  const base=path.resolve(folder,'demo');
  for(const [a,b,valid] of [['one','two',true],['','',false],['home','home',false],
    ['home','home/..data',false],['home/config','home',false],['data','data2',true],['work','work/x',false],
    ['work','work/../other',true],['work','WORK',process.platform!=='win32']]){
    assert.equal(distinctRoots(path.join(base,a),path.join(base,b)),valid,a+' / '+b);
  }
  assert(!distinctRoots(path.parse(base).root,base));
  assert(!distinctRoots(base,'local'));
});
test('13 · installed label comes from both the enabled receipt and the matching entry',async()=>{
  const fixture=path.join(folder,'work','contracts');
  await mkdir(fixture,{recursive:true});
  const profile=await mkdtemp(path.join(fixture,'label-'));
  const registry=path.join(profile,'code-mode','native-plugin');
  const label=path.join(registry,'current.json');
  const old=path.join(profile,'code-mode','native-releases','native-old');
  await mkdir(old,{recursive:true});
  await mkdir(registry,{recursive:true});
  await writeFile(path.join(old,'native-repl-bridge.mjs'),'');
  await writeFile(path.join(profile,'code-mode','native-repl-bridge.mjs'),'import "./native-releases/native-old/native-repl-bridge.mjs";');
  assert.equal(installedRelease(profile),'native-old');
  const active=path.join(profile,'plugins','cache','native-local','native-code-mode','1.2.3');
  const marker={active:true,installed:active,version:'1.2.3',engine:'native-new',entryHash:hash('new')};
  const save=data=>writeFile(label,JSON.stringify(data));
  await save(marker);
  assert.equal(installedRelease(profile),undefined);
  await mkdir(path.join(active,'native-releases','native-new'),{recursive:true});
  await writeFile(path.join(active,'server.mjs'),'new');
  await writeFile(path.join(active,'native-releases','native-new','native-repl-bridge.mjs'),'');
  assert.equal(installedRelease(profile),'native-new');
  for(const override of [{version:'..'},{engine:'native-missing'},{installed:root},{entryHash:hash('old')}]){
    await save({...marker,...override});assert.equal(installedRelease(profile),undefined);
  }
  await save({active:false});assert.equal(installedRelease(profile),'native-old');
});
test('14 · exactly one matching compiled script, same bytes as the served resource',async()=>{
  const {version}=JSON.parse(await readFile(path.join(plugin,'plugin.json'),'utf8'));
  const release=/^1\.0\.(\d+)$/.exec(version);assert(release);
  const receipt=JSON.parse(await readFile(path.join(folder,'evidence','widget-build-1'+release[1]+'.json'),'utf8'));
  const original=await nativeViewPage('raw');
  const script=nativeWidgetScript(original);
  const served=(await rawViewResource(latestViewUri)).contents[0].text;
  assert.equal(hash(script.source),receipt.source);
  assert.equal(hash(served),receipt.html);
  assert.equal(hash(nativeWidgetScript(served).source),receipt.sha256);
  assert.deepEqual((await readdir(root)).filter(f=>f.startsWith('native-widget-client-')),[receipt.emitted]);
  assert(!/<\/script/i.test(nativeWidgetScript(served).source));
});
const ui=await readFile(path.join(root,'native-code-mode-link-ui.js'),'utf8');
const lib=await readFile(path.join(root,'native-archive-view-ui.js'),'utf8');
const fn=ui.slice(ui.indexOf('async function joinRecordedPreview'),ui.indexOf('function appendRecordedRead'));
const decode=lib.slice(lib.indexOf('function decodeSavedPage('),lib.indexOf('function savedStreamValue'));
const join=new vm.Script(decode+fn+'\njoinRecordedPreview').runInNewContext({
   decoder:new TextDecoder('utf-8',{fatal:true}),base64Bytes:s=>Uint8Array.from(Buffer.from(s,'base64'))});
const page={state:'available',position:17,source:'journal',parts:[{type:'text',text:'Исходный вывод…',pagePreview:true}],next:{block:1,offset:0}};
const dataUri=v=>'data:application/json;base64,'+Buffer.from(JSON.stringify(v)).toString('base64');
const reference={type:'native_page_reference',src:dataUri({base64:Buffer.alloc(32768,65).toString('base64'),offset:0,bytes:32768})};
const rest={state:'available',position:17,source:'journal',parts:[reference]};
const {signal}=new AbortController();
test('15 · full 32 KiB page follows a short display excerpt, without a second logical page',async()=>{
  const before=JSON.stringify([page,rest]);
  const observed=[];
  const merged=await join(page,async(pointer,cancel,includeSource)=>{observed.push({...pointer});assert.equal(cancel,signal);assert.equal(includeSource,false);return rest;},signal);
  assert.deepEqual(observed,[{block:1,offset:0,source:'journal'}]);
  assert.equal(merged.parts[0],page.parts[0]);
  assert.equal(merged.parts[1],reference);
  assert(!merged.next);
  assert.equal(JSON.stringify([page,rest]),before);
  assert.equal(Buffer.from(JSON.parse(Buffer.from(merged.parts[1].src.split(',')[1],'base64')).base64,'base64').length,32768);
});
test('16 · no coalescing for genuine subsequent data, cancellation, another source, user text or a broken cursor',async()=>{
  for (const change of [{position:18},{state:'missing'},{source:'archive'},{failed:true},{settledJob:true},{next:{block:2,offset:0}},
      {parts:[reference,reference]},{parts:[{...reference,incomplete:true}]},{parts:[{...reference,type:'image'}]},
      {parts:[{...reference,src:'data:application/json;base64,IA=='}]},{parts:[{...reference,src:dataUri({})}]}]){
    assert.equal(await join(page,async()=>({...rest,...change}),signal),page);
  }
  assert.equal(await join(page,async()=>{throw Error('offline');},signal),page);
  let count=0;
  const read=async()=>{count++;return rest;};
  for (const change of [{state:'missing'},{parts:[{type:'text',text:'real'}]},{next:{block:1,offset:8}},{next:{block:2,offset:0}},{next:null},{failed:true}]){
    const value={...page,...change};
    assert.equal(await join(value,read,signal),value);
  }
  await join(page,read,AbortSignal.abort());assert.equal(count,0);
});
test('17 · a settled group gets a collective caption, only for complete and consecutive reads',()=>{
  const parser=ui.slice(ui.indexOf('function numberedPageCaption'),ui.indexOf('function appendCodeModeCell('));
  const caption=new vm.Script(parser+'\nnumberedPageCaption').runInNewContext();
  const part=n=>({operation:'exec_output',status:'completed',title:'Дочитать Э7 · часть '+n,pageExcerpt:{range:'test'}});
  const entries=[part(2),part(1),{tool:'native_js/js'}];
  assert.equal(caption({entries}),'Дочитать Э7 · 2 части');
  for (const [k,end]of [[4,'части'],[6,'частей'],[11,'частей'],[13,'частей'],[21,'часть'],[32,'части']])
    assert.equal(caption({entries:Array.from({length:k},(_,i)=>part(i+1))}),'Дочитать Э7 · '+k+' '+end);
  for (const extra of [{background:true},{unconfirmed:true},{before:201},{pendingJobs:1},{journalPending:true}])
    assert.equal(caption({entries,...extra}),undefined);
  for(const entry of [part(3),part(1),{...part(2),status:'failed'},{...part(2),pageExcerpt:null},
    {...part(2),title:'Вторая · часть 2'},{...part(2),title:'Дочитать Э7 · часть 0'}])
    assert.equal(caption({entries:[part(1),entry]}),undefined);
});
test('18 · shared-connection caps never evict a live kernel or charge other chats to a single owner', async()=>{
  const {createLanguageSessions,CONNECTION_CAPACITY,residentCapacity}=await load('native-language-sessions');
  const {PassThrough}=await import('node:stream');
  const {EventEmitter}=await import('node:events');
  let created=0,live=0;
  const start=()=>{
    const child=new EventEmitter();
    const id=++created;live++;
    Object.assign(child,{stdin:new PassThrough(),stdout:new PassThrough(),stderr:new PassThrough()});
    child.stdin.on('data',data=>{
      const {token}=JSON.parse(data.toString('utf8'));
      const marker=Buffer.from('\0codex-cell:'+token+':0\0');
      setImmediate(()=>{child.stdout.write(Buffer.concat([Buffer.from(String(id)),marker]));child.stderr.write(marker);});
    });
    child.stdin.on('end',()=>{live--;child.emit('close',0,null)});
    return {child};
  };
  assert.throws(()=>createLanguageSessions(start,0));
  // Exercise the same refusal, reset and preservation at both capacity levels.
  for(const cap of [CONNECTION_CAPACITY,residentCapacity(38*2**30,11*2**30)]){
  created=0;
  const sessions=createLanguageSessions(start,cap);
  const launch=(owner,dir=0)=>sessions.run('python',{code:'pass',timeout_ms:2000},[],{thread:owner,scope:owner},'python','d'+dir);
  const output=async cell=>{
    const chunks=[];
    cell.stdout.on('data',b=>chunks.push(b));
    assert.equal((await cell.done).code,0);
    await new Promise(f=>setImmediate(f));
    return Number(Buffer.concat(chunks).toString('utf8'));
  };
  try{
    for(let i=0;i<12;i++) assert.equal(await output(launch('a',i)),i+1);
    assert.throws(()=>launch('a',12),/чате.*12.*isolated/);
    for(let i=0;i<cap-12;i++) assert.equal(await output(launch('b'+i)),i+13);
    assert.equal(live,cap);assert.equal(created,cap);
    assert.throws(()=>launch('c'),new RegExp('подключении.*'+cap+'.*Код не выполнялся.*Открытые сеансы сохранены'));
    assert.equal(await output(launch('a')),1);
    assert.equal(await output(launch('b0')),13);
    assert.equal(await sessions.reset('a','python','python','d3'),true);
    assert.equal(live,cap-1);
    assert.equal(await output(launch('c')),cap+1);
    assert.equal(await output(launch('a')),1);
    await sessions.authorize({thread:'b0',scope:'updated'});
    assert.equal(live,cap-1);
    assert.equal(await output(launch('b1')),14);
  }finally{await sessions.close()}
  assert.equal(live,0);
  }
});
test('19 · reserve embedded image geometry with a bounded read and reject unusable headers',()=>{
  const fragment=lib.slice(lib.indexOf('function thumbnailDimensions('),lib.indexOf('function recordedMedia('));
  let max=0;
  const dims=new vm.Script(fragment+'\nthumbnailDimensions').runInNewContext({
    base64Bytes:s=>{max=Math.max(max,s.length);return Buffer.from(s,'base64')}});
  const url=(type,buf)=>'data:image/'+type+';base64,'+buf.toString('base64');
  const valid=(type,buf,w,h)=>assert.deepEqual([...dims(url(type,buf))],[w,h]);
  const png=Buffer.alloc(50000);
  png.write('89504e470d0a1a0a0000000d49484452',0,'hex');
  png.writeUInt32BE(144,16);png.writeUInt32BE(88,20);
  valid('png',png,144,88);
  for(const size of [0,65536,0xffffffff]){
    png.writeUInt32BE(size,16);
    assert.equal(dims(url('png',png)),undefined);
  }
  const gif=Buffer.alloc(16);gif.write('GIF89a');gif.writeUInt16LE(352,6);gif.writeUInt16LE(208,8);
  valid('gif',gif,352,208);
  const webp=Buffer.alloc(42);webp.write('RIFF');webp.write('WEBPVP8X',8);webp.writeUIntLE(799,24,3);webp.writeUIntLE(599,27,3);
  valid('webp',webp,800,600);
  webp[20]=8;assert.equal(dims(url('webp',webp)),undefined);
  webp.write('VP8L',12);webp[20]=0x2f;webp.writeUInt32LE(319|(239<<14),21);
  valid('webp',webp,320,240);
  webp.write('VP8 ',12);webp.write('9d012a',23,'hex');webp.writeUInt16LE(639,26);webp.writeUInt16LE(357,28);
  valid('webp',webp,639,357);
  assert(max<=44);
  for(const sample of [null,undefined,'','file:///c:/demo.png',url('png',gif),url('jpeg',gif),url('png',png.subarray(0,17))])
    assert.equal(dims(sample),undefined);
});

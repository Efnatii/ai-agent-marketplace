// Only the isolated, offline test window whose PID, port, HWND and desktop were checked.
import {assert,call,evaluate,readJson,run,attempt,profile,proof,socket,delay,join,writeFile} from "./renderer-base.mjs";
import {mkdir} from 'node:fs/promises';
const [op,suffix='first']=process.argv.slice(5);
assert.match(suffix,/^[a-z0-9-]+$/);
const config=await readJson('review-'+attempt+'.json');
assert.equal(config.environment.CODEX_HOME,profile.codexHome);
assert.equal(profile.provider,'isolated_audit');
assert.equal(config.working_directory,proof.userData);
const dest=join(run,'menu-'+attempt);
await mkdir(dest,{recursive:true});
const state=()=>evaluate(()=>{
  const sel=[...document.querySelectorAll('[contenteditable=true]')].filter(e=>e.offsetHeight);
  const editorFocus=document.hasFocus();
  const composer=sel.map(e=>({prompt:e.innerText.slice(0,100),focus:e===document.activeElement,role:e.getAttribute('role')}));
  const options=[...document.querySelectorAll('[role="option"],[role="menuitem"]')].filter(e=>e.offsetHeight).map(e=>e.innerText.slice(0,132));
  return {editorFocus,composer,options,route:location.pathname,labels:document.body.innerText.slice(-1380),width:innerWidth,height:innerHeight};
});
const shot=async name=>{
  const out=await call('Page.captureScreenshot',{format:'png',fromSurface:true,captureBeyondViewport:false});
  await writeFile(join(dest,name+'.png'),Buffer.from(out.data,'base64'),{flag:'wx'});
};
async function text(value){
  const prev=await evaluate(()=>{
    const editing=document.hasFocus();
    const sel=[...document.querySelectorAll('[contenteditable=true]')].filter(e=>e.offsetHeight);
    if(sel.length!==1)throw Error('An isolated empty editor was expected.');
    const e=sel[0],prior=e.innerText.trim();
    if(prior&&!/^\$(?:native|откр|уст|найт|связ|подкл|провер|исправ|разоб|выб|настрой)[-а-яёa-z]*$/iu.test(prior))throw Error('Draft is not owned by this test');
    if(editing && (!prior || e!==document.activeElement))throw Error('Not our command');
    if(!editing) e.focus({preventScroll:true});
    if(!editing && document.hasFocus())throw Error('Unexpected desktop change');
    const r=document.createRange();r.selectNodeContents(e);
    const s=window.getSelection();s.removeAllRanges();s.addRange(r);
    return prior;
  });
  if(!value&&!prev)return;
  if(value)await call('Input.insertText',{text:value});
  else await evaluate(()=>{if(!document.hasFocus())document.execCommand('delete')});
  await delay(650);
}
try{
  const before=await state();
  if(op==='type')await text('$native');
  else if(op==='clear')await text('');
  else if(op==='find'){
    const part=process.argv[7];
    assert.match(part,/^(?:native|откр|уст|найт|связ|подкл|провер|исправ|разоб|выб|настрой)[-а-яёa-z]*$/iu);
    await text('$'+part);
  }
  else if(op!=='inspect')throw Error('Unknown demo');
  const after=await state();
  await shot(suffix);
  await writeFile(join(dest,suffix+'.json'),JSON.stringify({before,after},null,2),{flag:'wx'});
  console.log(JSON.stringify(after));
}finally{socket.close()}

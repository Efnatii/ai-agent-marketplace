// Use the packaged document. Detect focus or selection requests without driving a desktop.
import assert from 'node:assert/strict';

export async function checkFocus({ui,show,q,click,report,idle}){
  const events=async()=>ui.evaluate(()=>window.focusLog.splice(0));
  await ui.evaluate(()=>{
    window.focusLog=[];
    const active=document.hasFocus.bind(document);
    Object.defineProperty(document,'hasFocus',{configurable:true,value:()=>window.pretendInactive?false:active()});
    for(const [proto,key] of [[HTMLElement.prototype,'focus'],[HTMLInputElement.prototype,'select'],[HTMLTextAreaElement.prototype,'select']]){
      const original=proto[key];
      proto[key]=function(...args){
        window.focusLog.push(key+' '+this.className);
        return original.apply(this,args);
      };
    }
    Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('offline')}}});
    window.pretendInactive=true;
  });
  await show('table',1201);
  await click('.lab-counter');
  await ui.evaluate(()=>document.querySelector('.lab-jump').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'})));
  const background=await events();
  await ui.evaluate(()=>window.pretendInactive=false);
  const counter=q('.lab-counter');
  await counter.press('Enter');
  const current=await q('.lab-jump').evaluate(x=>[document.hasFocus(),x===document.activeElement,x.selectionStart,x.selectionEnd,x.value.length]);
  await q('.lab-jump').press('Escape');
  const returned=await counter.evaluate(x=>document.activeElement===x);
  await events();
  await click('.lab-counter');
  const synthetic=await events();
  await ui.evaluate(()=>window.pretendInactive=true);
  await show('edit',1202);
  for(const label of ['Дополнительно','Версии и правка']){
    await ui.locator('summary').filter({hasText:label}).first().evaluate(el=>el.click());
  }
  await q('.lab-editor textarea[aria-label="Исходный код"]').evaluate(el=>{
    el.value='a = 40\nb = 3\nprint(a + b)';
    el.dispatchEvent(new Event('input',{bubbles:true}));
  });
  const cmd=q('.lab-editor textarea[readonly]').first();
  await click('.lab-editor [aria-label="Скопировать"]');await idle();
  assert(await cmd.isVisible(),'Fallback must preserve the command');
  assert(JSON.parse(await cmd.inputValue()).edit.ref);
  const fallback=await events();
  report.focus={background,current,returned,synthetic,fallback};
  assert.deepEqual(background,[],'No focus or selection in inactive table');
  assert.deepEqual(synthetic,[],'Untrusted click must not request focus');
  assert.deepEqual(fallback,[],'Copy failure cannot steal focus');
  assert.deepEqual(current,[true,true,0,1,1]);
  assert.equal(returned,true);
  report.results.push({k:'focus',keyboard:true,background:true,clipboard:true});
}

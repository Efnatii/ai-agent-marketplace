import {createHash} from 'node:crypto';
// Only DOM controls in the inactive, verified guest. Never touches the system pointer.
export async function exerciseFields({scene,file,j,tab,ctx,inspect,evaluate,views,center,capture,delay}){
  const guest=(fn,arg)=>evaluate(fn,arg,ctx);
  const measure=()=>guest(inspect);
  const changed=async label=>{
    await delay(240);
    const snap=await measure();
    if(snap.visibility!=='visible'||!snap.tabs[j]?.selected)throw Error('Вкладка изменилась во время действия.');
    await capture(file+'-'+label);
    return snap;
  };
  if(!['follow','long','exit','mixed','error','images','groups','image-text','presentation','cancel','code-mode','page','pages','recovery','history','formats'].includes(scene.name))return;
  const title=tab.tabs[j].label;
  if(scene.name==='pages'&&!title.startsWith('Код Code Mode')){
    tab.pages=[];
    for(let i=0;i<8;i++){
      const state=await guest(async n=>{
        const headers=[...document.querySelectorAll('summary')].filter(s=>s.getClientRects().length&&s.innerText.includes('Дочитать Э7'));
        const h=headers[n];if(!h)return null;
        if(!h.parentElement.open)h.click();
        return {total:headers.length,header:h.innerText.slice(0,125)};
      },i);
      if(!state)break;
      const read=()=>guest(n=>{
        const h=[...document.querySelectorAll('summary')].filter(s=>s.getClientRects().length&&s.innerText.includes('Дочитать Э7'))[n];
        const section=h?.parentElement;
        const pre=[...section?.querySelectorAll('pre')??[]].find(p=>p.getClientRects().length);
        const rails=[...section?.querySelectorAll('button.output-disclosure')??[]].filter(e=>e.getClientRects().length);
        const text=pre?.innerText;
        return {size:text?.length,start:text?.slice(0,55),end:text?.slice(-65),bars:rails.length,
          nav:[...section?.querySelectorAll('.code-mode-actions button')??[]].filter(b=>b.getClientRects().length).map(b=>b.innerText)};
      },i);
      let first;
      for(let n=0;n<75;n++){await delay(100);first=await read();if(first.size)break;}
      await delay(240);first=await read();
      await center();await delay(110);
      await capture(file+'-read-'+i);
      const change=async closing=>guest(({i,closing})=>{
        const header=[...document.querySelectorAll('summary')].filter(s=>s.getClientRects().length&&s.innerText.includes('Дочитать Э7'))[i];
        const section=header?.parentElement;
        const rail=[...section?.querySelectorAll('button.output-disclosure')??[]].find(e=>e.getClientRects().length&&e.getAttribute('aria-expanded')===String(closing));
        if(rail){rail.click();return true;}return false;
      },{i,closing});
      const expanded=await change(false);
      await delay(350);
      const full=await read();
      const text=await guest(n=>{
        const h=[...document.querySelectorAll('summary')].filter(s=>s.getClientRects().length&&s.innerText.includes('Дочитать Э7'))[n];
        const pre=[...h.parentElement.querySelectorAll('pre')].find(p=>p.getClientRects().length);
        return pre?.textContent;
      },i);
      if(typeof text==='string'){
        full.sha256=createHash('sha256').update(text).digest('hex');
        full.utf8Length=Buffer.byteLength(text);
      }
      if(expanded)await change(true);
      await guest(i=>{
        const h=[...document.querySelectorAll('summary')].filter(s=>s.getClientRects().length&&s.innerText.includes('Дочитать Э7'))[i];
        if(h.parentElement.open)h.click();
      },i);
      await delay(150);
      tab.pages.push({...state,first,full,expanded});
    }
    return;
  }
  const codeMode=title.startsWith('Код Code Mode');
  if (scene.name==='images'&&!codeMode){
    const state=async()=>guest(()=>{
      const buttons=[...document.querySelectorAll('button.image-preview')].filter(e=>e.getClientRects().length);
      const dialog=document.querySelector('dialog.image-group-dialog[open]');
      const current=dialog?.querySelector('img')?.src;
      return {captions:buttons.map(b=>b.getAttribute('aria-label')),visible:!!dialog,
        selected:buttons.findIndex(b=>b.querySelector('img')?.src===current),
        sizes:buttons.map(b=>{const img=b.querySelector('img');return [img.width,img.height,img.naturalWidth,img.naturalHeight]}),
        label:dialog?.querySelector('[aria-live]')?.innerText};
    });
    const before=await state();
    if (before.captions.length!==2||!before.captions.every(t=>t==='Увеличить изображение'))
      throw Error('Для этой проверки нужны две встроенные картинки без внешнего файла');
    await guest(()=>document.querySelector('button.image-preview').click());
    await delay(240);
    const first=await state();await capture(file+'-first');
    await guest(()=>document.querySelector('dialog button[aria-label="Следующее изображение"]').click());
    await delay(210);
    const second=await state();await capture(file+'-second');
    await guest(()=>document.querySelector('dialog button[aria-label="Предыдущее изображение"]').click());
    await delay(120);
    const previous=await state();
    await guest(()=>document.querySelector('dialog button[aria-label="Закрыть просмотр"]').click());
    await delay(180);
    const closed=await state();
    tab.gallery={before,first,second,previous,closed};
    if(first.selected!==0||second.selected!==1||previous.selected!==0||closed.visible)
      throw Error('Неверный порядок открытия или закрытия изображений');
    return;
  }
  if(codeMode&&!(j===0&&['follow','groups','error','recovery','page'].includes(scene.name)))return;
  const clicks=tab.actions=[];
  // Open the user's own row, its additional fields, and at most one trace of a cell.
  const indexes=new Set();
  for(let n=0;n<7;n++){
    const action=await guest(({seen,cell})=>{
      const items=[...document.querySelectorAll('details:not([open])>summary')].filter(s=>s.getClientRects().length);
      for(const s of items){
        const label=s.innerText?.trim()||'';
        if(!label||seen.includes(label))continue;
        if(!cell&&!/Дочитать|Прочитать|Дополнительно|^stderr|^stdout|Запуски|Изменения|Вывод|Сообщения|Данные файла|Сведения|Предупреждения/u.test(label))continue;
        if(cell&&/Сеанс Codex|Результат ячейки/u.test(label))continue;
        const el=s.parentElement;
        s.click();
        return [label,el.open];
      }
      return null;
    },{seen:[...indexes],cell:codeMode});
    if(!action)break;
    indexes.add(action[0]);
    await delay(180);
    const shot=await changed('section-'+n);
    clicks.push({action:'section',label:action[0],open:action[1],fields:shot.fields,details:shot.details});
    if(codeMode)break;
  }
  if(scene.name==='follow'&&title.startsWith('Дочитать')){
    await exercisePages({guest,clicks,file,capture,delay});
  }
  if(!['follow','long','groups','page','mixed','history','error','formats'].includes(scene.name))return;
  if(scene.name==='groups'&&codeMode===false)return;
  await delay(180);
  const state=(index)=>guest(i=>{
    const rendered=n=>n.getClientRects().length>0;
    const all=[...document.querySelectorAll('button.output-disclosure')].filter(rendered);
    const button=all[i];
    if(!button)return {count:all.length};
    const body=document.getElementById(button.getAttribute('aria-controls'));
    const rect=button.getBoundingClientRect();
    const text=body.innerText;
    const bars=all.filter(el=>el!==button).map(el=>el.getBoundingClientRect());
    const last=body.querySelector('code:last-child')||body;
    const overlaps=bars.filter(b=>b.left<rect.right&&b.right>rect.left&&b.top<rect.bottom-1&&b.bottom>rect.top+1).length;
    return {count:all.length,overlaps,opened:button.getAttribute('aria-expanded'),label:button.getAttribute('aria-label'),
       rect:[rect.left,rect.top,rect.width,rect.height],busy:button.hasAttribute('data-reading'),width:innerWidth,height:innerHeight,
       size:text.length,end:text.slice(-96),contentEnd:last.textContent.slice(-96),start:text.slice(0,82),overflow:body.scrollWidth-body.clientWidth,
       nested:body.querySelectorAll('.output-disclosure:not([hidden])').length};
  },index);
  const toggle=i=>guest(n=>{
    const el=[...document.querySelectorAll('button.output-disclosure')].filter(b=>b.getClientRects().length)[n];
    if(!el||document.visibilityState!=='visible')return false;
    el.click();return true;
  },i);
  const count=(await state(0)).count;
  for(let i=0;i<Math.min(5,count);i++){
    await center();await delay(200);
    const start=await state(i);
    if(start.opened!=='false')continue;
    const before=(await views()).frame.filter(f=>f[3]>0);
    if(!await toggle(i))throw Error('Контроль не реагирует');
    let after;
    for(let n=0;n<90;n++){
      await delay(n<5?100:180);
      after=await state(i);
      if(!after.busy&&after.opened==='true'&&n>3)break;
    }
    const host=(await views()).frame.filter(f=>f[3]>0);
    const opened=await changed('open-'+i);
    const record={action:'expand',i,start,after,before,host,fields:opened.fields};
    clicks.push(record);
    if(after.opened!=='true')continue;
    if(after.rect[3]>600){
      const offset=await evaluate(([x,y,w,h])=>{
        if(document.hasFocus())throw Error('Foreground changed');
        const element=[...document.querySelectorAll('iframe,webview')].find(e=>e.getClientRects().length&&(e.tagName==='WEBVIEW'||/Native|Code Mode/i.test(e.title)));
        let parent=element?.parentElement;
        while(parent&&!(parent.scrollHeight>parent.clientHeight+1&&['scroll','auto'].includes(getComputedStyle(parent).overflowY)))parent=parent.parentElement;
        if(!parent)return null;
        const initial=parent.scrollTop;
        parent.scrollTop+=element.getBoundingClientRect().top+y+Math.min(h*.60,3100)-innerHeight/2;
        return {initial,actual:parent.scrollTop};
      },after.rect);
      await delay(245);
      const rect=(await views()).frame.find(f=>f[3]>0);
      if(rect&&offset){
        const rail=await guest(([n,screen])=>{
          const button=[...document.querySelectorAll('button.output-disclosure')].filter(e=>e.getClientRects().length)[n];
          const r=button.getBoundingClientRect();
          const x=r.left+r.width/2,y=Math.max(r.top+10,Math.min(r.bottom-10,screen));
          const hit=document.elementFromPoint(x,y)===button;
          if(hit)button.dispatchEvent(new PointerEvent('pointermove',{clientX:x,clientY:y,bubbles:true}));
          return {hit,x,y,offset:y-r.top,top:button.style.getPropertyValue('--rail-pointer-top')};
        },[i,290-rect[2]]);
        record.scroll={...offset,rail};
        await capture(file+'-middle-'+i);
      }
    }
    if(!await toggle(i))throw Error('Не найдена кнопка обратного сворачивания');
    await delay(320);
    record.collapsed=await state(i);
    await center();await delay(130);
    await capture(file+'-closed-'+i);
  }
}

async function exercisePages({guest,clicks,file,capture,delay}){
  const record={action:'pages',pages:[]};
  clicks.push(record);
  const readPage=()=>guest(()=>{
    const displayed=n=>n.getClientRects().length;
    const pane=[...document.querySelectorAll('.recorded-read-result')].find(displayed);
    if(!pane)return {missing:true};
    const controls=[...pane.querySelectorAll('.code-mode-actions>*')].filter(displayed);
    const elements=[...document.querySelectorAll('.output-disclosure')].filter(displayed);
    const overlap=elements.filter((e,i)=>{
      const r=e.getBoundingClientRect();
      return elements.slice(i+1).some(n=>{
        const q=n.getBoundingClientRect();
        return r.left<q.right&&r.right>q.left&&r.bottom>q.top+1&&q.bottom>r.top+1;
      });
    });
    const pre=[...pane.querySelectorAll('pre')].filter(displayed).map(x=>x.innerText);
    const text=pre.join('\n');
    return {cursor:controls.filter(e=>e.tagName==='SPAN').map(e=>e.innerText).join(' '),
       actions:controls.filter(e=>e.tagName==='BUTTON'&&!e.disabled).map(e=>e.innerText),
       busy:pane.getAttribute('aria-busy'),size:text.length,head:text.slice(0,86),tail:text.slice(-100),
       bars:elements.map(e=>({label:e.getAttribute('aria-label')?.slice(0,110),bounds:[e.offsetTop,e.offsetHeight,e.offsetWidth]})),
       overlaps:overlap.length,sections:[...pane.querySelectorAll('summary')].filter(displayed).map(e=>e.innerText?.slice(0,80))};
  });
  const go=label=>guest(name=>{
    if(document.visibilityState!=='visible')throw Error('Hidden frame.');
    const e=[...document.querySelectorAll('.recorded-read-result .code-mode-actions button')].find(b=>b.getClientRects().length&&!b.disabled&&b.innerText===name);
    if(!e)return false;
    e.click();return true;
  },label);
  const change=async (label,old)=>{
    if(!await go(label))throw Error('Нет кнопки '+label);
    for(let i=0;i<60;i++){
      await delay(110);
      const state=await readPage();
      if(state.cursor!==old.cursor&&state.cursor&&state.size>0&&state.actions.length){
        await delay(190);return readPage();
      }
    }
    throw Error('Не изменилась часть после '+label+' '+old.cursor);
  };
  let state=await readPage();
  for(let page=0;page<32;page++){
    record.pages.push(state);
    if(page<2||!state.actions?.includes('Дальше'))await capture(file+'-page-'+page);
    if(!state.actions?.includes('Дальше'))break;
    state=await change('Дальше',state);
  }
  if(state.actions?.includes('Назад')){
    record.back=await change('Назад',state);
    await capture(file+'-back');
    record.backMatches=record.pages.at(-2).head===record.back.head&&record.pages.at(-2).tail===record.back.tail;
  }
  record.close=await guest(()=>{
    const button=[...document.querySelectorAll('.output-disclosure')].find(e=>e.getClientRects().length&&e.getAttribute('aria-expanded')==='true');
    if(!button)return null;
    const details=button.closest('details');
    button.click();return {detailsClosed:details&&!details.open};
  });
  await delay(270);await capture(file+'-row-again');
}

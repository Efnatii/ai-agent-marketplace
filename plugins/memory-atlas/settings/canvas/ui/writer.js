'use strict';
// Временные материалы остаются в профиле клиента. Только явная передача создаёт поступление.
window.AtlasWriting=function({node,act,show,body,controls,active,back,close,api,notice,reader,locals,upload,discard,copy,fmt,escapeLabel,profile}){
  const {begin,make,text,mark,button,pulse,commit}=controls;
  const size=n=>n>=1048576?(n/1048576).toLocaleString('ru',{maximumFractionDigits:1})+' МБ':
    n>=1024?Math.ceil(n/1024)+' КБ':fmt(n)+' Б';
  const isImage=f=>/\.(png|gif|jpe?g|avif|webp|bmp|svg)$/i.test(f.name);
  const kind=f=>isImage(f)?'photo':/\.(xlsx?|csv|tsv)$/i.test(f.name)?'cellGrid':/\.pdf$/i.test(f.name)?'leafPDF':
    /\.(js|jsx|ts|tsx|sql|py|html?|css)$/i.test(f.name)?'code':/\.pptx$/i.test(f.name)?'slides':'document';
  const link=(f,role)=>((role==='file'&&isImage(f))?'!':'')+'['+escapeLabel(f.name)+'](atlas:'+role+'/'+f.id+')';
  function thumbnail(file,name,alt=''){
    const tip=node('span',null,'writingThumb');tip.append(mark(kind({name})));
    if(!file||!isImage({name})||file.size>24*1048576)return tip;
    // Изображения показываем только через <img> и только из выбранных локальных файлов.
    const img=new Image(),url=URL.createObjectURL(file);
    const release=()=>URL.revokeObjectURL(url);
    img.alt=alt;img.decoding='async';img.referrerPolicy='no-referrer';
    img.onload=()=>{release();tip.replaceChildren(img);tip.classList.add('photo')};
    img.onerror=release;img.src=url;return tip;
  }
  function drops(el,accept){
    for(const event of ['drop','dragover','dragleave','dragenter'])el.addEventListener(event,e=>{
      if(!e.dataTransfer.types.includes('Files')&&event!=='dragleave')return;
      e.stopPropagation();e.preventDefault();
      if(event==='dragleave'&&el.contains(e.relatedTarget))return;
      el.classList.toggle('dragging',event==='dragover'||event==='dragenter');
      if(event==='drop')accept([...e.dataTransfer.files]);
    });
    el.addEventListener('paste',e=>{
      const files=[...e.clipboardData.files];
      if(files.length){e.preventDefault();e.stopPropagation();accept(files);}
    });
  }
  function picker(role,onApply,toEditor=null,initial=[]){
    const task=role==='query',owner=profile(),doc=task?'Длинное задание':'Файлы и изображения';
    const box=begin(doc,'mmPickup',toEditor);
    const ticket=active(),fresh=()=>active()===ticket&&owner.id===profile().id;
    let locked=false;
    const chosen=new Map(),recent=new Map();
    const choose=node('input',null,'pickSource');
    choose.type='file';choose.hidden=true;choose.multiple=true;choose.setAttribute('aria-label','Файлы на устройстве');
    if(task)choose.accept='.md,.txt,.mdx,.markdown,.csv,.jsonl,text/plain,text/markdown';
    const add=button('Выбрать на устройстве',()=>choose.click(),'mmZone pickZone',task?'document':'upload');
    const hint=task?'Текст в UTF-8, один или несколько файлов':'Перетащите сюда или вставьте из буфера';
    add.append(make('mmWords',text('Выбрать на устройстве'),text(hint,'mmHelp')),mark('plus'));
    const files=make('pickSelected'),shelf=make('pickShelf'),meter=text('','mmHelp pickStatus');
    meter.role='status';meter.setAttribute('aria-live','polite');
    let offset=owner.scope?0:null,page=0,reading=false;
    const items=make('pickRows'),cap=text(owner.title,'pickCap'),index=text('','pickIndex');
    const prev=button('Предыдущие материалы',()=>{page--;render();},'pickPage','left');
    const next=button('Следующие материалы',()=>{page++;render();},'pickPage','forward');
    const nav=make('pickNav',prev,index,next);
    index.setAttribute('aria-live','polite');
    shelf.append(make('pickHead',cap,nav),items);shelf.hidden=true;
    box.append(choose,add,files,shelf);
    const render=()=>{
      files.replaceChildren();items.replaceChildren();
      const push=(key,x,selected)=>{
        const element=button((selected?'Убрать ':'Добавить ')+x.name,()=>{
          if(locked)return;
          if(selected)chosen.delete(key);else chosen.set(key,x);
          render();(selected?add:ok).focus({preventScroll:true});
        },'pickItem',selected?'close':'plus');
        const action=element.firstChild;element.removeAttribute('data-hint');
        const info=make('mmWords',text(x.name),text(x.info,'mmHelp'));
        const thumb=thumbnail(x.file||x.local?.blob,x.name);
        if(x.version)thumb.replaceChildren(mark(kind(x)));
        element.replaceChildren(thumb,info,action);element.title=x.name;
        (selected?files:items).append(element);
      };
      for(const [k,x]of chosen)push(k,x,true);
      const pool=[...recent].filter(([k])=>!chosen.has(k));
      const count=chosen.size||innerHeight<630?2:3;
      const total=Math.ceil(pool.length/count);
      page=Math.max(0,Math.min(page,total-1));
      for(const [k,x]of pool.slice(page*count,(page+1)*count))push(k,x,false);
      files.hidden=!chosen.size;add.classList.toggle('has',!!chosen.size);
      shelf.hidden=!pool.length;nav.hidden=total<2;
      prev.disabled=page===0;next.disabled=page>=total-1;
      index.textContent=(page+1)+(offset==null?' / '+total:'');
      meter.classList.remove('issue');
      if(offset!=null&&!reading&&!locked&&pool.length<=(page+1)*count)void more();
      ok.disabled=!chosen.size||locked;
      if(locked)return;
      const n=[...chosen.values()].reduce((sum,x)=>sum+(x.file?.size||x.local?.offset||0),0);
      meter.textContent=chosen.size?fmt(chosen.size)+' выбрано'+(n?' · '+size(n):''):
        task?'Разобрать по частям и собрать ответ':'Вставить ссылку в Markdown';
    };
    const take=entries=>{
      if(locked)return;
      let problem='';
      for(const f of entries){
        if(!f.size){problem='Пустой файл · '+f.name;continue;}
        const id='f:'+f.name+'|'+f.size+'|'+f.lastModified;
        chosen.set(id,{file:f,name:f.name,info:size(f.size)});
      }
      render();if(problem)meter.textContent=problem;
      if(chosen.size){pulse(files);files.lastElementChild.scrollIntoView({block:'nearest'});}
    };
    drops(box,take);choose.onchange=()=>{take(choose.files);choose.value='';};
    async function extract(x){
      const pages=[];let offset=0;
      while(offset!=null){
        if(!fresh())throw Error('Выбор закрыт.');
        const p=await api('versions',{token:x.token,key:'text',offset});
        if(p.next!=null&&p.next<=offset)throw Error('Переход к следующей части недоступен.');
        pages.push(p.text);offset=p.next;
      }
      const raw=pages.join('').replace(/\r\n?/g,'\n');
      const at=raw.indexOf('Автоматическое извлечение из [[Реестр/Версия '+x.token+']]');
      const headerEnd=at<0?-1:raw.indexOf('\n\n',at);
      const contents=headerEnd<0?raw:raw.slice(headerEnd+2).replace(/^    /gm,'');
      if(!contents.trim())throw Error('У этой версии нет извлечённого текста.');
      return new File([contents],x.object+'.'+x.ext+'.'+x.token+'.md',{type:'text/markdown'});
    }
    async function checkTask(file){
      // Проверяем поток без распаковки всего задания в строку браузера.
      const decoder=new TextDecoder('utf-8',{fatal:true}),stream=file.stream().getReader();
      try{
        while(fresh()){
          const {value,done}=await stream.read();
          if(done){decoder.decode();return;}
          if(value.includes(0))throw Error();
          decoder.decode(value,{stream:true});
        }
      }catch{throw Error('Нужен текст UTF-8. Для другого формата выберите «Файл или фото».');}
      finally{stream.releaseLock();}
    }
    const ok=commit(box,'Вставить в Markdown',async()=>{
      if(!chosen.size||locked||!fresh())return;
      locked=true;add.disabled=true;files.inert=shelf.inert=true;
      const added=[],created=[];
      try{
        for(const x of chosen.values()){
          let r=x.local;
          if(!r){
            meter.textContent='Читаю · '+x.name;
            const f=x.file||await extract(x.version);
            if(task)await checkTask(f);
            if(!fresh())throw Error('Выбор закрыт.');
            r=await upload(f,role,(pos,total)=>{
              if(!fresh())throw Error('Выбор закрыт.');
              meter.textContent=size(pos)+' / '+size(total);
            });
            created.push(r.id);
          }
          added.push(link(r,role));
        }
        if(!fresh())throw Error('Выбор закрыт.');
        onApply(added.join('\n'));
        created.length=0;
      }catch(e){
        for(const id of created)await discard(id).catch(()=>{});
        if(fresh()){
          locked=false;add.disabled=false;files.inert=shelf.inert=false;render();
          meter.textContent=e.message||'Не удалось добавить файл.';meter.classList.add('issue');
        }
        return;
      }
    },meter,'forward');
    const cursor=owner.value;
    for(const [id,f]of [...locals].reverse()){
      if(f.owner!==owner.id||cursor.includes(id)||task&&f.role!=='query'||Date.parse(f.created)+owner.ttl*36e5<Date.now())continue;
      recent.set('u:'+id,{local:f,name:f.name,info:'На устройстве · '+size(f.offset)});
      if(recent.size>=4)break;
    }
    take(initial);add.focus({preventScroll:true});
    async function more(){
      reading=true;
      try{
        while(offset!=null&&fresh()){
          const p=await api('versions',{scope:owner.scope,offset,limit:32});
          if(!fresh())return;
          for(const x of p.items){
            if(x.scope!==owner.scope||!x.current||x.state!=='indexed'||!x.keys.includes('text'))continue;
            const name=x.object+'.'+x.ext;
            recent.set('v:'+x.token,{version:x,name,info:'Извлечённый текст · '+new Date(x.received).toLocaleDateString('ru-RU')});
          }
          offset=p.next==null||p.next<=offset?null:p.next;
          if([...recent.keys()].filter(k=>!chosen.has(k)).length>(page+1)*3)break;
        }
      }catch{offset=null;}
      finally{reading=false;if(fresh()&&!locked)render();}
    }
  }
  // При переходе на выбор вложения сохраняем позицию и черновик исходного поля.
  function edit(initial,save,setEditor){
    const ctx=profile(),ticket=show(ctx.changing?'Изменение памяти':'Запрос в Markdown','spread editorBook');
    const pad=make('writingPad'),preview=node('article',null,'doc writingView');
    const area=node('textarea',null,'big'),label=node('label',null,'draftBox');
    const notes=make('fileNotes'),footer=make('writingTools'),count=text('','count');
    area.setAttribute('aria-label',ctx.changing?'Текст изменения':'Текст запроса');
    area.placeholder=ctx.changing?'Что запомнить или изменить?':'Сформулируйте запрос…';
    area.spellcheck=false;area.value=initial.value;area.setSelectionRange(initial.a,initial.b);
    setEditor(area);label.append(area);preview.hidden=true;
    const current=()=>({value:area.value,a:area.selectionStart,b:area.selectionEnd,scroll:area.scrollTop});
    const focus=()=>area.focus({preventScroll:true});
    const renderPreview=()=>{
      preview.innerHTML=reader.render(area.value,{writer:true});
      for(const a of preview.querySelectorAll('a')){
        const url=a.getAttribute('href')||'';
        a.removeAttribute('href');
        if(url.startsWith('atlas:')||url.startsWith('web:')||url.startsWith('rx:')||url.startsWith('exact:')){
          a.classList.add('writingRef');
          a.prepend(mark(url.startsWith('web:')?'world':url.includes(':query/')?'document':'link'));
        }
      }
      if(!area.value.trim())preview.append(node('p','Пока здесь пусто.'));
      for(const placeholder of preview.querySelectorAll('[data-local-figure]')){
        const entry=locals.get(placeholder.dataset.localFigure);
        if(entry?.owner!==ctx.id||!entry.blob||!isImage(entry))continue;
        const alt=placeholder.textContent||entry.name;
        placeholder.className='writingFigure';
        placeholder.replaceChildren(thumbnail(entry.blob,entry.name,alt));
        if(alt!==entry.name)placeholder.append(node('span',alt,'writingCaption'));
      }
    };
    const previewAction=act('eye','Предпросмотр',()=>{
      const open=preview.hidden;preview.hidden=!open;label.hidden=open;
      previewAction.setAttribute('aria-pressed',String(open));
      previewAction.setAttribute('aria-label',open?'К Markdown':'Предпросмотр');
      previewAction.dataset.hint=previewAction.getAttribute('aria-label');
      previewAction.replaceChildren(mark(open?'code':'eye'));
      formats.hidden=open;
      if(open){renderPreview();preview.scrollTop=0;pulse(preview);}
      else{focus();pulse(area);}
    });
    previewAction.setAttribute('aria-pressed','false');
    const update=()=>{
      save(current());
      count.textContent=fmt(area.value.length)+' зн. · '+fmt(area.value.split('\n').length)+' стр.';
      redrawFiles();
    };
    let fileSignature=null;
    function redrawFiles(){
      const shown=[...locals.values()].filter(x=>x.owner===ctx.id&&area.value.includes(x.id));
      const sig=shown.map(x=>x.id).join('.');
      if(sig===fileSignature)return;
      fileSignature=sig;notes.replaceChildren();notes.hidden=!shown.length;
      for(const f of shown){
        const remove=act('close','Убрать из этого черновика · '+f.name,()=>{
          const link=new RegExp('!?\\[(?:\\\\.|[^\\]])*\\]\\(atlas:(?:file|query)/'+f.id+'\\)','g');
          const from=current();
          area.value=from.value.replace(link,'');
          const at=from.value.slice(0,from.a).replace(link,'').length;area.setSelectionRange(at,at);
          if(!preview.hidden)renderPreview();else focus();
          update();
        });
        const hide=act('trash','Удалить временную копию · '+f.name,async()=>{
          hide.disabled=true;
          try{
            await discard(f.id,true);
            if(active()!==ticket)return;
            remove.click();notice('Временная копия удалена.');
          }finally{hide.disabled=false;}
        });
        const chip=make('writingChip',thumbnail(f.blob,f.name),text(f.name,'writingName'),text(size(f.offset),'writingBytes'),remove,hide);
        chip.title=f.name;notes.append(chip);
      }
    }
    function openPicker(task,files=[]){
      const before=current();
      save(before);
      const restore=()=>edit(before,save,setEditor);
      const insert=md=>{
        const a=before.value.slice(0,before.a),b=before.value.slice(before.b);
        const phrase=(a&&!/\s$/.test(a)?' ':'')+md+(b&&/^\s/.test(b)?'':' ');
        before.value=a+phrase+b;before.a=before.b=a.length+phrase.length;
        save(before);back();
      };
      picker(task?'query':'file',insert,restore,files);
    }
    const wrap=(left,right=left)=>{
      const {a,b}=current(),s=area.value;
      const outer=s.slice(Math.max(0,a-left.length),a)===left&&s.slice(b,b+right.length)===right;
      const inside=b-a>=left.length+right.length&&s.slice(a,b).startsWith(left)&&s.slice(a,b).endsWith(right);
      const start=outer?a-left.length:a,end=outer?b+right.length:b;
      let mid=s.slice(a,b);
      if(inside&&!outer)mid=mid.slice(left.length,-right.length);
      const mark=outer||inside?'':left,tail=outer||inside?'':right;
      area.setRangeText(mark+mid+tail,start,end,'end');
      area.setSelectionRange(start+mark.length,start+mark.length+mid.length);
      focus();update();
    };
    const bold=act('bold','Полужирный · Ctrl+B',()=>wrap('**'));
    const ital=act('italic','Курсив · Ctrl+I',()=>wrap('_'));
    const code=act('code','Код',()=>wrap(String.fromCharCode(96)));
    const formats=make('writingFormats',bold,ital,code);
    const add=act('plus','Добавить файл',()=>openPicker(false));
    const ready=act('check','Вернуться к полотну',close,'primary');
    const actions=make('writingActions',add);
    if(!ctx.changing)actions.append(act('document','Добавить задание',()=>openPicker(true)));
    actions.append(previewAction);
    footer.append(actions,formats,count,act('copy','Копировать',()=>copy(area.value)),ready);
    pad.append(label,preview,notes,footer);body.append(pad);
    area.addEventListener('input',update);
    area.addEventListener('keydown',e=>{
      if(!(e.ctrlKey||e.metaKey)||e.altKey||e.isComposing)return;
      const action=e.key==='Enter'?ready:e.code==='KeyB'?bold:e.code==='KeyI'?ital:null;
      if(action){e.preventDefault();action.click();}
    });
    drops(pad,files=>openPicker(false,files));
    update();focus();area.scrollTop=initial.scroll||0;
    requestAnimationFrame(()=>{if(active()===ticket)area.scrollTop=initial.scroll||0;});
  }
  return {picker,edit,link};
};

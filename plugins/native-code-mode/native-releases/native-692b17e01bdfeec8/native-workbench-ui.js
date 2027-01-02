// Private renderer. Never evaluates strings from a tool, document or imported scenario.
const nativeLabUI=(()=>{
  const timing=new WeakMap(),editHistory=new Map(),charts=new WeakMap(),destroy=new WeakMap();
  const labels={table:'Таблица',sql:'Запрос',gallery:'Изображения',pdf:'Документ',timeline:'Время вызовов',mesh:'Геометрия',
    source:'Происхождение',trace:'Источники',error:'Ошибка',diff:'Изменения',json:'Данные'};
  const own=(o,k)=>o!=null&&Object.hasOwn(o,k);
  function el(tag,cls,txt){const a=document.createElement(tag);if(cls)a.className=cls;if(txt!=null)a.textContent=String(txt);return a}
  const line=()=>el('div','lab-line'),space=()=>el('span','lab-space');
  const str=v=>v===undefined?'—':v===null?'null':typeof v==='object'?JSON.stringify(v):String(v);
  function button(label,fn,title=label){const b=el('button','lab-button',label);b.type='button';b.title=title;b.setAttribute('aria-label',title);b.onclick=fn;return b}
  // A restored card can receive a synthetic action while its window is inactive.
  // Selecting an input can also foreground the window in an embedded webview.
  function focusFrom(event,field,select=false){
    if(!event?.isTrusted||document.hidden||!document.hasFocus()||!field.isConnected)return false;
    field.focus({preventScroll:true});
    if(document.activeElement!==field||!document.hasFocus())return false;
    if(select)field.select();
    return true;
  }
  function arrow(step,fn,title){
    const b=button('',fn,title);
    b.classList.add('lab-arrow',step<0?'lab-prev':'lab-next');return b;
  }
  function pager(prev,next){
    const pair=el('span','lab-pager');pair.append(prev,next);return pair
  }
  const nfmt=n=>n.toLocaleString('ru-RU');
  const ms=m=>!Number.isFinite(m)?'—':(m>=1000?(m/1000).toFixed(2)+' с':Number(m.toFixed(2))+' мс');
  function cleanup(root){
    for(const item of root.querySelectorAll('.native-lab')){destroy.get(item)?.abort();destroy.delete(item)}
  }
  function jsonTree(value,title=''){
    const box=el('div','lab-tree');
    if(value==null||typeof value!=='object'){
      const k=el('span','lab-tree-label',title);
      box.append(k,el('code','lab-tree-'+typeof value,str(value)));return box;
    }
    const isArr=Array.isArray(value),count=isArr?value.length:Object.keys(value).length;
    const node=el('details'),head=el('summary','',title+(isArr?'[ '+nfmt(count)+' ]':'{ '+nfmt(count)+' }'));
    node.append(head);box.append(node);
    node.ontoggle=()=>{
      if(!node.open){node.replaceChildren(head);return}
      let at=0;const sub=el('div','lab-tree-child'),keys=!isArr?Object.keys(value):null;
      const more=button('Ещё',add);
      function add(){const end=Math.min(count,at+32);more.remove();
        while(at<end){const k=keys?keys[at]:at;sub.append(jsonTree(value[k],k+' · '));at++}
        if(at<count){more.textContent='Ещё '+Math.min(count-at,32);sub.append(more)}
      }
      add();node.replaceChildren(head,sub)
    };
    if(!title)node.open=true;
    return box;
  }
  function schedule(view,fn,abort){
    let seq=0,busy=false,pending;
    return async function request(start,options={}){
      if(abort.aborted)return;
      pending={start,options};if(busy)return;
      busy=true;
      const round=++seq;
      while(pending&&!abort.aborted){
        const page=pending;pending=null;
        try{
          const m=await callViewTool('native_view_archive',{workbench:true,key:view.key,offset:page.start,...page.options},
            'Не удалось открыть область','Срок ожидания истёк.',abort,21000);
          const data=m?.['native-execution/window'];
          if(!data||data.kind!==view.kind)throw Error('Откройте исходный результат повторно.');
          if(!pending&&!abort.aborted&&round===seq)fn(data.data);
        }catch(e){if(!pending&&!abort.aborted)fn(null,e.message)}
      }
      busy=false;
    };
  }
  function table(view,signal){
    const wrap=el('div','lab-table-wrap'),nav=line(),stage=el('div','lab-grid'),info=el('span','lab-count'),warn=el('span','lab-alert');
    const lbl=el('span','lab-sort'),width=12;
    // Pages replace the displayed rows only. Lazy panels belong to the initial query.
    const {plan,inputs}=view.data;
    let d=view.data,total=d.total??d.rows.length,at=d.start??0,sort,desc=false;
    const page=schedule(view,(next,error)=>{
      wrap.removeAttribute('aria-busy');
      if(error){warn.textContent=error;return}
      if(next.total!==total||d.ref&&d.ref.hash!==next.ref?.hash){warn.textContent='Версия изменилась.';return}
      d=next;at=d.start;paint()
    },signal);
    const local=()=>!view.key;
    const range=el('input','lab-slider');range.type='range';range.min='0';range.step='1';range.setAttribute('aria-label','Начальная строка таблицы');
    function move(target,force=false){
      const base=local()?d.start??0:0;
      const max=local()?base+d.rows.length:total;
      target=Math.max(base,Math.min(Math.max(base,max-width),target));
      if(!force&&target>=d.start&&target+width<=d.start+d.rows.length||local()){at=target;paint();return}
      wrap.setAttribute('aria-busy','true');warn.textContent='';
      page(target,{count:24,...(sort?{sort,desc}:{})});
    }
    range.oninput=()=>{info.textContent='Строка '+nfmt(+range.value+1)};
    range.onchange=()=>move(+range.value);
    const prev=arrow(-1,()=>move(at-width),'Предыдущие строки'),next=arrow(1,()=>move(at+width),'Следующие строки');
    nav.classList.add('lab-tools');stage.tabIndex=0;stage.setAttribute('role','region');stage.setAttribute('aria-label','Строки таблицы');
    const jump=el('input','lab-jump');
    jump.type='text';jump.inputMode='numeric';jump.autocomplete='off';jump.hidden=true;
    jump.setAttribute('aria-label','Перейти к строке');
    const beginJump=event=>{
      jump.value=String(at+1);jump.hidden=false;choose.hidden=true;
      focusFrom(event,jump,true);
    };
    const choose=button('',beginJump,'Перейти к строке');
    choose.classList.add('lab-counter');choose.append(info);
    choose.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();beginJump(e)}};
    const hide=()=>{jump.hidden=true;choose.hidden=false};
    jump.onblur=hide;
    jump.onkeydown=e=>{
      if(e.key==='Escape'){hide();focusFrom(e,choose);return}
      if(e.key!=='Enter')return;
      e.preventDefault();e.stopPropagation();
      const value=Number(jump.value.replace(/\s/g,''));
      if(!Number.isInteger(value)||value<Number(range.min)+1||value>(local()?(d.start??0)+d.rows.length:total)){
        warn.textContent='Укажите номер строки в доступном диапазоне.';return;
      }
      hide();warn.textContent='';move(value-1);focusFrom(e,choose);
    };
    function paint(){
      const base=d.start??0,skip=Math.max(0,at-base),rows=d.rows.slice(skip,skip+width);
      if(!Number.isFinite(total)||!Array.isArray(d.rows))return;
      info.textContent=(rows.length?nfmt(at+1)+'–'+nfmt(at+rows.length):'0')+' из '+nfmt(total);
      const limit=local()?base+d.rows.length:total;
      range.min=String(local()?base:0);range.max=String(Math.max(+range.min,limit-width));range.value=String(at);
      range.hidden=prev.hidden=next.hidden=+range.max===+range.min;
      choose.disabled=range.hidden;choose.title=range.hidden?'Строки таблицы':'Перейти к строке';
      range.setAttribute('aria-valuetext','Строки '+info.textContent);
      prev.disabled=at<=+range.min;next.disabled=at>=+range.max;
      const cols=d.columns?.map(x=>x?.name??x)??[...new Set(rows.flatMap(Object.keys))];
      const t=el('table'),head=el('tr'),body=el('tbody'),thead=el('thead');
      for(const col of cols){
        const h=el('th');h.scope='col';
        if(rows.length&&rows.some(r=>typeof r[col]==='number')&&rows.every(r=>r[col]==null||typeof r[col]==='number'))h.className='numeric';
        const b=button(String(col)+(sort===col?(desc?' ↓':' ↑'):''),()=>{
          desc=sort===col?!desc:false;sort=col;
          if(local()){
            const cm=new Intl.Collator('ru',{numeric:true});
            d={...d,rows:d.rows.slice().sort((a,b)=>((typeof a[col]==='number'&&typeof b[col]==='number')?a[col]-b[col]:cm.compare(str(a[col]),str(b[col])))*(desc?-1:1))};
          }
          move(0,true)
        },'Сортировать по полю «'+col+'»');
        if(sort===col)h.setAttribute('aria-sort',desc?'descending':'ascending');h.append(b);head.append(h);
      }
      for(const row of rows){
        const tr=el('tr');
        for(const col of cols){
          const v=row[col],cell=el('td',typeof v==='number'?'number':'');
          if(str(v).length>100){const detail=el('details');detail.append(el('summary','',str(v).slice(0,56)+'…'),el('span','',str(v)));cell.append(detail)}else cell.textContent=str(v);
          tr.append(cell)
        }
        body.append(tr)
      }
      lbl.textContent=local()&&total>d.rows.length?'Сортировка в окне':'';
      thead.append(head);t.append(thead,body);stage.replaceChildren(t);
      if(!rows.length)stage.append(el('div','lab-note','Таблица без строк'));
    }
    warn.setAttribute('role','status');
    nav.append(choose,jump,range,pager(prev,next));wrap.append(nav,stage,lbl,warn);paint();
    if(plan)appendDetails('План DuckDB',()=>outputPanel(plan,'План','text',false,'detail'),wrap);
    if(inputs?.length)appendDetails('Источники',()=>sources(inputs),wrap);
    return wrap;
  }
  function timeline(data){
    const wrap=el('div','lab-clock'),hint=el('div','lab-selected');
    let list=Array.isArray(data)?data:data.trace||[];
    list=list.filter(r=>Number.isFinite(r.start)&&Number.isFinite(r.ms));
    const end=Math.max(1,...list.map(r=>r.start+r.ms));let limit=18;
    const more=button('Ещё вызовы',()=>{limit+=18;paint()});
    function paint(){
      const rows=el('div','lab-tracks');wrap.replaceChildren(rows);
      for(const [i,r]of list.slice(0,limit).entries()){
        const bad=r.status==='failed'||r.ok===false;
        const title=r.title||r.id||r.name||r.tool||'Операция '+(i+1);
        const row=button('',()=>{
          for(const n of rows.children)n.removeAttribute('aria-current');
          row.setAttribute('aria-current','true');
          const overlap=list.filter(q=>q!==r&&r.start<q.start+q.ms&&q.start<r.start+r.ms).length;
          const detail=[title,ms(r.start)+' → '+ms(r.start+r.ms),bad?'Ошибка':r.status==='skipped'?'Пропущен':r.reused?'Повторно использовано':null,
              r.deps?.length?'Входы — '+r.deps.join(', '):null,r.blocked?.length?'Причина — '+r.blocked.join(', '):null,
              r.attempt?'Попытка '+r.attempt:null,overlap?'Перекрытий '+overlap:null,r.reason].filter(Boolean);
          hint.textContent=detail.join(' · ');
        },title);
        row.className='lab-track';row.dataset.phase=bad?'error':r.reused?'reused':r.type||'tool';
        const track=el('span','lab-axis'),bar=el('span','lab-bar');
        bar.style.insetInlineStart=(100*r.start/end)+'%';bar.style.width=(100*r.ms/end)+'%';
        track.append(bar);row.append(el('span','lab-label',title),track,el('span','lab-t',ms(r.ms)));
        rows.append(row);
      }
      if(list.length>limit)wrap.append(more);
      wrap.append(hint);
      if(list.length)rows.firstElementChild.click();
    }
    paint();return wrap
  }
  function attachChart(list,entries,more){
    let state=charts.get(list);
    if(!state){state={data:new Map()};charts.set(list,state)}
    if(!more)state.data.clear();
    for(const x of entries){
      if(!Number.isSafeInteger(x.startedAfterMs)||!Number.isSafeInteger(x.durationMs))continue;
      const k=x.invocation??[x.tool,x.startedAfterMs,x.durationMs].join('@');
      state.data.set(k,{id:String(k),title:x.title||x.operation||x.tool,start:x.startedAfterMs,ms:x.durationMs,ok:(x.outcome??x.status)!=='failed'});
    }
    const rows=[...state.data.values()].sort((a,b)=>a.start-b.start);
    if(rows.length<2){state.node?.remove();state.node=null;return}
    if(!state.node){
      const cont=el('div','native-lab lab-linked');
      state.node=appendDetails('Ход выполнения',()=>timeline([...state.data.values()].sort((a,b)=>a.start-b.start)),cont);
      list.before(cont);state.box=cont;
    }else if(state.node.open){
      const sig=JSON.stringify(rows);
      if(sig!==state.sig){state.node.querySelector('.lab-clock')?.replaceWith(timeline(rows));state.sig=sig}
    }
  }
  function openSource(path,status){
    if(!path||!openImageFile(button('Открыть',()=>{}),path,reason=>{status.textContent=reason||'Открытие недоступно.'})){
      status.textContent=path||'Источник не указан.';
    }
  }
  const mimeOk=x=>typeof x==='string'&&/^data:image\/(?:png|jpeg|webp|gif);base64,[A-Za-z0-9+/=]+$/.test(x);
  function media(view,signal){
    const frame=el('div','lab-media'),area=el('div','lab-picture'),nav=line(),warn=el('span','lab-alert'),label=el('span','lab-count');
    const pdf=view.kind==='pdf',items=view.data.images||[];
    let d=view.data,i=pdf?d.page-1:0,full=false;
    const image=el('img');
    const page=schedule(view,(next,error)=>{
      if(error){warn.textContent=error;return}
      if(next.hash!==d.hash){warn.textContent='Версия файла изменилась.';return}
      i=next.page-1;d=next;paint();
    },signal);
    function move(n){if(pdf)page(n);else{i=n;paint()}}
    const prev=arrow(-1,()=>move(i-1),'Назад'),next=arrow(1,()=>move(i+1),'Вперёд');
    const status=el('span','lab-note'),open=button('Оригинал',()=>openSource((pdf?d:items[i])?.path,status),'Открыть файл в приложении');
    nav.classList.add('lab-tools','lab-media-tools');nav.append(label,open,pager(prev,next));
    area.tabIndex=0;area.setAttribute('role','button');area.setAttribute('aria-label','Увеличить или уменьшить изображение');
    let x=.5,y=.5;
    function origin(left,top){
      x=Math.max(0,Math.min(1,left));y=Math.max(0,Math.min(1,top));
      area.style.setProperty('--focus-x',(x*100)+'%');area.style.setProperty('--focus-y',(y*100)+'%');
    }
    function adjust(){
      if(!full||!area.isConnected||!image.naturalWidth)return;
      // If fitting the page already fills the width, switching max-height alone
      // does not zoom. Magnify the paper and its annotations together.
      const preview=Math.min(image.naturalWidth,300*image.naturalWidth/image.naturalHeight);
      const zoom=area.clientWidth<=1.1*preview;
      area.classList.toggle('lab-magnified',zoom);
      area.title=zoom?'Перемещайте указатель или используйте Shift и стрелки. Esc возвращает общий вид.':'Вернуть общий вид';
    }
    image.onload=adjust;
    area.setAttribute('aria-pressed','false');area.title='Увеличить';
    area.onclick=e=>{
      full=!full;area.classList.toggle('lab-full',full);area.setAttribute('aria-pressed',String(full));
      if(!full){area.classList.remove('lab-magnified');area.title='Увеличить';return}
      const r=area.getBoundingClientRect();
      origin(e.detail?(e.clientX-r.left)/r.width:.5,e.detail?(e.clientY-r.top)/r.height:.5);adjust()
    };
    area.onpointermove=e=>{
      if(!area.classList.contains('lab-magnified'))return;
      const r=area.getBoundingClientRect();origin((e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height)
    };
    area.onkeydown=e=>{
      if(['Enter',' '].includes(e.key)||e.key==='Escape'&&full){e.preventDefault();area.click();return}
      if(full&&e.shiftKey&&e.key.startsWith('Arrow')){
        e.preventDefault();
        origin(x+(e.key==='ArrowRight'?.2:e.key==='ArrowLeft'?-.2:0),y+(e.key==='ArrowDown'?.2:e.key==='ArrowUp'?-.2:0));return
      }
      if(e.key==='ArrowRight'&&!next.hidden&&!next.disabled){e.preventDefault();next.click()}
      else if(e.key==='ArrowLeft'&&!prev.hidden&&!prev.disabled){e.preventDefault();prev.click()}
    };
    function paint(){
      const it=pdf?d:items[i];if(!mimeOk(it?.uri))throw Error('Неизвестный тип изображения.');
      const count=pdf?it.pages:items.length;
      label.textContent=(pdf?'Страница ':it.name+' · ')+(i+1)+' из '+count+(pdf&&it.hits?' · найдено '+it.hits:'');
      prev.disabled=i<=0;next.disabled=i+1>=count;
      prev.hidden=next.hidden=count<2||(pdf&&!view.key);open.hidden=!it.path;
      image.src=it.uri;image.alt=label.textContent;
      const paper=el('div','lab-paper');paper.append(image);
      for(const box of it.boxes??[]){
        const mark=el('span','lab-mark');const [x,y,r,b]=box;
        Object.assign(mark.style,{left:x*100+'%',top:y*100+'%',width:(r-x)*100+'%',height:(b-y)*100+'%'});paper.append(mark)
      }
      area.replaceChildren(paper);if(full){origin(.5,.5);adjust()}
    }
    paint();frame.append(nav,area,warn,status);return frame
  }
  function mesh(v){
    const holder=el('div','lab-mesh'),bar=line(),canvas=el('canvas');
    canvas.width=960;canvas.height=520;canvas.tabIndex=0;
    canvas.setAttribute('aria-label','Вращение модели перетаскиванием или стрелками');
    const ctx=canvas.getContext('2d'),pts=v.vertices,faces=v.faces;
    if(!ctx||!pts?.length||!faces?.length||pts.length>2000||faces.length>1400)throw Error('Сетка недоступна.');
    const center=[0,1,2].map(k=>(Math.max(...pts.map(x=>x[k]))+Math.min(...pts.map(x=>x[k])))/2);
    const model=pts.map(p=>p.map((x,i)=>x-center[i])),rad=Math.max(...model.map(p=>Math.hypot(...p)),1e-8);
    let x=-.36,y=.64,zoom=1,dragging=null,frame;
    function paint(){
      frame=undefined;
      const a=Math.cos(x),b=Math.sin(x),c=Math.cos(y),s=Math.sin(y);
      const nodes=model.map(([i,j,k])=>{const m=(k*c-i*s),z=m*a+j*b,scale=(220*zoom/rad)/(1-z/(5*rad));
        return [480+(i*c+k*s)*scale,260-(j*a-m*b)*scale,z]});
      ctx.clearRect(0,0,960,520);ctx.lineWidth=1.5;
      for(const f of faces.map(face=>face.map(t=>nodes[t])).sort((p,q)=>p.reduce((z,m)=>z+m[2],0)/p.length-q.reduce((z,m)=>z+m[2],0)/q.length)){
        const [a,b,c]=f;
        ctx.beginPath();ctx.moveTo(...a.slice(0,2));
        for(const v of f.slice(1))ctx.lineTo(...v.slice(0,2));ctx.closePath();
        const light=Math.min(1,Math.abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/Math.max(1,Math.hypot(b[0]-a[0],b[1]-a[1])*Math.hypot(c[0]-a[0],c[1]-a[1])));
        ctx.fillStyle='hsla(220,40%,'+(43+light*23+(a[2]/rad)*13)+'%,.92)';ctx.fill();
        ctx.strokeStyle='rgba(15,28,59,.78)';ctx.stroke()
      }
    }
    const queue=()=>{if(!frame)frame=requestAnimationFrame(paint)};
    canvas.onpointerdown=e=>{dragging=[e.clientX,e.clientY];canvas.setPointerCapture?.(e.pointerId)};
    canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=()=>{dragging=null};
    canvas.onpointermove=e=>{if(!dragging)return;y+=(e.clientX-dragging[0])*.013;x+=(e.clientY-dragging[1])*.013;dragging=[e.clientX,e.clientY];queue()};
    canvas.onkeydown=e=>{if(!e.key.startsWith('Arrow'))return;e.preventDefault();
      y+=e.key==='ArrowRight'?.15:e.key==='ArrowLeft'?-.15:0;
      x+=e.key==='ArrowDown'?.15:e.key==='ArrowUp'?-.15:0;queue()};
    bar.classList.add('lab-tools');bar.append(el('span','lab-count',nfmt(faces.length)+(v.sampled?' из '+nfmt(v.total):'')+' граней'),space(),
      button('−',()=>{zoom=Math.max(.1,zoom*.8);queue()},'Отдалить'),
      button('+',()=>{zoom=Math.min(10,zoom*1.25);queue()},'Приблизить'),
      button('Сбросить',()=>{x=-.36;y=.64;zoom=1;queue()}));
    holder.append(bar,canvas);paint();return holder;
  }
  // Preserve source line numbers: use the same lexer as the code block,
  // but never feed a diagnostic snippet through a pretty-printer.
  function syntaxRows(text,language){
    if(!text||text.length>24000)return [];
    try{
      const code=literalPanel(text,'Код',language).querySelector('code');
      if(!code?.className||text!==code.textContent)return [];
      return revisionRows(code)
    }catch{return []}
  }
  function appendLine(block,txt,row){
    if(row&&row.textContent.replace(/(?:\r\n?|\n)$/,'')===txt){
      let tail=row.lastChild;
      while(tail?.lastChild)tail=tail.lastChild;
      if(tail?.nodeType===Node.TEXT_NODE)tail.data=tail.data.replace(/(?:\r\n?|\n)$/,'');
      if(row.textContent===txt){block.append(...row.childNodes);return}
    }
    block.append(txt)
  }
  // A diagnostic or a diff addresses physical rows. Borrow only the leading
  // column of the first visual line. Keep the actual text and lexer spans.
  function reviewColumns(source,language){
    const widths=[];
    if(typeof source!=='string'||source.length>24000||!/(?:^|[\r\n])[ \t]/.test(source))return widths;
    const {rows,text}=layoutSource(source,language,24000);
    if(rows){
      const visual=text.split(/\r\n?|\n/);
      for(let i=0;i<rows.length;i++){
        if(visual[i]!=null)widths[rows[i]-1]??=visual[i].match(/^ */)[0].length;
      }
    }
    return widths
  }
  function appendReviewLine(block,txt,row,columns){
    if(typeof txt!=='string'){appendLine(block,txt,row);return}
    const prefix=txt.match(/^[ \t]*/)[0];
    // The line number and +/- sign must not count toward tab stops.
    const width=columns??(prefix.includes('\t')?prefix.replaceAll('\t','    ').length:prefix.length);
    if((width===prefix.length&&!prefix.includes('\t'))||width>180||prefix.length>180||prefix===txt){
      appendLine(block,txt,row);return
    }
    const fragment=document.createDocumentFragment();
    appendLine(fragment,txt,row);
    const indent=el('span','lab-indent');
    indent.style.width=width+'ch';
    if(prefix){
      const walker=document.createTreeWalker(fragment,NodeFilter.SHOW_TEXT);
      let node,left=prefix.length;
      while((node=walker.nextNode())&&node.length<left)left-=node.length;
      if(!node){block.append(fragment);return}
      const range=document.createRange();
      range.setStart(fragment,0);range.setEnd(node,left);
      indent.append(range.extractContents());
    }
    block.append(indent,fragment)
  }
  function changes(v,language){
    const container=el('div','lab-changes'),lines=[];
    if(v?.before!=null&&v?.after!=null&&!v?.changed){
      const a=v.before,b=v.after;
      if(typeof a==='string'&&typeof b==='string'){
        const left=a.split(/\r\n?|\n/),right=b.split(/\r\n?|\n/);
        let idx=0,end=0;
        while(idx<left.length&&left[idx]===right[idx])idx++;
        while(end<Math.min(left.length,right.length)-idx&&left.at(-1-end)===right.at(-1-end))end++;
        const stage=(text,bits,kind)=>{
          const syntax=syntaxRows(text,language),columns=reviewColumns(text,language);
          const opposite=bits===left?right:left;
          for(let n=idx;n<bits.length-end;n++){
            const spacesOnly=opposite[n]!==bits[n]&&opposite[n]?.trimStart()===bits[n].trimStart();
            lines.push([kind,bits[n],syntax[n],spacesOnly?undefined:columns[n]])
          }
        };
        stage(a,left,'remove');stage(b,right,'add');
      }else{
        for(const k of new Set([...Object.keys(a),...Object.keys(b)])){
          if(str(a[k])!==str(b[k]))lines.push(['remove',k+' · '+str(a[k])],['add',k+' · '+str(b[k])]);
        }
      }
    }
    for(const x of v.removed??[])lines.push(['remove',x.text??str(x)]);
    for(const x of v.added??[])lines.push(['add',x.text??str(x)]);
    for(const d of v.changed??[]){
      if(d.fields)for(const [k,b]of Object.entries(d.fields)){
        const src=str(d.key)+' · '+k+' · ';lines.push(['remove',src+str(b.before)],['add',src+str(b.after)]);
      }else lines.push(['remove',str(d.before?.text??d.before)],['add',str(d.after?.text??d.after)]);
    }
    if(!lines.length)container.append(el('span','lab-note',v?.ok===false?'Требуется проверить расхождения.':'Нет изменений.'));
    let pos=0;
    const more=button('Ещё строки',add);
    function add(){more.remove();const end=Math.min(lines.length,pos+60);
      while(pos<end){
        const [kind,txt,row,width]=lines[pos++],block=el('code','lab-'+kind,kind==='add'?'+ ':'− ');
        appendReviewLine(block,txt,row,width);
        container.append(block)
      }
      if(pos<lines.length)container.append(more)
    }
    add();if(v.issues?.length)container.append(jsonTree(v.issues,'Проверить '));return container;
  }
  function focusCard(item,loc,signal){
    if(item.kind==='pdf'){
      if(item.data.page!==loc.page)throw Error('Неверная страница PDF.');
      return media({kind:'pdf',data:item.data},signal)
    }
    if(item.kind!=='sheet'||item.cell!==loc.cell||item.sheet!==loc.sheet)throw Error('Неверная ячейка.');
    const block=el('div','lab-grid lab-sheet'),table=el('table');
    table.setAttribute('aria-label',item.sheet+' · '+item.cell);
    for(const cells of item.cells){
      const row=el('tr');
      for(const c of cells){
        const t=el('td',c.id===item.cell?'lab-current':'');
        t.append(el('small','lab-note',c.id),el('div','',c.value===null?'':str(c.value)));row.append(t)
      }table.append(row)
    }
    block.append(table);return block
  }
  function sources(data,locations,signal){
    const w=el('div','lab-sources');
    const items=Array.isArray(data)?data:(data.matches??data.records??data.sources??data.affected??[data]);
    let pos=0;
    const more=button('Показать ещё',add);
    function add(){
      more.remove();const stop=Math.min(items.length,pos+10);
      while(pos<stop){const entry=items[pos++];if(!entry||typeof entry!=='object'){w.append(jsonTree(entry));continue}
        const row=el('div','lab-reference'),loc=entry.loc??{},status=el('small'),path=entry.path??data.path;
        const addr=[path?.split?.(/[\\/]/).at(-1)??entry.ref?.name??entry.title??entry.source,loc.sheet,loc.cell,
          !loc.sheet&&loc.page?'стр. '+loc.page:null,entry.ref?.version?'v'+entry.ref.version:null].filter(Boolean).join(' · ');
        const idx=pos-1;
        if(addr&&locations?.indices?.includes(idx)){
          const holder=el('div','lab-focus'),link=button(addr,async()=>{
            if(holder.hasChildNodes()){holder.hidden=!holder.hidden;link.setAttribute('aria-expanded',String(!holder.hidden));return}
            link.disabled=true;status.textContent='Открываю оригинал…';
            try{
              const response=await callViewTool('native_view_archive',{workbench:true,key:locations.key,offset:idx},
                'Оригинал не найден.','Истекло время чтения.',signal,22000);
              if(signal?.aborted||!row.isConnected)return;
              const result=response?.['native-execution/window'];
              if(result?.kind!=='source'||result.data?.hash!==(entry.hash??data.hash))throw Error('Исходник изменился.');
              holder.append(focusCard(result.data.location,loc,signal));status.textContent='';
              link.setAttribute('aria-expanded','true');
            }catch(e){if(!signal?.aborted)status.textContent=e.message}
            finally{link.disabled=false}
          },'Открыть фрагмент оригинала · '+addr);
          link.classList.add('lab-open-location');link.setAttribute('aria-expanded','false');
          row.append(link);queueMicrotask(()=>row.append(holder));
        }else if(addr)row.append(el('strong','',addr));
        if(path&&typeof path==='string'&&/^(?:[A-Za-z]:[\\/]|\/[^/])/.test(path)&&/\.(?:pdf|xlsx?|xlsm|docx?|pptx|png|jpe?g|csv|txt)$/i.test(path)){
          const open=button('↗',()=>openSource(path,status),'Открыть исходный файл');open.title=entry.url||path;row.append(open);
        }
        if(entry.text)row.append(el('div','',entry.text));
        if(entry.record?.cells){
          const cells=el('div','lab-cells');for(const [i,c]of entry.record.cells.entries()){
            const val=el('span',c===loc.cell?'lab-target':'',c+' · '+str(entry.record.formulas?.[c]??entry.record.values[i]));cells.append(val)
          }row.append(cells)
        }
        if(entry.tags)row.append(el('code','',entry.tags.join(', ')));
        if(entry.formula)row.append(el('code','',entry.formula));
        if(!entry.text&&!entry.record&&!entry.tags&&!entry.formula)row.append(jsonTree(entry,'Поля '));
        row.append(status);w.append(row);
      }
      if(pos<items.length)w.append(more)
    }
    add();if(!items.length)w.append(el('span','lab-note','Совпадений нет.'));
    if(data?.issues?.length)w.append(jsonTree(data.issues,'Проверить '));
    return w
  }
  function fault(value){
    const c=el('div','lab-error'),source=String(value.code??''),code=source.split(/\r\n?|\n/);
    const n=Number(value.line),known=Number.isInteger(n)&&n>0&&n<=code.length;
    const message=String(value.message??'').trim()||String(value.error??'').trim();
    c.append(el('div','lab-alert',message||'Нет описания ошибки.'));
    if(!source)return c;
    // At most seven lines. Keep highlighting across multi-line constructs.
    const syntax=syntaxRows(source,value.language),columns=reviewColumns(source,value.language);
    const lo=known?Math.max(0,n-4):0,hi=Math.min(code.length,known?n+3:7);
    if(!known)c.append(el('span','lab-note','Строка ошибки не указана или вне фрагмента.'));
    for(let i=lo;i<hi;i++){
      const row=el('code',known&&i===n-1?'lab-remove':'');
      row.append(el('span','lab-line-number',String(i+1).padStart(String(hi).length,' ')+'  '));
      appendReviewLine(row,code[i],syntax[i],columns[i]);c.append(row)
    }
    return c
  }
  function render(v){
    const w=el('figure','native-lab lab-result'),ctrl=new AbortController(),d=v.data;
    destroy.set(w,ctrl);w.dataset.kind=v.kind;
    try{
      if((v.kind==='table'||v.kind==='sql')&&d.rows)w.append(table(v,ctrl.signal));
      else if(v.kind==='timeline')w.append(timeline(d));
      else if(v.kind==='diff')w.append(changes(d,d?.language));
      else if(v.kind==='trace'||v.kind==='source')w.append(sources(d,v.locations,ctrl.signal));
      else if(v.kind==='mesh')w.append(mesh(d));
      else if(v.kind==='gallery'||v.kind==='pdf')w.append(media(v,ctrl.signal));
      else if(v.kind==='error')w.append(fault(d));
      else w.append(jsonTree(d));
      if(v.windowed)w.append(el('div','lab-note','Показана часть результата'+(v.original?' · '+v.original.name:'')+'.'));
    }catch{w.replaceChildren(el('div','lab-alert','Структура не соответствует виду. Доступны исходные данные.'),jsonTree(d))}
    // Keep the host's caption, typography and content rhythm. The toolbar reflows
    // with the caption without covering text or detaching the paging controls.
    const label=v.kind==='error'?'Ошибка':v.kind==='sql'?'Вывод · таблица':('Вывод · '+(labels[v.kind]||'Данные').toLowerCase());
    const caption=el('figcaption','lab-caption'),heading=el('span','',label);
    caption.append(heading);
    const tools=w.querySelector(':scope > :is(.lab-table-wrap,.lab-media,.lab-mesh) > .lab-tools');
    if(tools)caption.append(tools);
    if(v.kind==='error')w.setAttribute('data-failed','');
    w.prepend(caption);
    return w
  }
  function metrics(result,record,when){
    const b=el('div','native-lab lab-metrics'),s=result._meta?.['native-execution/session-timing']??{};
    b.setAttribute('role','list');b.setAttribute('aria-label','Время и расход');
    const usage=record?.view?.data?.model??result.structuredContent?.model;
    const values=[
      ['Ядро',s.kernel==='new'?'новое':s.kernel==='warm'?'прогретое':null],['Запуск',s.spawn_ms],
      ['Допуск',s.admission_ms],['Очередь',s.queued_ms],['После отправки',s.after_dispatch_ms],['Обработка',record?.compute_ms],
      ['Сериализация',record?.serialize_ms],['Подготовка вида',record?.prepare_view_ms],['Доставка',record?.transfer_ms],
      ['Сборка карточки',when?.dom],['До кадра',when?.paint],['Текст ответа',record?.model_bytes!=null?nfmt(record.model_bytes)+' Б':null],
      ['Вызовы инструментов',(record?.view?.data?.tools??record?.view?.data?.tool_calls)?.toString?.()],['Вызовы модели',usage?.model_calls?.toString()],
      ['Токены на входе',usage?.input_tokens?.toString()],['Токены на выходе',usage?.output_tokens?.toString()],
      ['Из кэша',usage?.cached_tokens?.toString()],['Стоимость',usage?.cost!=null?usage.cost+' '+(usage.currency??''):null]];
    for(const [k,v]of values)if(v!=null){
      const row=line();row.append(el('span','',k),space(),el('code','',typeof v==='number'?ms(v):v));b.append(row)
    }
    if(!usage)b.append(el('span','lab-note','Данные об оплате и токенах модели не переданы.'));
    if(usage?.source==='caller')b.append(el('span','lab-note','Расход передан вызывающей стороной.'));
    const d=record?.view?.data;
    if(record?.op==='profile'){
      for(const [k,v] of [['Повторных запросов',d?.repetitions],['Коротких ожиданий',d?.short_pending_waits],
        ['Запросы MCP',d?.request_bytes],['Ответы MCP',d?.response_bytes]]){
        if(v!=null){const row=line();row.append(el('span','',k),space(),el('code','',nfmt(v)+(k.endsWith('MCP')?' Б':'')));b.append(row)}
      }
    }
    if(record?.notice)b.append(el('span','lab-alert',record.notice));
    for(const n of b.children)n.setAttribute('role','listitem');
    return b;
  }
  function patch(a,b){
    const left=a.split(/\r?\n/),right=b.split(/\r?\n/);let start=0,end=0;
    if(left.length===right.length&&left.every((v,i)=>v===right[i]))return null;
    while(start<left.length&&left[start]===right[start])start++;
    while(end<Math.min(left.length,right.length)-start&&left.at(-1-end)===right.at(-1-end))end++;
    return {start:start+1,end:left.length-end,text:right.length-end===start?null:right.slice(start,right.length-end).join('\n')};
  }
  function editor(rev,input,ctx){
    const body=el('div','native-lab lab-editor'),menu=line(),source=el('textarea'),params=el('textarea'),command=el('textarea'),preview=el('div','lab-preview'),note=el('span','lab-note');
    const select=el('select'),target=el('input'),ref=el('details','lab-version');
    const revTitle=typeof rev.version==='number'?'Версия '+rev.version:'Ссылка на код';
    ref.append(el('summary','',revTitle),el('code','',rev.ref));
    for(const [value,label]of Object.entries({apply:'Изменить',fork:'Ветка',rerun:'Повторить',history:'История',rollback:'Вернуть'})){
      const opt=el('option','',label);opt.value=value;select.append(opt)
    }
    select.setAttribute('aria-label','Операция с версией');
    target.placeholder='Ссылка на версию';target.setAttribute('aria-label',target.placeholder);
    source.value=rev.code;source.spellcheck=false;source.setAttribute('aria-label','Исходный код');
    const paramLabel=el('details','lab-options');paramLabel.append(el('summary','','Параметры · JSON'),params);params.value='{}';params.rows=2;params.spellcheck=false;params.setAttribute('aria-label','Новые параметры JSON');
    source.rows=Math.min(18,Math.max(4,rev.code.split('\n').length+1));
    command.readOnly=true;command.rows=3;command.setAttribute('aria-label','Параметры вызова Native');
    const request=el('details','lab-request');
    request.append(el('summary','','Команда Native · JSON'),command);
    note.setAttribute('role','status');note.setAttribute('aria-live','polite');
    const clear=()=>{
      preview.replaceChildren();command.hidden=request.hidden=true;command.value='';request.open=false;
      note.textContent='';note.classList.remove('lab-alert')
    };
    const trim=()=>{target.hidden=select.value!=='rollback';source.hidden=!['apply','fork'].includes(select.value);
      paramLabel.hidden=params.hidden=select.value==='history';clear()};
    const make=()=>{
      try{
        const action=select.value,edit={action,ref:rev.ref};
        if(!source.hidden){
          const change=patch(rev.code,source.value);
          if(change)edit.changes=[change];
          else if(action==='apply')throw Error('Сначала измените исходник.');
          preview.replaceChildren(changes({before:rev.code,after:source.value},rev.language||input?.language||'javascript'))
        }
        if(action==='rollback'){if(!target.value.trim())throw Error('Укажите ссылку на прежнюю версию.');edit.to=target.value.trim()}
        const options=JSON.parse(params.hidden?'{}':params.value||'{}');
        if(!options||Array.isArray(options)||typeof options!=='object')throw Error('Ожидается объект параметров.');
        const payload={edit};
        if(Object.keys(options).length)payload.inputs=options;
        command.value=JSON.stringify(payload,null,4);request.hidden=command.hidden=false;
        note.classList.remove('lab-alert');
        command.rows=Math.min(8,Math.max(3,Math.ceil(command.value.length/Math.max(20,body.clientWidth/8))));
        note.textContent='Готово к копированию. Код не запускался.';
      }catch(err){clear();note.classList.add('lab-alert');note.textContent=err.message}
    };
    const copy=button('Скопировать',async event=>{
      make();if(!command.value)return;
      try{await navigator.clipboard.writeText(command.value);note.textContent='Скопировано.'}
      catch{
        request.open=true;
        note.textContent=focusFrom(event,command,true)
          ?'Команда выделена. Скопируйте её через Ctrl+C.'
          :'Выделите команду и скопируйте её через Ctrl+C.';
      }
    });
    menu.classList.add('lab-edit-tools');ref.title=rev.ref;
    const pair=el('span','lab-actions');pair.append(button('Проверить',make),copy);
    menu.append(select,ref,space(),pair);
    select.onchange=trim;source.oninput=params.oninput=target.oninput=clear;
    trim();body.append(menu,target,source,paramLabel,preview,request,note);
    const choices=[...editHistory.entries()].filter(([k,v])=>k!==rev.ref&&v.branch===ctx.branch);
    if(choices.length){
      const menu=line(),history=el('select');history.setAttribute('aria-label','Другая версия');
      for(const [k,v]of choices){const opt=el('option','',k+' · v'+v.version);opt.value=k;history.append(opt)}
      menu.append(history,button('Сравнить',()=>{
        const old=editHistory.get(history.value);if(!old)return;clear();
        target.value=history.value;
        preview.replaceChildren(el('strong','','Исходник'),changes({before:old.code,after:rev.code},rev.language||input?.language||'javascript'),
          el('strong','','Имена параметров'),changes({before:old.args,after:ctx.args}),
          el('strong','','Результат'),changes({before:old.output,after:ctx.output}))
      }));body.append(menu)
    }
    return body;
  }
  function attach(result,input,panel,extras,revision,started){
    const meta=result._meta??{},record=meta['native-execution/workbench'],v=record?.view;
    if(v?.kind&&own(labels,v.kind)){
      if(record.op==='view'&&!result.isError){
        const title=el('div','lab-head',v.title||labels[v.kind]);
        title.hidden=v.title&&[input?.title,meta['native-execution/title']].includes(v.title);
        const view=render(v);
        const prior=[...panel.childNodes];
        panel.replaceChildren(title,view);
        if(prior.length){
          const receipt=el('div');receipt.append(...prior);
          appendDetails('Вызов и квитанция',receipt,extras);
        }
      }else if((['query','table.write','table.page'].includes(record.op)&&v.data?.rows||
                v.kind==='trace'&&v.locations&&['index.source','index.search'].includes(record.op))&&!result.isError){
        const code=[...panel.children].find(n=>codeFoldSources.has(n)),saved=el('div');
        const shown=!!code;
        const view=render(v);
        for(const n of [...panel.childNodes])if(n!==code||!shown)saved.append(n);
        panel.append(view);
        if(saved.childNodes.length)appendDetails('Данные ответа',saved,extras);
      }else appendDetails(labels[v.kind]||'Данные',()=>render(v),panel);
    }
    if(revision?.action==='save'&&!revision.code&&!input?.source_clipped&&typeof input?.code==='string'&&
      input.code.split(/\r?\n/).length>=revision.lines)revision={...revision,code:input.code};
    if(revision?.ref&&typeof revision.code==='string'&&!revision.readOnly&&revision.code.length<=131072){
      const ctx={ref:revision.ref,version:revision.version,branch:revision.branch||revision.parent||revision.ref,code:revision.code,
        args:JSON.stringify(revision.input_keys||Object.keys(input?.inputs||{})),
        output:String(result.structuredContent?.stdout?.text??result.content?.find(c=>c.type==='text')?.text??'').slice(0,65536)};
      if(editHistory.size>=8&&!editHistory.has(revision.ref))editHistory.delete(editHistory.keys().next().value);
      editHistory.set(revision.ref,ctx);
      appendDetails('Версии и правка',()=>editor(revision,input,ctx),extras);
    }
    if(result.isError||meta['native-execution/is-error']){
      const err=result.structuredContent?.stderr?.text||result.content?.find(a=>a.type==='text')?.text||'';
      const pos=[...err.matchAll(/(?:line\s+|:\s*|строка\s+)(\d+)(?:[\s,:]|$)/gi)].at(-1);
      const code=input?.code||revision?.code;
      if(pos&&code&&+pos[1]<=code.split('\n').length)appendDetails('Место ошибки',()=>fault({line:+pos[1],message:err.trim().split('\n').at(-1),code}),extras)
    }
    if(!record&&!meta['native-execution/session-timing'])return;
    const measured={dom:performance.now()-started};timing.set(panel,measured);
    if(!document.hidden)requestAnimationFrame(()=>{if(panel.isConnected&&measured===timing.get(panel))measured.paint=performance.now()-started});
    appendDetails('Время и расход',()=>metrics(result,record,measured),extras);
  }
  return {attach,attachChart,render,cleanup,patch,clear(){editHistory.clear()}};
})();

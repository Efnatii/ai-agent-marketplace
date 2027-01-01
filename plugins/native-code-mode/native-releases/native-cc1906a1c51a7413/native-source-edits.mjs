// The caller identifies an immutable revision, never an implicitly "last" cell.
// All offsets below refer to rows of the same original, before any replacement.
import {randomBytes,createHmac} from 'node:crypto';
import {layoutSource} from './native-raw-view.mjs';

import {sourceNamePattern as valid,sourceLine as line,sourceActions as actions,validValueName,extraLanguages} from './native-inline-routing.mjs';
export const revisionKey = 'native-execution/revision';
// The per-version random key is private to the stored record. A widget can
// reopen that exact range on another connection with the same verified owner.
// Never return the random key or the session scope to MCP clients.
export const rangeTicket = Symbol('Native source range');
function ticket(v,start=1,end=v.lines) {
  return createHmac('sha256',Buffer.from(v.viewSecret,'hex'))
    .update(JSON.stringify([v.ref,start,end])).digest('hex').slice(0,48);
}
const route = ['language','source_type','interpreter','cwd','project','mode','session_id'];
const options = ['timeout_ms','title','args','yield_after_ms','output_format','result_language','inputs','load_values','load_versions','load_parts','save_as','if_version'];
const owns = (o,k) => Object.hasOwn(o,k);
const obj = o => !!o && typeof o === 'object' && !Array.isArray(o);
const wellFormed = text => typeof text === 'string' && text.isWellFormed() && !text.includes('\0');
const fail = message => {throw Object.assign(new Error(message+' Код не выполнялся.'), {name:'NativeSourceError'});};
const check = (o,keys) => {
  if (!obj(o)) fail('Для версии исходника нужен объект.');
  const unknown=Object.keys(o).filter(k=>!keys.includes(k));
  if(!unknown.length)return;
  if(owns(o,'edit')&&unknown.includes('code'))
    fail('Для изменения передайте только edit с ref и changes, без повторной отправки code. Для других входов используйте edit.action="rerun".');
  if(owns(o,'edit')&&unknown.some(k=>['cwd','project','source_type','interpreter'].includes(k)))
    fail('Ячейка уже хранит cwd, project, source_type и interpreter. Для edit опустите эти поля. Для другой среды запустите новый code.');
  if(owns(o,'edit')&&unknown.some(k=>['mode','session_id','language','args','inputs','timeout_ms'].includes(k)))
    fail('Это действие с исходником не запускает код. Уберите параметры запуска, передайте только edit, title и формат ответа.');
  fail('Недопустимые поля запроса версии исходника.');
};
function identifier(value) {
  if (typeof value!=='string' || !valid.test(value)) fail('Укажите точную ссылку на исходник Native.');
  return value;
}
const fresh = () => 'src-' + randomBytes(10).toString('hex');
const rowNumber = n => Number.isSafeInteger(n) && n>=1 && n<=line.maximum;
const split = source => source.match(/[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$/gu) ?? [];
const ending = row => /(?:\r\n|[\r\n])$/u.exec(row ?? '')?.[0] ?? '';
const bare = row => row.slice(0,row.length-ending(row).length);
const count = text => (text.match(/\r\n|[\r\n]/g)?.length ?? 0) + (text && !ending(text) ? 1 : 0);
const sourceLimit = 1024*1024;
const fields = (args,keys) => Object.fromEntries(keys.filter(k=>owns(args,k)).map(k=>[k,args[k]]));
function range(start,end,size,insert=false) {
  if (!rowNumber(start) || !Number.isSafeInteger(end) || end>size || end<start-(insert?1:0))
    fail('Неверный диапазон строк. В исходнике строк: ' + size + '. Нумерация начинается с 1.');
}

// A trailing newline ends the last row. Unchanged rows keep even mixed
// terminators. Neither added nor deleted lines acquire '+' or '-' in source.
export function replaceLines(source, changes) {
  if (!Array.isArray(changes) || !changes.length || changes.length>128)
    fail('Передайте от 1 до 128 изменений.');
  const rows = split(source);
  const fallback = ending(rows[0]) || '\n';
  const edits = changes.map(c=>{
    check(c,['start','end','text','expected']);
    const {start,end=start,text}=c;
    range(start,end,rows.length,true);
    if (text!==null && (!wellFormed(text) || text.length>sourceLimit) || text===null && end<start)
      fail('Для замены нужен текст. Для удаления строки используйте null.');
    if (owns(c,'expected') && (end<start || !wellFormed(c.expected) || c.expected.length>sourceLimit))
      fail('Для expected передайте точный текст заменяемых строк без последнего перевода строки.');
    return {start,end,text,expected:owns(c,'expected')?c.expected:undefined};
  }).sort((a,b)=>a.start-b.start);
  const pieces=[], hunks=[];
  let cursor=0, previous=0, chars=0;
  function append(text) {
    if (!text) return;
    chars+=text.length;
    if (chars>sourceLimit) fail('Размер изменённой ячейки превышает лимит.');
    pieces.push(text);
  }
  for (const {start,end,text,expected} of edits) {
    if (start<=cursor || start===previous) fail('Диапазоны пересекаются. Номера должны относиться к исходной версии.');
    const at=start-1;
    // Verify against the original, never against a pretty-printed widget or
    // an earlier hunk. Disjoint ranges bound the total work to one source.
    if (expected!==undefined && rows.slice(at,end).map(bare).join('\n')!==expected.replace(/\r\n?/gu,'\n'))
      fail('Строки '+start+'–'+end+' не совпали с expected. Уточните исходные строки через edit.show или edit.find.');
    const eol = ending(rows[at]) || ending(rows[at-1]) || fallback;
    append(rows.slice(cursor,at).join(''));
    let replacement='';
    if (text!==null) {
      const tail = end<rows.length ? eol : ending(rows.at(-1));
      const data=split(text);
      if (!data.length) data.push('');
      replacement=data.map((row,i)=>bare(row)+(i<data.length-1 ? eol : tail || (ending(row)||!bare(row) ? eol : ''))).join('');
      if (at===rows.length && pieces.length && !ending(pieces.at(-1))) append(eol);
    }
    const removed=rows.slice(at,end);
    if (replacement!==removed.join('')) {
      hunks.push({start,remove:removed.map(bare),add:count(replacement)});
    }
    append(replacement);
    previous=start;
    cursor=end;
  }
  append(rows.slice(cursor).join(''));
  const code=pieces.join('');
  if (code===source) fail('Изменения не меняют исходник. Для повтора используйте rerun.');
  if (!code.trim()) fail('Правка удаляет весь исполняемый код.');
  return {code,hunks};
}

function between(before,after) {
  if (before===after) return [];
  const a=split(before).map(bare),b=split(after).map(bare);
  let i=0,j=0;
  const n=Math.min(a.length,b.length);
  while (i<n && a[i]===b[i]) i++;
  while (j<n-i && a[a.length-j-1]===b[b.length-j-1]) j++;
  return [{start:i+1,remove:a.slice(i,a.length-j),add:b.length-j-i}];
}

function unavailable(db,ref){
  const info=db.explain?.(ref)??{reason:'unknown'};
  const why=({expired:'истекли семь дней хранения',scope:'исчерпан лимит версий чата',
    global:'достигнут общий предел версий',bytes:'исчерпан объём хранилища исходников',
    alias:'истекла дополнительная ссылка',unknown:'ссылка не найдена в текущем чате и профиле'})[info.reason];
  const count=info.limit?' Сейчас в этой области '+info.used+' из '+info.limit+'.':'';
  return {...info,message:'Версия недоступна — '+why+'.'+count+' Используйте edit:{action:"history"} без ref. Сверьте название, язык и версию.'};
}
function find(db,ref) {
  const value=db.get(identifier(ref));
  if (!value) {
    const hint=/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/iu.test(ref)
      ? ' Нужен code_ref или source_revision.ref. job_id относится к запуску.' : '';
    const recovery=unavailable(db,ref);
    throw Object.assign(Error(recovery.message+hint+' Код не выполнялся.'),{name:'NativeSourceError',recovery});
  }
  return value;
}
function metadata(v) {
  return fields(v,['ref','version','branch','parent','action','restored','language','lines','title','input_keys','value_keys','version_keys','part_keys']);
}
function formatLanguage(args) {
  return args.language==='bun' ? args.source_type??'javascript' : args.language??'javascript';
}
function label(v) {return v.ref+' · v'+v.version+' · '+v.language+' · '+v.lines+' стр.';}
function interfaceLabel(v) {
  const names=(key,items)=>items?.length?' · '+key+' '+items.join(', '):'';
  return label(v)+names('inputs',v.input_keys)+names('load_values',v.value_keys)+names('load_versions',v.version_keys)+names('load_parts',v.part_keys);
}
// A report sent to a model needs the actual output and a precise patch, not
// another copy of the input. Only change a positively identified source block.
// Raw, Raw View, and the immutable cached source are deliberately untouched.
export function revisionReport(first,revision) {
  const {code,action,ref,parent,hunks=[]}=revision;
  if (!parent && action!=='rerun' || typeof first!=='string' || !code) return;
  const opening=/^(\x60{3,})([a-z][a-z0-9_+-]{0,23})\n/u.exec(first);
  if(!opening)return;
  const display=first.startsWith(code,opening[0].length)?code:layoutSource(code,opening[2]).text;
  if (!first.startsWith(display,opening[0].length)) return;
  const fence=opening[1];
  const suffix=first.slice(opening[0].length+display.length);
  const closing=display.endsWith('\n')?fence:'\n'+fence;
  if (!suffix.startsWith(closing)) return;
  const output=suffix.slice(closing.length);
  if (output && !output.startsWith('\n\n')) return;
  const lines=hunks.length?split(code):[];
  let patch=action==='rerun'?label(revision)+' · повтор без изменений':
    '--- '+parent+'\n+++ '+ref;
  let delta=0;
  for (const {start,remove,add} of hunks) {
    const target=start+delta;
    patch+='\n@@ -'+(start-(remove.length?0:1))+','+remove.length+' +'+(target-(add?0:1))+','+add+' @@';
    for (const row of remove) {
      if (patch.length>1250) break;
      patch+='\n-'+row;
    }
    for (let i=0;i<add && patch.length<=1250;i++) patch+='\n+'+bare(lines[target-1+i]);
    delta+=add-remove.length;
    if (patch.length>1250) {
      patch=patch.slice(0,1200).replace(/[\uD800-\uDBFF]$/u,'')+'\n… Полный код · edit.show · '+ref;
      break;
    }
  }
  const width=Math.max(3,...Array.from(patch.matchAll(/\x60+/gu),m=>m[0].length+1));
  const mark='\x60'.repeat(width);
  return mark+(action==='rerun'?'text':'diff')+'\n'+patch+'\n'+mark+output;
}
function history(db,e) {
  check(e,['action','ref','before','query','limit']);
  const limit=owns(e,'limit')?e.limit:20;
  if(!Number.isInteger(limit)||limit<1||limit>20) fail('Укажите целый limit от 1 до 20.');
  if(owns(e,'query') && (!wellFormed(e.query)||!e.query.trim()||e.query.length>96)) fail('В query нужна непустая строка до 96 символов.');
  const terms=e.query?.trim().normalize('NFC').toLowerCase().split(/\s+/u);
  if (owns(e,'before') && (!Number.isSafeInteger(e.before)||e.before<1)) fail('Некорректный курсор истории.');
  const pivot=owns(e,'ref') ? db.get(identifier(e.ref)) : undefined;
  const recovery=owns(e,'ref')&&!pivot?unavailable(db,e.ref):undefined;
  const branch=pivot?.branchId??pivot?.branch;
  // Search only the authorized, bounded metadata. Read no code bodies and
  // continue with the cursor of the last match rather than the last scan.
  const rows=[];
  let beforeScan=e.before;
  do {
    const window=terms?32:limit+1;
    const page=db.list(branch,window,beforeScan);
    for(const item of page) {
      if(terms) {
        const fields=[item.ref,item.branch,item.title,item.language,...(item.input_keys??[]),...(item.value_keys??[]),...(item.version_keys??[]),...(item.part_keys??[])];
        const text=fields.join(' ').normalize('NFC').toLowerCase();
        if(!terms.every(term=>text.includes(term))) continue;
      }
      rows.push(item);
      if(rows.length>limit) break;
    }
    if(!terms || page.length<window || rows.length>limit) break;
    beforeScan=page.at(-1).cursor;
  } while(beforeScan);
  const items=rows.slice(0,limit);
  const before=rows.length>limit ? items.at(-1).cursor : undefined;
  const text=items.map(v=>interfaceLabel(v)+(v.parent?' ← '+v.parent:'')+(v.title?' · '+v.title:'')).join('\n') ||
    (terms?'Подходящих версий в этом чате нет.':'Здесь пока нет сохранённых исходников.');
  return {control:{text:(recovery?recovery.message+'\n':'')+text+(before?'\nСледующая страница · before '+before:''),
    data:{items,before,retention:db.limits?.(),...(recovery&&{recovery})}}};
}
// A search never scans other versions or returns the entire matched program.
// For minified code keep columns (UTF-16, 1-based) and explicit omissions.
// edit.show still returns the exact source, including its original EOLs.
function excerpt(row,at=0) {
  let left=Math.max(0,at-48),right=Math.min(row.length,left+192);
  if (left && /[\uDC00-\uDFFF]/u.test(row[left])) left--;
  if (right<row.length && /[\uD800-\uDBFF]/u.test(row[right-1])) right++;
  return {text:row.slice(left,right),...(left && {skip:left}),...(right<row.length && {more:row.length-right})};
}

function inspectSource(db,e) {
  const search=e.action==='find';
  check(e,['action','ref','start','limit',...(search?['query','end']:[])]);
  const v=find(db,e.ref);
  const {limit=20,start=1}=e;
  if (!Number.isInteger(limit)||limit<1||limit>20) fail('Укажите целый limit от 1 до 20.');
  const rows=[];
  let next,summary;
  if (search) {
    if (!wellFormed(e.query)||!e.query.length||e.query.length>96||/[\n\r]/u.test(e.query))
      fail('Для поиска укажите строку query от 1 до 96 символов без переносов.');
    const end=e.end??v.lines;
    range(start,end,v.lines);
    let line=0;
    for (const match of v.code.matchAll(/[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$/gu)) {
      if (++line<start) continue;
      if (line>end) break;
      const row=bare(match[0]),at=row.indexOf(e.query);
      if (at<0) continue;
      if (rows.length===limit) {next=line;break;}
      rows.push({line,column:at+1,...excerpt(row,at)});
    }
    summary=rows.length?'Совпавшие строки':'Совпадений в выбранных строках нет.';
  } else {
    const base=parentSnapshot(db,v);
    if (!base) fail(v.parent?'Предыдущая версия недоступна.':'У первой версии нет предка для сравнения.');
    const hunks=restoreHunks(v,base);
    const total=hunks.reduce((n,h)=>n+h.remove.length+h.add,0);
    if (!Number.isSafeInteger(start)||start<1||start>Math.max(1,total)) fail('Неверная позиция изменения.');
    let pos=0,delta=0;
    const current=split(v.code);
    for (const h of hunks) {
      const after=h.start+delta;
      for (let i=0;i<h.remove.length+h.add;i++) {
        if (++pos<start) continue;
        if (rows.length===limit) {next=pos;break;}
        const remove=i<h.remove.length;
        const line=remove?h.start+i:after+i-h.remove.length;
        rows.push({kind:remove?'-':'+',line,...excerpt(remove?h.remove[i]:bare(current[line-1]))});
      }
      if (next) break;
      delta+=h.add-h.remove.length;
    }
    summary=total?'Изменения относительно «'+base.ref+'» · '+total:
      base.code===v.code?'Исходники совпадают.':'Изменены окончания строк.';
  }
  const data={...metadata(v),[search?'matches':'changes']:rows,...(next&&{next_start:next})};
  const lines=rows.map(r=>(r.kind??'')+r.line+(search?' · '+r.column:'')+' │ '+
    (r.skip?'…':'')+r.text+(r.more?'…':'')).join('\n');
  const text=label(v)+'\n'+summary+(lines?'\n'+lines:'')+(next?'\nПродолжить с позиции '+next+'.':'');
  const inspection={kind:e.action,language:data.language,count:rows.length,
    ...(search && {width:e.query.length,skip:rows.map(r=>r.skip??0)})};
  return {control:{text,data,inspection,title:(search?'Найти строки в «':'Сравнить версии «')+v.ref+'»'}};
}
function readSource(db,e) {
  check(e,['action','ref','start','end']);
  const v=find(db,e.ref);
  const {start=1,end=owns(e,'start')?start:v.lines}=e;
  range(start,end,v.lines);
  const full=start===1 && end===v.lines;
  const rows=[];
  let index=0;
  for (const match of v.code.matchAll(/[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$/gu)) {
    if (++index>=start) rows.push(match[0]);
    if (index===end) break;
  }
  const code=full?v.code:rows.join('');
  const data={...metadata(v),start,end,code};
  const text=interfaceLabel(v)+'\n'+rows.map((s,i)=>String(i+start)+' │ '+bare(s)).join('\n');
  const base=full && parentSnapshot(db,v);
  return {control:{text,data},revision:{...metadata(v),start,end,code,
    [rangeTicket]:ticket(v,start,end),...(base && {hunks:restoreHunks(v,base)})}};
}
function restoreHunks(v,base) {
  if (!v.hunks) return between(base.code,v.code);
  const old=split(base.code);
  return v.hunks.map(({start,deleted,add})=>({start,remove:old.slice(start-1,start-1+deleted).map(bare),add}));
}

function parentSnapshot(db,v) {
  // Names are reusable after expiry. An unrelated version with the same
  // user-facing label must never become the old side of a diff or rollback.
  if (!v.parent || !v.parentIdentity) return;
  const prior=db.get(v.parent);
  return prior && ticket(prior)===v.parentIdentity ? prior : undefined;
}
function recover(db,base,to) {
  if (to!==undefined) identifier(to);
  let node=base;
  for (let i=0;i<256 && node.parent;i++) {
    node=parentSnapshot(db,node);
    if (!node) fail('Прежний исходник недоступен. Одноимённые версии нельзя подставить при откате.');
    if (to===undefined || node.ref===to) return node;
  }
  fail('Возврат возможен только к сохранённому предку этой версии.');
}
function reserve(db,ref) {
  if (db.get(ref)) fail('Имя версии уже занято. Выберите другое code_ref.');
}
function save(db,record,hunks,key) {
  const info=metadata(record);
  record.viewSecret=randomBytes(32).toString('hex');
  record.branchId??=randomBytes(24).toString('hex');
  if (hunks) record.hunks=hunks.map(({start,remove,add})=>({start,deleted:remove.length,add}));
  db.put(info,record,key);
  return info;
}
function requirements(args) {
  // Persist names, never the input data or the version number to be reused.
  const valueKeys=Array.isArray(args.load_values) && args.load_values.length<=16 && args.load_values.every(validValueName)
    ? args.load_values.filter(k=>!owns(args.load_versions??{},k)) : [];
  return {needsArgs:!!args.args?.length,needsInputs:!!args.load_values?.length,
    ...(obj(args.inputs) && {input_keys:Object.keys(args.inputs)}),
    ...(valueKeys.length && {value_keys:valueKeys}),
    ...(obj(args.load_versions) && {version_keys:Object.keys(args.load_versions)}),
    ...(obj(args.load_parts) && {part_keys:Object.keys(args.load_parts)})};
}
function checkReplay(origin,args,changed) {
  if(origin.needsArgs && !owns(args,'args')) fail('Укажите args заново. Аргументы запуска не сохраняются.');
  if(origin.needsInputs && !owns(args,'load_values') && !owns(args,'load_versions') && !owns(args,'inputs') && !owns(args,'load_parts'))
    fail('Укажите load_values заново. Значения не сохраняются с кодом.');
  // A new program may explicitly declare a different input contract. Reruns
  // and unchanged forks must always supply the original required names.
  const redefining=changed && (obj(args.inputs)||obj(args.load_versions)||obj(args.load_parts)||Array.isArray(args.load_values));
  const pinned=k=>owns(args.load_versions??{},k)||owns(args.load_parts??{},k);
  const floating=k=>Array.isArray(args.load_values) && args.load_values.includes(k);
  const missing=(redefining?[]:origin.input_keys??[]).filter(k=>!owns(args.inputs??{},k) && !floating(k) && !pinned(k));
  if(missing.length) fail('Для повтора укажите inputs или загрузите значения '+missing.join(', ')+'.');
  const required=[...(origin.version_keys??[]),...(origin.part_keys??[])];
  const unpinned=required.filter(k=>!pinned(k) && (!redefining || floating(k)));
  if(unpinned.length) fail('Для повтора укажите load_versions или load_parts для '+unpinned.join(', ')+'.');
}
function execute(db,args,e,action) {
  const optionsForAction={
    apply:['changes','run'],rerun:[],fork:['changes','run'],rollback:['to','run'],
  };
  check(e,['ref','action',...optionsForAction[action]]);
  if (owns(e,'run') && typeof e.run!=='boolean') fail('run принимает только true или false.');
  const run=e.run ?? (action==='apply'||action==='rerun');
  const base=find(db,e.ref);
  const branch=base.branch;
  if (action==='apply'||action==='rollback') {
    const head=db.list(base.branchId??branch,1)[0];
    if (!head || head.ref!==base.ref)
      fail('Версия уже изменилась. Текущая ссылка '+(head?.ref??'недоступна')+'. Для отдельной ветки используйте fork.');
  }
  if (action==='rerun' && owns(args,'code_ref')) fail('rerun не создаёт версию. Для копии используйте fork.');
  const restoring=action==='rollback' ? recover(db,base,e.to) : undefined;
  const origin=restoring??base;
  // An echoed engine is a consistency assertion, never a routing override.
  if (owns(args,'language')) {
    const saved=origin.runtime?.language??'node';
    if (!['node','python','powershell','bun',...extraLanguages].includes(saved) || saved!==args.language)
      fail('У edit язык берётся из сохранённой версии. Уберите language или выберите совпадающий исходник.');
  }
  const {code,hunks}=action==='apply'||owns(e,'changes') ? replaceLines(base.code,e.changes) :
    {code:origin.code,hunks:restoring?between(base.code,origin.code):[]};
  const runtime={...origin.runtime,...fields(args,['session_id','mode'])};
  if (['isolated','detached'].includes(runtime.mode)) {
    if (owns(args,'session_id')) fail('Именованный сеанс несовместим с отдельным запуском.');
    delete runtime.session_id;
  }
  if (run && runtime.session_id==='auto' && !owns(args,'session_id')) {
    fail('Укажите session_id фактического сеанса или auto для независимого запуска.');
  }
  const replay=action==='rerun';
  if(run) checkReplay(origin,args,code!==origin.code);
  const forwarded=run?{...runtime,...fields(args,options),code}:undefined;
  const engine=runtime.language==='bun'?{engine:'bun'}:{};
  if(replay) {
    db.heat?.(base.ref);
    // A repeat never creates a child revision. Do not split or recount the
    // source, rederive parent identity or reserve another branch on this path.
    return {args:forwarded,revision:{...metadata(base),action,code,hunks,...engine,[rangeTicket]:ticket(base)}};
  }
  const ref=identifier(args.code_ref??fresh());
  reserve(db,ref);
  const next={language:origin.language,ref,branch:action==='fork'?ref:branch,
    branchId:action==='fork'?undefined:base.branchId??branch,parentIdentity:ticket(base),
    version:action==='fork'?1:base.version+1,parent:base.ref,
    action,restored:restoring?.ref,code,lines:count(code),runtime,
    title:typeof args.title==='string'?args.title.slice(0,80):base.title};
  Object.assign(next,run?requirements(args):fields(origin,['needsArgs','needsInputs','input_keys','value_keys','version_keys','part_keys']));
  const info=save(db,next,hunks);
  const revision={...info,code,hunks,...engine,[rangeTicket]:ticket(next)};
  if (!run) return {control:{text:label(info)+'\nСохранено без запуска.',data:info},revision};
  return {args:forwarded,revision};
}

// Only automatically match parameterized tasks with a declared purpose, or
// anonymous calls. Separate titles, input contracts, projects, permission
// scopes or sessions cannot share a handle. A fork is always a separate head.
function identity(v) {
  const sorted=k=>[...(v[k]??[])].sort();
  return JSON.stringify([v.title,v.code,route.map(k=>[owns(v.runtime,k),v.runtime[k]]),
    v.needsArgs,v.needsInputs,...['input_keys','value_keys','version_keys','part_keys'].map(sorted)]);
}
function operation(db,args) {
  if (owns(args,'edit')) {
    const e=args.edit;
    if (!obj(e)) fail('Передайте объект edit с действием и ссылкой.');
    const act=owns(e,'action')?e.action:'apply';
    if (!actions.includes(act)) fail('Неизвестная операция edit.');
    const reads=['history','show','find','diff'].includes(act);
    const inert=reads||e.run===false||(['fork','rollback'].includes(act)&&e.run!==true);
    check(args,['edit','title','output_format',...(!reads?['code_ref']:[]),...(!inert?['mode','session_id','language',...options]:[])]);
    if (act==='history') return history(db,e);
    if (act==='show') return readSource(db,e);
    if (act==='find'||act==='diff') return inspectSource(db,e);
    return execute(db,args,e,act);
  }
  const ref=identifier(args.code_ref??fresh());
  reserve(db,ref);
  const {code,code_ref,...forward}=args;
  if (!wellFormed(code)||!code.trim()||code.length>sourceLimit) fail('Для сохранения нужен непустой допустимый исходник.');
  const runtime=fields(args,route);
  const record={ref,branch:ref,version:1,action:'save',code,runtime,
    language:formatLanguage(args),lines:count(code),...requirements(args),
    title:typeof args.title==='string'?args.title.slice(0,80):undefined};
  const parameterized=record.needsArgs||record.needsInputs||record.input_keys?.length||record.version_keys?.length||record.part_keys?.length;
  const canMatch=(!code_ref || parameterized&&record.title?.trim()&&record.title===args.title)&&
    !['auto'].includes(runtime.session_id)&&typeof db.equivalent==='function';
  const key=canMatch?identity(record):undefined;
  const previous=key&&db.equivalent(key);
  if(previous&&identity(previous)===key){
    checkReplay(previous,args,false);
    if(code_ref)db.alias(ref,previous);
    db.heat(previous.ref);
    return {args:{...forward,code},revision:{...metadata(previous),action:'rerun',code,hunks:[],
      ...(runtime.language==='bun'&&{engine:'bun'}),[rangeTicket]:ticket(previous)}};
  }
  return {args:{...forward,code},revision:save(db,record,undefined,key)};
}

export function prepareRevision(retained,scope,args,preflight,prepareOutput) {
  if (!obj(args)) return;
  const explicit=owns(args,'edit')||owns(args,'code_ref');
  if (['catalog','job_id','job_ids','wait_for','tail_bytes','limit_bytes','wait_ms','wait_total_ms','stream','offset','preview','values','script_path'].some(k=>owns(args,k))) {
    if (explicit) fail('Не смешивайте edit и code_ref с файлами, данными и наблюдением за задачей.');
    return;
  }
  if (!explicit && (!wellFormed(args.code)||!args.code.trim()||args.code.length>sourceLimit)) return;
  if (!scope) {
    if (explicit) fail('Ссылка на исходник требует подтверждённого профиля чата.');
    return;
  }
  const exporting=args.edit?.action==='export';
  if(exporting&&!prepareOutput)fail('Для экспорта задайте save_source рядом с edit. Пример — edit:{ref,action:"export"},save_source:"путь".');
  const writing=!['show','find','diff','history','export'].includes(args.edit?.action);
  const result=retained.sourceTransaction(scope,writing,db=>{
    if(exporting) {
      check(args,['edit','title','output_format']);
      check(args.edit,['action','ref']);
      const base=find(db,args.edit.ref);
      const data=metadata(base);
      return {control:{data,text:label(base)},writer:prepareOutput({...data,code:base.code},base.runtime??{}),exporting:true};
    }
    const pending=operation(db,args);
    if (prepareOutput) {
      if(!pending.args)fail('Для сохранения без запуска используйте edit.action="export".');
      const rev=pending.revision;
      const parent=['apply','rollback'].includes(rev.action)&&rev.parent?find(db,rev.parent).code:undefined;
      pending.writer=prepareOutput({...rev,code:pending.args.code},pending.args,parent);
    }
    if(writing && preflight && pending.args) {
      try { preflight(pending.args); }
      catch(error) { throw Object.assign(error,{name:'NativeSourceError'}); }
    }
    return pending;
  });
  if (!result) {
    if (explicit||prepareOutput) fail('История кода временно недоступна. Проверьте свободное место и доступ к каталогу Native.');
    return {warning:'Не удалось сохранить исходник для edit.'};
  }
  return result;
}

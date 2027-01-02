import {createHash, randomUUID} from 'node:crypto';
import {watch} from 'node:fs';
import {readFile} from 'node:fs/promises';
import {revisionLanguages} from './native-inline-routing.mjs';
// A source excerpt inside a Node diagnostic is positional. In particular,
// indentation, the caret and v8 file:line:column references must stay aligned.
// Do not infer a stack from a keyword in a log, an example or an object.
export function nodeDiagnostic(source) {
  if (typeof source !== 'string' || !source || !source.includes('\n')) return;
  const head = source.slice(0, 12288).trimStart();
  const header = /^(?:\[eval\](?:-wrapper)?|\[stdin\]|node:[^\r\n]{1,520}|(?:file:\/\/\/|[A-Za-z]:[\\/]|\/)[^\r\n]{1,1000}):\d+(?::\d+)?[ \t]*\r?\n/u;
  const reason = /^(?:Uncaught )?(?:[a-zA-Z_$][\w.$]{0,85})?(?:Error|Exception)(?: \[[\w-]{1,80}\])?:[^\r\n]{0,480}/mu;
  const located = header.test(head);
  if (!located && !/^(?:Uncaught )?(?:[a-zA-Z_$][\w.$]{0,85})?(?:Error|Exception)(?: \[[\w-]{1,80}\])?:/u.test(head)) return;
  const frame = /^[ \t]+at (?:[^\r\n]{0,220} \()?(?:node:|file:\/\/\/|\[eval\]|\[stdin\]|[A-Za-z]:[\\/]|\/)[^\r\n]{0,1024}:\d+:\d+\)?[ \t]*\r?$/mu;
  const sample = source.length > 12288 ? head + '\n' + source.slice(-4096) : head;
  const message = reason.exec(sample);
  if (!frame.test(sample) && !(located && (/^[ \t]*\^+[~^ \t]*\r?$/mu.test(sample) || (message && /\nNode\.js v\d+\.\d+\.\d+/u.test(sample))))) return;
  const cause = message?.[0]?.trim() || '';
  return {cause, embedded:located && !!cause};
}
// Shared by the MCP Report and browser. This is a bounded presentation pass,
// never part of evaluation, source hashing, range addressing or edit replay.
// 'rows' maps each extra visual line back to its original, one-based edit row.
export function layoutSource(source,language,limit=49152,preview=false) {
  const exact={text:source};
  if(typeof source!=='string'||source.length>limit||!source||/[\u0000\u001b]/u.test(source))return exact;
  const lang=String(language||'').toLowerCase();
  const step='    ';
  const js=/^(?:javascript|typescript|js|ts|bun|node|node\.?js)$/.test(lang);
  if (js && nodeDiagnostic(source)) return exact;
  const c=/^(?:c|cpp|csharp|cs|rust)$/.test(lang);
  const py=/^(?:python|py)$/.test(lang);
  const ps=/^(?:powershell|ps1|pwsh)$/.test(lang);
  const sql=lang==='sql';
  const matlab=lang==='matlab'||lang==='octave';
  const julia=lang==='julia'||lang==='jl';
  const r=lang==='r',lua=lang==='lua';
  const scientific=matlab||julia||r||lua;
  const wat=lang==='wasm'||lang==='wat';
  if(!js&&!py&&!ps&&!sql&&!c&&!scientific&&!wat)return exact;
  if(py&&/^Traceback \(most recent call last\):\r?\n/u.test(source))return exact;
  // Matrix spaces, long strings and nested comments are significant. Leave
  // ambiguous fragments literal. Never run code to format a report.
  if ((matlab&&/(?:^\s*[%#][{}]|\.\.\.)/m.test(source)) ||
      (julia&&/(?:#=|=#|"""|\$\(|\x60|@\w+)/u.test(source)) ||
      (r&&/\b[rR]["'][-=]*[({[]/u.test(source)) ||
      (lua&&/\[=*\[/u.test(source)))return exact;
  if (wat) {
    // A Markdown fence includes its final separator even for a single line.
    const suffix=source.match(/\r?\n$/u)?.[0]??'';
    if(suffix)source=source.slice(0,-suffix.length);
    // Only the unambiguous single-line text form. Preserve flat instruction
    // sequences and the complete bytes of each string and identifier.
    if(!/^\s*\(module\b/u.test(source)||/[\n\r;]|[^\S ]/u.test(source)||source.length>14000)return exact;
    const atom=/"(?:\\.|[^"\\])*"|[()]| +|[^"() ]+/uy;
    const out=[],opened=[];
    let pos=0,line='',space='';
    while (pos<source.length) {
      atom.lastIndex=pos;
      const m=atom.exec(source);
      if(!m)return exact;
      pos=atom.lastIndex;
      const token=m[0];
      if(token[0]===' '){space=token;continue;}
      if(token==='(') {
        if(opened.length>15)return exact;
        const separate=opened.length===1||opened.length>1&&/^(?:block|loop|if|then|else|func|local\.\w+|i(?:32|64)\.\w+)\b/u.test(source.slice(pos,pos+28));
        if(separate&&line) {
          out.push(line);
          line=step.repeat(opened.length);
          space='';
        }
        opened.push(out.length);
      } else if(token===')'){
        const begin=opened.pop();
        if(begin===undefined)return exact;
        if(begin<out.length) {
          out.push(line);
          line=step.repeat(opened.length);
          space='';
        }
      }
      if(out.length>300)return exact;
      line+=space+token;
      space='';
    }
    if(opened.length)return exact;
    out.push(line+space);
    const text=out.join(suffix||'\n')+suffix;
    return text===exact.text||text.length>limit*1.65?exact:{text,rows:out.map(()=>1)};
  }
  // Never guess inside heredocs, multiline literals, JSX, macros or templated SQL.
  if((py&&/(?:'''|"""|\\\r?\n)/.test(source))||
     (ps&&/(?:@["']|<#|[\x60]\r?\n|--%)/.test(source))||
     (c&&/(?:^|\n)\s*#(?!\s*include\s*[<"])|\\\r?\n|R"|@"|r#/.test(source))||
     (c&&/![(\[{]/u.test(lang==='rust'?source.replace(/\b(?:println|print|eprintln|eprint|format|vec)!([([])/gu,'$1'):source))||
     (sql&&/(?:\$[\w]*\$|\{\{|\/\*)/.test(source))||
     ((js||c)&&(source.includes('/*')&&/[\n\r]/.test(source)||source.includes('</'))))return exact;
  const lines=source.match(/[^\n\r]*(?:\r\n|[\n\r])|[^\n\r]+$/gu)??[];
  if(lines.length>1400)return exact;
  const pieces=[],rows=[];
  let total=0;
  // The scanner keeps all spaces inside strings and comments. Unsupported
  // tokens or an unterminated literal keep the complete original source.
  const token=/(?:\s+|[\p{L}\p{M}\p{N}_$]+|\*\*=|>>>=?|>>=|<<=|\/\/=|<=>|<>|\?\.|\?\?=|\|\|=|&&=|=>|->|::|\.\.\.|===|!==|[=!]=|[<>]=|(?:\+|-|\*|\/|%|&|\||\^|\?)=|\+\+|--|&&|\|\||\?\?|\*\*|<<|>>|:=|.)/uy;
  const op=/^(?:[=]|=>|(?:[+*/%&|^?-]|&&|\|\||\?\?)=|:=|={2,3}|!={1,2}|&&|\|\||\?\?)$/;
  // The exponent sign is part of a numeric literal, including 1.e-6.
  const exponent=/(?:\d(?:_?\d)*(?:\.(?:\d(?:_?\d)*)?)?|\.\d(?:_?\d)*)[eE][+-]?\d(?:_?\d)*(?:[jJ]\b)?/y;
  const word=/^[\p{L}\p{M}\p{N}_$]/u;
  const endValue=s=>word.test(s)||/^['"\x60\])}]/u.test(s);
  // Four visual columns per level. The original and its row numbers stay intact.
  // Python suites use lexical nesting, independent of the input indentation.
  // For existing multiline code infer only one- and two-space indentation.
  // Leave alignment columns alone, including hanging and mixed indents.
  const indents=[0];
  let unit=4;
  if(!py && lines.length>1){
    for(const line of lines){
      if(/^  \S/u.test(line))unit=Math.min(unit,2);
      if(/^ \S/u.test(line)){unit=1;break}
    }
  }
  let continued=0,suite=false,jsBase=0;
  for(let index=0;index<lines.length;index++) {
    const raw=lines[index];
    const eol=raw.match(/(?:\r\n|\r|\n)$/u)?.[0]??'';
    const content=raw.slice(0,raw.length-eol.length);
    let prefix=content.match(/^[ \t]*/u)[0];
    const s=content.slice(prefix.length);
    if(prefix.length>180||s.length>14000)return exact;
    if(c&&/^#\s*include\b/u.test(s)){
      rows.push(index+1);
      pieces.push(raw);
      total+=raw.length;
      continue;
    }
    const compound=py&&/^(?:(?:async\s+)?(?:def|with|for)|if|elif|else|class|try|except|finally|while|match|case)\b/u.test(s);
    const inputIndent=prefix.length;
    if(prefix.includes('\t'))prefix=prefix.replaceAll('\t',step);
    else if(!py&&s&&inputIndent&&unit<4&&inputIndent%unit===0&&inputIndent/unit<=20)
      prefix=step.repeat(inputIndent/unit);
    if(py&&s&&continued===0&&!s.startsWith('#')){
      const col=content.slice(0,inputIndent).replaceAll('\t','        ').length;
      if(col>indents.at(-1)){
        if(!suite)return exact;
        indents.push(col);
      }
      while(indents.at(-1)>col)indents.pop();
      if(col!==indents.at(-1)||indents.length>20)return exact;
      prefix=step.repeat(indents.length-1);
    }
    if(js&&s&&jsBase>0&&!prefix)prefix=step.repeat(jsBase-Number(s.startsWith('}')));
    let pos=0,space='',last='',current=prefix,depth=0,parens=0,brackets=0,prevPad=false;
    let afterBlock=false,split=false,force=false,hasText=false;
    const parts=[],stack=[];
    const spans=[];
    const newline=()=>{
      if(!hasText)return;
      spans.push(current);
      current=prefix+step.repeat(depth);
      space='';prevPad=false;hasText=false;
    };
    const add=(item,pad=false,before=false)=>{
      if(before&&hasText)newline();
      if(hasText)current+=space||((pad||prevPad)?' ':'');
      current+=item;hasText=true;
      prevPad=pad;
      space='';
    };
    while(pos<s.length){
      const ch=s[pos],next=s[pos+1];
      let item,comment=false;
      if(scientific) {
        const range=matlab||julia;
        const special=r?/^(?:<<-|->>|<-|->|%[^%\r\n]*%|\|>)/u:
          range?/^(?:\.(?:[\\+\-*/^]=?|=+)|\.\^|~=|=>|::|[\\^]=)/u:
          /^(?:\.\.\.?|~=|\/\/|::)/u;
        const op=special.exec(s.slice(pos))?.[0];
        if(op){item=op;pos+=item.length;}
      }
      if(item===undefined&&(js||py||sql||scientific||c||ps)&&/[0-9.]/u.test(ch)){
        exponent.lastIndex=pos;
        const num=exponent.exec(s);
        if(num){item=num[0];pos=exponent.lastIndex;}
      }
      if(py&&ch==='/'&&next==='/'){
        item=s[pos+2]==='='?'//=':'//';
        pos+=item.length;
      }
      if(item!==undefined) {
        // Compound operators are one token.
      }else if(((ps||py||r||julia||lang==='octave')&&ch==='#')||
               (matlab&&ch==='%')||((js||c)&&ch==='/'&&next==='/')||
               ((sql||lua)&&ch==='-'&&next==='-')){
        comment=true;item=s.slice(pos);pos=s.length;
      }else if((js||c)&&ch==='/'&&next==='*'){
        const at=s.indexOf('*/',pos+2);
        if(at<0)return exact;
        item=s.slice(pos,at+2);pos=at+2;
      }else if((matlab||julia)&&ch==="'"&&!space&&(endValue(last)||last==='.')){
        item=s[pos++]; // Transpose, distinct from a quoted string.
      }else if(ch==="'"||ch==='"'||ch==='\x60'&&!ps) {
        const start=pos++;
        let closed=false;
        while(pos<s.length){
          const v=s[pos++];
          if((!sql&&!ps&&!matlab&&v==='\\')||(ps&&ch==='"'&&v==='\x60')){pos++;continue;}
          if(v===ch){
            if((ps||sql||matlab)&&s[pos]===ch){pos++;continue;}
            closed=true;break;
          }
        }
        if(!closed&&!(preview&&js&&index===lines.length-1&&!eol))return exact;
        item=s.slice(start,pos);
        if(js&&ch==='\x60'&&item.includes('$'+'{')&&s.slice(pos).includes('\x60')&&item.split('{').length!==item.split('}').length)return exact;
      }else if(js&&ch==='/'&&next!=='='&&
          (last==='}'||last===')'&&(parts.at(-1)?.open?.control||!parts.at(-1)?.open))){
        // A regexp statement after a control condition or a block is not division.
        return exact;
      }else if(js&&ch==='/'&&(!endValue(last)||/^(?:return|case|yield|throw|await|void|typeof)$/.test(last))){
        // Regex literal including slashes in character classes.
        let inClass=false,found=false;
        const start=pos++;
        while(pos<s.length){
          const v=s[pos++];
          if(v==='\\'){pos++;continue;}
          if(v==='[')inClass=true;
          if(v===']')inClass=false;
          if(!inClass&&v==='/'){found=true;break;}
        }
        if(!found)return exact;
        while(/[a-z]/i.test(s[pos]??''))pos++;
        item=s.slice(start,pos);
      }else{
        if(ps&&ch==='\x60')return exact;
        token.lastIndex=pos;const m=token.exec(s);
        if(!m)return exact;
        pos=token.lastIndex;item=m[0];
        if(/^\s/u.test(item)){space=item;continue;}
      }
      const part={item,space,comment,pos,nested:stack.length};
      parts.push(part);
      // Match only actual delimiters, not punctuation in strings or regexes.
      if(item==='('||item==='['||item==='{'){
        part.block=(js||c||ps)&&item==='{'&&(last===')'||last==='=>'||
          /^(?:do|else|try|finally|catch)$/.test(last)||
          (!last&&(s.endsWith('}')||js&&/^\{\s*(?:const|let|var|await)\b/u.test(s)))||ps&&last==='=');
        if(js&&item==='(')part.control=/^(?:if|switch|for|while|catch|with)$/u.test(last);
        stack.push(part);
        if(py)continued++;
      }else if(item===')'||item===']'||item==='}'){
        if(py)continued=Math.max(0,continued-1);
        const start=stack.pop();
        if(start){
          const width=pos-start.pos;
          const length=width+prefix.length+Math.min(38,start.pos-1);
          start.multi=width>1&&(start.block||
            ((js||py||scientific&&!matlab&&start.item==='(')&&start.commas>0&&length>=88)||
            py&&start.generator&&length>96);
          part.open=start;
        }else if(js&&item==='}'&&jsBase)jsBase--;
      }else if(py&&stack.length&&/^(?:for|if|and|or)$/u.test(item)){
        const owner=stack.at(-1);
        if(item==='for')owner.generator=true;
        if(owner.generator)part.clause=owner;
      }else if(item===','&&stack.length){
        const owner=stack.at(-1);
        owner.commas=(owner.commas||0)+1;
        part.parent=owner;
      }
      last=item;space='';
    }
    // With an unfinished block only indent the body. Do not guess about
    // delimiters in an incomplete argument or data structure.
    if(js)for(const entry of stack){
      if(entry.block){
        entry.multi=true;
        if(++jsBase>16)return exact;
      }else if(preview&&index===lines.length-1&&entry.commas>0&&s.length-entry.pos>=88){
        entry.multi=true;
      }
    }
    const trailing=space;
    last='';space='';
    if(py&&parts.length&&!parts[0].comment)suite=false;
    let inSuite=false,declaration=-1,lambda=false;
    for(const [i,part] of parts.entries()){
      const {item,comment,block,open}=part;
      space=part.space;
      pos=part.pos;
      if(comment){add(item,false);break;}
      const close=open?.multi;
      if(close)depth--;
      const sqlBreak=sql&&s.length>42&&!parens&&/^(?:FROM|WHERE|HAVING|GROUP|ORDER|UNION|LIMIT|VALUES|RETURNING|SET|JOIN)$/i.test(item)&&!!last;
      // PowerShell bare arguments (C:\a-b, -Flags, 1.2.3, dates) are not arithmetic.
      const math=['+','-','*','/','%'].includes(item)&&endValue(last)&&
        !/^\d[\d_]*[eE]$/.test(last)&&
        !/^(?:return|case|yield|raise|await|throw|in|from|import|select|distinct|all|by|as|then)$/i.test(last)&&
!(c&&item==='*'&&!/^[0-9]/u.test(s.slice(pos,pos+1))&&!/^[0-9]/u.test(last));
      const matrix=(julia||matlab)&&brackets>0;
      const pad=matrix?false:scientific?
        op.test(item)||/^(?:<<-|->>|<-|->|~=|=>|\|>|[<>]=?|==|\.=?[+*/^\\-]=?|\.=|%[^%]*%|\.\.)$/u.test(item)||math:
        ps?item==='|'||op.test(item)&&last.startsWith('$')||
        math&&/^\$[\p{L}_\d]+$/u.test(last)&&/[\d$(]/.test(s[pos]??''):
        op.test(item)&&!(py&&parens&&item==='=')||py&&item==='//'||
        (py||lang==='javascript'||lang==='node'||lang==='js')&&/^(?:[<>]=?|\/\/=)$/.test(item)||
sql&&/^(?:[<>]|[<>]=|<>)$/.test(item)||
        c&&item==='<<'&&endValue(last)||
        math&&!(sql&&item==='*'&&(!s[pos]||s[pos]===','));
      // Separate adjacent statements after a block, including an empty body.
      // Object values, calls, type assertions and the rest of a compound statement stay attached.
      const nextStatement=js&&afterBlock&&word.test(item)&&
        !/^(?:else|catch|finally|while|in|of|instanceof|as|satisfies)$/.test(item);
      const before=split||force||close||sqlBreak||nextStatement||part.clause?.multi;
      if(!before&&(!space&&(
          block||last===','||last===';'||last===':'&&(js||py&&!brackets)||
          item==='('&&/^(?:if|for|foreach|while|switch|catch|with)$/.test(last)&&!py||
          item==='{'&&last===')'||last==='}'&&/^(?:else|catch|finally|while)$/.test(item))))space=' ';
      add(item,pad,before);
      force=false;split=false;
      if(part.multi){depth++;force=true;}
      if(js&&/^(?:var|let|const)$/.test(item)&&parens===0)declaration=depth;
      if(item===','&&(part.parent?.multi||js&&s.length>100&&declaration===depth&&
        !parens&&!brackets&&!part.parent?.commas))split=true;
      if(py&&item==='lambda'&&!part.nested)lambda=true;
      if(item===':'&&compound&&continued===0&&!part.nested&&!inSuite&&!lambda){
        if(!parts[i+1]||parts[i+1].comment)suite=true;
        else {depth++;inSuite=true;split=true;}
      }
      if(item==='(')parens++;
      if(item===')')parens--;
      if(item==='[')brackets++;
      if(item===']')brackets--;
      if(item===';'&&!parens&&!brackets){split=true;declaration=-1;}
      if(depth>16||spans.length>300)return exact;
      afterBlock=!!open?.block;
      last=item;
    }
    spans.push(current+trailing);
    const display=spans.join(eol||'\n')+eol;
    total+=display.length;
    if(total>limit*1.65||rows.length+spans.length>1800)return exact;
    for(let i=0;i<spans.length;i++)rows.push(index+1);
    pieces.push(display);
  }
  const text=pieces.join('');
  return text===source?exact:{text,rows};
}

const viewRoot = 'ui://native-execution/';
const viewVersion = 'v4/';
const uri = `${viewRoot}${viewVersion}raw-view.html`;
export const rawViewUri = uri;
export const latestViewUri = `${viewRoot}v5/latest.html`;
export const appMimeType = 'text/html;profile=mcp-app';
const runtimes = ['python', 'powershell', 'bun'];
const runtimeUris = new Map(runtimes.map(runtime =>
  [runtime, `${viewRoot}${viewVersion}raw-view-${runtime}.html`]));
const legacyUris = new Set(['', 'v2/', 'v3/', viewVersion].flatMap(version => [
  `${viewRoot}${version}raw-view.html`,
  ...runtimes.map(runtime => `${viewRoot}${version}raw-view-${runtime}.html`),
]));
const viewRuntimes = new Map([[uri, 'javascript'], [latestViewUri, 'javascript'],
  ...Array.from(runtimeUris, ([runtime, address]) => [address, runtime])]);
const resources = [{uri:latestViewUri, mimeType:appMimeType, name:'Код и вывод'}];
const fencedBlock = /^(`{3,})([a-z0-9][a-z0-9_+-]{0,23})\n((?:[\s\S]*\n)?)\1$(?![\s\S])/;
const imageMime = /^image\/(?:png|jpeg|gif|webp)$/;
const audioMime = /^audio\/(?:wav|x-wav|mpeg|mp4|ogg|flac|webm)$/;
const imageData = /^[a-zA-Z0-9+/]+={0,2}$/;
const receiptUri = /^data:application\/json;base64,[a-zA-Z0-9+/]+={0,2}$/;
const previewNotice = /^(?:Показано [0-9\u00a0\u202f]+ из [0-9\u00a0\u202f]+ строк\.(?: |$))?(?:Полный (?:текст|вывод): \x60report-[a-f0-9]{32}\x60\.)?$/;
const viewFiles = [
  'native-raw-view.html',
  'highlight.min.js',
  'highlight-powershell.min.js',
  'highlight-scientific.js',
  'native-archive-view-ui.js',
  'native-code-mode-link-ui.js',
  'native-batch-tabs-ui.js',
  'native-workbench-ui.js',
  'native-workbench.css',
];
const compiledViewFile = /^native-widget-client-[a-f0-9]{64}\.js$/;
let cachedPage;
let watchingViewFiles;
const widgetScriptStart = '<script type="module">';

function watchViewFiles() {
  try {
    const watcher = watch(new URL('.', import.meta.url), {persistent:false}, (_event, name) => {
      if (!name || viewFiles.includes(name) || compiledViewFile.test(name)) cachedPage = undefined;
    });
    watcher.once('error', () => {
      watchingViewFiles = false;
      cachedPage = undefined;
      watcher.close();
    });
    return true;
  } catch {
    return false;
  }
}

export function nativeWidgetScript(page) {
  const scriptStart = page.lastIndexOf(widgetScriptStart);
  const end = page.lastIndexOf('</script>');
  const start = scriptStart + widgetScriptStart.length;
  if (scriptStart < 0 || end <= start) throw Error('Native widget script is missing');
  const source = page.slice(start, end);
  const fingerprint = createHash('sha256').update(source).digest('hex');
  const asset = new URL(`./native-widget-client-${fingerprint}.js`, import.meta.url);
  return {start, end, source, asset};
}

async function useCompiledWidgetScript(page) {
  const {start, end, asset} = nativeWidgetScript(page);
  const compact = await readFile(asset, 'utf8').catch(() => undefined);
  if (!compact?.trim() || /<\/script/i.test(compact)) return page;
  return page.slice(0, start) + compact + page.slice(end);
}

export function descriptiveTitle(value) {
  if (typeof value !== 'string') return;
  const title = value.trim();
  if (title && !/^(?:native\s+)?(?:js|javascript|node(?:[ .]?js)?|python|powershell|bun)$/i.test(title)) return title;
}

const activeCellViews = new Map();

export function executionViewScope(meta) {
  const thread = meta?.threadId ?? meta?.['codex/sandbox-state']?.threadId ?? meta?.['codex/sandbox-state-meta']?.threadId;
  if (typeof thread !== 'string' || !/^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(thread)) return;
  return createHash('sha256').update(thread.toLowerCase()).digest('hex').slice(0, 32);
}

export function beginExecutionView(meta, parent) {
  const scope = executionViewScope(meta);
  if (!scope) return;
  const current = performance.timeOrigin + performance.now();
  if (!parent) return {order:[scope, current]};
  const key = scope + ':' + parent;
  const wave = activeCellViews.get(key) ?? {rank:current, active:0};
  activeCellViews.set(key, wave);
  ++wave.active;
  // Only overlapping requests in the same cell share a rank.
  let finished = false;
  return {
    order:[scope, wave.rank],
    finish() {
      if (finished) return;
      finished = true;
      if (--wave.active === 0) activeCellViews.delete(key);
    },
  };
}

export function isLegacyExecutionView(address) {
  return legacyUris.has(address);
}

export const rawCardByteLimit = 48 * 1024;
export const readableOutputByteLimit = 8 * 1024;
export const historyResultBytes = 64 * 1024;

// Bound the view to this invocation. A source reference identifies code, not its
// arguments. Never enumerate the environment, resolve stored values, or echo a
// generated launcher. This projection belongs to the UI, not tool content.
export const argumentViewKey = 'native-execution/arguments';
const sensitiveName = /pass(?:word|wd|phrase)?|pwd|token|secret|credential|auth|cookie|bearer|headers?|session|api[-_.]?key|key[-_.]?file|private[-_.]?key|access[-_.]?key|signature|(?:^|[-_.])(?:pin|key|cert|jwt|otp|dsn|sig)(?:$|[-_.])|парол|токен|секрет|ключ/iu;
const sensitiveText = /(?:\b(?:bearer|basic|digest)\s|(?:^|[/?#;&\s])(?:auth\w*|key|sig|token|pwd|password|secret|access[-_]token|api[-_]key)\s*[:=]|:\/\/|[?&#][^/\s]*=|@|-----BEGIN |(?:sk-|github_pat_|gh[pousr]_|xox[baprs]-|AKIA)[\w-]{8}|eyJ[\w-]{10,}\.|[\p{Cc}\p{Cf}\p{Zl}\p{Zp}])/iu;
const ordinaryOption = /^(?:--?|\/)(?:in|out|input|output|file|dir|path|root|target|source|format|type|mode|name|lang|language|count|limit|start|end|offset|page|size|width|height|version|color|config|project|cwd|threads|jobs|encoding|timeout|sort|order|filter|pattern|prefix|suffix|index|range|from|to|step|tag|label|value|scale|i|o|n)$/iu;
const hiddenValue = '•••';

function publicArgument(value) {
    if (value == null || typeof value === 'boolean' || typeof value === 'number') return String(value);
    if (Array.isArray(value)) return 'массив · ' + value.length;
    if (typeof value !== 'string') return 'объект';
    if (value.length > 4000 || sensitiveText.test(value) || /^\s*[\[{]/u.test(value) ||
        /^(?:[a-zA-Z0-9_+/=-]{24,}|[^\s]{36,})$/u.test(value) && !/[\\/.]/u.test(value)) return hiddenValue;
    return !value || /^\s|\s$|["']/u.test(value) ? JSON.stringify(value) : value;
}

export function argumentView(request) {
    if (!request || request.op || request.values || request.job_id || request.job_ids ||
        !(typeof request.code === 'string' || typeof request.script_path === 'string' ||
          (request.edit?.ref && request.edit.run !== false && !['show','find','diff','history','export'].includes(request.edit.action))) ||
        (request.output_format === 'raw_view' && typeof request.script_path === 'string')) return;
    const argv = Array.isArray(request.args) ? request.args : [];
    if (argv.length > 128 || argv.some(v=>typeof v!=='string' || v.length>4000) ||
        (Array.isArray(request.load_values) && request.load_values.length>16)) return;
    if (!argv.length && !request.inputs && !request.load_values && !request.load_parts && !request.load_versions) return;
    const kv = value => value && typeof value === 'object' && !Array.isArray(value) ? value : {};
    const inputs = kv(request.inputs);
    const versions = kv(request.load_versions);
    const parts = kv(request.load_parts);
    const names = new Set([...Object.keys(inputs), ...(Array.isArray(request.load_values) ? request.load_values : []),
        ...Object.keys(versions), ...Object.keys(parts)]);
    const count = argv.length + names.size;
    if (!count || names.size > 16) return;
    const rows = [];
    let bytes = 64;
    function add(key, value) {
        const row = [key, value];
        const n = Buffer.byteLength(JSON.stringify(row)) + 1;
        if (bytes + n > 8192) return false;
        bytes += n;
        rows.push(row);
        return true;
    }
    let maskNext = false;
    for (let i = 0; i < argv.length; i++) {
        const v = argv[i];
        const option = typeof v === 'string' && /^(--?[A-Za-z][\w.-]*|\/[\w.-]+)([=:])(.*)$/su.exec(v);
        let shown;
        if (maskNext) {
            shown = hiddenValue;
            maskNext = false;
        } else if (option) {
            const [,key,sep,value] = option;
            shown = key + sep + (ordinaryOption.test(key) && !sensitiveName.test(key) ? publicArgument(value) : hiddenValue);
        } else if (typeof v === 'string' && /^(--?[A-Za-z][\w.-]*|\/[A-Za-z][\w.-]*)$/u.test(v)) {
            const secret = sensitiveName.test(v) || /^-(?:p|H|u|k|P)$/u.test(v);
            maskNext = secret || (!ordinaryOption.test(v) && !/^(?:--(?:verbose|quiet|debug|force|dry-run|json|help|strict)|-[qvf])$/u.test(v)
                && !/^-{1,2}[a-z]/iu.test(String(argv[i+1] ?? '')));
            shown = /^-[pPHuk].+/u.test(v) && !ordinaryOption.test(v) ? hiddenValue : publicArgument(v);
        } else {
            shown = typeof v === 'string' && (sensitiveName.test(v.split(/[=:]/u,1)[0]) && /[=:]/u.test(v) ||
                /^-[pPHuk].+/u.test(v)) ? hiddenValue : publicArgument(v);
        }
        if (!add(i+1,shown)) {
            // A long value must not hide every following argument.
            if (!add(i+1,'… (' + v.length + ' симв.)')) break;
        }
    }
    for (const key of names) {
        if (typeof key !== 'string' || !/^[\p{L}_][\p{L}\p{N}_.-]{0,79}$/u.test(key)) continue;
        const pinned = Number.isSafeInteger(versions[key]) ? ' · v'+versions[key] : '';
        const value = sensitiveName.test(key) ? hiddenValue : Object.hasOwn(inputs,key) ? publicArgument(inputs[key])
            : (Object.hasOwn(parts,key) ? 'часть из памяти' : 'из памяти') + pinned;
        if (!add(key,value)) break;
    }
    return {count,rows};
}

// Only display sources in a Report. RAW, raw_view, command fences and
// immutable revision records always carry the original user bytes.
export function reportCodeBlock(code,language,literal=false) {
  const format=literal?language:({node:'javascript',nodejs:'javascript','node.js':'javascript',bun:'javascript',js:'javascript',ts:'typescript',py:'python',ps1:'powershell',pwsh:'powershell',jl:'julia',cs:'csharp',wat:'wasm'})[String(language).toLowerCase()]??language;
  return codeBlock(literal?code:layoutSource(code,language).text,format);
}
export function reportCodeFence(original) {
  if(typeof original!=='string'||original.length>49152)return original;
  const match=fencedBlock.exec(original);
  return match?reportCodeBlock(match[3],match[2]):original;
}

export function codeBlock(code, language) {
  // Source and output can themselves contain Markdown fences.
  const tick = String.fromCharCode(96);
  let width = 3;
  for (const match of code.matchAll(new RegExp(tick + '{3,}', 'g'))) {
    width = Math.max(width, match[0].length + 1);
  }
  const fence = tick.repeat(width);
  const tag = typeof language === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_+-]{0,23}$/.test(language) ? language.toLowerCase() : 'text';
  return fence + tag + '\n' + code + (code.endsWith('\n') || !code ? '' : '\n') + fence;
}

// A compact revision always points to the exact fenced source of this
// very reply. Do not infer a script from stdout or from the latest branch.
export function codeFromRawRevision(revision, raw) {
  const text = raw?.source;
  const units = revision?.units;
  if (revision?.from_raw !== true || typeof text !== 'string' ||
      !Number.isSafeInteger(units) || units < 0) return;
  const start = /^(\x60{3,})([a-z]{1,16})\n/u.exec(text);
  if (!start || start[2] !== revision.language || units > text.length - start[0].length) return;
  if (!revisionLanguages.includes(start[2])) return;
  const code = text.slice(start[0].length, start[0].length + units);
  const gap = !code || code.endsWith('\n') ? '' : '\n';
  if (text.slice(start[0].length + units) !== gap + start[1]) return;
  let width = 3;
  for (const match of code.matchAll(/\x60{3,}/gu)) width = Math.max(width, match[0].length + 1);
  if (width === start[1].length) return code;
}

const hostClippingMarker = /…([1-9]\d*) chars truncated…/;

export function truncatedMcpEnvelope(result, reviver) {
  if (result?._meta || result?.structuredContent !== undefined || result?.content?.length !== 1) return;
  const [block] = result.content;
  const text = block?.type === 'text' && block.text;
  if (typeof text !== 'string' || !text.startsWith('{"content":[') || !hostClippingMarker.test(text)) return;
  // Older App Server items can carry the shortened MCP result as a text envelope.
  let decoded;
  try { decoded = JSON.parse(text, reviver); }
  catch { return; }
  if (!Array.isArray(decoded?.content)) return;
  const clipped = decoded.content.find(part =>
    part?.type === 'text' && typeof part.text === 'string' && hostClippingMarker.test(part.text));
  if (!clipped) return;
  return {decoded, omittedChars:Number(hostClippingMarker.exec(clipped.text)[1])};
}

export function truncatedNativeResult(item, {reviver, requireNodeRaw = false} = {}) {
  const result = item.result;
  const envelope = truncatedMcpEnvelope(result, reviver);
  if (!envelope) return;
  const {decoded} = envelope;
  const meta = decoded._meta;
  const resourceUri = meta?.ui?.resourceUri;
  const knownView = viewRuntimes.has(resourceUri) || isLegacyExecutionView(resourceUri);
  if (knownView && !requireNodeRaw) return decoded;

  // A shortened Node RAW result has no widget URI. Match the recorded input
  // and stock REPL metadata before treating its text as a saved MCP envelope.
  const {code, output_format:format, title, language} = item.arguments ?? {};
  if (item.server !== 'native_js' || item.tool !== 'js' || language !== undefined ||
      format !== 'raw' || typeof code !== 'string' || typeof decoded.isError !== 'boolean' ||
      (!knownView && decoded.isError !== result.isError)) return;
  const duration = meta?.['codex/nodeReplExecutionDurationMs'];
  const elapsed = JSON.isRawJSON(duration) ? Number(duration.rawJSON) : duration;
  if (!Number.isFinite(elapsed) || elapsed < 0 ||
      meta['native-execution/raw']?.source !== codeBlock(code, 'javascript')) return;
  if (typeof title === 'string' && title.trim() &&
      meta['native-execution/title'] !== title.trim().slice(0, 300)) return;
  return decoded;
}

function delimitedRows(source, separator, maxRows, partial = false) {
  const rows = [];
  let fields = [];
  let start = source.charCodeAt(0) === 0xfeff ? 1 : 0;
  for (let offset = start; offset < source.length;) {
    if (source[offset] === '"') {
      let quote = source.indexOf('"', offset + 1);
      while (quote >= 0 && source[quote + 1] === '"') quote = source.indexOf('"', quote + 2);
      if (quote < 0) return partial ? rows : undefined;
      offset = quote + 1;
    } else {
      while (offset < source.length) {
        const character = source[offset];
        if (character === separator || character === '"' || character === '\r' || character === '\n') break;
        offset++;
      }
    }

    fields.push([start, offset]);
    if (fields.length > 512) return;
    const next = source[offset];
    if (next === separator) {
      if (fields.length === 512) return;
      start = ++offset;
      if (offset === source.length && !partial) rows.push([...fields, [offset, offset]]);
      continue;
    }
    if (next === undefined) {
      if (!partial) rows.push(fields);
      break;
    }
    if (next !== '\n' && !(next === '\r' && source[offset + 1] === '\n')) return partial ? rows : undefined;
    rows.push(fields);
    if (rows.length === maxRows) break;
    fields = [];
    offset += next === '\r' ? 2 : 1;
    start = offset;
  }
  return rows;
}

function delimitedType(value) {
  const field = value.replace(/^"|"$/g, '').trim();
  if (/^[+-]?\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?$/.test(field)) return 'number';
  if (/^(?:true|false|null)$/i.test(field)) return 'literal';
  if (value.startsWith('"') || /^\d{4}-\d{2}-\d{2}(?:T\S+)?$/.test(field)) return 'string';
}

function delimitedSeparator(source) {
  const sample = source.slice(0, 16384);
  const firstLine = sample.split(/\r?\n/, 1)[0];
  if (!/[,;\t]/.test(firstLine)) return;
  for (const separator of ['\t', ';', ',']) {
    if (!firstLine.includes(separator)) continue;
    const rows = delimitedRows(sample, separator, 16, sample.length < source.length);
    if (!rows || rows.length < 2) continue;
    const header = rows[0].map(([start, end]) => sample.slice(start, end).replace(/^"|"$/g, '').trim());
    if (header.length < 2 || rows.some(row => row.length !== header.length)) continue;
    if (!header.every(field => field.length <= 128 && /^[\p{L}_][\p{L}\p{N}\p{M}_ .%/()#-]*$/u.test(field))) continue;
    if (separator === '\t' || rows[0].every(([start]) => sample[start] === '"') ||
        rows.slice(1).some(row => row.some(([start, end]) => {
          const type = delimitedType(sample.slice(start, end));
          return type === 'number' || type === 'literal';
        }))) return separator;
  }
}

export function markupOutputLanguage(source) {
  let document = source.trim();
  if (/^(?:<\?xml[\s?]|#< CLIXML\r?\n)/.test(document)) return 'xml';
  if (!document.startsWith('<')) return;

  // Comments and processing instructions can surround the root in an XML document.
  while (document.startsWith('<!--') || document.startsWith('<?')) {
    const close = document.startsWith('<!--') ? '-->' : '?>';
    const end = document.indexOf(close, close.length + 1);
    if (end === -1) return;
    document = document.slice(end + close.length).trimStart();
  }
  if (/^(?:<!doctype\s+html\b|<html(?:\s|>))/i.test(document)) return 'html';
  const root = /^<([a-zA-Z_][\w.:-]*)(?:\s|\/?>)/.exec(document);
  if (!root) return;

  while (document.endsWith('-->') || document.endsWith('?>')) {
    const comment = document.endsWith('-->');
    const open = comment ? '<!--' : '<?';
    const close = comment ? '-->' : '?>';
    const from = document.lastIndexOf(open, document.length - open.length - close.length);
    if (from === -1 || document.indexOf(close, from + open.length) !== document.length - close.length) return;
    document = document.slice(0, from).trimEnd();
  }
  const closing = document.lastIndexOf('</');
  if ((closing >= 0 && document.endsWith('>') && document.slice(closing + 2, -1).trimEnd() === root[1])
      || /^<(?:[^<>"']|"[^"]*"|'[^']*')+\/>$/.test(document)) return 'xml';
}

const gitGraphCommit = /^([ |/\\]*\*(?:[-.]+)?[ \t]+)([a-f0-9]{7,64})(?=[ \t\r]|$)/i;

export function outputLanguage(source) {
  const value = source.trim();
  if (!value || value.slice(0,8192).includes('\0')) return 'text';
  if (nodeDiagnostic(value)) return 'text';
  if ((value.startsWith('{') && value.endsWith('}')) || (value.startsWith('[') && value.endsWith(']'))) {
    if (value.length <= 2 * 1024 * 1024) {
      try { JSON.parse(value); return 'json'; } catch { /* Check other formats below. */ }
    }
  }
  const gitDiffHeader = /^diff --(?:git|cc|combined) \S/;
  if (gitDiffHeader.test(value) ||
      /^(?:--- [^\n]+\r?\n\+\+\+ |@@ -\d+(?:,\d+)? \+\d+|@@@+ (?:-\d+(?:,\d+)? ){2,}\+\d+(?:,\d+)? @@@+(?:\s|$))/.test(value)) return 'diff';
  const markup = markupOutputLanguage(value);
  if (markup) return markup;
  // Sample syntax-bearing lines without guessing from the language of the command that printed them.
  let head = value.slice(0,16384);
  let lines = head.split(/\r?\n/,80);
  const has = pattern => lines.some(line => pattern.test(line));
  // Require an actual start line, not the word HTTP in a diagnostic.
  if (/^(?:HTTP\/(?:[12](?:\.\d)?|3) [1-5]\d\d(?:[ \t][^\r\n]*)?|(?:GET|POST|HEAD|PUT|DELETE|OPTIONS|PATCH) \S+ HTTP\/[123](?:\.\d)?)$/u.test(lines[0])) return 'http';
  const logLine=/^\[?\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?\]?[ \t]+\[?(?:TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)\]?(?:[ \t:]|$)/iu;
  if (logLine.test(lines[0]) && lines.slice(1).some(line=>logLine.test(line))) return 'log';
  if (/^(?:commit [0-9a-f]{7,64}(?:\s|$)|From [0-9a-f]{40,64} Mon Sep 17 00:00:00 2001\r?$)/i.test(lines[0]) &&
      has(gitDiffHeader)) return 'diff';
  if (gitGraphCommit.test(lines[0])) return 'git-log';
  if (value.length <= 2 * 1024 * 1024 && /^[\[{][^\r\n]*[\]}][ \t]*\r?\n/.test(value)) {
    let records = 0;
    for (const raw of value.split(/\r?\n/)) {
      const line = raw.trim();
      if (!line) continue;
      if (!/^[\[{]/.test(line)) { records = 0; break; }
      try { JSON.parse(line); records++; } catch { records = 0; break; }
    }
    if (records >= 2) return 'jsonl';
  }
  const fence = /^(?:\x60{3,}|~{3,})[\w+-]*[ \t]*$/;
  const heading = /^#{1,6}[ \t]+\S/;
  const yamlMapping = /^\s*(?:-\s+)?[\p{L}_][\p{L}\p{M}\p{N}_.-]*:(?:\s|$)/u;
  if (/^---[ \t]*$/.test(lines[0])) {
    const closing = lines.findIndex((line, index) => index > 1 && /^---[ \t]*$/.test(line));
    if (closing > 0 && lines.slice(1, closing).some(line => yamlMapping.test(line))) {
      const body = lines.slice(closing + 1).filter(line => /\S/.test(line));
      if (heading.test(body[0] ?? '') && !yamlMapping.test(body[1] ?? '')) return 'markdown';
    }
  }
  if (fence.test(lines[0]) || (heading.test(lines[0]) && has(fence))) return 'markdown';
  const yamlOpening = lines.find(line => /\S/.test(line) && !/^\s*#/.test(line)) ?? '';
  const yamlHeader = /^(?:---[ \t]*(?:#.*)?$|%YAML[ \t]+\d+\.\d+\b)/.test(yamlOpening);
  const yamlBlockScalar = /^ *(?:-[ \t]+)?[\p{L}_][\p{L}\p{M}\p{N}_.-]*:[ \t]+[|>](?:[1-9][+-]?|[+-][1-9]?)?[ \t]*(?:#.*)?$/u;
  // Code inside a YAML block scalar belongs to the data document.
  if ((yamlHeader && has(yamlMapping)) ||
      (yamlMapping.test(yamlOpening) && has(yamlBlockScalar))) return 'yaml';
  if (head.includes('"""') || head.includes("'''")) {
    const key = /(?:[A-Za-z0-9_-]+|"(?:[^"\\]|\\.)*"|'[^']*')/.source;
    const path = key + '(?:[ \\t]*\\.[ \\t]*' + key + ')*';
    const assignment = new RegExp('^[ \\t]*' + path + '[ \\t]*=[ \\t]*');
    const table = new RegExp('^[ \\t]*(?:\\[\\[' + path + '\\]\\]|\\[' + path + '\\])[ \\t]*(?:#.*)?$');
    const literalStart = new RegExp(assignment.source + "(?:\"\"\"|''')");
    const literal = lines.findIndex(line => literalStart.test(line));
    if (literal > 0) {
      const preamble = lines.slice(0, literal).filter(line => /\S/.test(line) && !/^[ \t]*#/.test(line));
      const first = preamble[0] ?? '';
      const typed = /^(?:true|false|\d{4}-\d{2}-\d{2})(?:[ \t]*(?:#.*)?)$/;
      // A bare triple-quoted assignment is also Python. Require a TOML preamble.
      if ((table.test(first) || assignment.test(first)) &&
          preamble.some(line => table.test(line) || (assignment.test(line) && typed.test(line.replace(assignment, ''))))) return 'toml';
    }
  }
  const openingFence = /^[ \t]{0,3}(\x60{3,}|~{3,})[ \t]*(?:[\w#+.-]+(?:[ \t][^\r\n]*)?)?$/;
  if (openingFence.test(lines[0])) return 'markdown';
  const fenceIndex = lines.findIndex((line, index) => index > 0 && openingFence.test(line));
  const marker = fenceIndex < 0 ? '' : openingFence.exec(lines[fenceIndex])[1];
  const preamble = marker ? lines.slice(0, fenceIndex) : [];
  const pythonString = /^[ \t]*(?:(?:\w+(?:[ \t]*:[^=\r\n]+)?[ \t]*=|return)[ \t]*)?[rubf]{0,2}(?:"""|''')/i;
  const embeddedCode = marker !== '' && !preamble.some(line => pythonString.test(line)) && lines.slice(fenceIndex + 1).some(line => {
    const closing = /^[ \t]{0,3}(\x60{3,}|~{3,})[ \t]*$/.exec(line)?.[1];
    return closing && closing[0] === marker[0] && closing.length >= marker.length;
  });
  if (embeddedCode) {
    // The example is part of the document. Only its preamble can identify an outer script.
    lines = preamble;
    head = lines.join('\n');
  }
  if (/^>>> /.test(head)) return 'python-repl';
  if (/^#![^\n]*\b(?:ba|da|k|z)?sh\b/.test(head)) return 'bash';
  // A printed file may be returned without a language hint. Require syntax,
  // never infer from the program that happened to read the file.
  if (/^#![^\n]*\bRscript\b/u.test(head) ||
      has(/^\s*[A-Za-z.][\w.]*\s*<-\s*(?:c|list|function|read\.csv|data\.frame|matrix|seq|tibble)\s*\(/u)) return 'r';
  if (/^#![^\n]*\bjulia\b/u.test(head) ||
      has(/^\s*using\s+(?:LinearAlgebra|Statistics|DataFrames|JuMP|CSV|Plots|Dates|Pkg)\s*(?:,|:|$)/u) ||
      /^\w+\s*=\s*\[[^\r\n\]]+\];[^\r\n]{0,300}\bprintln\(/u.test(head)) return 'julia';
  if (/^#![^\n]*\boctave(?:-cli)?\b/u.test(head) ||
      has(/^\s*(?:pkg\s+load\s+\w+|endfunction\b|unwind_protect\b)/u)) return 'octave';
  if (has(/^\s*function\s+(?:\w+|\[[\w ,]+\])\s*=\s*\w+\s*\(/u) ||
      /^[a-zA-Z]\w*\s*=\s*\[[\d.,\t ;+-]+\];\s*(?:[^\r\n]{0,300};\s*)?(?:fprintf|disp)\(/u.test(head)) return 'matlab';
  if (/^#![^\n]*\blua(?:5\.\d)?\b/u.test(head) ||
      has(/^\s*local\s+(?:function\s+\w+\s*\(|[a-zA-Z_]\w*(?:\s*,\s*\w+)*\s*=\s*(?:require\s*[(\x22']|[^\r\n;]{1,200};\s*(?:local\s+|print\()))/u)) return 'lua';
  if (/^\(module(?:\s+\$[^\s()]+)?\s+\((?:func|type|import|export|memory|table|global)\b/u.test(head))return 'wasm';
  if (/^\{\s*(?:const|let|var)\s+[A-Za-z_$][\w$]*\s*=(?!=)/u.test(head))return 'javascript';
  if (/^(?:(?:int|long|double|decimal|var|string|bool)\s+\w+\s*=[^;\n]+;\s*)?(?:System\.)?Console\.Write(?:Line)?\s*\(/u.test(head))return 'csharp';
  // A single-quoted mapping in the output of print() has no JSON grammar.
  // Treat it as a literal only. Never evaluate the printed representation.
  if (value.length <= 49152 && /^\[\s*\{\s*'(?:[^'\\\r\n]|\\.)+'\s*:\s*\S/u.test(head) &&
      /\}\s*\]$/u.test(value) && !/(?:^|[,:[])\s*(?:true|false|null|undefined)\b/u.test(head)) return 'python';
  if (value.length <= 49152 && /^\{\s*'(?:[^'\\\r\n]|\\.)+'\s*:\s*\S/u.test(head) &&
      value.endsWith('}') && !/(?:^|[,:[])\s*(?:true|false|null|undefined)\b/u.test(head)) return 'python';
  if (has(/^\s*import\s+[\w.]+(?:\s+as\s+\w+)?(?:\s*,\s*[\w.]+(?:\s+as\s+\w+)?)*\s*;\s*(?:print\(|[\w.]+\s*(?:=|\())/u)) return 'python';
  if (/^#![^\n]*\bpython(?:[23](?:\.\d+)?)?\b/.test(head) ||
      /^Traceback \(most recent call last\):\r?\n/.test(head) ||
      has(/^\s*(?:(?:async\s+)?def\s+\w+\([^)]*\)(?:\s*->[^:]+)?:|class\s+\w+(?:\([^)]*\))?:|from\s+\.*\w+(?:\.\w+)*\s+import\s+\w+)/) ||
      has(/^\s*(?:with\s+open\(.+\)\s+as\s+\w+:|if\s+__name__\s*==\s*['"]__main__['"]\s*:)/) ||
      has(/^\s*(?:import\s+(?:[a-zA-Z_]\w*\.)*[a-zA-Z_]\w*(?:\s+as\s+\w+)?\s*$|print\(.*\)\s*(?:#.*)?$|raise\s+\w+(?:Error|Exception)\s*\()/)) return 'python';
  if (has(/^\s*(?:#requires\s+-|(?:\[pscustomobject\]\s*)?@\{|(?:\[CmdletBinding\(\)\]\s*)?param\s*\(\s*(?:\[|\$)|\$[\w:]+(?:\.\w+)?\s*(?:[+?-]?=)|function\s+\w+-\w+)/i) ||
      has(/^\s*(?:\$(?:env|global|script|local|using):[\w]+\b|\$[\w.]+\s*\|\s*(?:[%?]\s*\{|[a-z]+-[a-z]\w*))/i) ||
      has(/^\s*\[[a-z_]\w*(?:\.[a-z_]\w*)*\]::[a-z_]\w*\b/i) ||
      has(/^\s*&\s+(['"])[^'"\r\n]+\.(?:exe|ps1|cmd|bat)\1(?:\s|$)/i) ||
      has(/^\s*(?:Get|Set|Test|Write|Invoke|Find|New|Import|Sort|Select|Where|ForEach|ConvertTo|ConvertFrom|Resolve|Join|Start|Stop|Copy|Move|Remove|Measure|Format|Out|Read|Compare|Add|Export|Clear)-[a-z]\w*\b(?=[ \t]+[^\s:]|[ \t]*[|;])/i) ||
      has(/^\s*(?:Get-(?:ChildItem|Command|Date|History|Host|Location|Module|Process|Service)|Clear-Host|Pop-Location)[ \t]*$/i)) return 'powershell';
  if (has(/^\s*(?:set\s+-[euxo]+|export\s+[A-Za-z_]\w*=|(?:if|elif)\b.*;\s*then\b|(?:for|while)\b.*;\s*do\b)/)) return 'bash';
  if (/^(?:SELECT\s+[\s\S]{0,1024}?(?:\bFROM\s+\S+|;\s*$)|WITH\s+\w+\s+AS\s*\(|INSERT\s+INTO\s+\S+|UPDATE\s+\S+\s+SET\b|(?:CREATE|ALTER)\s+(?:OR\s+REPLACE\s+)?(?:TABLE|VIEW|INDEX|FUNCTION)\s+\S+|DELETE\s+FROM\s+\S+)/i.test(head)) return 'sql';
  if (has(/^\s*using\s+System(?:\.[\w.]+)?\s*;/) ||
      has(/^\s*(?:(?:public|internal|private)\s+)?(?:record|struct)\s+\w+\s*\(/)) return 'csharp';
  if (has(/^\s*(?:package\s+\w+\s*$)/) && has(/^\s*(?:func\s+[\w(]|import\s*(?:\(|"))/)) return 'go';
  if (has(/^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+\w+\s*(?:<[^>]+>)?\s*\(/) ||
      has(/^\s*use\s+(?:std|crate|super|self)::[\w{]/)) return 'rust';
  if (has(/^\s*#\s*include\s*[<"]\S+/)) {
    return has(/^\s*(?:#\s*include\s*<(?:iostream|vector|string|memory|algorithm)>|using\s+namespace\s+\w+;)/) ||
      /\bstd::\w+/.test(head) ? 'cpp' : 'c';
  }
  if (has(/^\s*(?:export\s+)?(?:const|let|var)\s+(?:\[[^\]\r\n]{1,520}\]|\{[^}\r\n]{1,520}\})\s*=(?!=)/u)) return 'javascript';
  if (has(/^\s*(?:export\s+)?(?:(?:declare\s+)?(?:interface|enum)\s+\w[^={]*\{|type\s+\w+(?:<[^>]+>)?\s*=|(?:const|let|var)\s+\w+\s*:\s*[^=\n]+\s*=)/) ||
      has(/^\s*(?:import|export)\s+type\s+(?:[{*]|[\w$]+\s*(?:,|from\s+['"]))/) ||
      has(/^\s*(?:import|export)\s+\{\s*(?:[^}]*,\s*)?type\s+[\w$]+(?:\s+as\s+[\w$]+)?\s*[,}]/) ||
      /^[ \t]*(?:export[ \t]+(?:default[ \t]+)?)?(?:(?:async|declare)[ \t]+)?function\b[ \t]*\*?[ \t]*[\w$]+[ \t]*<\s*(?:const\s+)?[A-Za-z_$][\w$]*(?:\s*[,=>]|\s+extends\b)/m.test(head) ||
      has(/^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+\w+\((?:[^)]*:\s*[^)]+\)|[^)]*\)\s*:\s*[\w{\[])/)) return 'typescript';
  if (has(/^\s*(?:(?:export\s+(?:default\s+)?)?(?:async\s+)?function(?:\*)?\s+[\w$]+\s*\(|(?:export\s+)?(?:const|let|var)\s+[\w$]+\s*=|(?:import|export)\s+(?:\{[^}]*\}|[\w$]+|\*\s+as\s+\w+)\s+from\s+['"]|import\s*['"]|export\s+default\s+(?:[\w$]+|[\[{'"`])|(?:console|nodeRepl)\.\w+\(|module\.exports\s*=)/) ||
      /^\{\s*[a-zA-Z_$][\w$]*\s*:\s*\S/.test(head)) return 'javascript';
  if (/^(?:@(?:charset|import)\s+['"]|@(?:media|supports|keyframes)\b|[.#:\w][^\r\n{}]{0,100}\{\s*(?:--[\w-]+|[a-z][a-z-]*)\s*:[^{}\r\n]+(?:[;}\n]|\r\n))/.test(head)) return 'css';
  const configOpening = lines.find(line => /\S/.test(line) && !/^[ \t]*[#;]/.test(line)) ?? '';
  const configSection = /^\s*\[\[?[\w .-]+\]?\]\s*(?:[#;].*)?$/;
  const configAssignment = /^[ \t]*[\w.-]+[ \t]*=[ \t]*\S/;
  const jsonObjectAssignment = /^[ \t]*[\w.-]+[ \t]*=[ \t]*\{[ \t]*"(?:[^"\\]|\\.)*"[ \t]*:/;
  const startsWithConfig = configSection.test(configOpening) || configAssignment.test(configOpening);
  const containsJsonAssignment = has(jsonObjectAssignment);
  if (startsWithConfig && !containsJsonAssignment) {
    if (has(/^\s*[\w.-]+\s*=\s*\{\s*[\w.-]+\s*=.*\}\s*(?:#.*)?$/)) return 'toml';
    const assignments = lines.filter(line => configAssignment.test(line));
    // Headerless assignments are common in logs. Require config rows or a multiline value.
    const configRows = lines.every(line => !line.trim() || /^[ \t]*(?:[#;]|[\w.-]+[ \t]*=)/.test(line));
    const multilineValue = assignments.some(line => /=[ \t]*(?:\[[^\]]*$|"""|''')/.test(line));
    if (assignments.length && (has(configSection) || assignments.length >= 2 && (configRows || multilineValue))) {
      // Numbers and booleans occur in INI too. A bare word or path
      // outside a multiline value rules out TOML.
      const bareIniValue = /^[ \t]*[\w.-]+[ \t]*=[ \t]*(?!(?:true|false|inf|nan)[ \t]*(?:#|$))[\p{L}_]/u;
      if (!multilineValue && assignments.some(line => bareIniValue.test(line))) return 'ini';
      return assignments.some(line => /^\s*[\w.-]+\s*=\s*(?:["'\[]|true\b|false\b|\d{4}-\d{2}-\d{2}\b|[-+]?\d[\d_.]*(?:\s*(?:#.*)?$))/.test(line)) ||
        has(/^\s*\[\[/) ? 'toml' : 'ini';
    }
  }
  if (/["']/.test(head) && !containsJsonAssignment) {
    const key = /(?:[A-Za-z0-9_-]+|"(?:[^"\\\r\n]|\\[^\r\n])*"|'[^'\r\n]*')/.source;
    const path = key + '(?:[ \\t]*\\.[ \\t]*' + key + ')*';
    const header = new RegExp('^[ \\t]*(\\[\\[?)[ \\t]*(' + path + ')[ \\t]*(\\]\\]?)[ \\t]*(?:#.*)?$');
    const assignment = new RegExp('^[ \\t]*(' + path + ')[ \\t]*=[ \\t]*\\S');
    if (header.test(configOpening) || assignment.test(configOpening)) {
      const tableKeys = lines.flatMap(line => {
        const match = header.exec(line);
        return match && match[1].length === match[3].length ? [match[2]] : [];
      });
      if ((tableKeys.some(key => /["']/.test(key)) && has(assignment)) ||
          (tableKeys.length && lines.some(line => /["']/.test(assignment.exec(line)?.[1] ?? '')))) return 'toml';
    }
  }
  if (embeddedCode) return 'markdown';
  if (/^ {0,3}={3,}[ \t]*$/.test(lines[1] ?? '') && lines[0].length <= 200 &&
      /^[\p{L}\p{N}][\p{L}\p{N} \t.,:«»()–—-]*$/u.test(lines[0]) && /[ \t]+\p{L}/u.test(lines[0])) return 'markdown';
  // A report may contain a mapping in its footer even though its output starts with prose.
  if (yamlMapping.test(yamlOpening)) {
    const mappings = lines.filter(line => yamlMapping.test(line));
    const typedMapping = /^\s+|:\s*$|:\s+(?:true|false|null|~|\d+(?:\.\d+)?|\[\s*\]|\{\s*\})(?:\s*(?:#.*)?$)/;
    const hasMappingStructure = /^[a-zA-Z_]/.test(yamlOpening) || mappings.some(line => /^[ \t]+/.test(line));
    if (/^\s*-\s+/.test(yamlOpening) ||
        (hasMappingStructure && mappings.length >= 2 && mappings.some(line => typedMapping.test(line)))) return 'yaml';
  }
  if (has(/^#{1,6}\s+\S/) && (lines.length === 1 || has(/^\s*$/) ||
      has(/^\s*(?:>\s+\S|[-*+]\s+\S|\d+[.)]\s+\S)|!?\[[^\]\r\n]+\]\([^)\r\n]+\)/))) return 'markdown';
  if (has(fence) ||
      lines.filter(line=>/^\s*(?:[-*+]\s+\S|\d+[.)]\s+\S|>\s+\S)/.test(line)).length >= 2 ||
      has(/^\s*\|.+\|\s*$/) && has(/^\s*\|[ |:-]*---[ |:-]*\|\s*$/)) return 'markdown';
  const separator = delimitedSeparator(source);
  if (separator) return separator === '\t' ? 'tsv' : 'csv';
  return 'text';
}

export function formatJsonLayout(source, limit = 96 * 1024, previewChars = limit, validated = false, compact = false) {
  if (source.length > limit) return source;
  if (!validated) {
    try { JSON.parse(source); } catch { return source; }
  }

  function layout(expandNested) {
    // Preserve token spelling, including exact numbers, escapes and repeated keys.
    const pieces = [];
    let depth = 0, size = 0, previous, top, child;
    for (const [token] of source.matchAll(/"(?:[^"\\]|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"]+/gu)) {
      const closing = token === '}' || token === ']';
      const afterOpening = previous === '{' || previous === '[';
      if (closing) depth--;
      const lineBreak = previous === ',' || (closing ? !afterOpening : afterOpening);
      // Keep records on separate lines in both an array and {rows:[...]}.
      if (depth === 0 && !closing) top = token;
      if (depth === 1 && !closing && (token === '[' || token === '{')) child = token;
      const records = compact && top === '{' && child === '[';
      const split = expandNested || (closing ? depth === 0 || (records && depth === 1)
        : depth === 1 || (records && depth === 2));
      let prefix = '';
      if (previous === ':' && (expandNested || compact || depth === 1)) prefix = ' ';
      else if (split && lineBreak) prefix = '\n' + '    '.repeat(depth);
      else if (compact && previous === ',') prefix = ' ';
      size += prefix.length + token.length;
      if (size > limit) return;
      pieces.push(prefix, token);
      if (token === '{' || token === '[') depth++;
      if (depth > 64) return source;
      if (size > previewChars) break;
      previous = token;
    }
    return pieces.join('');
  }

  // Keep one root entry per line when nested indentation would exceed the display budget.
  return compact ? layout(false) ?? source : layout(true) ?? layout(false) ?? source;
}

export async function nativeViewPage(kind, runtime = 'javascript', {compiled = false} = {}) {
  const codeMode = kind === 'code_mode';
  const isPanel = codeMode || kind === 'settings';
  const [html, highlight, powershell, scientific, archiveScript, codeModeLink, batchTabs, lab, labStyle, controls, script, gallery] = await Promise.all([
    ...viewFiles.map(name => readFile(new URL(name, import.meta.url), 'utf8')),
    ...(isPanel ? [
      readFile(new URL('./native-settings.html', import.meta.url), 'utf8'),
      readFile(new URL('./native-settings-ui.js', import.meta.url), 'utf8'),
    ] : []),
    ...(kind === 'settings' ? [readFile(new URL('./native-release-gallery.html', import.meta.url), 'utf8')] : []),
  ]);
  const highlighting = '<script>' + highlight + '\n' + powershell + '\n' + scientific + '</script>';
  const common = html
    .replace('__RAW_VIEW_FENCE__', () => JSON.stringify(fencedBlock.source))
    .replace('__NATIVE_REVISION_LANGUAGES__', () => JSON.stringify(revisionLanguages))
    .replace('__RAW_REVISION_SOURCE__', () => codeFromRawRevision.toString())
    .replace('__RAW_VIEW_RECEIPT__', () => JSON.stringify(receiptUri.source))
    .replace('__RAW_VIEW_PREVIEW_NOTICE__', () => JSON.stringify(previewNotice.source))
    .replace('__RAW_VIEW_RUNTIME__', () => JSON.stringify(runtime))
    .replace('__RAW_VIEW_DELIMITED_ROWS__', () => delimitedRows.toString())
    .replace('__RAW_VIEW_DELIMITED_TYPE__', () => delimitedType.toString())
    .replace('__RAW_VIEW_DELIMITED_SEPARATOR__', () => delimitedSeparator.toString())
    .replace('__RAW_VIEW_MARKUP_LANGUAGE__', () => markupOutputLanguage.toString())
    .replace('__RAW_VIEW_GIT_GRAPH_COMMIT__', () => gitGraphCommit.toString())
    .replace('__RAW_VIEW_NODE_DIAGNOSTIC__', () => nodeDiagnostic.toString())
    .replace('__RAW_VIEW_OUTPUT_LANGUAGE__', () => outputLanguage.toString())
    .replace('__RAW_VIEW_JSON_LAYOUT__', () => formatJsonLayout.toString())
    .replace('__NATIVE_CODE_LAYOUT__', () => layoutSource.toString())
    .replace('__RAW_VIEW_LOCAL_IMAGE_PATH__', () => localImagePath.toString())
    .replace('// NATIVE_ARCHIVE_VIEW', () => archiveScript)
    .replace('// NATIVE_CODE_MODE_LINK', () => codeModeLink)
    .replace('// NATIVE_BATCH_TABS', () => batchTabs)
    .replace('// NATIVE_WORKBENCH', () => lab)
    .replace('/* NATIVE_WORKBENCH_STYLE */',()=>labStyle)
    .replace('<!-- HIGHLIGHT_JS -->', () => isPanel ? highlighting
      : '<template id="native-highlighting">' + highlighting + '</template>');
  const panelName = codeMode ? 'Code Mode' : 'Настройки Native';
  const page = isPanel ? common
    .replace('<title>Код и вывод</title>', `<title>${panelName}</title>`)
    .replace('<html lang="ru">', codeMode
      ? '<html lang="ru" data-native-view="code_mode">'
      : '<html lang="ru">')
    .replace('<!-- NATIVE_CONTROLS -->', () => {
      if (codeMode) return controls.replace('  <!-- NATIVE_RELEASE_GALLERY -->\n', '')
        .replace('aria-label="Настройки Native"', `aria-label="${panelName}"`);
      const verifiedRuns = gallery.match(/<!-- NATIVE_RELEASE_GALLERY_START -->([\s\S]+)<!-- NATIVE_RELEASE_GALLERY_END -->/)?.[1];
      if (!verifiedRuns) throw Error('В выпуске Native отсутствует содержимое галереи.');
      return controls.replace('<!-- NATIVE_RELEASE_GALLERY -->',
        () => '<details><summary>Проверенные прогоны Codex App</summary>' + verifiedRuns + '</details>');
    })
    .replace('connectRawView(); // NATIVE_APP', () => script)
    : compiled ? await useCompiledWidgetScript(common) : common;
  const fingerprint = createHash('sha256').update(page).digest('hex');
  return page.replace('<meta charset="utf-8">',
    `<meta charset="utf-8">\n<meta name="native-widget-content-sha256" content="${fingerprint}">`);
}

export function rawViewResource(uriToRead) {
  if (uriToRead !== latestViewUri) return;
  const runtime = viewRuntimes.get(uriToRead);
  if (!runtime) return;
  watchingViewFiles ??= watchViewFiles();
  if (cachedPage) return cachedPage;
  const page = nativeViewPage(undefined, runtime, {compiled:true}).then(text => ({
    contents:[{
      uri:uriToRead, mimeType:appMimeType, text,
      _meta:{
        'openai/widgetMinFrameHeight':0,
      },
    }],
  })).catch(error => {
    if (cachedPage === page) cachedPage = undefined;
    throw error;
  });
  if (watchingViewFiles) cachedPage = page;
  return page;
}

export function rawViewResourceList(reply, additional = []) {
  if (reply.error && reply.error.code !== -32601) return reply;
  const upstream = reply.result?.resources;
  if (!reply.error && !Array.isArray(upstream)) return reply;
  const own = [...resources, ...additional].filter(entry => !upstream?.some(existing => existing.uri === entry.uri));
  if (!own.length) return reply;
  const {error, ...response} = reply;
  return {...response, result:{...reply.result, resources:[...(upstream ?? []), ...own]}};
}

const textBlock = block => block?.type === 'text' && typeof block.text === 'string'
  && Object.keys(block).length === 2;

export const imageBlock = block => block?.type === 'image' && imageMime.test(block.mimeType)
  && typeof block.data === 'string' && imageData.test(block.data)
  && Object.keys(block).every(key => ['type','mimeType','data','_meta'].includes(key))
  && Object.keys(block._meta ?? {}).every(key => key === 'codex/imageDetail');

export const mediaBlock = block => imageBlock(block) || (block?.type === 'audio' && audioMime.test(block.mimeType)
  && typeof block.data === 'string' && imageData.test(block.data)
  && Object.keys(block).every(key => ['type','mimeType','data'].includes(key))) || widgetImageResource(block);

export function localImagePath(uri) {
  if (typeof uri !== 'string' || uri.length > 4096 || !/^file:\/\/\/[a-z]:\//i.test(uri) ||
      /[?#\\\x00-\x1f]/.test(uri) || /%(?:2f|5c)/i.test(uri)) return;
  let path;
  try { path = decodeURIComponent(uri.slice('file:///'.length)); } catch { return; }
  if (!/^[a-z]:\//i.test(path) || !/\.(?:png|jpe?g|gif|webp)$/i.test(path)) return;
  const segments = path.slice(3).split('/');
  if (segments.some(part => !part || /[<>:"|?*\\\x00-\x1f]/.test(part) || /[. ]$/.test(part) ||
      /^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(part))) return;
  return path.replaceAll('/', '\\');
}

function widgetImageResource(block) {
  if (block?.type === 'resource_link') return Boolean(localImagePath(block.uri)) &&
    (block.mimeType == null || imageMime.test(block.mimeType));
  const resource = block?.type === 'resource' && block.resource;
  return resource && typeof resource.uri === 'string' && imageMime.test(resource.mimeType)
    && typeof resource.blob === 'string' && resource.text == null && imageData.test(resource.blob);
}

export function inlineImageBytes(content) {
  return content.reduce((size, block) => size + (block?.type === 'image' ? block.data?.length ?? 0
    : block?.type === 'resource' && imageMime.test(block.resource?.mimeType) ? block.resource.blob?.length ?? 0 : 0), 0);
}

function executionMetadata(result, launch, title) {
  const meta = result._meta;
  if (meta?.ui?.resourceUri || meta?.['ui/resourceUri'] || meta?.['openai/outputTemplate']) return;
  const metadata = {...meta};
  if (typeof title === 'string' && title.trim()) metadata['native-execution/title'] = title.trim().slice(0, 300);
  if (result.isError === true) metadata['native-execution/is-error'] = true;
  if (launch && Buffer.byteLength(launch) <= 8 * 1024) metadata['native-execution/launch'] = launch;
  return metadata;
}

// Declaring an app resource eagerly mounts a WebView for each live result.
// Keep ordinary Report and machine-readable RAW in the host's activity rows.
function viewMetadata(result, launch, title) {
  const meta = executionMetadata(result, launch, title);
  if (!meta) return;
  return {
    ...meta,
    ui:{...meta.ui, resourceUri:uri},
    'openai/widgetSessionId':randomUUID(),
    'openai/ui':{...meta['openai/ui'], preferredModelDisplayMode:'inline'},
  };
}

export function attachReadPageView(result, title, range, excerpt, language, utf8) {
  const meta = viewMetadata(result, undefined, title);
  if (meta) result._meta = {...meta, 'native-execution/page':{range,excerpt,language,...(utf8 && {utf8})}};
  return result;
}

function exactPrefix(text, limit) {
  const prefix = text.slice(0, limit).replace(/[\uD800-\uDBFF]$/, '');
  return prefix.length < text.length ? {text:prefix, partial:true} : {text};
}

export function attachNodeOutputView(result, original, language, launch) {
  const meta = result._meta;
  if (meta?.ui?.resourceUri !== uri || (meta['native-execution/raw'] && !meta['native-execution/archive'])) return;
  const texts = (original.content ?? []).filter(textBlock).map(block => block.text);
  const text = texts.some(Boolean) ? texts.join('\n\n') : JSON.stringify(original.structuredContent) ?? '';
  if (!text) return;
  const view = {...meta, ...(launch && Buffer.byteLength(launch) <= 8 * 1024 && {'native-execution/launch':launch})};
  const archived = !!meta['native-execution/archive'];
  const recoverable = archived || result.content.some(block => block.name === 'native-js-original-reference.json'
    || (textBlock(block) && /\x60report-[a-f0-9]{32}\x60/.test(block.text)));
  const data = archived ? exactPrefix(text, 4800) : {text};
  const previewLanguage = () => language ?? markupOutputLanguage(text);
  view['native-execution/output'] = {...data, language:data.partial ? previewLanguage() : language};
  const size = () => Buffer.byteLength(JSON.stringify({...result, _meta:view}));
  if (size() > historyResultBytes && recoverable) {
    view['native-execution/output'] = {...exactPrefix(text, 4800), language:previewLanguage()};
  }
  if (size() <= historyResultBytes) result._meta = view;
}

function addFileChanges(meta, fileChanges, fits) {
  if (typeof fileChanges !== 'string' || !fileChanges || Buffer.byteLength(fileChanges) > 4 * 1024) return;
  const key = 'native-execution/file-changes';
  meta[key] = fileChanges;
  if (!fits()) delete meta[key];
}

export function attachJobOutputView(result, modes, output, launch, title, fileChanges, jobArchive, sourceText) {
  const view = modes.combined ? executionMetadata(result, launch, title) : viewMetadata(result, launch, title);
  if (!view) return result;
  view['native-execution/job-output'] = modes;
  view['native-execution/output'] = output;
  const fits = () => Buffer.byteLength(JSON.stringify({...result, _meta:view})) <= historyResultBytes;
  if (fits()) {
    if (jobArchive) view['native-execution/job-archive'] = jobArchive;
    if (!fits()) delete view['native-execution/job-archive'];
    if (sourceText) {
      view['native-execution/job-output'] = {...modes, sourceText};
      if (!fits()) view['native-execution/job-output'] = modes;
    }
    addFileChanges(view, fileChanges, fits);
    // The stock error row renders plain text. Keep the exact fenced source for
    // history and the widget. Never parse fences in a stream, RAW or RAW View.
    const first = result.content?.[0];
    if (result.isError === true && modes.combined && modes.source && !sourceText && textBlock(first)) {
      const header = /^(\x60{3,})([a-z0-9][a-z0-9_+-]{0,23})\n/u.exec(first.text);
      const boundary = header && '\n' + header[1];
      const end = header ? first.text.indexOf(boundary + '\n\n', header[0].length) : -1;
      if (end >= 0 && end <= 8192) {
        const split = end + boundary.length;
        const code = first.text.slice(header[0].length, end);
        const body = first.text.slice(split + 2);
        const plain = {...first, text:'Код · ' + header[2] + '\n' + code + '\n\nОшибка\n' + body};
        const meta = {...view, 'native-execution/job-output':{...modes, sourceText:first.text.slice(0, split)}};
        const content = [plain, ...result.content.slice(1)];
        if (Buffer.byteLength(JSON.stringify({...result, content, _meta:meta})) <= historyResultBytes) {
          result.content = content;
          result._meta = meta;
          return result;
        }
      }
    }
    result._meta = view;
  }
  return result;
}

const archiveReference = block => block?.type === 'resource_link'
  && ['native-job.json','native-js-report-reference.json'].includes(block.name)
  && block.mimeType === 'application/json' && typeof block.uri === 'string'
  && block.uri.length <= 16 * 1024 && receiptUri.test(block.uri);

export const reportDataReference = block => block?.type === 'resource_link'
  && ['native-js-original.json','native-js-original-reference.json','native-structured-output.json'].includes(block.name)
  && block.mimeType === 'application/json' && typeof block.uri === 'string'
  && block.uri.length <= 16 * 1024 && receiptUri.test(block.uri);

export function attachReportView(result, grant, title, readable, preview) {
  if (result?.structuredContent != null || !Array.isArray(result?.content)) return;
  const [source, ...rest] = result.content;
  const byteLimit = grant ? rawCardByteLimit
    : Math.min(rawCardByteLimit + inlineImageBytes(result.content), historyResultBytes);
  if (!grant && result.content.reduce((size, block) =>
    size + (block?.text?.length ?? block?.data?.length ?? block?.uri?.length ?? 0), 0) > byteLimit) return;
  if (!textBlock(source) || source.text.length > 64 * 1024 || !source.text.startsWith('```')
      || !rest.every(block => textBlock(block) || archiveReference(block) || reportDataReference(block) || mediaBlock(block))) return;
  const meta = executionMetadata(result, undefined, title);
  if (!meta) return;
  if (grant) meta['native-execution/archive'] = grant.original ? grant : {...grant, report:true};
  if (!grant || grant.original) meta['native-execution/report'] = true;
  if (readable && Buffer.byteLength(readable) <= readableOutputByteLimit) {
    meta['native-execution/readable-report'] = {text:readable, ...(preview && {preview:true})};
    if (Buffer.byteLength(JSON.stringify({...result,_meta:meta})) <= byteLimit) {
      result._meta = meta;
      return true;
    }
    delete meta['native-execution/readable-report'];
  }
  if (grant || Buffer.byteLength(JSON.stringify({...result,_meta:meta})) <= byteLimit) result._meta = meta;
}

export function attachRawView(result, launch, grant, title) {
  if (result?.structuredContent != null || !Array.isArray(result?.content)) return;
  const [source, ...output] = result.content;
  if (!textBlock(source) || source.text.length > 64 * 1024 || !fencedBlock.test(source.text)) return;
  const hasText = textBlock(output[0]);
  const attachments = hasText ? output.slice(1) : output;
  if (hasText ? output[0].text.length > 64 * 1024
              : !attachments.some(block => mediaBlock(block) || reportDataReference(block) || (grant && archiveReference(block)))) return;
  // Keep the client's ordinary view for attachments this widget cannot present.
  if (!attachments.every(block => archiveReference(block)
    || reportDataReference(block)
    || (textBlock(block) && block.text.length > 0 && previewNotice.test(block.text))
    || mediaBlock(block))) return;
  const meta = viewMetadata(result, launch, title);
  if (meta) result._meta = grant ? {...meta, 'native-execution/archive':grant} : meta;
}

// The client reads the original output from content/structuredContent. Keep
// the source and any display-only preview outside the agent's result.
export function attachRawResultView(result, source, {language, job, preview, launch, archive, title, fileChanges, jobArchive, status} = {}) {
  if (typeof source !== 'string' || source.length > rawCardByteLimit ||
      !Array.isArray(result?.content) || !result.content.every(block => textBlock(block) || mediaBlock(block)
        || (archive && archiveReference(block))) ||
      (job ? typeof result.structuredContent?.job_id !== 'string' : result.structuredContent != null)) return false;
  const meta = executionMetadata(result, launch, title);
  if (!meta) return false;
  meta['native-execution/raw'] = {
    source, ...(language && {language}), ...(job && {job:true}), ...(preview && {preview}),
    ...(status !== undefined && {status}),
  };
  if (archive) meta['native-execution/archive'] = archive;
  const byteLimit = job && jobArchive ? historyResultBytes : rawCardByteLimit;
  const fits = (view = meta) => Buffer.byteLength(JSON.stringify(job ? {...result, _meta:view} : view)) <= byteLimit;
  if (jobArchive) {
    const key = 'native-execution/job-archive';
    meta[key] = jobArchive;
    if (!fits()) {
      const compact = {...result._meta, [key]:jobArchive};
      if (job && fits(compact)) {
        result._meta = compact;
        return true;
      }
      delete meta[key];
      delete meta['native-execution/raw'].status;
    }
  }
  if (!fits()) return false;
  addFileChanges(meta, fileChanges, fits);
  result._meta = meta;
  return true;
}

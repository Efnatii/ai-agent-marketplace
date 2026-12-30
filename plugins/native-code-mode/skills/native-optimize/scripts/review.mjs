// Offline audit. Parse, never evaluate, the supplied Code Mode cells.
// No reading of other chats, package installations, network or telemetry.
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {open} from 'node:fs/promises';
import {rules,types,typeByRule} from './rules.mjs';
const {parse}=createRequire(import.meta.url)('acorn');
const hash=s=>createHash('sha256').update(s).digest('hex');
const known=new Set(['node','python','powershell','bun']);
const native='tools.mcp__native_js__js';
const own=(o,k)=>!!o&&Object.hasOwn(o,k);
const is=(x,type)=>x?.type===type;
const member=x=>is(x,'MemberExpression');
const call=x=>is(x,'CallExpression');
const id=x=>is(x,'Identifier')?x.name:'';
function simple(x){
    if(is(x,'Literal'))return x.value;
    if(is(x,'TemplateLiteral')&&!x.expressions.length)return x.quasis[0].value.cooked;
    if(is(x,'UnaryExpression')&&x.operator==='-'&&typeof simple(x.argument)==='number')return -simple(x.argument);
}
function key(x){return x?.computed?simple(x.property??x.key):id(x?.property??x?.key)||simple(x?.key)}
function name(x,n=0){
    if(!x||n>10)return '';
    if(is(x,'ChainExpression')||is(x,'AwaitExpression'))return name(x.expression??x.argument,n+1);
    if(member(x))return name(x.object,n+1)+'.'+(key(x)??'?');
    return id(x);
}
const callee=x=>call(x)?name(x.callee):'';
const arg=(x,i=0)=>x?.arguments?.[i];
const tool=x=>/^tools\.mcp__/.test(callee(x));
const flow=x=>/^flow\.(?:native|data|call|auto|run|choose|ensure|pages|edit|stream|recipe)$/.test(callee(x));
const nativeCall=x=>callee(x)===native||callee(x)==='flow.native'||(callee(x)==='flow.call'&&simple(arg(x))==='mcp__native_js__js');
const nativeArg=x=>arg(x,callee(x)==='flow.call'?1:0);
const awaited=x=>is(x,'AwaitExpression')?x.argument:x;
const list=x=>is(x,'ArrayExpression')?x.elements:[];
const items=x=>is(x,'ObjectExpression')?x.properties.filter(p=>p.type==='Property'):[];
const prop=(x,k)=>items(x).findLast(p=>key(p)===k)?.value;
const val=(x,k)=>simple(prop(x,k));
function tree(root){
    const nodes=[],parents=new WeakMap(),stack=[[root,null,0]];
    while(stack.length){
        const [x,parent,depth]=stack.pop();
        if(!x||typeof x.type!=='string')continue;
        if(nodes.length>=32000||depth>160)throw Error('tree limit');
        nodes.push(x);
        if(parent)parents.set(x,parent);
        for(const [k,v]of Object.entries(x)){
            if(k==='loc'||k==='regex'||!v||typeof v!=='object')continue;
            if(Array.isArray(v)){for(let i=v.length-1;i>=0;i--)stack.push([v[i],x,depth+1]);}
            else if(v.type)stack.push([v,x,depth+1]);
        }
    }
    return {nodes:nodes.sort((a,b)=>a.start-b.start||b.end-a.end),parent:x=>parents.get(x)};
}
const syntax={ecmaVersion:'latest',sourceType:'module',allowAwaitOutsideFunction:true,allowReturnOutsideFunction:true,locations:true,allowHashBang:true};
export function audit(source,{wrappers={},nativeAvailable=true}={},trail){
    if(typeof source!=='string'||source.length>384*1024)return {skipped:'size',signals:[]};
    let ast;
    try{ast=tree(parse(source,syntax));}catch{return {skipped:'syntax',signals:[]}}
    const {nodes,parent}=ast,signals=[],unique=new Set();
    function flag(rule,node){
        const line=node?.loc?.start.line??1,column=(node?.loc?.start.column??0)+1,k=rule+'@'+line+':'+column;
        if(unique.has(k)||signals.length>=128)return;
        if(!rules.has(rule))throw Error('Unknown audit rule '+rule);
        unique.add(k);
        signals.push({rule,type:typeByRule.get(rule),line,column});
    }
    const span=x=>x?source.slice(x.start,x.end):'';
    function inside(x,check){
        for(let y=parent(x);y;y=parent(y))if(check(y))return y;
    }
    const block=y=>['BlockStatement','Program','ArrowFunctionExpression','FunctionExpression','FunctionDeclaration'].includes(y.type);
    const locals=new WeakMap();
    const scopeOf=x=>inside(x,block)??nodes[0];
    function assign(n,v,x,local=true){
        if(!n)return;
        let scope=scopeOf(x);
        if(!local)for(let p=scope;p;p=inside(p,block))if(locals.get(p)?.has(n)){scope=p;break}
        if(!locals.has(scope))locals.set(scope,new Map());
        locals.get(scope).set(n,v);
    }
    function get(x){
        if(!id(x))return;
        for(let p=scopeOf(x);p;p=inside(p,block))if(locals.get(p)?.has(id(x)))return locals.get(p).get(id(x));
    }
    function resolve(x,n=0){
        if(n>=10)return x;
        if(id(x)&&get(x))return resolve(get(x),n+1);
        return x;
    }
    // Only follow source-carrying expressions. A replacement on an ordinary
    // variable or a report never constitutes evidence of a source rewrite.
    const T={stored:1,changed:2,reply:4,unsafe:8,inserted:16};
    const memo=new WeakMap(),sentCode=new WeakSet(),memory=new Map(),replies=new Map();
    // Resolve only local aliases and statically named properties. Respect the
    // last write, so an earlier replaced source cannot taint a later override.
    const updates=new WeakMap();
    function request(x,depth=0,budget={left:512}){
        const obj=resolve(x);
        if(!is(obj,'ObjectExpression')||depth>8)return;
        if(!updates.has(obj)&&!obj.properties.some(p=>is(p,'SpreadElement')))return obj;
        let parts=[];
        for(const p of obj.properties){
            if(--budget.left<0)return;
            if(!is(p,'SpreadElement')){parts.push(p);continue;}
            const origin=request(p.argument,depth+1,budget);
            if(budget.left<0)return;
            if(origin){
                budget.left-=origin.properties.length;
                if(budget.left<0)return;
                parts.push(...origin.properties);
            }else parts=[p]; // an unknown spread can replace earlier values
        }
        if(updates.has(obj))for(const [field,value]of updates.get(obj)){
            if(--budget.left<0)return;
            parts.push({type:'Property',key:{type:'Identifier',name:field},value});
        }
        return {...obj,properties:parts};
    }
    function isNativeAlias(x){
        return id(x?.callee)&&[native,'flow.native'].includes(name(resolve(x.callee)));
    }
    function provenance(x,n=0){
        if(!x||n>24)return 0;
        if(sentCode.has(x))return (memo.get(x)??0)|T.stored;
        if(memo.has(x))return memo.get(x);
        memo.set(x,0);
        const from=v=>provenance(v,n+1);
        let f=0;
        if(id(x))f=from(get(x));
        else if(member(x)){
            const fields=request(x.object);
            const field=typeof key(x)==='string'&&fields?prop(fields,key(x)):undefined;
            f=field?from(field):from(x.object);
            if(f&T.reply&&key(x)==='code'&&key(x.object)==='structuredContent'){
                const source=awaited(resolve(x.object.object));
                if(nativeCall(source)&&val(prop(resolve(nativeArg(source)),'edit'),'action')==='show')f|=T.stored;
                if(callee(source)==='flow.edit'&&(simple(arg(source,1))==='show'||val(arg(source,1),'action')==='show'))f|=T.stored;
            }
            if(f&T.reply&&['usage','description','instructions','keywords','metadata'].includes(key(x)))f|=T.unsafe;
        }else if(call(x)){
            const method=callee(x);
            if(method==='load'){
                const k=simple(arg(x));
                const earlier=typeof k==='string'&&trail?.has(hash(k));
                f=(memory.get(k)??(earlier?T.changed:0))|T.stored;
            }
            else if(tool(x)||flow(x)||isNativeAlias(x))f=T.reply;
            else if(['replace','replaceAll','slice','splice','split','join','concat','substring','substr','toSpliced'].includes(key(x.callee))){
                f=from(x.callee.object);
                if(f&T.stored)f|=T.changed;
            }else if(['JSON.parse','JSON.stringify','String'].includes(method)){
                f=from(arg(x));
                if(method==='JSON.stringify'&&f&T.stored)f=(f&~(T.stored|T.changed))|T.inserted;
            }
        }else if(is(x,'AwaitExpression'))f=from(x.argument);
        else if(is(x,'ChainExpression'))f=from(x.expression);
        else if(is(x,'TemplateLiteral')){
            const t=x.expressions.reduce((a,b)=>a|from(b),0);
            const frame=x.quasis.reduce((n,s)=>n+s.value.raw.trim().length,0);
            // A path interpolated in a NEW script is parameterisation, not
            // evidence that a previous program was edited.
            f=frame>0?((t&~(T.stored|T.changed))|(t&T.stored?T.inserted:0)):t;
        }
        else if(is(x,'BinaryExpression')&&x.operator==='+'){
            const left=from(x.left),right=from(x.right);
            f=left|right;
            if(typeof simple(x.left)==='string'&&simple(x.left).trim()&&(right&T.stored)&&!(right&T.changed))
                f=(f&~T.stored)|T.inserted;
            else if(f&T.stored)f|=T.changed;
        }
        memo.set(x,f);
        return f;
    }
    const inputKey=x=>simple(resolve(x));
    const launches=new Map(),writes=new Set(),refs=new Set(),edited=new Set(),executed=new Set();
    const advice=new Set(),values=new Set(),waits=new Set(),runs=new Set();
    const groups=new WeakMap(),catches=new Map();
    const parallel=x=>['Promise.all','Promise.allSettled'].includes(callee(x));
    const inline=x=>['node','bun','javascript','js'].includes(x);
    function codeCheck(code,at,language,mode,dialect,argv){
        const taint=provenance(code),v=resolve(code),text=simple(v);
        if(taint&T.stored&&taint&T.changed)flag('SRC01',at);
        if(taint&T.inserted||taint&T.reply&&(is(v,'TemplateLiteral')||is(v,'BinaryExpression')))flag('SRC02',at);
        if(taint&T.unsafe)flag('ENV09',at);
        if(v&&typeof v==='object')sentCode.add(v);
        if(typeof text!=='string')return;
        if(inline(language)&&text.length<65536){
            let parts;
            try{parts=tree(parse(text,syntax)).nodes;}catch{
                if(language==='bun'&&dialect!=='typescript'&&/\b(?:interface\s+\w+\s*\{|(?:const|let)\s+\w+\s*:\s*(?:string|number|boolean)\s*=)/u.test(text))flag('ENV03',at);
                return;
            }
            for(const y of parts){
                const method=callee(y).split('.').at(-1);
                if(mode==='isolated'&&['node','bun','js','javascript'].includes(language)&&list(argv).length>0&&
                   (member(y)&&name(y.object)==='process.argv'&&key(y)===2&&list(argv).length===1||
                    callee(y)==='process.argv.slice'&&simple(arg(y))===2))flag('ENV14',at);
                if(['console.log','console.dir','nodeRepl.write','process.stdout.write'].includes(callee(y))&&
                   y.arguments.some(a=>name(a)==='process.env'||callee(a)==='JSON.stringify'&&name(arg(a))==='process.env'))flag('OUT13',at);
                if((language==='node'||language==='js')&&!mode&&member(y)&&id(y.object)==='process'&&['cwd','env','argv','exit'].includes(key(y)))flag('ENV05',at);
                if(['execFile','execFileSync','spawn','spawnSync'].includes(method)&&
                   /(?:^|[\\/])(?:python(?:3(?:\.\d+)?)?|powershell|pwsh|node|bun)(?:\.exe)?$/i.test(simple(arg(y))??'')&&
                   list(arg(y,1)).some(a=>/^(?:-c|-e|-command|--eval)$/i.test(simple(a)??'')))flag('ENV01',at);
                if(['exec','execSync'].includes(method)&&(is(arg(y),'BinaryExpression')||is(arg(y),'TemplateLiteral')&&arg(y).expressions.length))flag('ENV02',at);
                if(['writeFile','writeFileSync'].includes(method)&&typeof simple(arg(y))==='string')writes.add(simple(arg(y)));
            }
        }
    }
    function analyzeNative(x,a){
        if(!is(a,'ObjectExpression'))return;
        const read=k=>inputKey(prop(a,k));
        const language=read('language')??'node',mode=read('mode'),edit=resolve(prop(a,'edit'));
        const op=read('op'),v=read('values'),code=prop(a,'code'),file=read('script_path'),inputs=resolve(prop(a,'inputs'));
        const value=inputKey(code),ref=read('code_ref'),job=prop(a,'job_id'),jobs=prop(a,'job_ids');
        const any=keys=>keys.some(k=>prop(a,k));
        if(code)codeCheck(code,x,language,mode,read('source_type'),prop(a,'args'));
        if(typeof read('title')==='string'&&/^(?:native(?: js)?|js|node(?:\.js)?|python|powershell|bun|ts)?$/iu.test(read('title').trim()))flag('OUT18',x);
        const launched=inside(x,z=>is(z,'IfStatement')&&z.consequent?.start<=x.start&&x.end<=z.consequent?.end);
        const active=runningSource(launched);
        if(active&&a===resolve(nativeArg(active))&&(code||file))flag('JOB09',x);
        if(code&&edit)flag('SRC05',x);
        if(ref){
            if(refs.has(ref))flag('SRC12',x);
            refs.add(ref);
        }
        if(edit){
            const action=val(edit,'action')??'apply',base=val(edit,'ref'),argRef=prop(edit,'ref');
            if(name(argRef).endsWith('.job_id')||/^job_id$/i.test(id(argRef)))flag('SRC06',x);
            if(any(['interpreter','project','cwd','source_type']))flag('ENV07',x);
            if(base&&['apply','rollback'].includes(action)){
                if(edited.has(base))flag('SRC08',x);
                edited.add(base);
                if(action==='apply'&&val(edit,'run')!==false&&ref)executed.add(ref);
            }
            if(base&&action==='rerun'&&executed.has(base)&&!any(['args','inputs','load_versions','load_values','load_parts']))flag('SRC07',x);
            const ranges=list(prop(edit,'changes')).map(z=>[val(z,'start'),val(z,'end')??val(z,'start')]).filter(r=>r.every(Number.isInteger)).sort((a,b)=>a[0]-b[0]);
            if(ranges.some(([s])=>s<1))flag('SRC10',x);
            if(ranges.some(([s],i)=>i&&(ranges[i-1][1]>=s||ranges[i-1][0]===s)))flag('SRC11',x);
        }
        if(typeof value==='string'&&value.length>=80){
            const token=hash(JSON.stringify([language,value,read('project'),mode,read('session_id'),read('interpreter')]));
            if(launches.has(token)){
                if(read('save_source')&&!launches.get(token)&&!any(['inputs','args']))flag('SRC09',x);
                else flag('SRC03',x);
            }
            launches.set(token,!!read('save_source'));
        }
        if(file&&writes.has(file))flag('SRC04',x);
        if(typeof file==='string'&&read('language')){
            const ext=file.split('.').at(-1).toLowerCase();
            const engines={py:['python'],ps1:['powershell'],ts:['bun'],tsx:['bun'],js:['node','bun'],m:['octave','matlab'],jl:['julia'],rs:['rust'],lua:['lua']};
            if(own(engines,ext)&&!engines[ext].includes(language))flag('ENV04',x);
        }
        if(['detached','isolated'].includes(mode)&&!op&&any(['inputs','session_id','load_values','load_versions','load_parts','save_as']))flag('ENV06',x);
        const chosen=name(prop(a,'language'));
        if(chosen.endsWith('.selection.language')&&code&&!any(['mode','interpreter','project'])&&!a.properties.some(y=>y.type==='SpreadElement'))flag('ENV08',x);
        if(a.properties.some(y=>is(y,'SpreadElement')&&/\.proposal(?:\.launch)?$/u.test(name(y.argument)))&&code)flag('ENV10',x);
        const argv=list(resolve(prop(a,'args'))).map(simple);
        if(argv.includes('--force-reinstall')||argv.includes('--ignore-installed'))flag('ENV12',x);
        if(op==='catalog'&&val(inputs,'manager')===true&&argv.some(t=>['add','install','remove'].includes(t)))flag('ENV13',x);
        if(any(['wait_ms','wait_total_ms'])&&!job&&!jobs)flag('JOB01',x);
        if(prop(a,'wait_ms')&&prop(a,'wait_total_ms')||read('wait_ms')>15000||read('wait_total_ms')>300000)flag('JOB02',x);
        if(job&&read('wait_ms')===0){
            const k=span(job);
            if(waits.has(k)||inside(x,y=>['WhileStatement','ForStatement','DoWhileStatement','ForOfStatement'].includes(y.type)))flag('JOB03',x);
            waits.add(k);
        }
        const catcher=inside(x,y=>is(y,'CatchClause'));
        const body=inside(x,y=>is(y,'TryStatement'));
        const signature=hash(span(a));
        if((code||file||/^(?:recipe.run|object.put|table.write|calc.update)$/u.test(op??''))&&body){
            if(catcher&&catches.get(body)===signature)flag('JOB05',x);
            if(!catcher)catches.set(body,signature);
        }
        const grp=inside(x,parallel);
        if(grp){
            if(!groups.has(grp))groups.set(grp,new Set());
            const group=groups.get(grp);
            const once=(k,rule)=>{if(group.has(k))flag(rule,x);group.add(k)};
            if(code&&known.has(language)&&(!mode||mode==='session')&&read('session_id')!=='auto')once('session:'+language+'/'+(read('session_id')??'main'),'FLOW04');
            const dest=read('save_source')||read('save_as')||val(inputs,'save');
            if(typeof dest==='string')once('write:'+dest,'FLOW05');
            if(['object.read','object.info','table.page','index.source','calc.page'].includes(op)&&val(inputs,'ref'))once(signature,'FLOW11');
        }
        if(op==='help'&&typeof val(inputs,'query')==='string'){
            if(advice.has(signature))flag('FLOW10',x);
            advice.add(signature);
        }
        if(op==='recipe.run'&&val(inputs,'run_id')){
            const run=val(inputs,'run_id');
            if(runs.has(run))flag('FLOW12',x);
            runs.add(run);
        }
        if(read('save_as')){
            if(typeof value==='string'&&known.has(language)&&!/(?:\bnative(?:Send|_send)\s*\(|\$NativeExport\b)/iu.test(value))flag('VAL01',x);
            if(values.has(read('save_as'))&&!prop(a,'if_version'))flag('VAL02',x);
            values.add(read('save_as'));
        }
        if(items(prop(a,'load_parts')).some(p=>is(p.value,'ObjectExpression')&&!prop(p.value,'version')))flag('VAL03',x);
        if(v&&code)flag('VAL04',x);
        if(op==='table.diff'&&is(inputs,'ObjectExpression')&&!prop(inputs,'key')&&!inputs.properties.some(z=>is(z,'SpreadElement')))flag('VAL08',x);
        if(typeof read('save_source')==='string'&&/\.(?:csv|xlsx|parquet|png|pdf|docx)$/iu.test(read('save_source')))flag('VAL10',x);
        if(code||file||op&&op!=='help')advice.clear();
    }
    function graph(x){
        const steps=items(resolve(arg(x))),opts=arg(x,1);
        const deps=new Map(steps.map(p=>[key(p),list(prop(p.value,'deps')).map(simple).filter(n=>typeof n==='string')]));
        if(prop(opts,'checkpoint')&&(!prop(opts,'environment')||!prop(opts,'scope')))flag('FLOW13',x);
        if(steps.length>1024)return;
        const open=new Set(),done=new Set();
        function visit(n){
            if(done.has(n))return;
            if(open.has(n)){flag('FLOW08',x);return}
            open.add(n);
            for(const dep of deps.get(n)??[]){
                if(!deps.has(dep))flag('FLOW09',x);
                else visit(dep);
            }
            open.delete(n);
            done.add(n);
        }
        for(const p of steps){
            const a=p.value;
            if(val(a,'pure')===true){
                if(val(a,'write')||val(a,'sideEffect'))flag('FLOW06',p);
                if(!prop(a,'version'))flag('FLOW07',p);
            }
            visit(key(p));
        }
    }
    const scopes=new WeakMap();
    function siblings(x){
        const block=scopeOf(x);
        if(!scopes.has(block))scopes.set(block,new Set());
        return scopes.get(block);
    }
    // Guard checks are local evidence, not proof about a remote operation.
    function runningSource(branch){
        const guard=branch?.test;
        if(!is(guard,'BinaryExpression')||!['===','=='].includes(guard.operator)||simple(guard.right)!=='running'||
           key(guard.left)!=='state'||key(guard.left.object)!=='structuredContent')return;
        const target=awaited(resolve(guard.left.object.object));
        if(nativeCall(target))return target;
    }
    function examineUse(x){
        const v=resolve(x.object),r=awaited(v);
        const p=parent(x),attr=key(x);
        if(callee(r)==='flow.pages'&&val(arg(r,1),'keep')===false&&['rows','originals'].includes(attr))flag('OUT15',x);
        if(!tool(r)&&!nativeCall(r))return; // A flow-native call already checks the envelope.
        const a=resolve(nativeArg(r));
        if(attr==='structuredContent'&&member(p)&&key(p)==='stdout'){
            const ret=inside(x,y=>is(y,'ReturnStatement'));
            if(ret&&runningSource(inside(ret,y=>is(y,'IfStatement')&&y.consequent?.start<=ret.start&&ret.end<=y.consequent?.end))===r&&
               [p,parent(p)].includes(ret.argument))flag('OUT14',ret);
            const dst=inside(x,y=>is(y,'VariableDeclarator'));
            if(dst&&/^(?:saved|exported|persisted)$/iu.test(id(dst.id))&&(prop(a,'save_as')||prop(a,'save_source'))&&
               !/source_file|transfer/u.test(span(dst)))flag('OUT19',dst);
        }
        if(attr==='structuredContent'&&prop(a,'job_ids')&&member(p)&&['stdout','stderr','output'].includes(key(p)))flag('JOB04',x);
        if(attr==='structuredContent'&&member(p)&&!siblings(x).has(id(x.object))&&!inside(x,y=>['TryStatement','IfStatement','ConditionalExpression'].includes(y.type))&&tool(r))flag('OUT04',x);
        if(attr==='isError')siblings(x).add(id(x.object));
        if(attr==='content'&&member(p)&&key(p)===0&&!inside(x,y=>is(y,'IfStatement')||is(y,'ConditionalExpression')))flag('OUT02',x);
        if(attr==='structuredContent'&&val(a,'output_format')==='raw_view')flag('OUT10',x);
    }
    const callbacks=new Set(['map','forEach','flatMap']);
    const hasTool=x=>!!x&&/\b(?:tools(?:\.|\[)|flow\.(?:native|call|data|choose)\s*\()/u.test(span(x));
    function promiseChecks(x,n){
        const a=arg(x),args=list(a);
        if(n==='Promise.all'&&args.filter(t=>tool(t)||flow(t)).length>=2)flag('FLOW01',x);
        if(n==='Promise.race'&&args.some(t=>tool(t)||flow(t))&&args.length>1)flag('FLOW14',x);
        if(['some','every','filter','find','findIndex'].includes(key(x.callee))&&a?.async&&hasTool(a))flag('FLOW15',x);
        if(parallel(x)&&key(a?.callee)==='map'&&hasTool(arg(a))){
            const collection=resolve(a.callee.object);
            const sliced=key(collection?.callee)==='slice';
            const start=sliced?arg(collection):undefined,end=sliced?arg(collection,1):undefined;
            const width=is(end,'BinaryExpression')&&end.operator==='+'&&id(start)&&id(start)===id(end.left)?inputKey(end.right):undefined;
            const from=inputKey(start),until=inputKey(end);
            const small=v=>Number.isSafeInteger(v)&&v>=0&&v<=128;
            const bounded=is(collection,'ArrayExpression')&&!list(collection).some(y=>is(y,'SpreadElement'))||
                small(width)||small(until)||end===undefined&&from<0&&small(-from);
            if(!bounded)flag('FLOW03',x);
        }
        if(n==='Promise.allSettled'&&is(parent(parent(x)),'VariableDeclarator')){
            const nm=id(parent(parent(x)).id);
            const after=source.slice(x.end,x.end+1500);
            if(nm&&after.includes(nm+'.filter')&&/status\s*===?\s*['"]fulfilled['"]/u.test(after)&&!/(?:rejected|\.reason\b)/u.test(after))flag('FLOW02',x);
        }
        if((tool(x)||flow(x)||n==='tools.exec_command')&&is(parent(x),'ExpressionStatement'))flag('JOB06',x);
        if(key(x.callee)==='forEach'&&arg(x)?.async&&hasTool(arg(x)))flag('JOB06',x);
        if(n==='tools.mcp__native_js__exec_job'&&val(a,'action')==='cancel'&&inside(x,y=>call(y)&&callbacks.has(key(y.callee))))flag('JOB07',x);
        if(/^(?:tools\.mcp__native_js__)(?:js_reset|exec_session_reset)$/u.test(n)&&inside(x,y=>is(y,'CatchClause')&&y.body.body.length===1))flag('JOB08',x);
    }
    function outputChecks(x,n){
        const a=arg(x),method=key(x.callee);
        const data=provenance(a);
        if(n==='text'&&data&T.reply){ // A host acknowledgement carries no tool result.
            const inner=nestedValue(a);
            if((tool(inner)||nativeCall(inner))&&callee(inner)!=='tools.mcp__codex_app__update_up_next')flag('OUT01',x);
            if(/\.data(?:\b|$)/u.test(name(a))&&/content|image/u.test(name(a)))flag('OUT08',x);
        }
        if(n==='JSON.parse'&&data&T.reply&&/\.content\b.*\.text$/u.test(name(a)))flag('OUT03',x);
        if(['includes','some','find','every','indexOf','endsWith'].includes(method)&&
           /(?:^|\.)(?:preview|excerpt|snippet)$/u.test(name(x.callee.object))&&provenance(x.callee.object)&T.reply)flag('OUT06',x);
        if(method==='slice'&&provenance(x.callee.object)&T.reply){
            const origin=name(x.callee.object).split('.')[0];
            if(replies.get(origin)==='object.read')flag('VAL09',x);
        }
        if(method==='filter'&&id(a)==='Boolean'&&key(resolve(x.callee.object)?.callee)!=='split'&&
           (provenance(x.callee.object)&T.reply||list(x.callee.object).some(v=>[0,false].includes(simple(v)))))flag('VAL06',x);
        if(method==='split'&&simple(a)===','&&/csv/i.test(name(x.callee.object)))flag('VAL07',x);
        if(n==='flow.profile'&&Number.isSafeInteger(val(a,'input_tokens'))&&val(a,'cached_tokens')>val(a,'input_tokens'))flag('OUT16',x);
        if(method==='sort'&&x.arguments.length===0&&provenance(x.callee.object)&T.reply&&
           /\.(?:amounts|prices|quantities|numbers|durations|latencies|counts)$/iu.test(name(x.callee.object))&&
           (member(parent(x))&&[0,-1,'at','pop','shift'].includes(key(parent(x)))))flag('VAL12',x);
        if(n==='flow.pages'){
            const next=prop(arg(x,1),'next');
            if(next&&is(next,'ArrowFunctionExpression')&&simple(next.body)!=null)flag('OUT09',x);
        }
        if(method==='catch'&&hasTool(x.callee.object)){
            if(simple(a?.body)===0)flag('OUT12',x);
            if(a?.body?.body?.length===0)flag('OUT05',x);
        }
        if(n==='Boolean'&&/\.stdout(?:\.text)?$/u.test(name(a))&&data&T.reply)flag('OUT11',x);
    }
    function nestedValue(x){
        const v=awaited(resolve(x));
        if(callee(v)==='JSON.stringify')return awaited(resolve(arg(v)));
        return v;
    }
    for(const x of nodes){
        if(['ArrowFunctionExpression','FunctionDeclaration','FunctionExpression'].includes(x.type)){
            if(!locals.has(x))locals.set(x,new Map());
            for(const v of x.params)if(id(v))locals.get(x).set(id(v),null);
        }
        if(is(x,'VariableDeclarator')&&id(x.id)){
            provenance(x.init);
            assign(id(x.id),x.init,x);
            const r=awaited(x.init);
            if(nativeCall(r))replies.set(id(x.id),val(nativeArg(r),'op'));
        }
        if(is(x,'VariableDeclarator')&&is(x.id,'ObjectPattern')&&x.init){
            // Bind each named field separately. Never guess a computed key
            // and never execute an imported helper to find its destination.
            for(const item of x.id.properties){
                if(!id(item.value)||typeof key(item)!=='string')continue;
                const value={type:'MemberExpression',object:x.init,property:item.key,computed:item.computed};
                provenance(value);
                assign(id(item.value),value,x);
            }
        }
        if(is(x,'AssignmentExpression')&&member(x.left)&&typeof key(x.left)==='string'){
            const obj=resolve(x.left.object);
            if(is(obj,'ObjectExpression')){
                if(!updates.has(obj))updates.set(obj,new Map());
                provenance(x.right);
                updates.get(obj).set(key(x.left),x.operator==='='?x.right:undefined);
            }
        }
        if(is(x,'AssignmentExpression')&&id(x.left)){
            provenance(x.right);
            assign(id(x.left),x.right,x,false);
        }
        if(is(x,'CatchClause')&&hasTool(parent(x)?.block)){
            if(!x.body.body.length)flag('OUT05',x);
            if(x.body.body.some(y=>is(y,'ReturnStatement')&&simple(y.argument)===0))flag('OUT12',x);
        }
        if(is(x,'Literal')&&typeof x.value==='number'&&Number.isInteger(x.value)&&!Number.isSafeInteger(x.value)&&inside(x,tool))flag('VAL05',x);
        if(member(x))examineUse(x);
        if((is(x,'Literal')&&typeof x.value==='bigint'||['NaN','Infinity'].includes(id(x))&&!(is(parent(x),'Property')&&parent(x).key===x))&&
           !inside(x,z=>call(z)&&['String','Number'].includes(callee(z)))&&inside(x,z=>tool(z)||nativeCall(z)))flag('VAL11',x);
        if(is(x,'BinaryExpression')&&x.operator==='-'){
            const clocks=[x.left,x.right].map(y=>callee(resolve(y)));
            if(clocks.includes('Date.now')&&clocks.includes('performance.now'))flag('OUT17',x);
            const outer=parent(x),dst=parent(outer);
            if(is(outer,'BinaryExpression')&&outer.operator==='/'&&simple(outer.right)===1000&&clocks[0]===clocks[1]&&
               ['Date.now','performance.now'].includes(clocks[0])&&/_ms$/iu.test(id(dst?.id)||key(dst)||''))flag('VAL13',x);
        }
        if(is(x,'AssignmentExpression')&&/(?:^|\.)(?:offset|byteOffset)$/u.test(name(x.left))&&
           /\.length$/u.test(name(x.right))&&/(?:\.text|decoded|chunkText)\.length$/u.test(name(x.right)))flag('OUT07',x);
        if(!call(x))continue;
        const n=callee(x),a=arg(x);
        if(n==='store'&&typeof simple(a)==='string'){
            const k=simple(a),bits=provenance(arg(x,1));
            memory.set(k,bits);
            if(trail){
                const keyHash=hash(k);
                trail.delete(keyHash);
                // Cross-cell evidence is limited to direct, unconditional stores.
                // Retain only the key digest and age. No arguments or code.
                if(is(parent(x),'ExpressionStatement')&&is(parent(parent(x)),'Program')&&
                   (bits&T.stored)&&(bits&T.changed)){
                    if(trail.size>=64)trail.delete(trail.keys().next().value);
                    trail.set(keyHash,16);
                }
            }
        }
        if(n==='tools.exec_command'&&nativeAvailable&&typeof val(a,'cmd')==='string'&&
           /^\s*(?:python\d*|node|bun|pwsh|powershell)(?:\.exe)?\s+(?:-c|-e|-command|--eval)\s/i.test(val(a,'cmd')))flag('ENV11',x);
        if(nativeCall(x)||isNativeAlias(x))analyzeNative(x,request(nativeArg(x)));
        if(n==='flow.edit'&&name(a).endsWith('.job_id'))flag('SRC06',x);
        if(n==='flow.auto')for(const branch of items(resolve(arg(x,1)))){
            const code=prop(request(branch.value),'code');
            if(code)codeCheck(code,x,'unknown');
        }
        if(n==='flow.run')graph(x);
        if(['eval','Function'].includes(n)&&provenance(a)&T.unsafe)flag('ENV09',x);
        // Optional wrapper signatures must be supplied by the owner of the
        // integration. Inferring their meaning from an arbitrary key is unsafe.
        if(callee(x.callee)==='eval'&&callee(arg(x.callee))==='load'){
            const k=simple(arg(arg(x.callee)));
            if(typeof k==='string'&&own(wrappers,k)){
                const spec=wrappers[k];
                const v=arg(x,spec);
                if(spec==='request')analyzeNative(x,request(a));
                else if(Number.isInteger(spec)&&spec>=0&&spec<=8&&v)codeCheck(v,x,'unknown');
            }
        }
        promiseChecks(x,n);
        outputChecks(x,n);
    }
    return {signals};
}

// A large rollout can contain base64 media larger than the audit window.
// Drop oversized records without accumulating a whole line. Offsets refer to
// the byte stream including CRLF. Only explicitly provided files are read.
export async function auditFile(path,{mode='log',maxMiB=32,end,examples=3,wrappers={},nativeAvailable=true}={}){
    if(!['cell','log'].includes(mode)||!Number.isSafeInteger(maxMiB)||maxMiB<1||maxMiB>2048||
       !Number.isSafeInteger(examples)||examples<0||examples>20)throw Error('Invalid audit limits');
    const file=await open(path,'r');
    try{
        const st=await file.stat();
        if(!st.isFile())throw Error('Regular file required');
        if(mode==='cell'){
            if(st.size>384*1024)throw Error('Cell too large');
            const result=audit((await file.readFile('utf8')).replace(/^\uFEFF/u,''),{wrappers,nativeAvailable});
            return {...result,signals:result.signals.map(item=>({...item,...rules.get(item.rule)}))};
        }
        const last=end??st.size;
        if(!Number.isSafeInteger(last)||last<0||last>st.size)throw Error('Invalid end');
        const first=Math.max(0,last-maxMiB*1024*1024);
        const report={first,end:last,cells:0,parsed:0,invalid:0,oversize:0,partial:0,byRule:{},byType:{}};
        if(last===first)return report;
        const chunk=Buffer.alloc(256*1024);
        let cursor=first,lineStart=first,parts=[],length=0,skip=false;
        if(first){
            await file.read(chunk,0,1,first-1);
            if(chunk[0]!==10){skip=true;report.partial++;}
        }
        const trail=new Map();
        const analyzeLine=()=>{
            const line=Buffer.concat(parts,length);
            if(!line.includes('"custom_tool_call"')||!line.includes('"exec"')){
                if(trail.size&&(line.includes('"session_meta"')||line.includes('"compacted"')||
                   line.includes('"context_compacted"')||line.includes('"turn_aborted"')))trail.clear();
                return;
            }
            let r;
            try{r=JSON.parse(line.toString('utf8'));}catch{trail.clear();report.invalid++;return;}
            if(r.type!=='response_item'||r.payload?.type!=='custom_tool_call'||r.payload.name!=='exec')return;
            const s=r.payload.input;
            report.cells++;
            for(const [digest,ttl]of trail){
                if(ttl===0)trail.delete(digest);else trail.set(digest,ttl-1);
            }
            const result=audit(s,{wrappers,nativeAvailable},trail);
            if(result.skipped){
                trail.clear();
                report[result.skipped==='syntax'?'invalid':'oversize']++;
                return;
            }
            report.parsed++;
            const found=new Set(),causes=new Set();
            for(const {rule,type,line,column}of result.signals){
                if(!causes.has(type)){
                    report.byType[type]=(report.byType[type]??0)+1;
                    causes.add(type);
                }
                const item=report.byRule[rule]??={cells:0,hits:0,examples:[]};
                item.hits++;
                if(found.has(rule))continue;
                item.cells++;found.add(rule);
                if(item.examples.length<examples)item.examples.push({at:lineStart,line,column,sha256:hash(s)});
            }
        };
        while(cursor<last){
            const {bytesRead}=await file.read(chunk,0,Math.min(chunk.length,last-cursor),cursor);
            if(!bytesRead)throw Error('Log changed during audit');
            let begin=0;
            for(let i=0;i<=bytesRead;i++){
                if(i!==bytesRead&&chunk[i]!==10)continue;
                if(!skip){
                    length+=i-begin;
                    if(length>2*1024*1024){parts=[];skip=true;trail.clear();report.oversize++;}
                    else if(i>begin)parts.push(Buffer.from(chunk.subarray(begin,i)));
                }
                if(i!==bytesRead){
                    if(!skip&&length)analyzeLine();
                    length=0;skip=false;parts=[];lineStart=cursor+i+1;
                }
                begin=i+1;
            }
            cursor+=bytesRead;
        }
        if(length&&!skip){
            if(last===st.size)analyzeLine();
            else report.partial++;
        }
        return report;
    }finally{await file.close();}
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
    const [command,file,raw='{}']=process.argv.slice(2);
    if(command==='types')console.log(JSON.stringify(types));
    else if(command==='rules')console.log(JSON.stringify(Object.fromEntries(rules)));
    else if(!['cell','log'].includes(command)||!file)throw Error('Use cell <path> or log <path> [options.json as text]');
    else console.log(JSON.stringify(await auditFile(file,{...JSON.parse(raw),mode:command})));
}

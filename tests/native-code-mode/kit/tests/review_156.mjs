import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {resolve,join} from 'node:path';
import {readdir} from 'node:fs/promises';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const [folder,out,pw,exe,plugin,tag,mode]=process.argv.slice(2);
const {chromium}=createRequire(import.meta.url)(pw);
const [engine,...others]=await readdir(join(plugin,'native-releases'));
assert.equal(others.length,0);
const build=join(plugin,'native-releases',engine);
await mkdir(out,{recursive:true});
const checks=[];
const names=['table','sql','json','gallery','pdf','timeline','mesh','trace','diff','error'];
const j=async f=>JSON.parse(await readFile(f,"utf8"));
const {nativeViewPage}=await import(pathToFileURL(build+'/native-raw-view.mjs'));
const html=await nativeViewPage('raw','javascript',{compiled:mode!=='source'});
const digest=s=>createHash("sha256").update(s).digest('hex');
const errors=[],reports=[],host=[];
const browser=await chromium.launch({headless:true,chromiumSandbox:true,executablePath:exe,args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
try{
    const page=await browser.newPage({viewport:{width:840,height:820},colorScheme:'dark'});
    await page.route('**/*',r=>r.abort());
    page.on("pageerror",e=>errors.push(e.message.slice(0,200)));
    await page.setContent('<style>body{margin:0;background:#202020;color:#fff}iframe{border:0}</style>');
    await page.evaluate(html=>{
        const f=document.createElement('iframe');f.width=736;f.height=320;
        window.sizes=[];
        const send=fields=>f.contentWindow.postMessage({jsonrpc:"2.0",...fields},"*");
        window.present=({input,result},rank)=>{
            result._meta["native-execution/view-rank"]=rank;
            send({method:"ui/notifications/tool-input",params:{arguments:input}});
            send({method:"ui/notifications/tool-result",params:result});
        };
        window.addEventListener('message',({source,data})=>{
            if(source!==f.contentWindow)return;
            if(data.method==="ui/initialize")send({id:data.id,result:{hostContext:{theme:'dark'},hostCapabilities:{}}});
            if(data.method==="ui/notifications/initialized")window.ready=true;
            if(data.method==="ui/notifications/size-changed"){
                f.height=data.params.height;
                window.sizes.push(data.params.height)
            }
        });
        f.srcdoc=html;document.body.appendChild(f);
    },html);
    await page.waitForFunction(()=>window.ready,undefined,{timeout:8000});
    const ui=page.frames()[1];
    for(const [i,kind] of names.entries()){
        const item=await j(folder+'/views-0-'+kind+'.json');
        const original=digest(JSON.stringify(item.result._meta["native-execution/workbench"].view.data));
        await page.evaluate(({item,i})=>window.present(item,i+1),{item,i});
        const sel='.native-lab[data-kind="'+kind+'"]';
        try{await ui.waitForSelector(sel,{timeout:2400})}
        catch(e){errors.push([kind,await ui.evaluate(()=>document.body.innerText.slice(0,180))]);continue}
        const info=await ui.locator(sel).first().evaluate(async el=>{
            for(let n=0;n<4;n++)await new Promise(requestAnimationFrame);
            const rows=Array.from(el.querySelectorAll('.lab-error code,.lab-changes code'));
            // Use positions of real glyphs, not the computed tab-size of the parent.
            const measured=rows.map(row=>{
                const probe=document.createElement('span');
                probe.textContent='0000000000';probe.style.cssText='position:absolute;visibility:hidden;white-space:pre';
                row.append(probe);
                const char=probe.getBoundingClientRect().width/10;probe.remove();
                const walker=document.createTreeWalker(row,NodeFilter.SHOW_TEXT);
                let text,mark=/^[−+] /.test(row.textContent)?2:row.querySelector('.lab-line-number')?.textContent.length??0;
                const marker=mark;
                while((text=walker.nextNode())){
                    if(mark>=text.length){mark-=text.length;continue}
                    const first=text.data.slice(mark).search(/\S/);
                    if(first>=0){
                        const range=document.createRange();
                        range.setStart(text,mark+first);range.setEnd(text,mark+first+1);
                        const left=range.getBoundingClientRect().left-row.getBoundingClientRect().left-parseFloat(getComputedStyle(row).paddingLeft);
                        return Math.round(left/char-marker);
                    }
                    mark=0
                }
                return null;
            });
            return {measured,kind:el.dataset.kind,chars:el.innerText.length,width:el.scrollWidth,text:el.innerText.slice(0,98),
                images:el.querySelectorAll("img").length,rowText:rows.map(x=>x.textContent),
                tabs:rows.map(x=>getComputedStyle(x).tabSize),st:rows.map(x=>x.querySelectorAll('[class*=hljs]').length),
                error:el.innerText.includes("Структура не соответствует")};
        });
        info.payload=original;
        reports.push(info);
        if(info.error)errors.push(kind);
        if(kind==='diff'||kind==='error')await page.locator('iframe').screenshot({path:out+'/'+tag+'-'+kind+'.png',animations:'disabled'});
    }
    // Character and source guards. Fixture data is never evaluated.
    const examples=[
        ['python','if ready:','print(1)','print(2)',''],
        ['javascript','if (ready) {','show(1);','show(2);','}'],
        ['typescript','if (ready) {','let n: number = 1;','let n: number = 2;','}'],
        ['powershell','if ($ok) {','Write-Output 1','Write-Output 2','}'],
        ['sql','SELECT * FROM (','SELECT 1 AS n','SELECT 2 AS n',') AS t'],
        ['c','int main() {','return 1;','return 2;','}'],
        ['cpp','int main() {','return 1;','return 2;','}'],
        ['csharp','class App {','int n = 1;','int n = 2;','}'],
        ['rust','fn main() {','let x = 1;','let x = 2;','}'],
        ['lua','if a then','print(1)','print(2)','end'],
        ['julia','function f()','return 1','return 2','end'],
        ['matlab','if a','v = 1;','v = 2;','end'],
        ['octave','if a','v = 1;','v = 2;','endif'],
        ['r','if (a) {','print(1)','print(2)','}'],
        ['wasm','(module','(func (result i32) (i32.const 1))','(func (result i32) (i32.const 2))',')','\t'],
        ['python','if ready:\r\n  if ok:','print(1)','print(2)','','    ',8],
        ['python','if ready:\n\tif ok:','print(1)','print(2)','','\t\t',8],
        ['javascript','if (x) {','f("A\tB");','f("C  D");','}','\t'],
        ['python','x = """','literal','changed','"""','  ',2],
        ['python','if ready:','print(1)','print(1)','','  ',2,'    ',4]
    ];
    if(mode!=='base'){
        for(const kind of ['error','diff']){
            const item=await j(folder+'/views-0-'+kind+'.json');
            for(const [ix,[lang,header,a,b,tail,pad='  ',want=4,pad2=pad,want2=want]] of examples.entries()){
                const buildBody=body=>[header,body,...(tail?[tail]:[])].join('\n');
                const before=buildBody(pad+a),after=buildBody(pad2+b);
                const line=header.split('\n').length+1;
                const obj=kind==='error'?{code:before,line,language:lang,message:'Case '+ix}:{before,after,language:lang};
                const view=item.result._meta['native-execution/workbench'].view;
                view.data=obj;view.title='Audit '+ix+' '+lang;
                const rank=40+(kind==='error'?0:examples.length)+ix;
                item.input.title=view.title;item.result._meta['native-execution/title']=view.title;
                await ui.evaluate(()=>{window.lastReview=document.querySelector('.native-lab[data-kind]')});
                await page.evaluate(({item,rank})=>window.present(item,rank),{item,rank});
                await ui.waitForFunction(([kind,ix])=>document.querySelector('.native-lab[data-kind="'+kind+'"]')&&
                    document.querySelector('.native-lab[data-kind="'+kind+'"]')!==window.lastReview&&
                    (kind==='diff'||document.querySelector('.lab-alert')?.textContent==='Case '+ix),[kind,ix],{timeout:3000});
                const sample=await ui.locator('.native-lab[data-kind="'+kind+'"]').first().evaluate(async el=>{
                    await new Promise(requestAnimationFrame);
                    const rows=[...el.querySelectorAll('.lab-error code.lab-remove,.lab-changes code')];
                    const nums=rows.map(r=>r.querySelector('.lab-line-number')?.textContent);
                    return {texts:rows.map((r,i)=>r.textContent.slice(nums[i]?.length??2)),num:nums[0]?Number(nums[0]):null,
                        columns:rows.map((r,i)=>{
                            const pad=r.querySelector('.lab-indent');
                            if(!pad)return r.textContent.slice(nums[i]?.length??2).match(/^[ \t]*/)[0].replaceAll('\t','    ').length;
                            const probe=document.createElement('span');
                            probe.style.cssText='display:inline-block;width:1ch';r.append(probe);
                            const n=pad.getBoundingClientRect().width/probe.getBoundingClientRect().width;
                            probe.remove();return Math.round(n);
                        })};
                });
                const expected=kind==='error'?{texts:[pad+a],num:line,columns:[ix===19?4:want]}:{texts:[pad+a,pad2+b],num:null,columns:[want,want2]};
                const passed=JSON.stringify(sample)===JSON.stringify(expected);
                checks.push({kind,ix,lang,passed,sample,expected});
                if(!passed)errors.push({kind,ix,lang,sample,expected});
            }
        }
    }
    host.push(...await page.evaluate(()=>window.sizes.slice(-14)));
}finally{await browser.close()}
const proof={tag,engine,checks,driver:digest(await readFile(import.meta.filename)),html:digest(html),reports,errors,host};
await writeFile(out+'/'+tag+'-display.json',JSON.stringify(proof,null,4),{flag:'wx'});
const two=reports.slice(-2).map(x=>x.measured);
console.log(JSON.stringify({k:reports.map(t=>t.kind),two,checks:checks.length,errors:errors.slice(0,3),hash:proof.html}));
assert.equal(errors.length,0);
assert.deepEqual(reports.map(t=>t.kind),names);
assert.deepEqual(two,mode==='base'?[[2,2],[0,2,2]]:[[4,4],[0,4,4]]);
assert(reports.slice(-2).every(x=>x.tabs.every(v=>v==='4')&&x.st.some(n=>n>0)));

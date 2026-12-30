// Run the packaged widget on direct Native results. The parent simulates only
// the host messages, selection of the latest tab and viewport, never the UI.
import assert from 'node:assert/strict';
import {readFile,readdir,writeFile,mkdir} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const [folder,out,library,exe,root=resolve(import.meta.dirname,'../plugins/native-code-mode')]=process.argv.slice(2);
const [dir,...extra]=await readdir(join(root,'native-releases'));
assert.equal(extra.length,0);
const hash=v=>createHash('sha256').update(v).digest('hex');
const {nativeViewPage}=await import(pathToFileURL(join(root,'native-releases',dir,'native-raw-view.mjs')));
const widget=await nativeViewPage('raw','javascript',{compiled:true});
const {chromium}=createRequire(import.meta.url)(library);
const read=async name=>JSON.parse(await readFile(join(folder,name+'.json'),'utf8'));
const fields='native-execution/arguments',key='native-execution/latest-batch';
const proof=await read('proof');
assert.equal(proof.engine,dir);
const calls={};
for(const row of proof.calls) calls[row.name]=await read(row.name);
assert(!JSON.stringify(calls).includes('fictional-canary'));
await mkdir(out);
const source=v=>JSON.stringify(v).replace(/</gu,'\\u003c');
function replay(list,current,theme){
    const rows=list.map(name=>structuredClone(calls[name]));
    const {input,result}=rows[current];
    const meta=result._meta;
    meta['native-execution/view-rank']=100;
    meta[key]={waveId:100,current,currentVersion:current,parts:rows.map((_,i)=>i),
        titles:rows.map(v=>v.input.title),states:rows.map(v=>v.result.isError?'error':'report'),
        companions:rows.flatMap((v,i)=>i===current?[]:[{index:i,version:i,...v}])};
    return '<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Аргументы запуска · Native</title>'+
        '<style>html{color-scheme:'+theme+'}body{margin:0;padding:14px;background:'+(theme==='dark'?'#202020':'white')+'}iframe{display:block;margin:auto;width:100%;max-width:804px;border:0}</style>'+
        '<iframe title="Native"></iframe><script>'+
        'const frame=document.querySelector("iframe"),theme='+source(theme)+',data='+source({input,result})+';'+
        'const send=p=>frame.contentWindow.postMessage({jsonrpc:"2.0",...p},"*");'+
        'window.requests=[];window.heights=[];window.onmessage=e=>{if(e.source!==frame.contentWindow)return;const m=e.data;'+
        'if(m.method==="ui/initialize")send({id:m.id,result:{hostContext:{theme},hostCapabilities:{}}});'+
        'if(m.method==="ui/notifications/initialized"){send({method:"ui/notifications/tool-input",params:{arguments:data.input}});send({method:"ui/notifications/tool-result",params:data.result})}'+
        'if(m.method==="ui/notifications/size-changed"){frame.height=m.params.height;heights.push(m.params.height)}'+
        'if(m.method==="tools/call")requests.push(m.params.name)};frame.srcdoc='+source(widget)+';</script></html>';
}
const publicNames=['edit','rerun','repeat','named','wait','large','empty'];
const interactive=replay(publicNames,1,'dark');
assert(!/Efnatii|fictional-canary|WindowsApps|C:(?:\/|\\\\)|native-execution\/failure-watch":"/iu.test(source(publicNames.map(n=>calls[n]))));
const demo=join(out,'arguments.html');
await writeFile(demo,interactive,{flag:'wx'});
const output={engine:dir,driver:hash(await readFile(import.meta.filename)),widget:hash(widget),
    standalone:hash(interactive),transport:hash(await readFile(join(folder,'proof.json'))),
    cases:[],heights:[],requests:[],errors:[],screens:[]};
const browser=await chromium.launch({executablePath:exe,headless:true,chromiumSandbox:true,
    args:['--disable-background-networking','--disable-sync','--disable-component-update','--no-default-browser-check']});
try {
    for(const [width,theme] of [[760,'dark'],[340,'dark'],[540,'light']]){
        const context=await browser.newContext({viewport:{width,height:900},colorScheme:theme});
        await context.route(/^https?:/u,route=>route.abort());
        const page=await context.newPage();
        page.on('pageerror',e=>output.errors.push(e.message));
        async function verify(names,current,indices){
            const html=replay(names,current,theme);
            await page.goto('about:blank');
            await page.setContent(html);
            const scope=page.frames()[1];
            await scope.waitForSelector('[role=tab][aria-selected=true]',{timeout:5000});
            for(const idx of indices){
                const name=names[idx];
                const tab=scope.locator('[role=tab]').nth(idx);
                await tab.evaluate(el=>el.click());
                await scope.waitForFunction(i=>document.querySelectorAll('[role=tab]')[i]?.getAttribute('aria-selected')==='true',idx,{timeout:2600});
                const observation=await scope.evaluate(async()=>{
                    const heights=[];
                    for(let i=0;i<8;i++){
                        await new Promise(requestAnimationFrame);
                        heights.push(Math.round(document.body.getBoundingClientRect().height));
                    }
                    const panel=document.querySelector('[role=tabpanel]');
                    const fields=[...panel.querySelectorAll('.invocation-arguments')];
                    const figure=fields[0];
                    const fold=figure?.querySelector('button.output-disclosure');
                    const texts=()=>[...figure?.querySelectorAll('.source-row')??[]].map(x=>x.textContent);
                    const visible=fold&&!fold.hidden;
                    let expansion;
                    if(visible){
                        const h=figure.offsetHeight;
                        fold.click();
                        await new Promise(requestAnimationFrame);
                        const big=figure.offsetHeight;
                        fold.click();
                        await new Promise(requestAnimationFrame);
                        expansion=[h,big,figure.offsetHeight];
                    }
                    return {panels:fields.length,headings:[...panel.querySelectorAll('figcaption')].map(x=>x.textContent),
                        rows:texts(),heights,expansion,leak:panel.textContent.includes('fictional-canary'),
                        wide:document.body.scrollWidth>document.documentElement.clientWidth+1,
                        text:panel.textContent,controls:figure?.querySelectorAll('.output-disclosure').length};
                });
                const {panels,headings,rows,heights,expansion,leak,wide,text,controls}=observation;
                console.log(width,name,headings.slice(0,3).join(' / '));
                assert(!wide&&!leak);
                const info=calls[name].result._meta[fields];
                assert.equal(panels,info?1:0,name);
                if(info){
                    assert.equal(controls,1);
                    assert.deepEqual(rows,info.rows.map(([k,v])=>typeof k==='string'?k+' = '+v:v));
                    const pos=headings.findIndex(v=>v.startsWith('Аргументы · '));
                    assert.equal(pos,1,name+' '+headings.join(','));
                    assert(!headings[0].includes('скрыто аргументов'));
                    assert.ok(headings.length>=3 || name==='background');
                }
                if(name==='large')assert(expansion && expansion[0]===expansion[2] && expansion[1]>expansion[0]);
                if(['edit','rerun','repeat'].includes(name)){
                    const expected={edit:'37',rerun:'59',repeat:'50'}[name];
                    assert(text.includes(expected));
                    assert.equal(text.includes('план.csv'),name==='rerun');
                }
                assert.equal(new Set(heights.slice(-4)).size,1);
                const focus={width,theme,name,panels,rows:rows.length,expansion,stable:true};
                output.cases.push(focus);
                if(['rerun','named','wait','edit','large'].includes(name)&&!output.screens.find(s=>s.name===name&&s.width===width)){
                    const path=join(out,name+'-'+width+'.png');
                    await page.locator('iframe').screenshot({path,timeout:2900});
                    output.screens.push({name,width,sha256:hash(await readFile(path))});
                }
            }
            const report=await page.evaluate(()=>({requests:window.requests,heights:window.heights}));
            output.requests.push(...report.requests);
            output.heights.push(report.heights);
        }
        await verify(publicNames,1,[1,0,2,1,3,5,4,6,1]);
        await verify(['initial','failed','background','report','literal','file'],0,[0,1,2,3,4,5]);
        await context.close();
    }
    assert.equal(output.cases.length,45);
    assert.deepEqual(output.requests,[]);
    assert.deepEqual(output.errors,[]);
    await writeFile(join(out,'proof.json'),JSON.stringify(output,null,2));
    console.log('Measured',output.cases.length,'tab selections, no extra reads.');
} finally {
    await browser.close();
}

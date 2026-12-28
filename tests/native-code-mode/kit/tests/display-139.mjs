// Check the real renderer functions in an offline Chromium context. The desktop
// host is verified separately through the compiled widget and the MCP protocol.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import {writeFile,mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {samples,literal} from './display-input-139.mjs';
const [engine,api,executablePath,out] = process.argv.slice(2);
const mod=await import(pathToFileURL(join(engine,'native-raw-view.mjs')));
const {chromium}=createRequire(import.meta.url)(api);
const digest=v=>createHash('sha256').update(v).digest('hex');
const html=await mod.nativeViewPage('raw','javascript');
const inject='connectRawView(); // NATIVE_APP';
assert.ok(html.includes(inject));
await mkdir(out,{recursive:true});
const exact=Object.entries(literal).every(([lang,s])=>mod.layoutSource(s,lang).text===s);
const signs=[
  ['{ const paths={input:"C:/work/project",output:"D:/tmp/out"}; }','javascript'],
  ["[{'name': 'QF1', 'price': 42}, {'name': 'QF2', 'price': 17}]",'python'],
  ['#!/usr/bin/octave-cli\nv=[2 3];disp(v);','octave'],
  ['using LinearAlgebra\nv=[1,2];println(sum(v))','julia'],
  ['local s=require("json");print(s)','lua'],
  ["x<-c(3,4);mean(x)",'r'],
  ['{"result":"using LinearAlgebra\\nprintln(123)"}','json'],
  ['<p>x &lt;- c(1,2)</p>','xml'],
  ['Сравнить размеры в R, Julia, MATLAB и Octave.','text'],
  ['exit status 42','text'],
  ['1.5.28','text'],
  ['C:\\Models\\Octave\\load.m','text'],
  ['package version ^2.0.4','text'],
  ['Ошибок нет. В строке указано Console.WriteLine(42)','text'],
  ['# Справка\n\n~~~julia\nusing LinearAlgebra\n~~~','markdown'],
].map(([value,expected])=>({value,expected,observed:mod.outputLanguage(value)}));
const errors=[],rows=[];
const browser=await chromium.launch({executablePath,headless:true,chromiumSandbox:true,
 args:['--disable-background-networking','--no-default-browser-check','--disable-sync']});
try {
  const page=await browser.newPage({viewport:{width:728,height:750}});
  await page.route('**/*',r=>r.abort());
  page.on('pageerror',err=>errors.push(String(err)));
  await page.setContent(html.replace(inject,'Object.assign(window,{archiveText,foldCode,outputPanel,sourcePanel});'));
  for(const [language,source] of Object.entries(samples)){
    const {text,rows:mapping}=mod.layoutSource(source,language);
    const report=mod.reportCodeBlock(source,language);
    const rule={
      inferred:mod.outputLanguage(source)===({node:'javascript',octave:'matlab'}[language]||language),
      layout:text!==source&&text.includes('\n')&&Boolean(mapping)&&mapping.length===text.split('\n').length,
      stable:mod.layoutSource(text,language).text===text,
      report:report.slice(report.indexOf('\n')+1,report.lastIndexOf('\n'))===text,
      literal:mod.reportCodeBlock(source,language,true)===mod.codeBlock(source,language),
    };
    const panes=await page.evaluate(({language,source,expected})=>{
      const main=document.querySelector('main');
      main.replaceChildren();
      const report={};
      function add(key,part){
        if(!main.contains(part)) main.append(part);
        const panel=part.querySelector('.source-rows,.output-lines')||part.querySelector('pre')||part;
        const rows=[...panel.querySelectorAll('.source-row')];
        const shown=rows.length?rows.map(el=>el.textContent).join('\n'):panel.textContent;
        const tokens=[...panel.querySelectorAll('[class*="hljs-"]')];
        const sel=getSelection();
        sel.selectAllChildren(panel);
        const dt=new DataTransfer();
        const copy=new ClipboardEvent('copy',{bubbles:true,cancelable:true,clipboardData:dt});
        panel.dispatchEvent(copy);
        const kept=copy.defaultPrevented?dt.getData('text/plain'):sel.toString();
        sel.removeAllRanges();
        report[key]={matches:shown===expected,copy:kept===source,tokens:tokens.length,
          colors:new Set(tokens.map(t=>getComputedStyle(t).color)).size,
          first:tokens.slice(0,2).map(t=>[t.className,t.textContent]),
          ...(shown===expected?{}:{sample:shown.slice(0,125)})};
      }
      add('code',foldCode(source,'Код',language));
      add('cell',sourcePanel(source,'Код ячейки',language));
      add('archiveCode',archiveText(source,'Код',language));
      add('output',outputPanel(source,'Вывод',language));
      add('extra',outputPanel(source,'Дополнительно',language,false,'detail'));
      add('archive',archiveText(source,'Дочитать',language));
      add('automatic',outputPanel(source,'Автоопределение',undefined));
      add('autoArchive',archiveText(source,'Дочитать без подсказки',undefined));
      return report;
    },{language,source,expected:text});
    const overflow=[];
    for(const width of [336,728]){
      await page.setViewportSize({width,height:780});
      overflow.push(await page.evaluate(()=>Math.max(0,document.documentElement.scrollWidth-innerWidth)));
    }
    const png=await page.locator('main').screenshot({path:join(out,language+'.png')});
    const good=Object.values(rule).every(Boolean)&&!overflow.some(Boolean)&&
      Object.values(panes).every(x=>x.matches&&x.copy&&x.tokens>0);
    rows.push({language,rule,good,panes,overflow,source,text,sha256:digest(png)});
    const summary=Object.entries(panes).filter(([k,v])=>!v.matches||!v.copy||!v.tokens).map(([k,v])=>k+(!v.matches?'M':'')+(!v.copy?'C':'')+(!v.tokens?'H':''));
    if(!good)console.log(language,summary.join(' '),overflow,Object.keys(rule).filter(k=>!rule[k]));
  }
}finally{await browser.close();}
const ok=rows.filter(x=>x.good).length;
await writeFile(join(out,'checks.json'),JSON.stringify({exact,signs,controls:Object.keys(literal).length,errors,ok,rows},null,2)+'\n',{flag:'wx'});
console.log('OK',ok,'/',rows.length,'literal',exact,'errors',errors.slice(0,2));
assert.deepEqual(signs.filter(x=>x.observed!==x.expected),[]);
assert.equal(ok,15);
assert.ok(exact&&!errors.length);

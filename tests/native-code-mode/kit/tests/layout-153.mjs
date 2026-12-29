// Inspect tokens and line mappings without executing the examples. Python AST is checked by check_153.py.
import {readFile,readdir,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
const [plugin,packages,receipt] = process.argv.slice(process.argv[1]?.endsWith('layout-153.mjs')?2:1);
const entries=await readdir(join(plugin,'native-releases'));
if(entries.length!==1)throw Error('Нужна одна версия');
const folder=join(plugin,'native-releases',entries[0]);
const {layoutSource,reportCodeBlock,reportCodeFence,codeBlock}=await import(pathToFileURL(join(folder,'native-raw-view.mjs')));
const {parse}=await import(pathToFileURL(join(packages,'node/node_modules/@babel/parser/lib/index.js')));
const digest=x=>createHash('sha256').update(x).digest('hex');
const ast=(s,language)=>JSON.stringify(parse(s,{sourceType:'module',plugins:language==='typescript'?['typescript']:[]}).program,
 (k,v)=>['start','end','range','extra','loc','errors','leadingComments','trailingComments','innerComments'].includes(k)?undefined:v);
const p='python',j='javascript',t='typescript',w='powershell';
const tests=[
 [p,'items=85;pages=(items+41)//42;print(pages)','//'],
 [p,'total=135;total//=7;print(total)','//='],
 [p,'scale=1.e-6;print(scale)','1.e-6'],
 [p,'dist=2.E+7j;print(dist)','2.E+7j'],
 [p,'def n(x):\n if x>0:return (x-1)//4\n return 0\nprint(n(3))','//'],
 [p,'import pathlib as p\nq=p.Path("C:/work/sources")/"run.py";print(str(q))','"C:/work/sources"'],
 [p,'s="phase; //    tag";t=f"{5//2:03d}";print(s,t) # keep //','//    tag'],
 [p,'values=[(number,number**2,number//4) for number in range(3,144) if number%3==0 and number**2>45 and (number+2)%7!=0 and number%12!=8]','//',120],
 [p,'cost=882;fee=cost//2 if cost>150 else cost//3;print(fee)','//'],
 [p,'def f(x):\r\n if x:\r\n  return x//2\r\n return 0\r\n','//'],
 [p,'x="""a  / /  b\n c,d""";print(x)','a  / /  b'],
 [p,'n=5;print([n//i for i in (1,2,4)])','//'],
 [p,'print(1.e-4 + 1E-2 + .4E+2)','1.e-4'],
 [p,'step=2;seq=list(range(5));print(seq[::step])','::'],
 [p,'x=3;print(f"{x=}",f"{x//2}",x//2)','{x=}'],
 [j,'const q=prices.reduce((a,b)=>a+b,0)/2;console.log(q);','\n'],
 [j,'const k=1.e-4;const a=.33e-7;console.log(k+a)','1.e-4'],
 [j,'const rx=/[/;]{2,}/g;console.log(rx.test("//"))','/[/;]{2,}/g'],
 [j,'const report={source:"a,b;{ }",value:Math.round(42),flags:["A","B"]};if(report.value>2){console.log(report)}','a,b;{ }'],
 [j,'const d=new Date();const ratio=d.valueOf()/1000;console.log(ratio)','\n'],
 [t,'const input:number[]=[1,2,3];const result=input.map((n:number)=>n/2);console.log(result)','\n'],
 [t,'const code:string="C:/shared/bin/x --help";const n:number=1.E+3;console.log(code,n)','1.E+3'],
 [w,"& 'C:/Program Files/Python/python.exe' -X utf8 -u 'C:/some/path.py' -Item x-2","-X utf8 -u"],
 [w,'$i=4;$x=$i/2;Write-Output "a; b $x"','"a; b $x"'],
 [w,'$files=Get-ChildItem -LiteralPath "D:\\lab" | Where-Object {$_.Length -gt 4};$files.Count','-gt 4'],
 ['sql',"select count(*) as n from parts where name='Price; //  x' and total>=1.E-5 order by name;",'1.E-5'],
 [j,'{ const map='+JSON.stringify(Object.fromEntries(Array.from({length:18},(_,n)=>['key'+n,'C:/project/item number '+n+'.json'])))+';console.log(map.key1); }','\n',100],
 [p,'def summarize(batch):\n return dict('+Array.from({length:8},(_,i)=>'part_'+i+'=batch['+i+']').join(',')+')','\n',85],
 [j,'const entries=rows.map(r=>[r.key,Number(r.cost),r.title,r.supplier,r.code,r.version,r.source,r.amount]);console.log(entries);','\n',108],
 [p,"x=1;print(x) # tag: //= and 1.e-55",'tag: //= and 1.e-55'],
 [j,'const x=String(1);const flag=x==="1";if(flag){console.log(x)}else{throw Error("other")}','\n'],
 [p,'numbers=[24,42,52];print({n: n//6 for n in numbers})','//']
];
const cases=tests.map(([language,input,marker,width],i)=>{
 const {text,rows}=layoutSource(input,language);
 const report=reportCodeBlock(input,language);
 const asFence=reportCodeFence(codeBlock(input,language));
 const literal=reportCodeBlock(input,language,true);
 const rowCount=text.split(/\r\n|\r|\n/).length-Number(text.endsWith('\n'));
 const checks={
   chars:input.replace(/\s/g,'')===text.replace(/\s/g,''),
   literal:literal===codeBlock(input,language),
   report:report===codeBlock(text,language)&&report===asFence,
   lines:!rows||rows.length===rowCount&&rows.every((x,k)=>x>0&&x<=input.split('\n').length&&(!k||rows[k-1]<=x)),
   marker:text.includes(marker),width:!width||Math.max(...text.split('\n').map(s=>s.length))<=width
 };
 if(language===j||language===t)try{checks.ast=ast(input,language)===ast(text,language)}catch{checks.ast=false}
 const bad=Object.keys(checks).filter(k=>!checks[k]);
 return {id:'T'+String(i+1).padStart(2,'0'),language,input,text,checks,bad};
});
const result={source:digest(await readFile(join(folder,'native-raw-view.mjs'))),count:cases.length,cases};
if(receipt)await writeFile(resolve(receipt),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify([tests.length,cases.filter(c=>c.bad.length).map(c=>[c.id,c.bad])]));

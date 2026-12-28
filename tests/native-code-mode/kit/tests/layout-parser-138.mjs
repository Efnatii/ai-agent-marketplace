// Run with an explicit Native dependency root. No package installs at test time.
import {readFile,writeFile,readdir} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {resolve,join} from 'node:path';
import {performance} from 'node:perf_hooks';
const [dependencies,output,plugin=join(import.meta.dirname,'../plugins/native-code-mode')]=process.argv.slice(2);
const [entry]=await readdir(join(plugin,'native-releases'));
const {layoutSource}=await import(pathToFileURL(join(plugin,'native-releases',entry,'native-raw-view.mjs')));
const {parse}=await import(pathToFileURL(join(dependencies,'node/node_modules/@babel/parser/lib/index.js')));
const controls={
 javascript:[
  "{ const l={\"path0\":\"C:/Local/Project alpha/Records/checks-0/sources/code/functions.js\",\"path1\":\"C:/Local/Project alpha/Records/checks-1/sources/code/functions.js\",\"path2\":\"C:/Local/Project alpha/Records/checks-2/sources/code/functions.js\",\"path3\":\"C:/Local/Project alpha/Records/checks-3/sources/code/functions.js\",\"path4\":\"C:/Local/Project alpha/Records/checks-4/sources/code/functions.js\",\"path5\":\"C:/Local/Project alpha/Records/checks-5/sources/code/functions.js\",\"path6\":\"C:/Local/Project alpha/Records/checks-6/sources/code/functions.js\",\"path7\":\"C:/Local/Project alpha/Records/checks-7/sources/code/functions.js\",\"path8\":\"C:/Local/Project alpha/Records/checks-8/sources/code/functions.js\",\"path9\":\"C:/Local/Project alpha/Records/checks-9/sources/code/functions.js\",\"path10\":\"C:/Local/Project alpha/Records/checks-10/sources/code/functions.js\",\"path11\":\"C:/Local/Project alpha/Records/checks-11/sources/code/functions.js\",\"path12\":\"C:/Local/Project alpha/Records/checks-12/sources/code/functions.js\",\"path13\":\"C:/Local/Project alpha/Records/checks-13/sources/code/functions.js\",\"path14\":\"C:/Local/Project alpha/Records/checks-14/sources/code/functions.js\",\"path15\":\"C:/Local/Project alpha/Records/checks-15/sources/code/functions.js\",\"path16\":\"C:/Local/Project alpha/Records/checks-16/sources/code/functions.js\",\"path17\":\"C:/Local/Project alpha/Records/checks-17/sources/code/functions.js\",\"path18\":\"C:/Local/Project alpha/Records/checks-18/sources/code/functions.js\",\"path19\":\"C:/Local/Project alpha/Records/checks-19/sources/code/functions.js\",\"path20\":\"C:/Local/Project alpha/Records/checks-20/sources/code/functions.js\"},fs=await import(\"node:fs/promises\"),path=await import(\"node:path\"),read=async f=>(await fs.readFile(f,\"utf-8\")).replace(/^\\uFEFF/,\"\");\nconst text=await read(l.path0);nodeRepl.write(text);\n}",
  "function onClick(){if(x){return y;}else{return 0;}}const d=[1,2,3];",
  "const p={s:\"[,]; }\",q:{k:\"a second string, with a comma\",path:\"C:/tmp/Example of a long title with spaces.txt\"}};console.log(p);",
  "const row=xs.map(x=>({a:x,b:x+'a'.repeat(125)}));",
  "async function read(){\nconst items=await service();\nreturn items?.map(row=>row.id);\n}\nread();",
  "function test(x){return /[}]+/.test(x);}console.log(test(\"}}\"));",
  'const a=2,b=8;const v={a,b};console.log(a*b+3,v);',
  'let p=3;const f=x=>{if(x>p){return {ok:true,x};}else{return null;}};console.log(f(6));',
  'const s="Строка;  внутри  строки";const t="a\\\"b"; // q;   x',
  'const s=/[а-я;\\/]/giu;const flag=s.test("текст");',
  'for(let i=0;i<3;i++){console.log(i);}',
  'const a=1;const v=\x60КНС; 1 \x24{a*8}\x60;console.log(v);',
  'const list=[1,2,3];const sum=list.reduce((n,x)=>n+x,0);',
  'const p = await Promise.allSettled([read("a"),read("b")]);text(p);',
  'let q=0;q+=2;q**=3;const d=q/2;console.log(d);',
  'const s="line 1";\r\nconst y=1.5e-3;nodeRepl.write({s,y});\r\n',
  'let a=1;let b=2;const c=a+++b;console.log(c);',
  'const q=2; if(q) /[=;]/.test("a;b");',
  'const x={p:null};const out=x?.p??"n";console.log(out);',
  'function* vals(){yield* [6,7];}const a=[...vals()];',
  'function first(){return 7;}function second(){return 8;}console.log(first()+second());',
  'if (flag){}nextJob();',
  'try{run();}catch(err){warn(err);}finally{close();}done();',
  'do{tick();}while(stillWorking);finish();',
  'const view=()=>{return {a:1};};view();',
  'const text="}console.log(";const apply=(fn)=>{fn();};apply(()=>{});',
  'const a=2/* note;   spaces */;const b=3;',
  'const buffer=Buffer.from([0,1]); const q=buffer[0]>>2;',
  'let a=0x5e;a>>=2;a<<=1;a>>>=1;',
  'const x=1;const s=\x60a \x24{(x)=>{return x;}}\x60;',
  'const j=JSON.parse("{\\"a\\":42}");nodeRepl.write(j.a);',
  'const pin=<div data-v="a; b">1*2</div>; const x=2;',
  'const node=<Input size={1} label="a  + b" />; const y=5;'
 ],
 typescript:[
  'const d=(x:number)=>{return 2*x;};const row={key:"ЩА",qty:21};console.log(d(row.qty));',
  'const counts:number[]=[18,24];function total(a:number[]) {return a.reduce((x,y)=>x+y,0);}console.log(JSON.stringify({quantity:total(counts)}));',
  'function make(){return {n:4};}const model=make();console.log(model.n);',
  'const point = {x:4,y:5} as const;const x=point.x;',
  'const test = {b:1} satisfies Record<string,number>;console.log(test.b);',
  'type Pair<T>=[T,T];const q:Pair<number>=[6,7];',
  'interface Item{qty:number;label:string};let k:Item={qty:6,label:"A;B"};',
  'function id<T extends number>(x:T):T{return x;}const x=id(6);',
  'const a:ReadonlyArray<string>=["a","b"];console.log(a[0]);',
  'const a=new Map<string,number>();a.set("a;1",1);',
  'const fn=async(x:number)=>{await delay(x);return x*x;};'
 ],
 python:[
  "from pathlib import Path\nimport sys\nsys.dont_write_bytecode=True\n_perf=Path('C:/Projects/Specifications/checks')\nexec(compile((_perf/'paths.py').read_text('utf-8-sig'),str(_perf/'paths.py'),'exec'))\ndef hot38(engine,file):\n a=json.loads(nd(Z/'catalog-cost.mjs',engine,H/'packages/native',5,'trace',cwd=Z,timeout=60));save(Z/(file+'.json'),a)\n for r in a[-4:]:print(r[\"name\"],round(r[\"dt\"],1),r['counts'],r['unique'],r['keys'])\nhot38(E,'catalog-trace0')",
  "def f(rows):\n for r in rows:\n  if r.get('ok'):\n   print(r['qty'],r['unit'])\n  else: print('n/a')\n return rows",
  "if {'a':1} == x:print('ok')",
  "if a[1:3]:x=1;y=2;print(x,y)",
  "if fn(lambda x: x+1):print(3)",
  "data={'levels':[1,2,3],'table':{'long_identifier':'value, with spaces here','source_file':'data/A/B/C/D'}}",
  "def wrap(row):\n if row:\n  return (row['a'],\n     row['b'])\n return None\nprint(wrap(None))",
  "def wrap(x:int=4)->int:\n  # comment\n  x+=3\n  return x\n",
  "match x:\n case 0: print('zero')\n case _: print(x)",
  "total=0\nfor i in range(7):total+=i;print(i,total)",
  "def t(a,b):\n\treturn a+b\nprint(t(3,4))",
  "def work(a,b):\n if a:\n    b=1\n c=42\n return a+b+c",
  "q={'num':6,'unit':'кВт'}\nprint(f'{q[\"num\"]:d} {q[\"unit\"]}')",
  'qty=6;price=7;print(qty*price) # comment; ;',
  'x=1;label="с\\\"трока;  2";print(label,x)',
  'x=2;value=f"Итог; {x*2:10.2f}";print(value)',
  'xs=[1,2,3];ys=xs[1:];print(xs[::2])',
  'a={"v":3,"t":"a: b"};print(a["v"])',
  'n=0; n+=3; n**=4; n//=3',
  'v=10; assert(v:=v-2)==8',
  's="a";y=r"p:\\1;3";print(s+y)',
  'q=1.2e-4;print(-q,+q,(-q)**2)',
  'if True: a=1;b=2;print(a+b)',
  'def x(q=7):\r\n    return q*6\r\nprint(x())\r\n',
  'a=lambda x:x**2;b=[a(n) for n in range(3)]',
  's="""1;\n2; 3"""\nprint(s)',
  'x=1 \\\n+ 2\nprint(x)',
  'def mul(a,b,/,*,factor=1): return a*b*factor',
  'q=3;value=f"{q=}, {q * 2:.2f}";print(value)'
 ],
 powershell:[
  "$q=6;$price=7;$sum=$q*$price;Write-Output $sum",
  "$s='C:\\Каталог с пробелом\\a-b.py';Write-Output $s",
  "$k=@{q=6; unit=7};$s=$k.q*$k.unit",
  "$x=Get-Item -LiteralPath '.\\КНС 2.ps1';$x.FullName",
  "$m=1..4|ForEach-Object {$_*2}; $m",
  "$q=1; if($q -lt 4){$q++;Write-Output $q}",
  "$q=6;\"a; $($q * 4)\"; #  hi",
  "Write-Output -InputObject 'a;  b';Write-Output -InputObject -7",
  "$s=@'\nx; 3\n'@\nWrite-Output $s",
  "$t=@(1,2,3);$sum=($t|Measure-Object -Sum).Sum"
 ],
 sql:[
  'select sum(qty*unit) as total from (values (6,7)) t(qty,unit) where qty>0',
  'select * from invoices where vendor=\'A;B\' and qty>=2 order by qty desc;',
  'select item,round(sum(price*qty),2) as overall from ledger group by item having sum(qty)>0',
  'SELECT "a b", \'Номер;  6\' as note FROM records WHERE id<>0;',
  'with x as (select 2 as q) select x.q*7 as n from x;',
  'select 2+5, 3*4;select 11 as N; -- x;y',
  'select 6 as a,7 as b, a::decimal(12,2) as amount',
  "select count(*) from purchase where qty<=10 and contact='a''b';",
  'select 1.2e-4, -5, x / 2 as half from data;'
 ]
};
const items=[];
const ast=(s,lang)=>JSON.stringify(parse(s,{sourceType:'module',plugins:lang==='typescript'?['typescript']:['jsx']}),
 (k,x)=>['start','end','loc','extra','range','errors'].includes(k)?undefined:x);
for(const [language,list] of Object.entries(controls))for(const [id,source]of list.entries()){
  const x=layoutSource(source,language);
  const record={id,language,source,text:x.text,chars:source.replace(/\s/gu,'')===x.text.replace(/\s/gu,''),
    rowMap:!x.rows||x.rows.length===x.text.split(/\r?\n/).length-Number(x.text.endsWith('\n'))};
  if(['javascript','typescript'].includes(language)){
    try{record.parse=ast(source,language)===ast(x.text,language)}catch(e){record.parse=false;record.error=e.message.slice(0,90)}
  }
  const breaks={
    'function first()':['}\nfunction second()', '}\nconsole.log('],
    'if (flag){}':['{}\nnextJob('],
    'try{run();}':['} catch', '} finally', '}\ndone('],
    'do{tick();}':['} while'],
    'const counts:number[]':['}\nconsole.log('],
    'function make()':['}\nconst model']
  };
  for(const [prefix,patterns] of Object.entries(breaks))if(source.startsWith(prefix)){
    record.layout=patterns.every(p=>x.text.includes(p));
    if(!record.layout)record.error='Incorrect block boundary';
  }
  items.push(record);
}
const space=performance.now();
const guards=[';'.repeat(13999),'/'.repeat(13800),'{"'.repeat(6800),' \n'.repeat(2000),'9'.repeat(50000),'/*'.repeat(6000)+'\n'+'x'.repeat(1000),'{{'.repeat(4000), 'foo=1'.repeat(2100)];
const guardsOk=guards.every(s=>typeof layoutSource(s,'javascript').text==='string');
const elapsed=performance.now()-space;
const bad=items.filter(x=>!x.chars||!x.rowMap||x.parse===false||x.layout===false);
const data={items,guardsOk,elapsed,bad:bad.length};
await writeFile(output,JSON.stringify(data),{flag:'wx'});
console.log(items.length,bad.length,Math.round(elapsed),bad.slice(0,1));
if(!guardsOk||bad.length||elapsed>1800)process.exitCode=1;

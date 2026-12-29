// Same inputs on the previous and current renderer. Never execute text received from a report.
import {readFile, readdir, writeFile} from 'node:fs/promises';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=resolve(process.argv[2]||join(import.meta.dirname,'../plugins/native-code-mode'));
const [tag,...extra]=await readdir(join(root,'native-releases'));
assert.equal(extra.length,0);
const dir=join(root,'native-releases',tag);
const {layoutSource,reportCodeBlock,codeBlock,formatJsonLayout,reportCodeFence}=await import(pathToFileURL(join(dir,'native-raw-view.mjs')));
const {formatResultText}=await import(pathToFileURL(join(dir,'native-repl-presentation.mjs')));
const sha=x=>createHash('sha256').update(x).digest('hex');
const functions=[
 ['javascript','if(ok){if(value){next();}done();}',[0,4,8,4,4,0]],
 ['javascript','if (ok) {\n  if (value) {\n    next();\n  }\n}',[0,4,8,4,0]],
 ['javascript','function t() {\r\n\tconst name = "T\\t A  A";\r\n\treturn name;\r\n}',[0,4,4,0]],
 ['typescript','const check = (x: number) => {if(x){return x;}return 0;};',[0,4,8,4,4,0]],
 ['javascript','const prices = {\n  QF1: 27,\n  values: [\n    7,\n    8\n  ]\n};',[0,4,4,8,8,4,0]],
 ['python','def f(x):\n  if x:\n    return x\n  return 0',[0,4,8,4]],
 ['python','def f():\n\tif True:\n\t\treturn "  test  "',[0,4,8]],
 ['powershell','if($ok){if($on){Write-Output 42}}',[0,4,8,4,0]],
 ['powershell','if ($n) {\n  $total = 17 * 89\n  Write-Output $total\n}',[0,4,4,0]],
 ['sql','SELECT * FROM (\n  SELECT 7 AS n\n) AS t',[0,4,0]],
 ['c','int main(){if(1){return 0;}}',[0,4,8,4,0]],
 ['cpp','int main() {\n  return 0;\n}',[0,4,0]],
 ['csharp','class Example {\n  void Run() {\n    Work();\n  }\n}',[0,4,8,4,0]],
 ['rust','fn main() {\n  let a = 42;\n}',[0,4,0]],
 ['lua','if x then\n  print(1)\nend',[0,4,0]],
 ['julia','function f()\n  return 42\nend',[0,4,0]],
 ['matlab','if a\n  b = [1 2; 3 4];\nend',[0,4,0]],
 ['octave','if a\n  b=42;\nendif',[0,4,0]],
 ['r','if (ready) {\n  print(42)\n}',[0,4,0]],
 ['wasm','(module (func (result i32) (i32.const 42)))',[0,4,8,4,0]],
 ['typescript','if (a) {\n    const v = "x  y";\n}',[0,4,0]]
];
const shape=s=>s.split(/\r?\n/).map(x=>x.match(/^ */)[0].length);
const rows=functions.map(([lang,input,want],index)=>{
    const shown=layoutSource(input,lang);
    const out=formatResultText(input,true,false,lang);
    const s=shown.text;
    const checks={
        indent:String(shape(s))===String(want)&&!(/^\s*\t/m.test(s)),
        original:reportCodeBlock(input,lang,true)===codeBlock(input,lang),
        spelling:s.replace(/\s/g,'')===input.replace(/\s/g,''),
        source:reportCodeBlock(input,lang)===codeBlock(s,lang),
        fence:reportCodeFence(codeBlock(input,lang))===codeBlock(s,lang),
        output:out===s.replace(/\r\n?/g,'\n'),
        lineEndings:!input.includes('\r\n')||s.split('\r\n').length===input.split('\r\n').length,
        mapping:!shown.rows||shown.rows.length===shape(s).length&&shown.rows.every((n,i)=>n>=1&&n<=shape(input).length&&(!i||n>=shown.rows[i-1])),
    };
    if(index===2)checks.string=s.includes('"T\\t A  A"');
    if(index===6)checks.string=s.includes('"  test  "');
    return {id:index+1,lang,input,want,shown:s,out,checks,ok:Object.values(checks).every(Boolean)};
});
const data='{"q":1.20,"q":[9007199254740993,"x\\t  y"]}';
const structured=formatJsonLayout(data);
const safety={
    json:structured==='{\n    "q": 1.20,\n    "q": [\n        9007199254740993,\n        "x\\t  y"\n    ]\n}',
    saved:layoutSource('a="""item\n  fixed\n\tliteral"""','python').text==='a="""item\n  fixed\n\tliteral"""',
    caret:layoutSource('[eval]:1\n  foo(\n     ^\nSyntaxError: Unexpected end of input\nNode.js v24.0.0','javascript').text.includes('\n  foo(\n     ^\n'),
    tsv:layoutSource('Key\tValue\nA\t1','tsv').text==='Key\tValue\nA\t1',
    quotedTab:layoutSource('function t(){\n\treturn "A\tB";\n}','javascript').text.includes('\n    return "A\tB";'),
    raw:reportCodeBlock('if(x){f();}','javascript',true)===codeBlock('if(x){f();}','javascript'),
    scalar:formatResultText('Hello  World')==='Hello  World',
    jsonInvalid:formatJsonLayout('{"x":[')==='{"x":[',
    bound:layoutSource('if(x){f();}','javascript',5).text==='if(x){f();}',
};
const result={engine:tag,driver:sha(await readFile(import.meta.filename)),layout:sha(await readFile(join(dir,'native-raw-view.mjs'))),
    report:sha(await readFile(join(dir,'native-repl-presentation.mjs'))),rows,safety};
if(process.argv[3])await writeFile(process.argv[3],JSON.stringify(result,null,2)+'\n',{flag:'wx'});
const bad=rows.filter(x=>!x.ok).map(x=>[x.id,Object.keys(x.checks).filter(k=>!x.checks[k])]);
console.log(JSON.stringify({bad,safety:Object.keys(safety).filter(k=>!safety[k])}));
if(process.argv[4]!=='before')assert(!bad.length&&Object.values(safety).every(Boolean));

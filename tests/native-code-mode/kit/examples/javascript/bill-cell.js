// @exec: {"yield_time_ms":60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
async function example20(id,file){
 const native=async args=>{
   let r=await tools.mcp__native_js__js({...args,output_format:'raw',timeout_ms:90000,yield_after_ms:13000});
   while(r.structuredContent?.state==='running')r=await tools.mcp__native_js__js({title:'Дождаться результата проверки',job_id:r.structuredContent.job_id,wait_ms:15000,output_format:'raw'});
   const data=r.structuredContent;
   if(r.isError||data?.exit_code)throw Error(data?.stderr?.text||r.content[0]?.text);
   return (data?.stdout?.text??r.content[0]?.text??'').trim().replace(/\x1b\[[0-9;]*m/g,'');
 };
 const first=await Promise.allSettled([
  native({title:'Найти «Контактер» в ведомости через openpyxl и RapidFuzz',language:'python',session_id:id,inputs:{file},code:`import openpyxl,json
from rapidfuzz import process,fuzz
book=openpyxl.load_workbook(native_values['file'],read_only=True)
rows=list(book['Аппараты'].values)[1:]
book.close()
match,score,at=process.extractOne("Контактер",[r[1] for r in rows],scorer=fuzz.ratio)
assert match=="Контактор" and 85<score<100
print(json.dumps({"items":rows,"matched":match,"row":at+2,"similarity":round(score,1)},ensure_ascii=False))`}),
  native({title:'Независимо сверить количество через ImportExcel',language:'powershell',session_id:id,code:`$ErrorActionPreference='Stop'
Import-Module ImportExcel
$items=Import-Excel -Path '${file.replaceAll("'","''")}' -WorksheetName 'Аппараты'
[Console]::WriteLine(($items | Measure-Object -Property 'Штук' -Sum).Sum)`}),
  native({title:'Вычислить итог в TypeScript через read-excel-file и decimal.js',language:'bun',source_type:'typescript',session_id:id,code:`const {readSheet}=await import("read-excel-file/node")
const Money=(await import("decimal.js")).default
const table=await readSheet(${JSON.stringify(file)})
const codes:number[]=[1,2]
const value=codes.reduce((s,i)=>s.plus(new Money(String(table[i][3])).times(Number(table[i][2]))),new Money(0))
console.log(value.toFixed(2))`})
 ]);
 const fails=first.filter(x=>x.status==='rejected');if(fails.length)throw Error(fails.map(f=>String(f.reason)).join(' | '));
 const [line,qty,sum]=first.map(r=>r.value);
 const parsed=JSON.parse(line);
 const checked=JSON.parse(await native({title:'Проверить результат Python в Node через ml-matrix и decimal.js',mode:'isolated',code:`import {Matrix} from "ml-matrix"
import Money from "decimal.js"
const rows=${JSON.stringify(parsed.items)}
const n=Matrix.rowVector(rows.map(r=>r[2]))
const p=Matrix.columnVector(rows.map(r=>new Money(r[3]).times(100).toNumber()))
console.log(JSON.stringify({units:n.sum(),total:new Money(n.mmul(p).get(0,0)).div(100).toFixed(2)}))`}));
 if(checked.units!==5 || checked.total!=="8221.30" || checked.units!==Number(qty)||checked.total!==sum)throw Error('Суммы расходятся');
 return {name:parsed.matched,row:parsed.row,similarity:parsed.similarity,units:checked.units,total:checked.total};
}
const recipe=await example20("libtest",INPUTFILE);
text(JSON.stringify(recipe));

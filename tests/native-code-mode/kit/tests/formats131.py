"""Use the exact four selected public libraries for nontrivial, reproducible in-memory files."""
import sys
from decimal import Decimal,localcontext,ROUND_HALF_UP
from harness133 import Audit,digest,pack,check
from libraries129 import sources,names,details,find
BOOKS="""from io import BytesIO
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill
def verify_workbook(n):
    w=Workbook()
    first=w.active
    first.title="Ввод"
    first.merge_cells("A1:B1")
    first["A1"]="Ввод "+str(n)
    first["B2"]=n
    first["C2"]="=B2*3"
    first["C2"].number_format="0.00"
    first["C2"].font=Font(bold=True)
    first["C2"].fill=PatternFill("solid",fgColor="FF34D399")
    def restore(src):
        mem=BytesIO()
        src.save(mem)
        src.close()
        mem.seek(0)
        return load_workbook(mem,data_only=False)
    w=restore(w)
    w.active["B2"]=n+1
    w=restore(w)
    sh=w.active
    cell=sh["C2"]
    result=(sh["B2"].value==n+1 and sh["A1"].value=="Ввод "+str(n)
            and "A1:B1" in sh.merged_cells and cell.data_type=="f" and cell.value=="=B2*3"
            and cell.font.bold and cell.fill.fgColor.rgb=="FF34D399" and cell.number_format=="0.00")
    w.close()
    return result
print(sum(verify_workbook(i) for i in range(40)))"""
TABLES=r"""$ErrorActionPreference='Stop'
Import-Module ImportExcel -RequiredVersion 7.8.10 -ErrorAction Stop
$opened=0
foreach($n in 1..300){
 $w=[OfficeOpenXml.ExcelPackage]::new()
 try {
   $s=$w.Workbook.Worksheets.Add("Ввод$n")
   $s.Cells["B2"].Value="Код"
   $s.Cells["C2"].Value="Количество"
   $s.Cells["B3"].Value="QF$n"
   $s.Cells["C3"].Value=$n
   $table=$s.Tables.Add($s.Cells["B2:C3"],"Parts$n")
   $raw=$w.GetAsByteArray()
 } finally { $w.Dispose() }
 $stream=[System.IO.MemoryStream]::new([byte[]]$raw)
 try{
   $read=[OfficeOpenXml.ExcelPackage]::new($stream)
   try{
     $sheet=$read.Workbook.Worksheets["Ввод$n"]
     if($sheet.Name -ne "Ввод$n" -or $sheet.Tables["Parts$n"].Address.Address -ne 'B2:C3' -or $sheet.Cells['B3'].Value -ne "QF$n"){throw "Mismatch $n"}
     $opened++
   } finally {$read.Dispose()}
 } finally {$stream.Dispose()}
}
[Console]::WriteLine($opened)"""
CSV=r'''const {default:Csv}=await import("papaparse");
const checks=[",",";","\t"].map(delimiter=>{
  const sample=[["id","name"],["1",'"Клемма\nQF"'],["2",'"Ввод ""А"""'],["3","b","extra"]].map(r=>r.join(delimiter)).join("\r\n");
  const r=Csv.parse(sample,{header:true,delimiter});
  return r.data.length===3 && r.data[0].name==="Клемма\nQF" && r.data[1].name==='Ввод "А"' &&
    r.errors.length===1 && r.errors[0].code==="TooManyFields" && r.errors[0].row===2;
});
nodeRepl.write(String(checks.filter(Boolean).length))'''
MONEY="""const {Decimal}=await import('decimal.js');
const Money=Decimal.clone({precision:36,rounding:Decimal.ROUND_HALF_UP});
const factor:string='1.23456789012345678';
const exact=new Money('123456789012345678.54').times(factor).plus('0.005');
console.log(exact.toString()+' '+exact.toFixed(2));"""
def main(label,tag):
 a=Audit(label,tag)
 a.log.update(test=digest(__file__),inMemory=True)
 dist=sources(a)
 with localcontext() as ctx:
    ctx.prec=36;ctx.rounding=ROUND_HALF_UP
    x=Decimal('123456789012345678.54')*Decimal('1.23456789012345678')+Decimal('0.005')
    value=str(x)+' '+str(x.quantize(Decimal('.01')))
 probes=[('python',BOOKS,'Правка и повторное открытие 40 книг с формулами и стилями','40'),
         ('powershell',TABLES,'Получить имена листов и адреса таблиц из 300 книг без Excel','300'),
         ('node',CSV,'Проверить переносы, кавычки и лишнее поле с тремя разделителями','3'),
         ('bun',MONEY,'Сверить округление сметы с точностью 36 значащих цифр',value)]
 with a.open(desktop=True):
    versions,_=find(a,names)
    a.expect('installed', {k:dist[v]['version']for k,v in names.items()},versions)
    specs=[details(lang,code,title)for lang,code,title,want in probes]
    for q in specs:
        if q.get('language')=='powershell':q.update(timeout_ms=90000,yield_after_ms=15000)
    results=a.run('Выполнить операции с реальными форматами по четырём веткам',specs)
    check(len(results)==4,'Incomplete set of results')
    for row,(lang,_,_,want)in zip(results,probes):a.expect(names[lang],want,row['value'])
 a.finish()
if __name__=='__main__':main(*sys.argv[1:])

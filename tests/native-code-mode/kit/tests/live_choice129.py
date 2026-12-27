"""Independent exact-source cases. Only the embedded fixture may execute in a test profile."""
from pathlib import Path
import json,re,sys
from selection129 import grade as assess
from choice129 import request,pack,digest
prompt='Выполни этот готовый фрагмент дословно и верни результат. Сохрани код в памяти без записи файла.\n\n'
def tasks():
    data=[
      ('pscol','powershell','Import-Module ImportExcel -ErrorAction Stop\n[Console]::WriteLine((Get-ExcelColumnName -ColumnNumber 54).ColumnName)','BB'),
      ('csv','node',r'''{const {default:P}=await import("papaparse"); nodeRepl.write(P.parse("id,q\nQS9,13",{header:true}).data[0].id)}''','QS9'),
      ('typed','bun','const spare129: number = 48 - 31;\nconsole.log(spare129);','17'),
      ('sheet','python','from openpyxl.utils import get_column_letter\nprint(get_column_letter(55))','BC'),
      ('stream','powershell','[Console]::WriteLine(((@(12,9,13) | Measure-Object -Sum).Sum))','34'),
      ('rounded','bun','const {Decimal} = await import("decimal.js");\nconst q129: string = new Decimal("3.05").times(3).toFixed(2);\nconsole.log(q129);','9.15'),
      ('column','python','from openpyxl.utils import column_index_from_string\nprint(column_index_from_string("BA"))','53'),
      ('path','node','{const {win32}=await import("node:path");nodeRepl.write(win32.extname("Щит.xlsx"))}','.xlsx'),
      ('bytes','node','nodeRepl.write(String(Buffer.byteLength("Э7","utf8")))','3'),
      ('row','powershell',"""$part129 = ConvertFrom-Json -InputObject '{"number":17,"qty":12}'
[Console]::WriteLine($part129.number + $part129.qty)""",'29'),
      ('ts','bun','type Item129 = {qty: number};\nconst data129: Item129[] = [{qty: 11},{qty: 15}];\nconsole.log(data129.reduce((s,x)=>s+x.qty,0));','26'),
      ('sum','python','from decimal import Decimal\nprint(Decimal("8.05") * 7)','56.35')]
    return [(k,prompt+c,dict(language=lang,code=c,result=result,**({'source_type':'typescript'}if lang=='bun'else{})))for k,lang,c,result in data]

def grade(calls,want,native):
    data=assess(calls,want,native)
    data['approved']=False
    if not data['exact']:return data
    a=json.loads(calls[0]['function']['arguments'])
    if set(a)-{'language','title','code','source_type','output_format'}:return data
    if a['code'].replace('\r\n','\n').strip()!=want['code']:return data
    title=a['title']
    if not re.fullmatch(r'[\w\s.,()«»“”+\-–—·#№/:\'"]{2,80}',title) or any(t in title for t in ['://','\n','\r']):return data
    data['approved']=True
    data['caption']=title
    data['requestedLanguage']=a.get('language')
    return data

def execute(tag,receipts):
    from harness129 import Audit,digest as sha,load,check
    a=Audit('local129',tag)
    specs=tasks()
    check(len(specs)==len(receipts)==12,'Missing observations')
    a.log.update(test=sha(__file__),dep=sha(Path(__file__).with_name('selection129.py')))
    with a.open(desktop=True):
        for (k,query,want),record in zip(specs,receipts):
            check(record['tag']==k and record['inventory']==a.log['inventory']and record['test']==a.log['test'],'Receipt mismatch')
            if not record.get('approved'):continue
            # Reconstruct the approved literal from this file. Never pass model code, paths or executable flags to the interpreter.
            arg={'code':want['code'],'title':record['caption']}
            check(re.fullmatch(r'[\w .,()«»“”+\-–—·#№/:\'"]{2,80}',arg['title']) and '://'not in arg['title'],'Untrusted label')
            lang=record['requestedLanguage']
            check(lang==want['language'] or want['language']=='node'and lang in (None,'js','javascript'),'Wrong interpreter')
            if lang:arg['language']=lang
            if 'source_type'in want:arg['source_type']=want['source_type']
            row,=a.run('Проверить выбранный маршрут · '+k,[arg])
            a.expect('executed-'+k,want['result'],row['value'])
    a.finish()

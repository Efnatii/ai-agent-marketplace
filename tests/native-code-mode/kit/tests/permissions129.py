"""Verify four runtime boundaries without changing sandbox, execution policy or registry."""
import sys,json
from pathlib import Path
from harness129 import Audit,check,digest,pack
from matrix129 import JS
from libraries129 import details
def boundaries(a,write):
    tag='workspace' if write else 'readonly'
    allow=a.work/('allowed-'+tag+'-'+a.attempt.name)
    block=a.attempt/('denied-'+tag)
    check(not allow.exists()and not block.exists(),'Marker already present')
    with a.open(write=write):
        ordered=[
            details('powershell','[Console]::WriteLine((Get-Date -Date "2026-03-16").Year)','Определить год встроенным командлетом'),
            details('bun','const n:number=3; console.log(7*n)','Вычислить размер ведомости в TypeScript'),
            details('node','const {default:P}=await import("papaparse");nodeRepl.write(String(P.parse("QF,8").data[0][1]))','Извлечь количество из CSV в Node'),
            details('python','from openpyxl.utils import get_column_letter\nprint(get_column_letter(28))','Найти адрес колонки в Python')]
        values=[r['value']for r in a.run('Проверить четыре среды под установленными ограничениями',ordered)]
        a.expect(tag+'-runtimes',['2026','21','8','AB'],values)
        p=details('python',r"""from pathlib import Path
import json
def write_probe(p):
    try:
        with Path(p).open('x') as out:out.write('129')
        return 'written'
    except PermissionError:return 'denied'
print(json.dumps([write_probe(v)for v in native_values['targets']]))""",'Проверить разрешённый каталог и границу записи')
        p['inputs']={'targets':[str(allow),str(block)]}
        row,=a.run('Проверить запись в новых файлах тестовой рабочей папки',[p])
        a.expect(tag+'-writable-scope',['written' if write else 'denied','denied'],json.loads(row['value']))
        a.expect(tag+'-disk-check',[write,False],[allow.exists() and allow.read_text()=='129',block.exists()])
        code=r"""{
        const fs=await import('node:fs/promises');
        const p=process.env.NODE_PATH+'/decimal.js';
        const data={};
        try{data.stat=(await fs.stat(p+'/decimal.mjs')).size>0}catch(e){data.stat=false}
        try{data.list=(await fs.readdir(p)).length>0}catch(e){data.list=e.code}
        try{const x=await import('decimal.js');data.value=new x.Decimal('13.50').times(2).toFixed(2)}
        catch(e){data.value=String(e).includes("Cannot find")?'unresolved':'unknown-error'}
        console.log(JSON.stringify(data))
        }"""
        r,=a.run('Проверить импорт decimal.js в Bun',[dict(details('bun',code,'Проверить чтение каталога и импорт decimal.js'),source_type='javascript')])
        bun=json.loads(r['value'])
        a.log.setdefault('imports',{})[tag]={'bun':bun}
        check(bun=={'stat':True,'list':True,'value':'27.00'}or bun=={'stat':True,'list':'EPERM','value':'unresolved'},'Unclassified Bun outcome '+str(bun))
        ps=r"""$failed=$null
        try{
         $mod=Import-Module -Name ImportExcel -PassThru -RequiredVersion 7.8.10 -ErrorAction Stop
         [Console]::WriteLine((Get-ExcelColumnName -ColumnNumber 28))
        }catch{
         $failed=$_.Exception
         $chain=@()
         while ($failed) {$chain+=$failed.GetType().Name; $failed=$failed.InnerException}
         [Console]::WriteLine(($chain -join ','))
        }"""
        snippet=pack(dict(details('powershell',ps,'Проверить ImportExcel и тип отказа при загрузке')))
        value,events=a.execute('Зафиксировать реальный результат загрузки командлета',JS+'const r=await first('+snippet+'); emit([!!r.isError,output(r)]);',errors=0)
        a.log['imports'][tag]['powershell']=value
        check(value in [[False,'AB'],[False,'PSSecurityException,SecurityException']],'Unclassified PowerShell outcome '+str(value))
        check((events[-1]['status']=='failed')==value[0],'PowerShell failure not propagated')
        if value[1]=='PSSecurityException,SecurityException':
            req=dict(details('powershell','Import-Module -Name ImportExcel -RequiredVersion 7.8.10 -ErrorAction Stop','Проверить передачу отказа без обработчика'))
            denied,ev=a.execute('Убедиться, что отказ доходит до App Server',JS+'const r=await first('+pack(req)+'); emit([!!r.isError,r.structuredContent?.exit_code]);',errors=1)
            a.expect(tag+'-module-refusal',[True,1],denied)
        a.save()
if __name__=='__main__':
    a=Audit(*sys.argv[1:]);a.log.update(test=digest(__file__),dep=digest(Path(__file__).with_name('matrix129.py')))
    for w in (False,True):boundaries(a,w)
    a.finish()

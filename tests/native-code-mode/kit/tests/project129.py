"""CSV → exact decimals in Bun → XLSX in a separate Python environment → ImportExcel."""
import sys,json,hashlib,zipfile
from pathlib import Path
from harness129 import Audit,check,digest,pack,make
from libraries129 import sources,details
from matrix129 import invoke

def exercise(label,tag):
    a=Audit(label,tag)
    dist=sources(a)
    a.log.update(test=digest(__file__),deps={f:digest(Path(__file__).with_name(f)) for f in ['libraries129.py','matrix129.py']})
    work=a.work/('Проект '+tag)
    check(work.resolve()==work and work.parent==a.work,'Test workspace')
    work.mkdir()
    folder=work/'.venv'
    py=folder/'Scripts/python.exe'
    inputs=[]
    for label in ('et-xmlfile','openpyxl'):
        wheel=a.work/dist[label]['filename']
        check(wheel.resolve()==wheel and digest(wheel)==dist[label]['sha256'],'Wheel mismatch')
        inputs.append(str(wheel))
    ready=details('python',r'''import sys,venv,subprocess
from pathlib import Path
toolpath=Path('''+repr(str(py))+r''')
venv.EnvBuilder(with_pip=False,symlinks=False).create(toolpath.parents[1])
p=subprocess.run([sys.executable,'-m','pip','--python',str(toolpath),'install','--no-index','--no-input','--disable-pip-version-check','--no-cache-dir','--no-compile','--no-deps',*'''+repr(inputs)+r'''],capture_output=True,timeout=44,creationflags=subprocess.CREATE_NO_WINDOW)
if p.returncode:raise RuntimeError(p.stderr.decode('utf-8','replace')[-240:])
print(toolpath.is_file(),p.returncode)''','Создать среду проекта и установить два проверенных пакета')
    ready.update(mode='isolated',timeout_ms=65000)
    with a.open(write=True):
        check(not folder.exists(),'Use a new folder')
        row,=a.run('Подготовить среду проекта без сети',[ready])
        a.expect('offline-environment','True 0',row['value'])
    check(py.is_file()and py.resolve()==py,'Python executable')
    a.log['interpreter']=digest(py)
    with a.open(desktop=True):
        def python(proj,title,code):
            p=details('python',code,title)
            if proj:p.update(interpreter=str(py))
            return p
        def origins():
            return [python(project,'Проверить библиотеку '+label,
              "import sys,openpyxl as xl\norigin_name="+repr(label)+"\nprint(sys.executable)\nprint(xl.__file__)\nprint(xl.__version__)")
              for project,label in [(True,'проекта'),(False,'общей среды')]]
        rows=a.run('Сопоставить две среды Python в одном чате',origins())
        for project,root,row in zip(['project','common'],[folder,a.packs/'python'],rows):
            exe,module,version=row['value'].splitlines()
            a.expect(project+'-environment',[True,True,'3.1.5'],[
              Path(exe).resolve()==(root/'Scripts/python.exe').resolve(),Path(module).resolve().is_relative_to(root),version])
        keep=a.run('Проверить независимость одноимённых переменных',[python(own,'Прочитать признак среды '+name,
            'print(origin_name)')for own,name in [(False,'пакетов'),(True,'проекта')]])
        a.expect('python-isolation',['общей среды','проекта'],[row['value']for row in keep])
        values=[]
        for n,qty,total in [(1,8,'70.40'),(2,10,'78.70')]:
            csv=work/f'Перечень {n}.csv'
            doc=work/f'Результат {n}.xlsx'
            with csv.open('x',encoding='utf8',newline='')as f:f.write('id;qty;price\r\nQF1;3;12.40\r\nQS2;'+str(qty)+';4.15\r\n')
            node=details('node','''{
 const {default:parse129}=await import("papaparse");
 const fs129=await import("node:fs/promises");
 const rows=parse129.parse(await fs129.readFile('''+pack(str(csv))+''',"utf8"),{delimiter:";",skipEmptyLines:true,header:true});
 if(rows.errors.length||rows.data.length!==2)throw Error("CSV");
 nativeSend(rows.data);
}''','Разобрать CSV в Node через Papa Parse')
            node.update(save_as='parts',if_version=values[-1][0] if values else 0)
            bun=details('bun','''{
 const {Decimal}=await import("decimal.js");
 const rows=nativeValues.parts as Array<{id:string,qty:string,price:string}>;
 const items=rows.map(r=>[r.id,Number(r.qty),new Decimal(r.price).times(r.qty).toFixed(2)]);
 nativeSend({items,total:items.reduce((s,r)=>s.plus(r[2]),new Decimal(0)).toFixed(2)});
}''','Посчитать стоимость двух позиций в Bun')
            bun.update(save_as='quote',if_version=values[-1][1] if values else 0)
            writer=python(True,'Записать XLSX через openpyxl из проекта',
                '''invoice=native_values["quote"]
book=xl.Workbook()
sheet=book.active
sheet.title="BOM"
sheet.append(["ID","Qty","Amount"])
for row in invoice["items"]:sheet.append(row)
sheet.append(["TOTAL",sum(r[1] for r in invoice["items"]),invoice["total"]])
book.save('''+repr(str(doc))+''')
book.close()
print(invoice["total"])''')
            reader=details('powershell',r"""Import-Module -Name ImportExcel -RequiredVersion 7.8.10 -ErrorAction Stop
$lines=@(Import-Excel -Path '"""+str(doc).replace("'","''")+r"""' -WorksheetName BOM -ErrorAction Stop)
[Console]::WriteLine(("$($lines.Count)/$($lines[1].ID)/$($lines[2].Qty)/$($lines[2].Amount)"))""",'Перечитать материальный итог XLSX в PowerShell')
            out=invoke(a,'Обработать ведомость четырьмя языками в одной ячейке · '+str(n),
                'const [node,bun,writer,reader]='+pack([node,bun,writer,reader])+''';
const d=await payload(node);
const x=d.transfer.saved.version;
const q=await payload({...bun,load_versions:{parts:x}});
const v=q.transfer.saved.version;
const b=output(await raw({...writer,load_versions:{quote:v}}));
const s=output(await raw(reader));
emit([x,v,b,s]);''')
            a.expect('pipeline-'+str(n),[total,'3/QS2/'+str(3+qty)+'/'+total],out[2:])
            check(zipfile.is_zipfile(doc),'Workbook missing')
            values.append((out[0],out[1],digest(doc)))
        a.expect('new-input-new-values',[True,True,True],[values[0][0]!=values[1][0],values[0][1]!=values[1][1],values[0][2]!=values[1][2]])
        a.log['files']=[v[-1] for v in values]
    with a.open(desktop=True):
        row,=a.run('Проверить файл из нового подключения',[python(True,'Перечитать итог после нового подключения',
           'import openpyxl\nprint(openpyxl.load_workbook('+repr(str(doc))+',read_only=True)["BOM"]["C4"].value)')])
        a.expect('reconnected-file','78.70',row['value'])
    a.finish()
if __name__=='__main__':exercise(*sys.argv[1:])

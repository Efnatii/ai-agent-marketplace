"""Install the actual distributions from the plugin lock using Native on a disposable marketplace profile."""
from harness129 import Audit,check,root,digest,make,pack,load
from pathlib import Path
import base64,hashlib,sys,re
names={'node':'papaparse','bun':'decimal.js','python':'openpyxl','powershell':'ImportExcel'}

def sources(a):
    dist=root/'work/distribution129'
    stamp=load(dist/'verified.json')
    where=a.installed/'packages/native/analysis'
    lock=load(where/'analysis.lock.json')
    npm=where/'package-lock.json.lock'
    check(digest(npm)==lock['npm']['sha256']['package-lock.json'],'Lock checksum')
    versions=load(npm)['packages']
    check(set(stamp)==set(names.values())|{'et-xmlfile'},'Expected distributions')
    for key,v in stamp.items():
        path=dist/v['filename']
        check(path.resolve()==path and path.parent==dist and path.name==v['filename'],'Local filename')
        check(digest(path)==v['sha256'] and v['bytes']==path.stat().st_size,'Hash of '+key)
        if v['language'] in ('node','bun'):
            row=versions['node_modules/'+key]
            check(row['integrity']=='sha512-'+base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode(),'SRI '+key)
        else:
            row=lock[v['language']][key]
            check(row['sha256']==v['sha256'] and row['filename']==path.name,'SHA-256 '+key)
        check(row['version']==v['version'],key)
    return stamp

def find(a,names):
    rows=[dict(title='Найти '+pkg+' в '+lang,catalog=dict(query=pkg,language=lang,manager=True),output_format='raw')for lang,pkg in names.items()]
    src="""const specs="""+pack(rows)+""";
    const results=await Promise.allSettled(specs.map(async x=>{
      const r=await tools.mcp__native_js__js(x),s=r.structuredContent;
      if(r.isError||!s||!Array.isArray(s.items))throw Error('catalog');
      const item=s.items.find(t=>t.name.toLowerCase()===x.catalog.query.toLowerCase());
      return [x.catalog.language,s.manager,item?.version??null];
    }));
    text(JSON.stringify(results.map(r=>r.status==='fulfilled'?r.value:['error',String(r.reason).slice(0,100)])));"""
    data,_=a.execute('Проверить наличие пакетов и путь установщика',src)
    check(len(data)==len(names) and all(v[0]==k and Path(v[1])==a.packs/'packages.mjs' for k,v in zip(names,data)),str(data)[:280])
    return {t[0]:t[2] for t in data},Path(data[0][1])

def add(a,manager,language,archive,title,negative=False):
    arg=dict(title=title,mode='isolated',script_path=str(manager),args=['add',language,str(archive)],timeout_ms=85000,yield_after_ms=13000)
    row,=a.run(title,[arg],(0,) if negative else ())
    check(row.get('exit') is not None and (row['exit']!=0)==negative,'Installer result missing')
    return row

def install(a):
    stamp=sources(a)
    a.log.update(distributions=stamp,fetch=digest(Path(__file__).with_name('locked_sources129.mjs')),manager=digest(a.packs/'packages.mjs'))
    versions={k:stamp[v]['version']for k,v in names.items()}
    for item in stamp.values():
        f=item['filename'];src=root/'work/distribution129'/f
        dest=a.work/f
        if not dest.exists():
            with dest.open('xb')as fp:fp.write(src.read_bytes())
        check(dest.resolve()==dest and digest(dest)==item['sha256'],'Staged input '+f)
    with a.open(write=True):
        found,manager=find(a,names)
        a.expect('no-matching-library-before-install',{k:None for k in names},found)
        for lang,key in names.items():
            item=stamp[key]
            row=add(a,manager,lang,a.work/item['filename'],'Установить '+key+' '+item['version'])
            a.expect('manager-'+lang,0,row['exit'])
            a.expect('lock-cleared-'+lang,False,(a.packs/lang/'.install.lock').exists())
        found,_=find(a,names)
        a.expect('same-session-catalog',versions,found)
    with a.open():
        found,_=find(a,names)
        a.expect('reconnected-catalog',versions,found)
        found,_=find(a,{'python':'et-xmlfile'})
        a.expect('transitive-xml-dependency',{'python':stamp['et-xmlfile']['version']},found)

def details(lang,code,title):
    p={'title':title,'code':code}
    if lang!='node':p.update(language=lang,yield_after_ms=13500)
    if lang=='bun':p.update(source_type='typescript')
    return p

def exercise(a):
    stamp=sources(a)
    first=[
        details('node',r'''const {default:P}=await import("papaparse");const rows=P.parse("id,n,price\nQF1,3,12.40\nQS2,8,4.15",{header:true});nodeRepl.write(JSON.stringify([rows.data.length,rows.errors.length,rows.data[1].id]))''','Извлечь строки ведомости через Papa Parse'),
        details('bun','''const {Decimal:D}=await import("decimal.js");const prices:[number,string][]=[[3,"12.40"],[8,"4.15"]]; const amount=prices.reduce((s,[n,p])=>s.plus(new D(p).times(n)),new D(0));console.log(amount.toFixed(2));''','Вычислить сумму в TypeScript без погрешности копеек'),
        details('python','''from io import BytesIO
import openpyxl as xl
book=xl.Workbook()
sheet=book.active
sheet.append(["ID","Qty","Price"])
sheet.append(["QF1",3,12.4])
sheet.append(["QS2",8,4.15])
stream=BytesIO()
book.save(stream)
stream.seek(0)
saved=xl.load_workbook(stream)
print(saved.active["A3"].value,saved.active["B3"].value)''','Перечитать позиции из XLSX через openpyxl'),
        details('powershell','''$mod=Import-Module -Name ImportExcel -RequiredVersion 7.8.10 -PassThru -ErrorAction Stop
$address=(Get-ExcelColumnName -ColumnNumber 28).ColumnName
[Console]::WriteLine(("$($mod.Version)/$address"))''','Вычислить адрес 28-го столбца через ImportExcel')]
    again=[
        details('node','nodeRepl.write(String(rows.data.reduce((x,r)=>x+Number(r.n),0)))','Сложить количества из разобранного CSV'),
        details('bun','console.log(amount.times(100).toFixed(0))','Перевести вычисленную сумму в копейки'),
        details('python','print(sum(row[1] for row in list(saved.active.values)[1:]))\nsaved.close()\nbook.close()','Посчитать позиции в загруженной книге'),
        details('powershell','[Console]::WriteLine((Get-ExcelColumnName -ColumnNumber 703).ColumnName)','Найти столбец после ZZ без нового импорта')]
    for phase in ('fresh','reconnected'):
        with a.open(desktop=True):
            found,_=find(a,names)
            a.expect(phase+'-versions',{k:stamp[v]['version']for k,v in names.items()},found)
            for test,specs,want in [('imports',first,['[2,0,"QS2"]','70.40','QS2 8','7.8.10/AB']),('reuse',again,['11','7040','11','AAA'])]:
                rows=a.run('Проверить четыре среды · '+test,specs)
                check(len(rows)==4 and all('value'in r for r in rows),'Four results')
                for lang,q,x in zip(names,rows,want):a.expect(phase+'-'+test+'-'+lang,x,q['value'])
            paths=[
                details('node','nodeRepl.write(String(typeof P.unparse))','Проверить экспорт CSV в Node.js'),
                details('bun','console.log(Bun.resolveSync("decimal.js",process.env.NODE_PATH))','Уточнить файл библиотеки в Bun'),
                details('python','print(xl.__file__)','Уточнить путь библиотеки XLSX'),
                details('powershell','[Console]::WriteLine($mod.Path)','Узнать путь импортированного модуля Excel')]
            checks=a.run('Проверить происхождение импортов',paths)
            a.expect(phase+'-node-export','function',checks[0]['value'])
            for lang,r in zip(list(names)[1:],checks[1:]):
                p=Path(r['value']).resolve(strict=True)
                a.expect(phase+'-local-path-'+lang,True,p.is_relative_to(a.packs/lang))
    check((a.packs/'node/node_modules/papaparse/package.json').is_file(),'Imported package metadata')
    a.expect('node-pinned',stamp['papaparse']['version'],load(a.packs/'node/node_modules/papaparse/package.json')['version'])

if __name__=='__main__':
    phase,label,tag=sys.argv[1:]
    a=Audit(label,tag);a.log.update(test=digest(__file__),phase=phase)
    {'install':install,'use-desktop':exercise}[phase](a)
    a.finish()

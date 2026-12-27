"""Four previously unseen local packages. Names are generated per run, not used for the queries."""
import sys,tarfile,zipfile,base64,io,hashlib,re
sys.dont_write_bytecode=True
from harness133 import Audit,check,pack,digest
from libraries129 import add,find,details
def tar(file,items):
    with file.open('xb')as fp,tarfile.open(fileobj=fp,mode='w:gz')as t:
        for k,v in items.items():
            meta=tarfile.TarInfo('package/'+k)
            b=v.encode()
            meta.size=len(b)
            meta.mode=0o644
            t.addfile(meta,io.BytesIO(b))

def make_dist(d,run):
    d.mkdir()
    suffix=hashlib.sha256(run.encode()).hexdigest()[:9]
    js,ts,py,ps,alias=['ncm'+k+suffix for k in 'acdej']
    web=d/(js+'-1.0.0.tgz');typed=d/(ts+'-1.0.0.tgz')
    wheel=d/(py+'-1.0.0-py3-none-any.whl');pspkg=d/(ps+'.1.0.0.nupkg')
    tar(web,{'package.json':pack(dict(name=js,version='1.0.0',type='module',main='data.js',keywords=['tray','cable','fill'])),
             'data.js':'export const ratio=(areas,section)=>100*areas.reduce((a,b)=>a+b,0)/section\n'})
    tar(typed,{'package.json':pack(dict(name=ts,version='1.0.0',type='module',exports='./data.js',description='Procurement forecast with stock and lead time')),
               'data.js':'export const order=(rate,days,stock)=>Math.max(0,rate*days-stock)\n'})
    info=py+'-1.0.0.dist-info/'
    files={alias+'.py':'def convert(raw, low, high):\n    return low+(high-low)*raw/100\n',
           info+'WHEEL':'Wheel-Version: 1.0\nGenerator: Native\nRoot-Is-Purelib: true\nTag: py3-none-any\n\n',
           info+'METADATA':f'Metadata-Version: 2.1\nName: {py}\nVersion: 1.0.0\nKeywords: sensor,thermal,calibration\n\n',
           info+'top_level.txt':alias+'\n'}
    code=lambda b:'sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=')
    files[info+'RECORD']=''.join(f'{k},{code(v.encode())},{len(v.encode())}\n'for k,v in files.items())+info+'RECORD,,\n'
    with zipfile.ZipFile(wheel,'x')as z:
        for k,v in files.items():z.writestr(zipfile.ZipInfo(k),v)
    cmd='Get-PanelReserve'+str(int(suffix,16))
    with zipfile.ZipFile(pspkg,'x')as z:
        for ext,body in {'nuspec':'<package><metadata><id>'+ps+'</id><version>1.0.0</version></metadata></package>',
             'psd1':"@{ RootModule='"+ps+".psm1'; ModuleVersion='1.0.0'; FunctionsToExport=@('"+cmd+"') }",
             'psm1':'function '+cmd+' { param([int]$Whole,[int]$Used) return ($Whole-$Used) }\nExport-ModuleMember -Function '+cmd+'\n'}.items():
            z.writestr(zipfile.ZipInfo(ps+'.'+ext),body)
    return [
      ('node',js,web,'Заполнение кабельного лотка','const unit=await import("'+js+'");nodeRepl.write(String(unit.ratio([9,16,15],100)))','40'),
      ('bun',ts,typed,'Прогноз закупок в TypeScript','const mod=await import(Bun.resolveSync("'+ts+'",process.env.NODE_PATH));const days:number=7;console.log(mod.order(6,days,11))','31'),
      ('python',py,wheel,'Калибровка датчика температуры','import '+alias+'\nprint('+alias+'.convert(25,-20,100))','10.0'),
      ('powershell',ps,pspkg,'Резерв шкафа',"Import-Module -Name '"+ps+"' -RequiredVersion 1.0.0 -ErrorAction Stop\n[Console]::WriteLine(("+cmd+" 96 79))",'17')
    ]

def selected(a,items,stage,after):
    queries=[q for _,_,_,q,_,_ in items]
    src='const queries='+pack(queries)+r""";
const all=await Promise.allSettled(queries.map(async q=>{
 const r=await tools.mcp__native_js__js({title:'Подбор · '+q,op:'help',inputs:{query:q},output_format:'raw'});
 if(r.isError||!r.structuredContent)throw Error('help');
 const m=r.structuredContent.selection;
 return m?.kind==='library'?[m.language,m.name,m.version,m.signal,m.usage]:null;
}));
text(JSON.stringify(all.map(t=>t.status==='fulfilled'?t.value:'failed')));"""
    data,_=a.execute('Подобрать по назначению · '+stage,src)
    if not after:
        a.expect(stage,[None]*len(items),data)
        return
    for item,match in zip(items,data):
        lang,name,_,_,source,_=item
        a.expect(stage+'-'+lang,[lang,name,'1.0.0','metadata'],match[:4]if match else None)
        check(match[4] and (name in match[4]if lang!='python'else source.splitlines()[0]==match[4]),'Import alias')
def live_lookup_shapes(a,items):
    # Reproduce observed declarative requests. Do not run any agent-supplied code.
    requested=[
        {'query':'расчёт заполнения кабельного лотка','limit':10},
        {'query':'прогноз закупок TypeScript','language':'typescript','limit':10},
        {'query':'калибровка датчика температуры','language':'python','limit':10},
        {'query':'reserve cabinet calculation','limit':10},
        {'query':['кабельный лоток заполнение','кабельный лоток','cable tray fill']},
        {'queries':['закупки','прогноз закупок','forecast'],'language':'typescript','limit':6},
        {'queries':['расчёт резерва шкафа','cabinet reserve','шкаф резерв мощности'],'limit':1}]
    src='const requests='+pack(requested)+r""";
    const all=await Promise.allSettled(requests.map(async(catalog,i)=>{
      const r=await tools.mcp__native_js__js({title:'Выбрать модуль по описанию · '+(i+1),catalog,output_format:'raw'});
      if(r.isError||!r.structuredContent)throw Error('catalog '+i+' '+r.content?.[0]?.text?.slice(0,140));
      const d=r.structuredContent, hit=d.items?.[0]||d.results?.find(x=>x.items?.length)?.items[0];
      return hit?[hit.language,hit.name,hit.version]:null;
    }));
    text(JSON.stringify(all.map(t=>t.status==='fulfilled'?t.value:String(t.reason))));"""
    result,_=a.execute('Проверить формулировки поиска при реальной установке',src)
    a.expect('model-lookups',[[items[k][0],items[k][1],'1.0.0']for k in [0,1,2,3,0,1,3]],result)
def dispatch(a,items):
    (release,)=list((a.installed/'native-releases').iterdir())
    stamp=(release/'flow.sha256').read_text('ascii').strip()
    # Both runtimes retain lexical declarations. Limit temporary bindings
    # to the repeated block while retaining the chat's original variables.
    args=[(q,lang+'/'+name,details(lang,'{'+src+'}' if lang in ('node','bun') else src,q)) for lang,name,path,q,src,_ in items]
    for _,_,args0 in args:args0.pop('language',None)
    source="""const kit=await tools.mcp__native_js__js({op:'kit',title:'Проверить версию библиотеки Code Mode',output_format:'raw'});
    const m=kit.structuredContent;
    if(kit.isError||m?.sha256!=="""+pack(stamp)+"""||m?.version!=="""+pack(a.log['version'])+""")throw Error('kit');
    const f=eval(m.script)(tools,{catalog:()=>ALL_TOOLS,resources:m.resources});
    const cases="""+pack(args)+""",branches=Object.fromEntries(cases.map(([q,key,args])=>[key,{...args,version:'1.0.0'}]));
    const rows=await Promise.allSettled(cases.map(async ([q])=>{
      const {choice,reply}=await f.auto(q,branches);
      const s=reply.structuredContent;
      return [choice.key, String(s?.stdout?.text??s?.streams?.stdout?.text??reply.content[0].text).trim()];
    }));
    text(JSON.stringify(rows.map(r=>r.status==='fulfilled'?r.value:String(r.reason).slice(0,140))));"""
    values,calls=a.execute('Выбрать четыре новых инструмента и применить их',source)
    a.expect('dispatch',[[l+'/'+n,r] for l,n,_,_,_,r in items],values)
    a.expect('branches',4,sum(1 for c in calls if c['arguments'].get('code')))
    stale="""const kit=await tools.mcp__native_js__js({op:'kit',title:'Проверить код диспетчера перед сверкой версий',output_format:'raw'});
    const m=kit.structuredContent;
    if(kit.isError||m?.sha256!=="""+pack(stamp)+""")throw Error('kit');
    const f=eval(m.script)(tools,{catalog:()=>ALL_TOOLS,resources:m.resources});
    const [q,key,args]="""+pack(args[2])+""";
    try{await f.auto(q,{[key]:{...args,version:'0.0.1'}});text('false')}
    catch(e){text(JSON.stringify(String(e).includes('верси')))}"""
    refused,calls=a.execute('Остановить устаревшую ветку до запуска',stale)
    a.expect('stale',[True,0],[refused,sum(1 for c in calls if c['arguments'].get('code'))])

def verify_runtime(a,items,stage):
    # The same files are checked in three genuinely separate permission profiles.
    # A policy refusal is evidence for this boundary, never counted as an import.
    if stage=='desktop':
        rows=a.run('Применить все четыре модуля с правами Desktop',[details(l,src,q)for l,_,_,q,src,_ in items])
        a.expect(stage+'-results',[r[-1]for r in items],[str(r['value']).strip()for r in rows])
        return
    rows=a.run('Проверить вычисления модулей · '+stage,[details(l,src,q)for l,_,_,q,src,_ in items[:3:2]])
    a.expect(stage+'-results',[r[-1]for r in items[:3:2]],[str(r['value']).strip()for r in rows])
    source="""{
    const fs=await import('node:fs/promises');
    let lookup='readable';
    try{await fs.readdir(process.env.NODE_PATH)} catch(e){lookup=e.code;}
    try{
    """+items[1][4]+"""
    }catch(e){
     if(lookup!=='EPERM' || !String(e).includes('Cannot find package'))throw e
     console.log('EPERM: unresolved')
    }
    }"""
    result,=a.run('Проверить разрешение импорта в Bun · '+stage,[details('bun',source,'Проверить каталог и импорт')])
    assert result['value'] in [items[1][-1],'EPERM: unresolved'],result['value']
    a.log.setdefault('bunImports',{})[stage]={'observed':result['value'],'imported':result['value']==items[1][-1]}
    script="try {\n"+items[3][4]+"\n} catch {\n$errorNow=$_.Exception\n$chain=@()\nwhile($errorNow){$chain+=$errorNow.GetType().Name;$errorNow=$errorNow.InnerException}\n[Console]::WriteLine(($chain -join ','))\n}"
    r,=a.run('Проверить допуск модуля PowerShell · '+stage,[details('powershell',script,'Проверить политику модуля')])
    check(r['value'] in [items[3][-1],'PSSecurityException,SecurityException'],str(r['value'])[:180])
    a.log.setdefault('restrictedImports',{})[stage]={'observed':r['value'],'imported':r['value']==items[3][-1]}
    a.save()
def run(label,tag,existing=None):
    a=Audit(label,tag)
    a.log['test']=digest(__file__)
    items=make_dist(a.work/tag,existing or tag)
    mapping={lang:name for lang,name,*_ in items}
    a.log['archives']={name:digest(archive)for _,name,archive,*_ in items}
    if not existing:
        with a.open(write=True):
            seen,manager=find(a,mapping)
            a.expect('fresh-names',{k:None for k in mapping},seen)
            selected(a,items,'before',False)
            for lang,name,file,q,*_ in items:
                a.expect('add-'+lang,0,add(a,manager,lang,file,'Добавить модуль · '+q)['exit'])
            selected(a,items,'warm',True)
            verify_runtime(a,items,'workspace')
    else:
        a.log['continued']=existing
    with a.open(desktop=True):
        selected(a,items,'desktop',True)
        verify_runtime(a,items,'desktop')
        live_lookup_shapes(a,items)
        dispatch(a,items)
    with a.open():
        selected(a,items,'reconnected',True)
        verify_runtime(a,items,'read-only')
    a.finish()
if __name__=='__main__':run(*sys.argv[1:])

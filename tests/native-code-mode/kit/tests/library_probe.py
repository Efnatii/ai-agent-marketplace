from pathlib import Path
import sys, json, os
sys.dont_write_bytecode=True
from local_host import local_host
from roundtrip import cell,result
root=Path(__file__).resolve().parents[1]
def inspect(cli,profile,label,series):
    assert __debug__ and profile==root/'work/Чистая установка/Профиль' and not (profile/'auth.json').exists()
    assert label.isalnum() and series.isalnum()
    work=profile.parent/'Задания'
    name='nativelab'+series
    bun="""const mod = 'LIBNAME', dir = process.env.NODE_PATH, path = require('node:path');
const f = require('node:fs');
console.log([process.cwd(),dir]);
for(const [name,fn] of Object.entries({
  work:()=>f.statSync(process.cwd()).isDirectory(),
  folder:()=>f.readdirSync(process.cwd()).length,
  root:()=>f.readdirSync(dir).includes(mod),
  file:()=>f.readFileSync(path.join(dir,mod,'package.json'),'utf8'),
  bare:()=>Bun.resolveSync(mod,process.cwd()),
  fromRoot:()=>Bun.resolveSync(mod,path.dirname(dir)),
  rootImport:()=>import(path.join(dir,mod,'index.js')).then(m=>m.compute(6)),
  require:()=>require(mod).compute(6),
  implicit:()=>import(mod).then(m=>m.compute(6))
})){try{console.log(name,await fn())}catch(e){console.log(name,e.code||'',(e.message||String(e)).slice(0,200))}}""".replace('LIBNAME',name)
    ps="""$m = 'LIBNAME'
Get-ExecutionPolicy -List | ForEach-Object { Write-Output "$($_.Scope)=$($_.ExecutionPolicy)" }
Write-Output "Effective=$(Get-ExecutionPolicy)"
$mod = Get-Module -Name $m -ListAvailable | Select-Object -First 1
Write-Output "Path=$($mod.Path)"
if($mod){Get-Content -LiteralPath $mod.Path}
try {Import-Module -Name $m -ErrorAction Stop; Get-NativeSample -N 6}
catch {Write-Output $_.FullyQualifiedErrorId; $e=$_.Exception;while($e){ Write-Output ($e.GetType().Name+' '+$e.Message);$e=$e.InnerException }}""".replace('LIBNAME',name)
    out=root/'work'/('packages-inspect-'+label+'.json')
    assert not out.exists()
    with local_host(cli,profile,work,root/'work'/('inspect-'+label+'.log'))as(client,fixture):
        h=client.start()
        tid=h['thread']['id']
        assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
        assert len([r for r in client.catalog(tid) if r['name']=='native_js'])==1
        specs=[dict(title='Проверить импорт '+lang+' '+mode,code=code,output_format='raw',mode=mode,language=lang,yield_after_ms=15000)for lang,code in [('powershell',ps),('bun',bun)]for mode in ['session','isolated']]
        responses,_=client.turn(tid,[cell(specs)],name='Проверить разрешение путей в установленных пакетах')
        rows=result(responses)
        out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
        for s,b in zip(specs,rows):print(s['mode'],b['lang'],b.get('exit'),b.get('value','')[:75])
if __name__=='__main__':inspect(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4])

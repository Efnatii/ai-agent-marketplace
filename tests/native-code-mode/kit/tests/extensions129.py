"""A PowerShell host extension with a visible, versioned command. No registry or global module writes."""
import zipfile,sys,hashlib
from harness129 import Audit,check,digest
from libraries129 import find,details,add

def artifact(root,mod,mismatch=False):
    fn=root/(mod+'.'+('bad'if mismatch else 'good')+'.nupkg')
    manifest="@{RootModule='"+mod+".psm1';ModuleVersion='"+('2.0.0'if mismatch else '1.0.0')+"';FunctionsToExport=@('Get-PanelSpare')}"
    body="""function Get-PanelSpare {
  param([int]$Capacity,[int]$Used)
  if($Used -lt 0 -or $Used -gt $Capacity){throw 'Panel capacity exceeded'}
  return ($Capacity-$Used)
}
Export-ModuleMember -Function Get-PanelSpare
"""
    desc='<package><metadata><id>'+mod+'</id><version>1.0.0</version></metadata></package>'
    body=body.replace('Get-PanelSpare','Get-PanelSpare'+mod[-9:])
    manifest=manifest.replace('Get-PanelSpare','Get-PanelSpare'+mod[-9:])
    with zipfile.ZipFile(fn,'x')as z:
        for ext,data in [('nuspec',desc),('psm1',body),('psd1',manifest)]:
            z.writestr(zipfile.ZipInfo(mod+'.'+ext),data)
    return fn,hashlib.sha256(body.encode()).hexdigest()

def exercise(label,tag):
    a=Audit(label,tag)
    mod='PanelCapacityTest'+hashlib.sha256(tag.encode()).hexdigest()[:9]
    dest=a.packs/'powershell'/'Modules'/mod/'1.0.0'
    check(dest.resolve()==dest and not dest.exists(),'Test isolation')
    alias='Get-PanelSpare'+mod[-9:]
    good,src=artifact(a.work,mod)
    broken,_=artifact(a.work,mod,True)
    request={'powershell':mod}
    a.log.update(test=digest(__file__),dep=digest(__file__.replace('extensions129.py','libraries129.py')),extension=mod,
                 archives=[digest(good),digest(broken)],module=src)
    def run(caption,script):
        row,=a.run(caption,[details('powershell',script,caption)])
        return row['value']
    def activation():
        path=run('Подключить модуль расчёта резервных мест',"$extension=Import-Module -Name '"+mod+"' -RequiredVersion 1.0.0 -PassThru -ErrorAction Stop\n[Console]::WriteLine($extension.Path)")
        from pathlib import Path
        check(Path(path).resolve()==(dest/(mod+'.psm1')).resolve(), 'Unexpected origin '+str(path)[-104:])
        return run('Вычислить резерв щита через добавленный модуль','[Console]::WriteLine(('+alias+' -Capacity 36 -Used 23))')
    with a.open(write=True):
        found,manager=find(a,request)
        a.expect('module-not-installed',{'powershell':None},found)
        row=add(a,manager,'powershell',broken,'Проверить отказ при несовпадении версии',True)
        a.expect('reject-incompatible-manifest',[True,False],[row['exit']!=0,dest.exists()])
        row=add(a,manager,'powershell',good,'Установить модуль расчёта резерва щита')
        a.expect('install-extension',0,row['exit'])
        a.expect('module-bytes',src,digest(dest/(mod+'.psm1')))
        a.expect('module-visible-in-catalog',{'powershell':'1.0.0'},find(a,request)[0])
    with a.open(desktop=True):
        a.expect('use-extension','13',activation())
        # Asking Get-Command for an exact name can itself autoload another module.
        cmd=("Remove-Module -Name '"+mod+"' -ErrorAction Stop\n"
             "$present=Test-Path 'Function:\\"+alias+"'\n"
             "[Console]::WriteLine([bool]($present -or (Get-Module -Name '"+mod+"')))")
        a.expect('disable-command','False',run('Отключить расширение и проверить список команд',cmd))
        a.expect('reenable-command','13',activation())
    with a.open(write=True):
        row=add(a,manager,'powershell',good,'Проверить защиту установленной версии от замены',True)
        a.expect('existing-version-preserved',[True,src],[row['exit']!=0,digest(dest/(mod+'.psm1'))])
    with a.open(desktop=True):
        a.expect('reload-extension','13',activation())
        a.expect('unload-extension','False',run('Выгрузить команду из повторного сеанса',cmd))
    # Retire only the module created by this run, preserving every file for rollback.
    retired=a.attempt/'retired'
    check(not retired.exists() and retired.resolve()==retired and dest.resolve()==dest and
          dest.is_relative_to(a.packs)and digest(dest/(mod+'.psm1'))==src, 'retire scope')
    dest.rename(retired)
    with a.open():
        a.expect('retired-module-not-found',{'powershell':None},find(a,request)[0])
        q=run('Проверить отсутствие мода в новом процессе',"[Console]::WriteLine([bool](Get-Module -ListAvailable -Name '"+mod+"'))")
        a.expect('retired-module-not-loadable','False',q)
    a.expect('restorable',src,digest(retired/(mod+'.psm1')))
    a.finish()
if __name__=='__main__':exercise(*sys.argv[1:])

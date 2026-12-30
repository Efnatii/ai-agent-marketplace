"""Prepare account-local runtimes. No package network, no app edits, no permission changes."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import venv

ROOT=Path(__file__).resolve().parent
RELEASE='native-5ac7c451f441ab85'
RESOLVER=ROOT/'native-releases'/RELEASE/'native-codex-package.exe'
def digest(path):
    with path.open('rb') as fd: return hashlib.file_digest(fd,'sha256').hexdigest()
def run(cmd, timeout=30):
    r=subprocess.run([str(x) for x in cmd],shell=False,stdin=subprocess.DEVNULL,
      stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',errors='replace',
      creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=timeout)
    if r.returncode: raise RuntimeError(f'{Path(cmd[0]).name} ({r.returncode}): {r.stderr[-360:]}')
    return r.stdout.strip()
def path_units(path):
    return len(str(path).encode('utf-16-le'))//2

def resolve_tools():
    if path_units(RESOLVER)<=252:
        location=run([RESOLVER])
    else:
        # The unpacked installer can itself be under a very long path before
        # there is an owned profile. This copy lives only during registration.
        with tempfile.TemporaryDirectory(prefix='native-') as scratch:
            target=Path(scratch).resolve(strict=True)/'host.exe'
            if path_units(target)>252:
                raise ValueError('Распакуйте Native в каталог с более коротким путём.')
            with target.open('xb') as fd:fd.write(RESOLVER.read_bytes())
            if digest(target)!=digest(RESOLVER):raise ValueError('Программа проверки Codex изменилась')
            location=run([target])
    resources=Path(location)/'app/resources'
    if not resources.is_absolute() or not (resources/'codex.exe').is_file(): raise RuntimeError('Требуется Codex Desktop x64')
    return resources
def select(name,*candidates):
    for c in candidates:
        if c and Path(c).is_absolute() and Path(c).is_file(): return Path(c).resolve(strict=True)
    raise RuntimeError('Установите '+name+' и добавьте его в PATH, либо укажите путь при установке.')
def which_file(name):
    for segment in os.environ.get('PATH','').split(os.pathsep):
        path=Path(segment.strip('"'))
        if not path.is_absolute(): continue
        p=path/name
        if p.is_file(): return p
def ps_query(ps,query):
    return run([ps,'-NoLogo','-NoProfile','-NonInteractive','-Command',
        '$ErrorActionPreference="Stop"\n[Console]::OutputEncoding=[Text.Encoding]::UTF8\n'+query])
def program_files():
    # A restricted launcher can omit ProgramFiles. Use the system's registered
    # location for x64, never a relative fallback or the caller's current folder.
    location = os.environ.get('ProgramFiles')
    if location and Path(location).is_absolute():
        return Path(location)
    if os.name != 'nt':
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows\CurrentVersion',
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value,kind=winreg.QueryValueEx(key,'ProgramFilesDir')
        if kind == winreg.REG_SZ and value and Path(value).is_absolute():
            return Path(value)
    except OSError:
        pass
    return None

def ps7(ps,explicit=None):
    if explicit:return select('PowerShell 7',explicit)
    candidate=which_file('pwsh.exe')
    if not candidate:
        base=program_files()
        candidate=base/'PowerShell/7/pwsh.exe' if base else None
    if candidate and candidate.is_file():return candidate.resolve()
    folder=ps_query(ps,"Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime.*' | Sort-Object Version -Descending | Select-Object -ExpandProperty InstallLocation")
    return select('PowerShell 7',*(Path(f)/'dependencies/native/powershell/pwsh.exe' for f in folder.splitlines()))
def installed_bun():
    # Reuse a known *source*, never the data or settings of the other profile.
    base=Path.home()/'.codex/packages/native'
    try:
        version=json.loads((base/'runtimes.json').read_text('utf-8-sig'))['bunVersion']
        if isinstance(version,str) and re.fullmatch(r'\d+\.\d+\.\d+',version):
            return base/'toolchains/bun'/version/'bun.exe'
    except (OSError,ValueError,TypeError,KeyError):pass
def discover(options):
    ps=select('Windows PowerShell', Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe')
    installer=ps7(ps,options.pwsh)
    mod=installer.parent/'Modules/Microsoft.PowerShell.PSResourceGet'
    psget=select('Microsoft.PowerShell.PSResourceGet',options.ps_resource_get,mod/'Microsoft.PowerShell.PSResourceGet.psd1',
        *sorted(mod.glob('*/Microsoft.PowerShell.PSResourceGet.psd1'),reverse=True))
    node=select('Node.js 22+',options.node or which_file('node.exe'))
    if int(run([node,'-p','process.versions.node.split(".")[0]']))<22: raise RuntimeError('Требуется Node.js 22 или новее')
    npm=select('npm',node.parent/'node_modules/npm/bin/npm-cli.js',node.parent/'npm.cmd',which_file('npm.cmd'))
    bun=(select('Bun',options.bun) if options.bun else select('Bun',which_file('bun.exe'),Path.home()/'.bun/bin/bun.exe',installed_bun()))
    ver=run([bun,'--version'])
    if not re.fullmatch(r'\d+\.\d+\.\d+',ver): raise ValueError('Не удалось определить версию Bun')
    paths=ps_query(ps,'[Console]::Write($env:PSModulePath)')
    result=dict(schemaVersion=1,node=str(node),npm=str(npm),powershell=str(ps),psInstaller=str(installer),
       psResourceGet=str(psget),bunVersion=ver,psModulePath=paths)
    return result,bun
def assert_no_redirect(base,path):
    try: rel=path.relative_to(base)
    except ValueError: raise ValueError('Путь за пределами профиля')
    current=base
    for bit in rel.parts:
        if bit in ('..','.') or ':' in bit: raise ValueError('Путь за пределами профиля')
        current=current/bit
        if current.is_symlink() or getattr(current,'is_junction',lambda:False)() or current.resolve()!=current:
            raise ValueError(f'Native не меняет перенаправленные каталоги: {current}')
def host_units(file):
    """Same UTF-16 budget as path.win32.toNamespacedPath in the MCP launcher."""
    name=str(file)
    reserve=0 if name.startswith(('\\\\?\\','\\\\.\\')) else 6 if name.startswith('\\\\') else 4
    return path_units(file)+reserve
def host_files(folder):
    # Match nativeHelper in native-package-layout.mjs. Both helpers are part
    # of the release inventory. Neither the client nor PATH selects a binary.
    for source in (RESOLVER,RESOLVER.with_name('native-process-job.exe')):
        checksum=digest(source)
        dest=folder/'toolchains'/('win-'+checksum[:20])/'host.exe'
        if host_units(dest)>252:
            raise ValueError('Слишком длинный путь к среде Native. Выберите более короткий путь к профилю.')
        assert_no_redirect(folder.parent.parent,dest)
        yield source,dest,checksum

def check_host(source,dest,checksum):
    if (not dest.is_file() or dest.stat().st_nlink!=1 or
        dest.stat().st_size!=source.stat().st_size or
        list(dest.parent.iterdir())!=[dest] or digest(dest)!=checksum):
        raise ValueError(f'Нельзя подтвердить файл {source.name} в {dest.parent}. Исходные данные сохранены.')

def prepare_hosts(folder):
    plan=list(host_files(folder))
    for source,dest,checksum in plan:
        if dest.parent.exists():check_host(source,dest,checksum)
    for source,dest,checksum in plan:
        if not dest.parent.exists():
            root=dest.parent.parent
            root.mkdir(parents=True,exist_ok=True)
            assert_no_redirect(folder.parent.parent,root)
            tmp=Path(tempfile.mkdtemp(dir=root,prefix='.new-'))
            assert_no_redirect(root,tmp)
            file=tmp/'host.exe'
            with file.open('xb') as fd:fd.write(source.read_bytes())
            check_host(source,file,checksum)
            # On Windows rename never overwrites an existing directory.
            # A concurrent identical installer may have published first.
            try:tmp.rename(dest.parent)
            except FileExistsError:
                check_host(source,dest,checksum)
                assert_no_redirect(root,file)
                check_host(source,file,checksum)
                file.unlink()
                tmp.rmdir()
        assert_no_redirect(folder.parent.parent,dest)
        check_host(source,dest,checksum)

def registered_powershell(manifest):
    """Relocate only a vanished pair originally supplied by the registered Codex runtime."""
    if manifest.get('schemaVersion') != 1: return None
    paths=[manifest.get(k) for k in ('psInstaller','psResourceGet')]
    if not all(isinstance(x,str) and x for x in paths):return None
    old_exe,old_module=map(Path,paths)
    if old_exe.exists() or old_module.exists():return None
    base=program_files()
    if base is None:return None
    apps=base/'WindowsApps'
    if not old_exe.is_relative_to(apps) or not old_exe.is_absolute():return None
    rel=old_exe.relative_to(apps)
    if len(rel.parts)!=5 or not re.fullmatch(r'OpenAI\.CodexPrimaryRuntime\.v[\d-]+_[\d.]+_x64__3k8sg7r9htsxt',rel.parts[0]):return None
    if Path(*rel.parts[1:])!=Path('dependencies/native/powershell/pwsh.exe'):return None
    module=Path('Modules/Microsoft.PowerShell.PSResourceGet/Microsoft.PowerShell.PSResourceGet.psd1')
    if old_module!=old_exe.parent/module:return None
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    packages=ps_query(ps,"Get-AppxPackage -Name 'OpenAI.CodexPrimaryRuntime.*' | Sort-Object Version -Descending | Select-Object -ExpandProperty InstallLocation")
    for line in packages.splitlines():
        current=Path(line)
        if current.parent!=apps or not re.fullmatch(r'OpenAI\.CodexPrimaryRuntime\.v[\d-]+_[\d.]+_x64__3k8sg7r9htsxt',current.name):continue
        exe=current/Path(*rel.parts[1:])
        resource=exe.parent/module
        if not exe.is_file() or not resource.is_file():continue
        if exe.resolve()!=exe or resource.resolve()!=resource:continue
        # Check the executable and the actual module together before committing the pair.
        probe="$ErrorActionPreference='Stop'; Import-Module (Join-Path $PSHOME '"+module.as_posix()+"'); (Get-Command Save-PSResource -Module Microsoft.PowerShell.PSResourceGet).Name"
        if ps_query(exe,probe)!='Save-PSResource':continue
        return dict(manifest,psInstaller=str(exe),psResourceGet=str(resource))
    return None

def existing_environment(folder,*,repair=False):
    path=folder/'runtimes.json'
    assert_no_redirect(folder.parent.parent,path)
    original=path.read_bytes()
    manifest=json.loads(original)
    candidate=registered_powershell(manifest)
    versions=verify(folder,candidate or manifest)
    if candidate is None:return versions,None
    if not repair:return versions,'pending'
    lock=folder.parent/'.native-prepare.lock'
    lock.mkdir()
    try:
        if original!=path.read_bytes():raise RuntimeError('Среда изменилась во время проверки.')
        backup=folder.parent/('native-runtimes-'+str(time.time_ns())+'.before.json')
        with backup.open('xb') as stream:stream.write(original)
        if backup.read_bytes()!=original:raise RuntimeError('Не подтверждена копия runtimes.json')
        temporary=lock/'runtimes.json'
        updated=(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n').encode('utf8')
        with temporary.open('xb') as stream:stream.write(updated)
        if path.read_bytes()!=original:raise RuntimeError('Среда изменилась во время подготовки.')
        os.replace(temporary,path)
        try:
            if path.read_bytes()!=updated:raise RuntimeError('Изменилась запись runtimes.json.')
            versions=verify(folder)
        except BaseException:
            if path.read_bytes()==updated:
                with temporary.open('xb') as stream:stream.write(original)
                os.replace(temporary,path)
            raise
        return versions,str(backup)
    finally:
        (lock/'runtimes.json').unlink(missing_ok=True)
        lock.rmdir()

def verify(folder,manifest=None):
    profile=folder.parent.parent
    assert_no_redirect(profile,folder/'runtimes.json')
    if manifest is None:manifest=json.loads((folder/'runtimes.json').read_text('utf-8-sig'))
    if manifest.get('schemaVersion')!=1 or not re.fullmatch(r'\d+\.\d+\.\d+',manifest.get('bunVersion','')): raise ValueError('Неверная версия runtimes.json')
    paths={key:select(key,manifest[key]) for key in ('node','npm','powershell','psInstaller','psResourceGet')}
    paths['python']=select('Python', folder/'python/Scripts/python.exe')
    paths['bun']=select('Bun',folder/'toolchains/bun'/manifest['bunVersion']/'bun.exe')
    for candidate in [folder/'python/Scripts/python.exe',folder/'toolchains/bun'/manifest['bunVersion']/'bun.exe',folder/'packages.mjs']:
        assert_no_redirect(profile,candidate)
    if int(run([paths['node'],'-p','process.versions.node.split(".")[0]']))<22: raise RuntimeError('Требуется Node.js 22 или новее')
    if run([paths['bun'],'--version'])!=manifest['bunVersion']: raise ValueError('Версия Bun расходится с манифестом')
    if not (folder/'packages.mjs').is_file():raise ValueError('Менеджер packages.mjs отсутствует')
    py=run([paths['python'],'-I','-B','-c','import json,sys,pip;print(json.dumps([sys.version.split()[0],sys.prefix,pip.__version__]))'])
    pyver,prefix,pip=json.loads(py)
    if Path(prefix).resolve()!=(folder/'python').resolve(): raise ValueError('Python запущен за пределами каталога пакетов')
    return {'node':run([paths['node'],'--version']),'bun':manifest['bunVersion'],'powershell':ps_query(paths['powershell'],'$PSVersionTable.PSVersion.ToString()'),'python':pyver,'pip':pip,'managerSHA256':digest(folder/'packages.mjs')}
def prepare(profile,options):
    if sys.version_info<(3,11) or os.name!='nt':raise RuntimeError('Нужны Windows и Python 3.11+')
    resources=resolve_tools()
    profile=profile.resolve()
    folder=profile/'packages/native'
    assert_no_redirect(profile,folder)
    if (folder/'runtimes.json').is_file():
        versions,backup=existing_environment(folder,repair=True)
        prepare_hosts(folder)
        return dict(created=False,resources=str(resources),root=str(folder),versions=versions,
                    **({'powerShellPathsBackup':backup} if backup else {}))
    if folder.exists() and any(folder.iterdir()):
        raise RuntimeError('В packages/native уже есть данные без манифеста. Восстановите runtimes.json, файлы не затронуты.')
    cfg,bun=discover(options)
    profile.mkdir(exist_ok=True,parents=True)
    folder.parent.mkdir(exist_ok=True,parents=True)
    lock=folder.parent/'.native-prepare.lock'
    lock.mkdir()
    owned=False
    try:
        # Keep the final venv path valid: console script launchers contain absolute paths.
        if folder.exists() and any(folder.iterdir()):raise RuntimeError('Среда была изменена параллельно.')
        if folder.exists():
            # Only a directory empty at both checks may be adopted.
            if not folder.is_dir() or any(folder.iterdir()):raise RuntimeError('Не пустой каталог пакетов.')
        else:folder.mkdir()
        owned=True
        for sub in ('cache','node/node_modules','bun/node_modules','powershell/Modules'):
            (folder/sub).mkdir(parents=True,exist_ok=True)
        target=folder/'toolchains/bun'/cfg['bunVersion']/'bun.exe'
        target.parent.mkdir(parents=True,exist_ok=True)
        with bun.open('rb') as src, target.open('xb') as dst: shutil.copyfileobj(src,dst,1024*1024)
        if digest(target)!=digest(bun): raise RuntimeError('Ошибка копирования Bun')
        environment=folder/'python'
        venv.EnvBuilder(with_pip=True,symlinks=False).create(environment)
        for name in ('packages.mjs','README.md'):
            with (folder/name).open('xb') as fd:fd.write((ROOT/'packages/native'/name).read_bytes())
        prepare_hosts(folder)
        with (folder/'runtimes.json').open('x',encoding='utf-8',newline='\n') as fd:
            json.dump(cfg,fd,indent=2,ensure_ascii=False)
        return dict(created=True,resources=str(resources),root=str(folder),versions=verify(folder))
    except BaseException as ex:
        # A venv cannot be staged at a temporary path. Retain the failed tree so
        # the verified final location is usable on retry. Do not remove any data.
        if owned and folder.is_dir():
            assert_no_redirect(profile,folder)
            saved=folder.with_name('native-incomplete-'+str(time.time_ns()))
            if saved.exists():raise RuntimeError('Каталог сохранения уже занят.') from ex
            folder.rename(saved)
            raise RuntimeError(f'Подготовка не завершена. Файлы сохранены в {saved}. Причина: {ex}') from ex
        raise
    finally: lock.rmdir()
def add_arguments(ap):
    for name in ('bun','node','pwsh','ps-resource-get'): ap.add_argument('--'+name,type=Path)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Создать или проверить автономное окружение Native.')
    ap.add_argument('--profile',type=Path,required=True)
    add_arguments(ap)
    args=ap.parse_args()
    print(json.dumps(prepare(args.profile,args),indent=2,ensure_ascii=False))

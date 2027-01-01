"""Local installation into a named Codex home. Zero profile copies. No network."""
from __future__ import annotations
import argparse, contextlib, copy, functools, hashlib, json, os, re, shutil, stat, subprocess, sys, tempfile, time, tomllib
from pathlib import Path, PurePosixPath
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
REL='plugins/native-code-mode'
PLUGIN=ROOT/REL
NAME='native-code-mode'
MARKET='native-local'
FULL=NAME+'@'+MARKET
sys.path.insert(0,str(PLUGIN))
import prepare
digest=prepare.digest
def encode(value):
    return json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8')+b'\n'
def load(path):return json.loads(path.read_text('utf-8-sig'))
def read(path):return path.read_bytes() if path.is_file() else b''
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def config(raw):return tomllib.loads(raw.decode('utf-8-sig'))
def atomic(file,data,expected=None):
    if file.is_symlink():raise RuntimeError('Ссылка вместо целевого файла: '+str(file))
    file.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=file.parent,delete=False) as fd:
        tmp=Path(fd.name)
        fd.write(data)
        fd.flush()
        os.fsync(fd.fileno())
    try:
        if expected is not None and read(file)!=expected:raise RuntimeError(f'Параллельное изменение {file.name}, запись отменена.')
        os.replace(tmp,file)
    finally:
        if tmp.is_file():tmp.unlink()
def check_member(root,path):
    """Read-only verification of an existing package member, never permission to write."""
    if os.name!='nt':
        return prepare.assert_no_redirect(root,path)
    # Check every component, including the leaf. Reject all reparse points and
    # resolve the full path once, instead of reopening every ancestor repeatedly.
    current=root
    for bit in path.relative_to(root).parts:
        if bit in ('..','.') or ':' in bit:raise ValueError('Путь за пределами пакета')
        current=current/bit
        try:info=current.lstat()
        except FileNotFoundError:
            # Repair must use the original policy for all missing destinations.
            return prepare.assert_no_redirect(root,path)
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Переадресация в пакете Native: '+str(current))
    if current.resolve(strict=True)!=path:raise ValueError('Изменён путь файла Native: '+str(path))

def validate(root,manifest):
    seen=set()
    for rel,expected in manifest.items():
        name=PurePosixPath(rel)
        if ('..' in name.parts or ':' in rel or '\\' in rel or name.is_absolute() or rel!=name.as_posix() or
            any(part.endswith((' ','.')) for part in name.parts) or not re.fullmatch('[a-f0-9]{64}',expected) or
            not (rel.startswith(REL+'/') or rel=='.agents/plugins/marketplace.json') or rel.casefold() in seen):
            raise ValueError('Недопустимый путь в описи')
        f=root/rel
        check_member(root,f)
        if not f.is_file() or digest(f)!=expected:raise ValueError('Повреждён файл '+rel)
        seen.add(rel.casefold())
    if not {REL+'/server.mjs',REL+'/plugin.json',REL+'/agent.mjs','.agents/plugins/marketplace.json'}<=set(manifest):
        raise ValueError('Неполная опись')
    for f in (root/REL).rglob('*'):
        check_member(root,f)
        if f.is_file() and f.relative_to(root).as_posix() not in manifest:
            raise ValueError('Неучтённый файл в каталоге плагина: '+str(f.relative_to(root)))
def validate_cache(folder,manifest):
    for rel,expected in manifest.items():
        if not rel.startswith(REL+'/'):continue
        f=folder/rel[len(REL)+1:]
        check_member(folder,f)
        if not f.is_file() or digest(f)!=expected:raise RuntimeError('Кэш плагина расходится с описью: '+rel)
def stage(profile):
    manifest=load(ROOT/'inventory.json')
    validate(ROOT,manifest)
    key=digest(ROOT/'inventory.json')[:20]
    target=profile/'code-mode/native-plugin/sources'/key
    prepare.assert_no_redirect(profile,target)
    prepare.assert_no_redirect(profile,target/'inventory.json')
    if not (target/'inventory.json').exists():
        # A previous copy may have stopped halfway. Inspect the complete
        # destination set before writing even the first missing file.
        for rel in manifest:
            f=target/rel
            prepare.assert_no_redirect(profile,f)
            if f.exists() and (not f.is_file() or digest(f)!=manifest[rel]):
                raise ValueError(f'Изменён каталог источника {rel}')
        for rel in manifest:
            f=target/rel
            f.parent.mkdir(parents=True,exist_ok=True)
            if f.exists():
                if digest(f)!=manifest[rel]:raise ValueError(f'Изменён каталог источника {rel}')
            else:
                with f.open('xb') as fd: fd.write((ROOT/rel).read_bytes())
        atomic(target/'inventory.json',(ROOT/'inventory.json').read_bytes(),b'')
    if digest(target/'inventory.json')!=digest(ROOT/'inventory.json'):raise RuntimeError('Изменена локальная опись')
    validate(target,manifest)
    return target
def call(cli,profile,*args,want_json=False):
    allow={'SYSTEMROOT','WINDIR','PUBLIC','PROGRAMDATA','HOMEDRIVE','HOMEPATH','USERPROFILE','LOCALAPPDATA','APPDATA','TEMP',
           'TMP','PATH','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROCESSOR_ARCHITECTURE','NUMBER_OF_PROCESSORS','USERNAME',
           'USERDOMAIN','COMSPEC','SYSTEMDRIVE','LANG','LC_ALL'}
    env={k:v for k,v in os.environ.items() if k.upper() in allow}
    env.update(CODEX_HOME=str(profile),NO_COLOR='1')
    arg=[str(cli),*map(str,args)]
    if want_json:arg.append('--json')
    result=subprocess.run(arg,env=env,cwd=profile,stdin=subprocess.DEVNULL,timeout=60,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(f'Codex {" ".join(args[:2])} ({result.returncode}): '+result.stderr.decode('utf-8','replace')[-420:])
    return json.loads(result.stdout) if want_json else result.stdout
def get_native(cfg):return cfg.get('mcp_servers',{}).get('native_js')
def previous_source(cfg):
    value=cfg.get('marketplaces',{}).get(MARKET)
    if not value:return None
    if value.get('source_type')!='local' or not value.get('source'):raise ValueError('Это имя каталога уже занято')
    p=Path(value['source'].removeprefix('\\\\?\\')).resolve()
    if not (p/REL/'plugin.json').is_file():raise ValueError('Предыдущий локальный источник плагина недоступен для отката')
    return p
def owner(profile):
    return profile/'code-mode/native-plugin'
# This option is local to the bridge. Never set NODE_OPTIONS for tools,
# interpreters, other agents or the caller. Older packages have no prefix.
BRIDGE_MEMORY='--max-semi-space-size=8'
def bridge_args(installed):
    args=load(installed/'.mcp.json')['mcpServers']['native_js']['args']
    if args not in (['./server.mjs'],[BRIDGE_MEMORY,'./server.mjs']):
        raise ValueError('Неизвестная команда запуска пакета Native.')
    return [*args[:-1],str(installed/'server.mjs')]
def assert_known(cfg,profile):
    item=get_native(cfg)
    if item is not None:
        args=item.get('args',[])
        node=Path(item.get('command') or '')
        if node.name.lower() not in ('node','node.exe') or (node.is_absolute() and not node.is_file()):
            raise ValueError('У native_js собственная команда запуска. Она оставлена без изменений.')
        home=item.get('env',{}).get('CODEX_HOME')
        if home and Path(home).resolve()!=profile:raise ValueError('Подключение Native указывает на другой профиль.')
        legacy=isinstance(args,list) and len(args)==1
        managed=isinstance(args,list) and len(args)==2 and args[0]==BRIDGE_MEMORY
        if (not item.get('enabled',True) or not (legacy or managed)
                or not isinstance(args[-1],str) or not Path(args[-1]).is_absolute()):
            raise ValueError('Настроенный native_js отключён либо имеет особый запуск. Он оставлен без изменений.')
        entry=Path(args[-1]).resolve()
        if managed and (entry.name!='server.mjs' or not entry.is_relative_to(profile/'plugins/cache'/MARKET/NAME)
                        or entry.parent.is_symlink() or bridge_args(entry.parent)[:-1]!=args[:-1]):
            raise ValueError('Аргументы запуска не принадлежат установленной версии Native.')
        if not (entry.is_file() and ((entry.name=='native-repl-bridge.mjs' and entry.is_relative_to(profile/'code-mode')) or
           (entry.name=='server.mjs' and entry.is_relative_to(profile/'plugins/cache'/MARKET/NAME)))):
            raise ValueError('Имя native_js принадлежит другому серверу. Проверьте конфигурацию.')
    previous=previous_source(cfg)
    if previous and not previous.is_relative_to(owner(profile)/'sources'):
        raise ValueError('Каталог native-local уже принадлежит другой установке.')
    if FULL in cfg.get('plugins',{}) and not previous: raise ValueError('Не найден исходный каталог установленного плагина.')
    if cfg.get('plugins',{}).get(FULL,{}).get('enabled') is False:raise ValueError('Плагин отключён пользователем. Настройка сохранена.')
def protected(cfg,profile):
    value=copy.deepcopy(cfg)
    for section,key in [('plugins',FULL),('marketplaces',MARKET)]:
        value.get(section,{}).pop(key,None)
        if not value.get(section):value.pop(section,None)
    if get_native(value) is not None:get_native(value).pop('args',None)
    skills=value.get('skills',{})
    original=profile/'skills/native-execution/SKILL.md'
    if 'config' in skills:
        skills['config']=[row for row in skills['config'] if row.get('path')!=str(original)]
        if not skills['config']:skills.pop('config')
    if not skills:value.pop('skills',None)
    return value
def adjust(raw,profile,installed):
    """Retarget the known adapter only. Match on parsed config before and after."""
    initial=config(raw)
    text=raw.decode('utf-8')
    nl='\r\n' if '\r\n' in text else '\n'
    entry=get_native(initial)
    expected=copy.deepcopy(initial)
    if entry is not None:
        lines=text.splitlines(keepends=True)
        section=False
        hits=[]
        for i,line in enumerate(lines):
            if line.strip().startswith('['):
                section=re.fullmatch(r'\s*\[mcp_servers\.(?:native_js|"native_js"|'+chr(39)+'native_js'+chr(39)+r')\]\s*(?:#.*)?',line.strip()) is not None
            if section and re.match(r'\s*args\s*=',line):hits.append(i)
        if len(hits)!=1:raise RuntimeError('Нет однозначной строки args сервера native_js.')
        i=hits[0]
        m=re.fullmatch(r'(\s*args\s*=\s*)\[.*\]([^\r\n]*)(\r?\n)?',lines[i])
        if not m:raise RuntimeError('Не удалось безопасно заменить args существующего Native')
        args=bridge_args(installed)
        lines[i]=m[1]+json.dumps(args,ensure_ascii=False)+m[2]+(m[3] or '')
        text=''.join(lines)
        get_native(expected)['args']=args
    old=profile/'skills/native-execution/SKILL.md'
    if old.is_file():
        source=old.read_bytes()
        if source!=(installed/'skills/native-execution/SKILL.md').read_bytes() and hash_bytes(source) not in load(PLUGIN/'predecessors.json')['skillHashes']:
            raise ValueError('Обнаружен пользовательский вариант навыка. Существующий файл сохранён.')
        setting=expected.setdefault('skills',{}).setdefault('config',[])
        existing=[x for x in setting if x.get('path')==str(old)]
        if not existing:
            setting.append(dict(path=str(old),enabled=False))
            text+=nl+nl.join(['[[skills.config]]','path = '+json.dumps(str(old),ensure_ascii=False),'enabled = false',''])
        elif len(existing)!=1 or existing[0].get('enabled') is not False:
            raise ValueError('Для прежнего навыка отдельно задано включение. Настройка сохранена.')
    result=text.encode('utf-8')
    if config(result)!=expected:raise RuntimeError('Обновление затронуло другие параметры')
    return result
def registered_caches(profile,only=None,excluded=()):
    """Only existing copies installed by this profile, identified by a complete receipt."""
    cache=profile/'plugins/cache'/MARKET/NAME
    records=owner(profile)/'transactions'
    for path in (cache,records):
        prepare.assert_no_redirect(profile,path)
        if not path.is_dir():return
    versions={p.name for p in cache.iterdir() if re.fullmatch(r'\d+\.\d+\.\d+',p.name)}
    known={}
    for tx in records.iterdir():
        if not tx.name.isdecimal():continue
        pointer=tx/'transaction.json'
        prepare.assert_no_redirect(profile,pointer)
        if not pointer.is_file():continue
        entry=load(pointer)
        if entry.get('stage') not in ('registered','rolled-back'):continue
        status=entry.get('status') or {}
        version=status.get('version')
        if version not in versions or (only and version not in only):continue
        folder=cache/version
        if Path(status.get('installed',''))!=folder:continue
        fingerprint=status.get('sourceHash','')
        if not re.fullmatch('[0-9a-f]{64}',fingerprint):continue
        previous=owner(profile)/'sources'/fingerprint[:20]
        if Path(entry.get('source',''))!=previous:continue
        proof=(fingerprint,status.get('entryHash'))
        if not isinstance(proof[1],str):raise ValueError('Нет подписи загрузчика Native '+version)
        known.setdefault(version,{}).setdefault(proof,set()).add(entry['stage'])
    for version,receipts in sorted(known.items()):
        # A rolled-back candidate can have the same label as a subsequent
        # installation. Resolve before excluding the sources held separately.
        # Never choose by timestamp or trust a partial directory in a tie.
        ambiguous=len(receipts)>1
        installed=[key for key,stages in receipts.items() if 'registered' in stages]
        if ambiguous and len(installed)!=1:
            raise ValueError('Противоречивые квитанции Native '+version)
        fingerprint,server=installed[0] if installed else next(iter(receipts))
        folder=cache/version
        prepare.assert_no_redirect(profile,folder)
        if not folder.is_dir():continue
        source=owner(profile)/'sources'/fingerprint[:20]
        inventory=source/'inventory.json'
        prepare.assert_no_redirect(profile,inventory)
        if not inventory.is_file() or digest(inventory)!=fingerprint:
            raise ValueError('Не подтверждена сохранённая опись Native '+version)
        manifest=load(inventory)
        if server!=manifest.get(REL+'/server.mjs'):
            raise ValueError('Расхождение загрузчика Native '+version)
        if ambiguous:
            existing,missing=cache_contents(profile,folder,source,manifest)
            if not existing or missing:
                raise ValueError('Неоднозначная неполная копия Native '+version)
            for path in folder.rglob('*'):
                prepare.assert_no_redirect(profile,path)
                if path.is_file() and path not in existing:
                    raise ValueError('Неоднозначное содержимое кэша Native '+version)
        if source in excluded:continue
        yield folder,source,manifest

def cache_contents(profile,folder,source,manifest,*,hold=None):
    validate(source,manifest)
    if load(source/REL/'plugin.json')['version']!=folder.name:
        raise ValueError('Версия кэша расходится с источником')
    existing,missing={},{}
    for rel,expected in manifest.items():
        if not rel.startswith(REL+'/'):continue
        path=folder/rel[len(REL)+1:]
        check_member(profile,path)
        if not path.exists():
            missing[path]=(source/rel,expected)
            continue
        if not path.is_file():raise ValueError('Ожидался файл прежнего Native: '+rel)
        if hold is not None:pin_sources(hold,path)
        if digest(path)!=expected:
            raise ValueError('Изменён файл прежнего Native. Запись отменена. '+rel)
        existing[path]=expected
    return existing,missing

def restore_missing(profile,filename,original,expected):
    """Publish a complete file only into a still empty slot. Never overwrite a live file."""
    prepare.assert_no_redirect(profile,filename)
    data=original.read_bytes()
    if hash_bytes(data)!=expected:raise ValueError('Изменился исходный файл Native')
    filename.parent.mkdir(parents=True,exist_ok=True)
    prepare.assert_no_redirect(profile,filename)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=filename.parent,delete=False) as out:
            temp=Path(out.name)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if digest(temp)!=expected:raise OSError('Неполная запись файла Native')
        prepare.assert_no_redirect(profile,filename)
        if os.name=='nt':
            os.rename(temp,filename)  # Windows refuses an existing destination.
        else:
            os.link(temp,filename)
    finally:
        if temp is not None:temp.unlink(missing_ok=True)

def repair_cache(profile,version):
    if not re.fullmatch(r'\d+\.\d+\.\d+',version or ''):
        raise ValueError('Укажите версию существующего кэша Native')
    with lock(profile):
        found=list(registered_caches(profile,only={version}))
        if not found:raise ValueError('Нет зарегистрированного кэша Native для этой версии')
        folder,source,manifest=found[0]
        existing,missing=cache_contents(profile,folder,source,manifest)
        if not existing:raise ValueError('Пустую или удалённую установку восстанавливать нельзя')
        for f in folder.rglob('*'):
            prepare.assert_no_redirect(profile,f)
            if f.is_file() and f not in existing:raise ValueError('Кэш содержит неизвестный файл')
        result=dict(version=version,sourceHash=digest(source/'inventory.json'),preserved=len(existing),added=[])
        if not missing:return result
        journal=owner(profile)/'cache-repairs'/(str(time.time_ns())+'.json')
        prepare.assert_no_redirect(profile,journal)
        result.update(stage='repairing',missing=[p.relative_to(folder).as_posix() for p in missing])
        atomic(journal,encode(result),b'')
        try:
            for path,(original,expected) in missing.items():
                restore_missing(profile,path,original,expected)
                result['added'].append(path.relative_to(folder).as_posix())
            validate_cache(folder,manifest)
            result['stage']='verified'
        except BaseException:
            result['stage']='incomplete'
            raise
        finally:
            atomic(journal,encode(result))
        return result

@functools.cache
def file_api():
    import ctypes as win
    from ctypes import wintypes as t
    kernel=win.WinDLL('kernel32',use_last_error=True)
    create,close=kernel.CreateFileW,kernel.CloseHandle
    create.argtypes=[t.LPCWSTR,t.DWORD,t.DWORD,t.LPVOID,t.DWORD,t.DWORD,t.HANDLE]
    create.restype=t.HANDLE
    close.argtypes=[t.HANDLE]
    close.restype=t.BOOL
    return create,close,t.HANDLE(-1).value

def pin_sources(stack,path):
    # A path pinned by the Windows kernel cannot be removed during plugin add.
    # Native handles avoid exhausting Python's CRT file descriptors after many upgrades.
    if os.name!='nt':
        stack.enter_context(path.open('rb'))
        return
    import ctypes as win
    create,close,invalid=file_api()
    # GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, OPEN_EXISTING.
    handle=create(str(path),0x80000000,3,None,3,0x00200000,None)
    if handle==invalid:
        raise win.WinError(win.get_last_error())
    stack.callback(close,handle)

@contextlib.contextmanager
def protect_other_releases(profile,*excluded_sources):
    """Codex can collect all older cache trees, even versions two updates behind."""
    with contextlib.ExitStack() as held:
        pinned={}
        for folder,source,manifest in registered_caches(profile,excluded=excluded_sources):
            # Acquire the kernel pin before the first digest. A second digest
            # immediately before yield only reread the same file. Still verify
            # every entry after the CLI has returned, while all pins are held.
            existing,_=cache_contents(profile,folder,source,manifest,hold=held)
            pinned.update(existing)
        yield
        if any(not path.is_file() or digest(path)!=expected for path,expected in pinned.items()):
            raise RuntimeError('Кэш предыдущего подключения изменился при установке')

@contextlib.contextmanager
def read_previous_release(profile,previous,source):
    """Keep the verified resources of live, older Windows clients open while Codex updates its cache."""
    if previous is None or previous==source:
        yield
        return
    prepare.assert_no_redirect(profile,previous/'inventory.json')
    if previous!=owner(profile)/'sources'/digest(previous/'inventory.json')[:20]:
        raise ValueError('Неизвестный источник прежней установки.')
    manifest=load(previous/'inventory.json')
    validate(previous,manifest)
    version=load(previous/REL/'plugin.json')['version']
    target=load(source/REL/'plugin.json')['version']
    def number(text):
        if not re.fullmatch(r'\d+\.\d+\.\d+',text):
            raise ValueError('Неизвестная версия Native.')
        return tuple(map(int,text.split('.')))
    if number(version)>=number(target):
        raise ValueError('Для возврата к предыдущей версии используйте rollback.')
    folder=profile/'plugins/cache'/MARKET/NAME/version
    prepare.assert_no_redirect(profile,folder)
    # Codex walks older directories during "plugin add". Keeping just one
    # resident DLL or file open can leave a partially deleted old version.
    # Read and retain the complete old manifest until the new one is checked.
    # Only an installed version in our own verified source tree is eligible.
    with contextlib.ExitStack() as readers:
        for rel,expected in manifest.items():
            if not rel.startswith(REL+'/'):continue
            f=folder/rel[len(REL)+1:]
            check_member(profile,f)
            if not f.is_file():
                raise ValueError('Прежняя установка неполна. Отсутствует '+rel)
            handle=readers.enter_context(f.open('rb'))
            if hashlib.file_digest(handle,'sha256').hexdigest()!=expected:
                raise ValueError('Изменён ресурс прежней версии '+rel)
        yield
    validate_cache(folder,manifest)

def select(cli,profile,source,previous):
    if previous!=source:
        if previous:call(cli,profile,'plugin','marketplace','remove',MARKET)
        call(cli,profile,'plugin','marketplace','add',source)
    reply=call(cli,profile,'plugin','add',FULL,want_json=True)
    if reply.get('pluginId')!=FULL or reply.get('version')!=load(source/REL/'plugin.json')['version']:raise RuntimeError('Клиент выбрал иной плагин')
    installed=Path(reply['installedPath']).resolve()
    if not installed.is_relative_to(profile/'plugins/cache'/MARKET/NAME):raise RuntimeError('Неожиданный каталог установки')
    validate_cache(installed,load(source/'inventory.json'))
    return installed
def verify(cli,profile,source):
    prepare.assert_no_redirect(profile,source/'inventory.json')
    manifest=load(source/'inventory.json')
    if source!=owner(profile)/'sources'/digest(source/'inventory.json')[:20]:
        raise ValueError('Адрес установки плагина расходится с её описью')
    validate(source,manifest)
    cfg=config(read(profile/'config.toml'))
    if previous_source(cfg)!=source or not cfg['plugins'][FULL]['enabled']:raise RuntimeError('Нет активного плагина в профиле')
    result=call(cli,profile,'plugin','list','--marketplace',MARKET,want_json=True)
    items=[x for x in result.get('installed',[]) if x['pluginId']==FULL and x['enabled']]
    if len(items)!=1 or items[0]['version']!=load(source/REL/'plugin.json')['version']:raise RuntimeError('Версия в каталоге не совпала')
    installed=profile/'plugins/cache'/MARKET/NAME/items[0]['version']
    prepare.assert_no_redirect(profile,installed)
    validate_cache(installed,manifest)
    rows=call(cli,profile,'mcp','list',want_json=True)
    entries=[q for q in rows if q.get('name')=='native_js' and q.get('enabled')]
    if len(entries)!=1:raise ValueError('Ожидался один активный сервер native_js')
    transport=entries[0]['transport']
    expected=bridge_args(installed)
    actual=transport.get('args',[])
    if (transport['type']!='stdio' or not actual or actual[:-1]!=expected[:-1]
            or Path(actual[-1]).resolve()!=installed/'server.mjs'):
        raise ValueError('Codex выбрал иной исполняемый файл Native')
    engine=re.search(r"^const tag = '([a-z0-9.-]+)';$", (installed/'server.mjs').read_text('utf-8'),re.M)
    if not engine or not (installed/'native-releases'/engine[1]/'native-repl-bridge.mjs').is_file():raise RuntimeError('Не определена установленная среда Native')
    return dict(version=items[0]['version'],engine=engine[1],verified=len(manifest),registered=1,installed=str(installed),
                sourceHash=digest(source/'inventory.json'),entryHash=digest(installed/'server.mjs'))
def verify_requested(profile):
    preflight(profile)
    source=previous_source(config(read(profile/'config.toml')))
    expected=digest(ROOT/'inventory.json')
    if source!=owner(profile)/'sources'/expected[:20]:
        raise ValueError('В профиле не выбран проверяемый выпуск. Сверьте профиль и каталог установки.')
    marker=load(owner(profile)/'current.json')
    if not marker.get('active') or marker.get('sourceHash')!=expected or digest(source/'inventory.json')!=expected:
        raise ValueError('Опись установленной версии не совпадает с проверяемым выпуском')
    result=verify(prepare.resolve_tools()/'codex.exe',profile,source)
    if any(marker.get(k)!=result[k] for k in ('entryHash','engine','version')):
        raise ValueError('Рабочая запись расходится с установленной версией')
    result['runtimes']=prepare.verify(profile/'packages/native')
    return result
def write_event(folder,entry):
    atomic(folder/'transaction.json',encode(entry))
@contextlib.contextmanager
def lock(profile):
    holder=owner(profile)/'install.lock'
    prepare.assert_no_redirect(profile,holder)
    holder.parent.mkdir(exist_ok=True,parents=True)
    try:holder.mkdir()
    except FileExistsError:raise RuntimeError('Другой процесс уже начал установку. Сверьте журнал.')
    try:yield
    finally:holder.rmdir()
def selection_fingerprint(cfg,profile):
    legacy=get_native(cfg)
    old=str(profile/'skills/native-execution/SKILL.md')
    display=[s for s in cfg.get('skills',{}).get('config',[]) if s.get('path')==old]
    choice={'legacy':legacy and legacy.get('args'),'skill':display,
            'plugin':cfg.get('plugins',{}).get(FULL),'source':cfg.get('marketplaces',{}).get(MARKET)}
    return hash_bytes(json.dumps(choice,sort_keys=True,ensure_ascii=False).encode())
def reverse_adjust(raw,prior,profile):
    """Keep edits to unrelated sections (including app-managed sections)."""
    expected=config(raw)
    text=raw.decode('utf-8')
    old=get_native(prior)
    if old is not None:
        if get_native(expected) is None: raise ValueError('Прежняя секция была удалена параллельно.')
        lines=text.splitlines(keepends=True)
        section=False
        edited=0
        for i,line in enumerate(lines):
            if line.strip().startswith('['):
                section=re.fullmatch(r'\s*\[mcp_servers\.(?:native_js|"native_js"|'+chr(39)+'native_js'+chr(39)+r')\]\s*(?:#.*)?',line.strip()) is not None
            if section and re.match(r'\s*args\s*=',line):
                m=re.fullmatch(r'(\s*args\s*=\s*)\[.*\]([^\r\n]*)(\r?\n)?',line)
                if not m:raise ValueError('Изменился формат args.')
                lines[i]=m[1]+json.dumps(old['args'],ensure_ascii=False)+m[2]+(m[3] or '')
                edited+=1
        if edited!=1:raise RuntimeError('Не найдена строка возврата прежнего пути.')
        text=''.join(lines)
        get_native(expected)['args']=old['args']
    if not any(z.get('path')==str(profile/'skills/native-execution/SKILL.md') for z in prior.get('skills',{}).get('config',[])):
        former=str(profile/'skills/native-execution/SKILL.md')
        blocks=re.compile(r'(?ms)^\[\[skills\.config\]\][^\n]*\n.*?(?=^\[|\Z)')
        def drop_duplicate(m):
            row=config(m[0].encode())['skills']['config'][0]
            if row!={'path':former,'enabled':False}:return m[0]
            expected['skills']['config'].remove(row)
            # Keep unrelated comments, including the first line of the next section.
            return ''.join(l for l in m[0].splitlines(keepends=True) if not l.strip() or l.lstrip().startswith('#'))
        text=blocks.sub(drop_duplicate,text)
        if 'skills' in expected and expected['skills'].get('config')==[]:
            expected['skills'].pop('config')
            if not expected['skills'] and not re.search(r'(?m)^\[skills\]',text): expected.pop('skills')
    data=text.encode('utf-8')
    restored=config(data)
    if restored!=expected or selection_fingerprint(restored,profile)!=selection_fingerprint(prior,profile):
        raise RuntimeError('Выборочный откат затронул лишние параметры.')
    return data
@contextlib.contextmanager
def use_existing_cache(profile,record,prior):
    """Rollback to a verified local version without replacing the whole Codex cache root."""
    previous=record.get('previousMarker') or {}
    status=record.get('status') or {}
    old=previous.get('version')
    new=status.get('version')
    if not (old and new and old!=new and prior.get('plugins',{}).get(FULL,{}).get('enabled')):
        yield False
        return
    copies={d.name:(d,s,m) for d,s,m in registered_caches(profile,only={old,new})}
    if old not in copies or new not in copies:
        yield False
        return
    prior_folder,prior_source,_=copies[old]
    current,current_source,_=copies[new]
    if prior_source!=previous_source(prior) or current_source!=Path(record['source']):
        raise ValueError('Не совпадает источник версии при откате')
    if not (tuple(map(int,old.split('.')))<tuple(map(int,new.split('.')))):
        raise ValueError('Не подтверждён порядок версий')
    for version,receipt in [(old,previous),(new,status)]:
        folder,source,manifest=copies[version]
        if receipt['sourceHash']!=digest(source/'inventory.json') or Path(receipt['installed'])!=folder:
            raise ValueError('Не совпадает квитанция установки')
        existing,missing=cache_contents(profile,folder,source,manifest)
        if missing:raise ValueError('Неполный кэш для отката. Используйте repair-cache для '+version)
        for f in folder.rglob('*'):
            prepare.assert_no_redirect(profile,f)
            if f.is_file() and f not in existing:raise ValueError('Посторонний файл в кэше')
    parked=owner(profile)/'retired'/str(time.time_ns())/new
    prepare.assert_no_redirect(profile,parked)
    parked.parent.mkdir(exist_ok=False,parents=True)
    for path in (current,parked):
        prepare.assert_no_redirect(profile,path)
        if path.resolve()!=path or not path.is_relative_to(profile):
            raise ValueError('Перенаправление каталога установщика')
    if parked.exists() or current==prior_folder:raise ValueError('Неожиданный путь версии')
    # Only move the explicitly withdrawn version. Older clients may still have
    # files locked. A lock on the withdrawn version fails before a config write.
    before=read(profile/'config.toml')
    before_marker=read(owner(profile)/'current.json')
    try:
        current.rename(parked)
    except PermissionError as ex:
        raise RuntimeError('Версия '+new+' занята или недоступна для перемещения. Закройте использующее её соединение перед откатом. Настройки сохранены.') from ex
    try:
        validate_cache(parked,copies[new][2])
        yield True
        record['retired']=str(parked)
    except BaseException:
        for path in (parked,current):
            prepare.assert_no_redirect(profile,path)
            if path.resolve()!=path or not path.is_relative_to(profile):
                raise ValueError('Путь к восстановлению кэша изменён')
        if current.exists():raise RuntimeError('Кэш снова появился. Возвращаемая копия сохранена.')
        parked.rename(current)
        # A CLI rejection can happen after marketplace remove and before marketplace add.
        # Restore our settings only if unrelated profile sections have not changed.
        cfg=profile/'config.toml'
        marker=owner(profile)/'current.json'
        now=read(cfg)
        if read(marker)==before_marker and now!=before:
            if protected(config(now),profile)!=protected(config(before),profile):
                raise RuntimeError('При откате изменились сторонние параметры. Профиль сохранён.')
            active=config(now)
            if previous_source(active) not in (None,prior_source,current_source):
                raise RuntimeError('Изменился источник Native. Профиль сохранён.')
            if get_native(active) not in (get_native(config(before)),get_native(prior)):
                raise RuntimeError('Изменился сервер Native. Профиль сохранён.')
            atomic(cfg,before,now)
        raise

def restore(cli,profile,record,before,selective=False):
    with use_existing_cache(profile,record,config(before)) as available:
        return restore_selection(cli,profile,record,before,selective,available)

def restore_selection(cli,profile,record,before,selective,available):
    f=profile/'config.toml'
    active=config(read(f))
    prior=config(before)
    safe=protected(active,profile)
    if not selective and safe!=protected(prior,profile):
        raise RuntimeError('Есть посторонние изменения профиля. Автоматическая замена исходным файлом отменена.')
    old=previous_source(prior)
    now=previous_source(active)
    if now and not now.is_relative_to(owner(profile)/'sources'):raise RuntimeError('Подмена источника, откат отменён')
    if old:
        if old!=now and now:call(cli,profile,'plugin','marketplace','remove',MARKET)
        if now!=old:call(cli,profile,'plugin','marketplace','add',old)
        if prior.get('plugins',{}).get(FULL,{}).get('enabled') and not available:
            call(cli,profile,'plugin','add',FULL,want_json=True)
    else:
        if FULL in active.get('plugins',{}):call(cli,profile,'plugin','remove',FULL,want_json=True)
        if now:call(cli,profile,'plugin','marketplace','remove',MARKET)
    post=read(f)
    if protected(config(post),profile)!=safe:raise RuntimeError('Параллельное изменение профиля при откате')
    if selective:before=reverse_adjust(post,prior,profile)
    remove=not selective and not record['existed'] and not before
    if remove:
        if read(f)!=post:raise RuntimeError('Обнаружено параллельное изменение')
        if f.is_file():f.unlink()
    else:atomic(f,before,post)
    if read(f)!=before or f.exists()==remove:raise RuntimeError('Не удалось вернуть конфигурацию')
    if old and prior.get('plugins',{}).get(FULL,{}).get('enabled'):verify(cli,profile,old)
    prior_marker=record.get('previousMarker')
    if prior_marker:atomic(owner(profile)/'current.json',encode(prior_marker))
    else:atomic(owner(profile)/'current.json',encode({'active':False}))
    return dict(restored=True,savedRuntimes=True,configuration=hash_bytes(before),selective=selective)
def preflight(profile):
    validate(ROOT,load(ROOT/'inventory.json'))
    for path in [profile/'config.toml',owner(profile)/'transactions',owner(profile)/'current.json',
                 owner(profile)/'sources',profile/'plugins/cache'/MARKET/NAME]:
        prepare.assert_no_redirect(profile,path)
def install(args,profile):
    preflight(profile)
    if (profile/'native-agent-profile.json').exists():
        raise ValueError('Этот профиль принадлежит отдельному MCP. Выберите профиль Codex.')
    config_file=profile/'config.toml'
    raw=read(config_file)
    cfg=config(raw)
    assert_known(cfg,profile)
    runtimes=prepare.prepare(profile,args)
    cli=Path(runtimes['resources'])/'codex.exe'
    with lock(profile):
        if raw!=read(config_file):raise RuntimeError('Профиль обновился во время подготовки. Повторите установку.')
        source=stage(profile)
        root=owner(profile)
        previous=previous_source(cfg)
        current=root/'current.json'
        old_marker=load(current) if current.is_file() else None
        if previous==source and old_marker and old_marker.get('active') and old_marker['sourceHash']==digest(source/'inventory.json'):
            return dict(**verify(cli,profile,source),alreadyInstalled=True)
        tx=root/'transactions'/str(time.time_ns())
        tx.mkdir(parents=True,exist_ok=False)
        atomic(tx/'before.toml',raw)
        entry=dict(before=hash_bytes(raw),existed=config_file.exists(),previousMarker=old_marker,
                   source=str(source),release=prepare.RELEASE,action='install',stage='preparing')
        write_event(tx,entry)
        selection_started=False
        try:
            with protect_other_releases(profile,previous,source),read_previous_release(profile,previous,source):
                selection_started=True
                installed=select(cli,profile,source,previous)
            rr=read(config_file)
            if protected(config(rr),profile)!=protected(cfg,profile):raise RuntimeError('Конфигурация изменилась во время установки')
            updated=adjust(rr,profile,installed)
            if rr!=updated:atomic(config_file,updated,rr)
            status=verify(cli,profile,source)
            if protected(config(read(config_file)),profile)!=protected(cfg,profile):raise RuntimeError('Изменились незатронутые параметры')
            entry.update(after=digest(config_file),stage='registered',status=status,
                         selected=selection_fingerprint(config(read(config_file)),profile))
            write_event(tx,entry)
            atomic(current,encode(dict(active=True,transaction=tx.name,**status)))
        except BaseException as ex:
            if not selection_started:
                entry.update(stage='refused',reason=type(ex).__name__)
                write_event(tx,entry)
                raise
            entry.update(stage='reverting',reason=type(ex).__name__)
            write_event(tx,entry)
            restore(cli,profile,entry,raw)
            entry.update(stage='reverted')
            write_event(tx,entry)
            raise
        return dict(**status,runtimes=runtimes['versions'],transaction=tx.name)
def rollback(profile):
    cli=prepare.resolve_tools()/'codex.exe'
    prepare.assert_no_redirect(profile,profile/'config.toml')
    prepare.assert_no_redirect(profile,owner(profile)/'current.json')
    with lock(profile):
        root=owner(profile)
        current=load(root/'current.json')
        if not current.get('active'):return dict(restored=True,alreadyRestored=True)
        if not re.fullmatch(r'\d+',current['transaction']):raise ValueError('Неверный номер транзакции')
        folder=root/'transactions'/current['transaction']
        for name in ['transaction.json','before.toml']:
            prepare.assert_no_redirect(profile,folder/name)
        entry=load(folder/'transaction.json')
        before=read(folder/'before.toml')
        active=read(profile/'config.toml')
        selective=entry['after']!=hash_bytes(active)
        if entry['before']!=hash_bytes(before) or (selective and entry.get('selected')!=selection_fingerprint(config(active),profile)):
            raise RuntimeError('Изменились параметры Native или резервная копия. Существующий профиль сохранён.')
        if selective:
            atomic(folder/('before-rollback-'+str(time.time_ns())+'.toml'),active,b'')
        result=restore(cli,profile,entry,before,selective)
        entry.update(stage='rolled-back')
        write_event(folder,entry)
        return result
def agent(args,profile):
    if not args.workspace:raise ValueError('Укажите --workspace')
    preflight(profile)
    for child in ['native-agent-profile.json','native-mcp.json']:
        prepare.assert_no_redirect(profile,profile/child)
    workspace=args.workspace.resolve(strict=True)
    if not workspace.is_dir() or workspace==Path(workspace.anchor) or profile.is_relative_to(workspace) or workspace.is_relative_to(profile):
        raise ValueError('Нужны отдельные каталоги данных и проекта. Корень диска не подходит.')
    marker=profile/'native-agent-profile.json'
    if profile.exists() and any(profile.iterdir()) and not marker.exists():raise ValueError('Укажите отдельный пустой профиль MCP.')
    profile.mkdir(parents=True,exist_ok=True)
    if not marker.exists():atomic(marker,b'{"policy":"workspace-read-v1"}\n',b'')
    if load(marker)!={'policy':'workspace-read-v1'}:raise ValueError('Неподдерживаемый тип профиля.')
    if not (profile/'config.toml').exists():atomic(profile/'config.toml',b'',b'')
    env=prepare.prepare(profile,args)
    runtime=load(profile/'packages/native/runtimes.json')
    with lock(profile):
        folder=stage(profile)
        out=profile/'native-mcp.json'
        target=encode(dict(mcpServers={'native_js':dict(command=runtime['node'],args=[str(folder/REL/'agent.mjs')],
                       cwd=str(workspace),env=dict(NATIVE_AGENT_HOME=str(profile),NATIVE_WORKSPACE=str(workspace)))}))
        if out.exists() and read(out)!=target:
            shadow=profile/('native-mcp.'+digest(out)[:14]+'.json')
            if not shadow.exists():atomic(shadow,read(out),b'')
        atomic(out,target)
        return dict(config=str(out),policy='workspace-read-v1',runtimes=env['versions'])
def doctor(args,profile):
    preflight(profile)
    if (profile/'native-agent-profile.json').exists():
        raise ValueError('Этот профиль принадлежит отдельному MCP. Выберите профиль Codex.')
    manifest=load(ROOT/'inventory.json')
    raw=read(profile/'config.toml')
    cfg=config(raw)
    assert_known(cfg,profile)
    resources=prepare.resolve_tools()
    folder=profile/'packages/native'
    prepare.assert_no_redirect(profile,folder)
    prepared=(folder/'runtimes.json').is_file()
    repair=None
    if prepared:versions,repair=prepare.existing_environment(folder)
    else:
        if folder.is_dir() and any(folder.iterdir()):raise ValueError('Есть файлы среды без манифеста runtimes.json')
        tools,bun=prepare.discover(args)
        versions=dict(node=prepare.run([tools['node'],'--version']),python=sys.version.split()[0],bun=tools['bunVersion'],
                      powershell=prepare.ps_query(tools['powershell'],'$PSVersionTable.PSVersion.ToString()'))
    flags=cfg.get('features',{})
    return dict(ready=True,prepared=prepared,files=len(manifest),engines=versions,
                **({'powerShellPathsRepair':repair} if repair else {}),
                client=resources.parents[1].name,existingNative=get_native(cfg) is not None,config=hash_bytes(raw),
                flags={n:flags.get(n,'default') for n in ('code_mode','code_mode_only')})
def storage_report(profile):
    """Read counters without loading any retained scripts, keys or output."""
    import sqlite3
    if not profile.is_dir():
        raise ValueError('Нет такого каталога профиля')
    folder=profile/'code-mode'/'native-tmp'
    prepare.assert_no_redirect(profile,folder)
    free=shutil.disk_usage(profile).free
    stores={}
    tables={'output':['outputs'],'code':['source_versions'],
            'job-status':['job_status','job_launches'],'view-wave':['latest_waves'],
            'archive':['archive_pages'],'history':['archive_pages'],'report-original':['archive_pages']}
    for key,names in tables.items():
        path=folder/('retained-'+key+'-v1.sqlite')
        row=stores[key]={'status':'absent'}
        try:
            prepare.assert_no_redirect(profile,path)
            if not path.exists():
                continue
            if not path.is_file() or path.stat().st_nlink!=1:
                row['status']='unavailable'
                continue
            if any((path.parent/(path.name+s)).exists() for s in ('-wal','-shm','-journal')):
                row['status']='sidecar-present'
                continue
            deadline=time.monotonic()+0.5
            with contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=0.05)) as db:
                db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
                db.execute('PRAGMA query_only=ON')
                db.execute('PRAGMA trusted_schema=OFF')
                db.execute('BEGIN')
                size,pages,reusable=[db.execute('PRAGMA '+name).fetchone()[0]
                                     for name in ('page_size','page_count','freelist_count')]
                counts={}
                for name in names:
                    if not db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?",(name,)).fetchone():
                        raise sqlite3.DatabaseError('unknown schema')
                    if name=='latest_waves':
                        counts[name]={'rows':db.execute('SELECT count(*) FROM '+name).fetchone()[0]}
                    else:
                        total,expiry,expired=db.execute('SELECT count(*),min(expires),count(*) FILTER (WHERE expires <= ?) FROM '+name,
                                                       (int(time.time()*1000),)).fetchone()
                        counts[name]={'rows':total,'earliestExpiryMs':expiry,'expired':expired}
                row.update(status='ok',fileBytes=path.stat().st_size,pageBytes=size,pages=pages,
                           reusablePages=reusable,reusableBytes=reusable*size,usedPages=pages-reusable,counts=counts)
        except (sqlite3.Error,OSError,ValueError) as exc:
            row.update(status='unavailable',reason=getattr(exc,'sqlite_errorname',type(exc).__name__))
    return dict(readOnly=True,volumeFreeBytes=free,stores=stores,
                reusableBytes=sum(x.get('reusableBytes',0) for x in stores.values()))

def rules_advice(profile, node=None, *, preview=False):
    """Offer the packaged instructions without modifying or returning user files."""
    script=PLUGIN/'native-releases'/prepare.RELEASE/'native-agent-rules.mjs'
    template=PLUGIN/'skills/native-execution/references/agents-fragment.md'
    messages={
        'add':'Добавьте правила Native в AGENTS.md, чтобы агент находил готовые инструменты и выбирал среду под задачу.',
        'update':'Обновите прежние правила Native в AGENTS.md для повторных запусков через Edit и проверки результатов Code Mode.',
        'current':'Глобальный блок Native в AGENTS.md совпадает с рекомендацией.',
        'override':'Проверьте AGENTS.override.md перед обновлением правил.',
        'review':'Перед изменением AGENTS.md сверьте свои инструкции с рекомендацией.',
        'unavailable':'Автоматическая сверка недоступна. Правила можно проверить в настройках Native.',
        'external':'Для отдельного клиента используйте его собственные инструкции.',
    }
    state='unavailable'
    revision=None
    try:
        # Never select an executable from a profile supplied for inspection.
        executable=prepare.select('Node.js',node or prepare.which_file('node.exe'))
        info=json.loads(prepare.run([executable,script,'--inspect-native-rules',profile],timeout=4))
        if info.get('state') in messages:
            state=info['state']
            revision=info.get('revision')
    except (AttributeError,TypeError,RuntimeError,ValueError,OSError,subprocess.SubprocessError):
        pass
    result=dict(state=state,revision=revision,changed=False,message=messages[state])
    if state not in ('current','external'):
        result['preview']='$native-settings Покажи изменения для AGENTS.md'
    if preview:
        result['recommendation']=template.read_text('utf-8-sig').strip()
    return result

def main():
    parser=argparse.ArgumentParser(description='Native · установка в Codex, отдельный MCP, проверка и возврат')
    parser.add_argument('action',nargs='?',choices=['install','verify','rollback','agent','doctor','storage','repair-cache','rules'],default='install')
    parser.add_argument('--version',help='Версия установленного кэша для repair-cache')
    parser.add_argument('--profile',type=Path)
    parser.add_argument('--workspace',type=Path)
    prepare.add_arguments(parser)
    args=parser.parse_args()
    if args.action=='agent' and not args.profile:parser.error('Для отдельного клиента нужен --profile')
    profile=(args.profile or Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')).resolve()
    if profile==Path(profile.anchor):raise ValueError('Укажите каталог профиля')
    if args.version and args.action!='repair-cache':parser.error('--version применяется только с repair-cache')
    if args.action=='rules':
        validate(ROOT,load(ROOT/'inventory.json'))
        result=rules_advice(profile,args.node,preview=True)
    elif args.action=='repair-cache':result=repair_cache(profile,args.version)
    elif args.action=='doctor':result=doctor(args,profile)
    elif args.action=='storage':result=storage_report(profile)
    elif args.action=='agent':result=agent(args,profile)
    elif args.action=='install':
        result=install(args,profile)
        result['agent_rules']=rules_advice(profile,args.node)
    elif args.action=='rollback':result=rollback(profile)
    else:result=verify_requested(profile)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as err:
        print('Native: '+str(err),file=sys.stderr)
        raise SystemExit(1)

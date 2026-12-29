"""Specialized engines. The parent already runs inside the Codex job and sandbox.
No shell, package downloads, inherited IDE sessions or elevation are used here.
"""
import atexit,base64,os,json,shutil,subprocess,sys,tempfile,time,threading,traceback
from pathlib import Path
from .store import integer,path_of,digest,jsonbytes
from .objects import versions
HERE=Path(__file__).resolve().parent
FLAGS=getattr(subprocess,'CREATE_NO_WINDOW',0)
def folder(key,default):return Path(os.environ.get(key)or default)
PF=folder('PROGRAMFILES','C:/Program Files')
PF86=folder('PROGRAMFILES(X86)','C:/Program Files (x86)')
def latest(root,pattern):
    def key(p):
        import re
        return tuple(int(n)for n in re.findall(r'\d+',p.as_posix()))
    try:return sorted(root.glob(pattern),key=key,reverse=True)
    except OSError:return []
def available(*options):
    for opt in options:
        if not opt:continue
        p=Path(opt)
        if p.is_absolute() and p.is_file() and p.suffix.lower()in ('.exe','.com','') and p.resolve().parent!=Path.cwd():
            return str(p.absolute())
    return None
def program(n):
    # Ignore launchers in CWD and command wrappers such as npm's Rscript.cmd.
    return available(shutil.which(n+'.exe' if os.name=='nt' else n))
def ms(pattern):
    return available(*(p for base in (PF,PF86)for p in latest(base/'Microsoft Visual Studio','*/*/'+pattern)))
def modules(ctx):
    if ctx.get('toolsRoot'):return Path(ctx['toolsRoot'])/'analytics'/'1.0.21'/'node_modules'
    return None
def binary(lang,ctx):
    if lang in ('julia','octave')and ctx.get('toolsRoot'):
        root=Path(ctx['toolsRoot'])/'toolchains'/'portable'
        fixed={'julia':'julia-1.10.10/bin/julia.exe','octave':'octave-11.3.0/mingw64/bin/octave-cli.exe'}
        pinned=available(root/fixed[lang])
        if pinned:return pinned
    if lang=='csharp':return ms('MSBuild/Current/Bin/Roslyn/csi.exe')or program('csi')
    if lang in ('c','cpp'):
        return ms('VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe')or program('clang++'if lang=='cpp'else'clang')or program('g++'if lang=='cpp'else'gcc')
    if lang=='matlab':return available(*latest(PF/'MATLAB','R*/bin/matlab.exe'),program('matlab'))
    if lang=='octave':return available(program('octave-cli'),*latest(PF/'GNU Octave','*/mingw64/bin/octave-cli.exe'),*latest(PF,'GNU Octave*/mingw64/bin/octave-cli.exe'))
    if lang=='r':return available(*latest(PF/'R','R-*/bin/x64/Rscript.exe'),*latest(PF/'R','R-*/bin/Rscript.exe'),program('Rscript'))
    if lang=='julia':return available(*latest(Path.home()/'AppData/Local/Programs','Julia*/bin/julia.exe'),*latest(Path.home()/'.julia/juliaup','julia-*/bin/julia.exe'),program('julia'))
    if lang=='rust':return program('rustc')
    if lang in ('lua','wasm'):
        pkg=modules(ctx)
        if lang=='lua' and (exe:=program('lua')):return exe
        if pkg and (pkg/('fengari' if lang=='lua'else 'wabt')/'package.json').is_file():
            return program('node')
        return None
    return program(lang)
def adapter(label,exe):
    if not exe:return None
    if label=='sql':return 'DuckDB'
    if Path(exe).stem.lower()=='node':
        if label=='lua':return 'Fengari'
        if label=='wasm':return 'WABT + WebAssembly'
    return None

def local_python_names():
    """Bounded check of the current directory, without importing any project code."""
    import _imp
    names=getattr(sys,'stdlib_module_names',None)
    if not names:return {'status':'unavailable'}
    try:
        cwd=Path.cwd()
        if cwd==cwd.parent:return {'status':'skipped_root'}
        conflicts=[]
        status='checked'
        with os.scandir(cwd) as entries:
            for i,entry in enumerate(entries):
                if i>=256 or len(conflicts)>=12:
                    status='partial'
                    break
                stem,dot,suffix=entry.name.rpartition('.')
                if not dot or suffix!='py' or stem not in names:continue
                if stem in sys.builtin_module_names or _imp.is_frozen(stem):continue
                if entry.is_file(follow_symlinks=False):conflicts.append(entry.name)
        return dict(status=status,possible_shadowing=sorted(conflicts))
    except OSError:
        return {'status':'unavailable'}

def doctor(ctx,labels=None):
    entries={}
    extended=('sql','csharp','c','cpp','rust','julia','r','matlab','octave','lua','wasm')
    primary=ctx.get('primary',{})
    for label in labels or extended:
        if label not in extended and label not in primary:raise ValueError('Неизвестная среда doctor.')
        exe=primary[label] if label in primary else sys.executable if label=='sql'else binary(label,ctx)
        entries[label]={'path':exe,'state':'found'if exe else 'unavailable'}
        name=adapter(label,exe)
        if name:entries[label]['adapter']=name
    if 'python' in entries:entries['python']['local_files']=local_python_names()
    packages=['pyarrow','duckdb','openpyxl','python-docx','PyMuPDF','rapidocr','onnxruntime','beautifulsoup4']
    libs=versions(packages if not labels or 'python' in labels else packages[:2] if 'sql' in labels else [])
    if 'sql'in entries and (libs['duckdb']is None or libs['pyarrow']is None):entries['sql']['state']='missing_dependencies'
    return {'languages':entries,'libraries':libs,'node_packages':str(modules(ctx)) if modules(ctx)else None,
        'state':'discovery','runs_code':False}
def msvc_env(exe):
    root=Path(exe).parents[3]
    kits=PF86/'Windows Kits/10'
    sdks=[p for p in latest(kits/'Lib','10.*')if (kits/'Include'/p.name/'um').is_dir() and (p/'ucrt/x64').is_dir()]
    if not sdks:raise RuntimeError('Для MSVC нужен Windows SDK.')
    version=sdks[0].name
    env=os.environ.copy()
    env.update(INCLUDE=os.pathsep.join(str(p)for p in [root/'include',*[kits/'Include'/version/k for k in ('ucrt','um','shared','winrt')]]),
      LIB=os.pathsep.join(str(p)for p in [root/'lib/x64',sdks[0]/'um/x64',sdks[0]/'ucrt/x64']),
      PATH=os.pathsep.join([str(Path(exe).parent),str(kits/'bin'/version/'x64'),env.get('PATH','')]))
    return env
def decode(x):
    try:return x.decode('utf-8')
    except UnicodeDecodeError:
        try:return x.decode('oem')
        except (LookupError,UnicodeError):return x.decode('utf8','backslashreplace')
def invoke(cmd,*,cwd=None,env=None,src=None,timeout=45):
    p=subprocess.run([str(v)for v in cmd],cwd=cwd,env=env,creationflags=FLAGS,shell=False,
        input=src,stdin=None if src is not None else subprocess.DEVNULL,capture_output=True,timeout=timeout)
    return {'exit_code':p.returncode,'stdout':decode(p.stdout),'stderr':decode(p.stderr),'executable':str(cmd[0])}
class CsSession:
    def __init__(self,csi,cwd):
        self.lock=threading.Lock()
        self.errors=tempfile.TemporaryFile()
        self.path=csi
        self.p=subprocess.Popen([csi,str(HERE/'roslyn.csx')],cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors,creationflags=FLAGS,shell=False)
    def close(self):
        p=self.p
        if not p.stdin.closed:p.stdin.close()
        try:p.wait(timeout=1)
        except subprocess.TimeoutExpired:p.terminate();p.wait(timeout=2)
        p.stdout.close();self.errors.close()
    def run(self,code,values,timeout):
        with self.lock:
            packet=base64.b64encode(code.encode('utf8'))+b'\t'+base64.b64encode(jsonbytes(values))+b'\n'
            p=self.p
            watchdog=threading.Timer(timeout,lambda:p.kill() if p.poll()is None else None)
            watchdog.daemon=True;watchdog.start()
            try:
                p.stdin.write(packet);p.stdin.flush()
                response=p.stdout.readline()
                parts=response.rstrip(b'\r\n').split(b'\t')
                if len(parts)!=3 or parts[0]not in (b'0',b'1'):
                    if p.poll()is None:p.kill()
                    p.wait(timeout=4)
                    self.errors.seek(0)
                    why=decode(self.errors.read())or decode(response)
                    raise RuntimeError('Потеряно ядро C#. Повтор отключён, проверьте эффект. '+why[-900:])
                code,out,err=parts
                return dict(exit_code=int(code),stdout=base64.b64decode(out,validate=True).decode('utf8'),
                            stderr=base64.b64decode(err,validate=True).decode('utf8'),executable=self.path,pid=p.pid)
            finally:watchdog.cancel()
_CSHARP=None
def close_cs():
    global _CSHARP
    if _CSHARP:
        cur,_CSHARP=_CSHARP,None
        cur.close()
atexit.register(close_cs)
def matlab_batch(file,source,temp,env,runtime):
    """Choose one entry point before execution. Never retry a script on failure."""
    import re,secrets
    def quoted(p):
        s=str(p)
        if any(ord(c)<32 or c in '\u2028\u2029' for c in s):
            raise ValueError('В пути MATLAB есть недопустимый управляющий символ.')
        return "'"+s.replace("'","''")+"'"
    if source is None:return 'run('+quoted(file)+')'
    env['NATIVE_SOURCE_PATH']=str(file)
    # Stock run resolves the stem as a MATLAB identifier. Do not accidentally
    # execute a same-name P-file instead of the explicitly verified source.
    keywords={'break','case','catch','classdef','continue','else','elseif','end','for',
              'function','global','if','otherwise','parfor','persistent','return',
              'spmd','switch','try','while'}
    if re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,2047}',file.stem) and file.stem not in keywords:
        if file.with_suffix('.p').exists():
            raise ValueError('Рядом находится одноимённый P-файл. MATLAB может выполнить его вместо указанного .m. Запуск отменён.')
        return 'run('+quoted(file)+')'
    # Keep the bytes, line numbers, sibling lookup and the source directory.
    # Use only this batch process' private path. Never write to the user's project.
    name='native_script_'+secrets.token_hex(12)
    alias=temp/(name+'.m')
    with alias.open('xb') as fp:fp.write(source)
    runtime['sourceAlias']=True
    return ("addpath("+quoted(temp)+",'-begin');cd("+quoted(file.parent)+");"
            "assert(strcmpi(which('"+name+"'),"+quoted(alias)+"));"+name+";")

def language_op(op,p,db,ctx):
    global _CSHARP
    if op=='doctor':return doctor(ctx,p.get('languages'))
    lang,code=ctx['language'],ctx['code']
    if lang not in ('csharp','c','cpp','rust','r','matlab','octave','julia','lua','wasm'):raise ValueError('Неизвестный язык.')
    script=ctx.get('script')
    original=Path(script['file']) if script else None
    executable=p.get('executable')
    if executable:
        target=path_of(executable)
        if not Path(executable).is_absolute() or target.suffix.lower()!='.exe':raise ValueError('Укажите абсолютный путь к установленному интерпретатору.')
        exe=str(target)
    else:exe=binary(lang,ctx)
    if not exe:raise RuntimeError('Не найдена среда '+lang+'. Установите её или передайте inputs.executable. Код не запускался.')
    ctx['runtime']={'language':lang,'executable':exe}
    name=adapter(lang,exe)
    if name:ctx['runtime']['adapter']=name
    timeout=integer(p.get('seconds',60),1,3600)
    values=p.get('values',{})
    if not isinstance(values,dict):raise ValueError('В values нужен словарь.')
    args=p.get('args',[])
    if lang=='wasm':
        import math
        # WAT arguments go to the typed JS runtime, never to a command line.
        # Keep i64 exact (a decimal string with n), never coerce null or bool.
        def numeric(a):
            if type(a)is str:return bool(a.strip())and '\x00' not in a
            if type(a)not in (int,float)or not math.isfinite(a):return False
            return abs(a)<=9007199254740991 or type(a)is float and not a.is_integer()
        if not isinstance(args,list)or not all(map(numeric,args)):raise ValueError('Для WAT передайте конечные числа, для i64 — десятичную строку с суффиксом n.')
    elif not isinstance(args,list)or any(not isinstance(a,str)or '\x00'in a for a in args):raise ValueError('Передайте строковые аргументы.')
    if original is not None:
        import hashlib
        if not original.is_absolute() or not original.is_file():
            raise ValueError('Файл исходника больше недоступен. Запуск отменён.')
        with original.open('rb') as reader:
            source=reader.read(1024*1024+1)
        if len(source)>1024*1024 or hashlib.sha256(source).hexdigest()!=script['sha256'] or source.decode('utf-8-sig')!=code:
            raise ValueError('Исходник изменился после чтения. Запуск отменён.')
    if lang=='csharp':
        if args:raise ValueError('В C# используйте NativeValues и inputs.values.')
        if ctx.get('once'):
            isolated=CsSession(exe,os.getcwd())
            try:return isolated.run(code,values,timeout)
            finally:isolated.close()
        lost=_CSHARP and _CSHARP.p.poll()is not None
        if _CSHARP and (_CSHARP.path!=exe or lost or p.get('fresh')):close_cs()
        if _CSHARP is None:_CSHARP=CsSession(exe,os.getcwd())
        result=_CSHARP.run(code,values,timeout)
        if lost:result['stderr']='Ядро C# было перезапущено. Переменные предыдущего процесса недоступны.\n'+result['stderr']
        return result
    with tempfile.TemporaryDirectory(prefix='native-'+lang+'-')as temp:
        d=Path(temp)
        ext={'cpp':'cpp','c':'c','rust':'rs','julia':'jl','r':'R','matlab':'m','octave':'m','lua':'lua','wasm':'wat'}[lang]
        f=original or d/('native_task.'+ext)
        if original is None:f.write_text(code,'utf8',newline='\n')
        env=os.environ.copy()
        if values:env['NATIVE_INPUT_JSON']=jsonbytes(values).decode()
        if lang in ('c','cpp','rust'):
            output=d/'task.exe'
            if lang=='rust':
                compiler=[exe,'--edition','2021','--crate-name','native_task',f,'-o',output]
                cl=binary('cpp',ctx)
                if cl and Path(cl).name.lower()=='cl.exe':env={**env,**msvc_env(cl)}
            elif Path(exe).name.lower()=='cl.exe':
                env={**env,**msvc_env(exe)}
                compiler=[exe,'/nologo','/utf-8','/std:c++17'if lang=='cpp'else '/std:c17','/EHsc'if lang=='cpp'else '/TC',f,'/Fe:'+str(output)]
            else:compiler=[exe,'-std=c++17'if lang=='cpp'else '-std=c17',f,'-o',output]
            build=invoke(compiler,cwd=d,env=env,timeout=timeout)
            if build['exit_code']:return build
            if not output.exists():raise RuntimeError('Компилятор не создал файл.')
            result=invoke([output,*args],env=env,timeout=timeout)
            warnings=build['stderr']+'\n'.join(l for l in build['stdout'].splitlines()if l.strip()!=f.name)
            if warnings:result['stderr']=warnings+'\n'+result['stderr']
            return result
        if lang in ('lua','wasm')and Path(exe).stem.lower()=='node':
            pkg=modules(ctx)
            if not pkg:raise RuntimeError('Нет модулей Native для Lua или WebAssembly.')
            return invoke([exe,HERE/'runtime.mjs',lang,pkg,f],src=jsonbytes({'values':values,'args':args,'export':p.get('export_name','main')}),timeout=timeout)
        if lang=='matlab':
            if args:raise ValueError('В MATLAB передайте inputs.values.')
            # A restricted chat cannot write into the user's roaming profile.
            # Isolate this batch process in its own already authorised scratch space.
            if ctx.get('temporaryPreferences'):
                prefs=d/'preferences'
                prefs.mkdir()
                env['MATLAB_PREFDIR']=str(prefs)
                ctx['runtime']['temporaryPreferences']=True
            batch=matlab_batch(f,source if original is not None else None,d,env,ctx['runtime'])
            cmd=[exe,'-wait','-nosplash','-nodesktop','-batch',batch]
        elif lang=='octave':cmd=[exe,'--quiet','--no-gui','--no-init-file',f,*args]
        elif lang=='r':cmd=[exe,'--vanilla',f,*args]
        elif lang=='julia':cmd=[exe,'--startup-file=no','--history-file=no',f,*args]
        elif lang=='lua':cmd=[exe,f,*args]
        else:raise ValueError('Для WAT нужен Node.js с модулем wabt.')
        return invoke(cmd,env=env,timeout=timeout)

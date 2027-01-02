"""Portable services. Invoked inside the same Python worker and permission profile as an ordinary cell."""
import atexit,base64,contextlib,hashlib,importlib.metadata,json,os,sys,tempfile,time,uuid,traceback
from pathlib import Path
from .store import Vault,clean,text,jsonbytes,integer,digest,name
from .objects import object_op,table_op
VERSION='1.0.63'
_INSTALL_GROUPS={
    'tables':frozenset(('duckdb','numpy','pyarrow','openpyxl','et_xmlfile')),
    'readers':frozenset(('PIL','pymupdf','pypdf','docx','bs4','lxml','pymupdf4llm','onnxruntime')),
    'documents':frozenset(('native_documents','rapidocr'))
}
def _run_checked(op,p,ctx,db):
    try:
        return dispatch(op,p,ctx,db)
    except ModuleNotFoundError as e:
        # Keep the original exception, status and traceback. Never install on behalf of a query.
        if op=='language':raise
        top=(e.name or '').partition('.')[0]
        part=next((k for k,v in _INSTALL_GROUPS.items() if top in v),None)
        if top in ('numpy','openpyxl','et_xmlfile') and (op.startswith(('document.','index.')) or op=='view' and p.get('kind') in ('source','gallery','pdf')):
            part='readers'
        if part:
            e.add_note(f'В выбранной среде Native отсутствует модуль {top}. Через $native-install проверьте набор {part} и установите недостающие зависимости. Код не перезапускался.')
        raise
_KERNEL=uuid.uuid4().hex
_WATCH={}
_SCRATCH=None
_SEEN={}
def scratch():
    global _SCRATCH
    if _SCRATCH is None:_SCRATCH=tempfile.TemporaryDirectory(prefix='native-session-',ignore_cleanup_errors=True)
    return _SCRATCH.name
def context(packet,p):
    ctx=dict(packet,kernel=_KERNEL)
    ctx['call']=uuid.uuid4().hex
    if 'storage' in p:
        root=Path(p['storage'])
        if not root.is_absolute()or root==root.parent:raise ValueError('Укажите абсолютный каталог для локальной базы.')
        ctx['root']=str(root/'.native-data')
    return ctx
def _scope(p):
    data=p.get('space',{})
    if type(data) is not dict:raise ValueError('Ожидается объект space.')
    return data
@contextlib.contextmanager
def vault(ctx,p):
    level=_scope(p).get('scope','chat')
    with contextlib.ExitStack()as stack:
        if level in ('session','call'):
            ctx['scratch']=scratch() if level=='session' else ''
            ctx['temp']=stack.enter_context(tempfile.TemporaryDirectory(prefix='native-call-',ignore_cleanup_errors=True))if level=='call'else ''
        # Refuse before dispatch. Never change scope or start a second empty store silently.
        try:db=stack.enter_context(Vault(ctx,_scope(p)))
        except PermissionError as exc:
            if level not in ('session','call') and 'storage' not in p:
                raise PermissionError('Нет доступа к хранилищу. Укажите в inputs.storage абсолютный путь к разрешённой папке для всей серии.') from exc
            raise
        yield db
def needs_db(op,p):
    if op in ('table.diff','table.check','query','calc.total','engineering.check'):
        return bool(p.get('save')or p.get('space')or p.get('storage')or p.get('persist')or
          any(isinstance(s,dict)and 'ref'in s for s in [p.get('source'),p.get('before'),p.get('after'),p.get('evidence'),p.get('requirements'),*(p.get('tables')or{}).values()]))
    if op=='view':
        # A revision caption may contain a field named ref. It is not a request to
        # open a vault unless the whole value is a reference or it selects a table.
        d=p.get('data')
        lookup=isinstance(d,dict) and 'ref' in d and (p.get('kind') in ('table','sql') or len(d)==1 and p.get('kind') not in ('pdf','gallery','mesh'))
        return bool(p.get('save') or p.get('persist') or lookup)
    if op in ('document.read','document.diff','document.verify','language','doctor'):
        return bool(p.get('save')or p.get('persist')or p.get('storage')or p.get('space')or
              any(isinstance(p.get(k),dict) and 'ref'in p[k]for k in ('before','after','data')))
    return True
def dispatch(op,p,ctx,db):
    if op.startswith(('object.','snapshot.')):return object_op(op,p,db,ctx)
    if op=='query'or op.startswith(('calc.','table.')):return table_op(op,p,db,ctx)
    if op.startswith(('document.','index.','engineering.')):
        from .documents import document_op
        return document_op(op,p,db,ctx)
    if op.startswith(('recipe.','checkpoint.','workflow.')):
        from .recipes import recipe_op
        return recipe_op(op,p,db,ctx)
    if op in ('doctor','language'):
        from .languages import language_op
        return language_op(op,p,db,ctx)
    if op=='view':
        from .views import view
        return view(p,db,ctx)
    raise ValueError('Неизвестная операция '+str(op))
def select_result(data,fields):
    if not fields:return data
    if type(fields)is not list or type(data)is not dict:raise ValueError('Для fields требуется список ключей результата.')
    protected={'warnings','issues','key_audit','errors','error','status','complete','missing','ok','next','total','object','ref','count','unsupported','environment_changes','unrestored','limited'}
    if 'key_audit' in data and data.get('ok') is False and data.get('issues'):
        fields=[k for k in fields if k not in ('added','changed','removed','unchanged')]
    selected={k:data[k]for k in fields}
    return {**selected,**{k:v for k,v in data.items()if k in protected}}
def bounded(data,p,ctx,db):
    """Budget changes the model envelope only. Avoid a lossy result when no writable vault is available."""
    size=integer(p.get('budget',12000),256,262144,'Бюджет байтов')
    raw=jsonbytes(clean(data));fields=p.get('fields')
    if not fields and len(raw)<=size:return raw.decode()
    target=select_result(clean(data),fields)
    if db is None:
        try:
            with vault(ctx,p)as writer:return bounded(data,p,ctx,writer)
        except (PermissionError,OSError) as exc:
            if fields or p.get('persist')or 'budget'in p:raise
            # The outer Native archiver can provide a stream even if the workspace is read-only.
            return raw.decode()
    item=db.put('output-'+uuid.uuid4().hex,raw,'json',info={'operation':ctx['op']})
    result={'original':item['ref'],'bytes':len(raw),'filtered':True}
    output={**result,'result':target}
    if len(jsonbytes(output))<=size:return text(output)
    errors={k:target[k] for k in ('errors','error','warnings','issues','key_audit','missing','ok','complete','object','next','count','total','version','ref','unsupported','unrestored') if isinstance(target,dict) and k in target}
    output={**result,**errors}
    if len(jsonbytes(output))>size:
        output={'original':item['ref'],'filtered':True,'bytes':len(raw),'review_required':True,
         'issue_count':sum(len(errors[k]) for k in ('issues','warnings','errors','missing','unsupported','unrestored') if isinstance(errors.get(k),list)),
         'ok':errors.get('ok'),'complete':errors.get('complete')}
    if isinstance(target,dict):
        for key in fields or ['columns','totals','rows','matches','changed','added','removed','unchanged','changes','items','sources','records','affected','updated','engineering','text','message','problems','saved']:
            if key not in target or key in output:continue
            v=target[key]
            if len(jsonbytes({**output,key:v}))<=size:output[key]=v
            elif isinstance(v,(str,list)):
                lo,hi=0,len(v)+1
                while lo+1<hi:
                    n=(lo+hi)//2
                    if len(jsonbytes({**output,key:v[:n]}))<=size:lo=n
                    else:hi=n
                if lo:output[key]=v[:lo]
    if len(jsonbytes(output))>size:
        output={'original':item['ref'],'review_required':True,'bytes':len(raw)}
    return text(output)
def execute(packet,params=None):
    """Return the Python value without applying the optional model envelope."""
    p=dict(params or {});ctx=context(packet,p);op=ctx['op']
    cm=vault(ctx,p) if needs_db(op,p)else contextlib.nullcontext()
    with cm as db:return dispatch(op,p,ctx,db)
def _watch_tick(namespace,final=False):
    notes=[]
    for key,(ctx,p,last) in list(_WATCH.items()):
        try:
            vals={k:namespace[k] for k in p['keys'] if k in namespace}
            missing=[k for k in p['keys']if k not in namespace]
            if missing:
                if not final:notes.append('Переменных нет в ядре · '+', '.join(missing))
                continue
            from .objects import pack
            fp=digest(jsonbytes(pack(vals)))
            if fp==last:continue
            with vault(ctx,p)as db:
                result=object_op('snapshot.save',{**p,'values':vals},db,ctx)
            p['if_version']=result['object']['ref']['version']
            _WATCH[key]=(ctx,p,fp)
        except Exception as error:
            notes.append('Снимок '+p['name']+' не обновлён · '+str(error))
    return notes
def _snapshot_watch(ctx,p,namespace):
    from .store import _space
    label=name(p['name'])
    if _scope(p).get('scope','chat') in ('session','call'):raise ValueError('Для восстановления после закрытия нужна долговременная область.')
    # Match the exact physical store, policy and space used by Vault. A label
    # is only unique inside that scope. Do not open a database on unwatch.
    identity=(os.path.normcase(str(Path(ctx['root']).resolve())),_space(ctx,_scope(p)),label)
    if ctx['op']=='snapshot.unwatch':
        old=_WATCH.pop(identity,None)
        return {'stopped':bool(old)}
    if identity not in _WATCH and len(_WATCH)>=8:raise ValueError('Сначала снимите одно из восьми наблюдений.')
    keys=p.get('keys')
    if not isinstance(keys,list)or not keys or any(not isinstance(k,str)or not k.isidentifier()or k.startswith('_')or k in ('native_values','native_send')for k in keys):
        raise ValueError('Укажите имена сохраняемых переменных Python в keys.')
    old=_WATCH.get(identity)
    _WATCH[identity]=(dict(ctx,code=''),dict(p),None)
    issues=_watch_tick(namespace)
    if _WATCH[identity][2] is None:
        _WATCH.pop(identity)
        if old:_WATCH[identity]=old
        raise ValueError(' '.join(issues))
    return {'watching':label,'keys':keys,'version':_WATCH[identity][1]['if_version'],'warnings':issues}
def run(namespace):
    started=time.perf_counter_ns()
    params=namespace['native_values'].copy()
    packet=params.pop('nativeLabControl')
    ctx=context(packet,params)
    op=ctx['op']
    cm=vault(ctx,params) if needs_db(op,params) and op not in ('snapshot.watch','snapshot.unwatch') else contextlib.nullcontext()
    with cm as db:
        if op in ('snapshot.watch','snapshot.unwatch'):
            data=_snapshot_watch(ctx,params,namespace)
        else:data=_run_checked(op,params,ctx,db)
        if op=='snapshot.load' and params.get('into_session'):
            incoming=data['values']
            if any(not k.isidentifier()or k.startswith('_')or k in ('native_values','native_send')for k in incoming):
                raise ValueError('Некорректные имена для восстановления.')
            conflicts=sorted(set(incoming)&set(namespace))
            if conflicts and not params.get('replace'):raise ValueError('В сеансе уже есть '+', '.join(conflicts))
            namespace.update(incoming)
            data={k:v for k,v in data.items()if k!='values'}
        if packet.get('save'):
            chosen=params.get('export')
            namespace['native_send'](data[chosen] if chosen else data)
        if op=='language':
            if 'runtime'in ctx:namespace['_native_present_121']={'op':op,'runtime':ctx['runtime']}
            if data.get('stdout'):print(data['stdout'],end='')
            if data.get('stderr'):print(data['stderr'],end='',file=sys.stderr)
            if data.get('exit_code'):raise SystemExit(data['exit_code'])
        else:
            from .views import report,build
            computed=time.perf_counter_ns()
            payload=report(data)if op=='view'and not params.get('include_data')else data
            wire=bounded(payload,params,ctx,db)
            serialized=time.perf_counter_ns()
            receipt=json.loads(wire)
            try:
                visual=build(op,data,ctx,params,receipt)
                if visual and len(jsonbytes(visual))>87040:visual=None
                namespace['_native_present_121']={'op':op,'view':visual,
                    'compute_ms':round((computed-started)/1e6,3),'serialize_ms':round((serialized-computed)/1e6,3),
                    'prepare_view_ms':round((time.perf_counter_ns()-serialized)/1e6,3),'model_bytes':len(wire.encode('utf8'))}
            except (KeyError,ValueError,TypeError,OverflowError)as e:
                if op=='view':raise
                namespace['_native_present_121']={'op':op,'notice':str(e)[:180]}
            if op=='query' and ctx.get('language')=='sql':
                namespace['_native_present_121']['runtime']={'language':'sql','executable':sys.executable,'adapter':'DuckDB'}
            # A completed interpreter can still report failed checks. Preserve
            # the verdict before fields/budget selection without copying rows.
            if op in ('table.check','table.diff','document.diff','engineering.check',
                      'recipe.test','recipe.run','recipe.resume') and isinstance(data,dict):
                verdict={k:data[k] for k in ('ok','complete') if type(data.get(k)) is bool}
                if receipt.get('review_required') is True:
                    verdict['review_required']=True
                if verdict:
                    namespace['_native_present_121']['validation']=verdict
            print(wire)

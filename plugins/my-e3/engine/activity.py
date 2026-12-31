"""Lightweight change cursor and bounded, non-persistent MCP timing."""
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from threading import Lock
from time import perf_counter, time
from .common import ensure
from . import PLUGIN_VERSION

_clock=perf_counter()
_origin=time()
_recent=deque(maxlen=4096)
_lock=Lock()
_seq=0


@contextmanager
def track(tool,protocol_error,args=None):
    global _seq
    start=perf_counter()
    category='ok'
    field=reason=None
    project=args.get('name') if type(args)is dict and type(args.get('name'))is str else None
    try:
        yield
    except Exception as e:
        category='protocol' if isinstance(e,protocol_error) else 'request' if isinstance(e,ValueError) else 'runtime'
        field=getattr(e,'path',None)
        if category=='protocol':
            reason=getattr(e,'reason','invalid_request')
        else:reason=type(e).__name__
        raise
    finally:
        end=perf_counter()
        if tool!='my_e3_activity':
            with _lock:
                _seq+=1
                _recent.append(dict(sequence=_seq,tool=tool,category=category,field=field,
                                    reason=reason,_scope=hash(project) if project else None,
                                    start=round(start-_clock,6),end=round(end-_clock,6)))


def spans(rows):
    """Report union, elapsed span and sum separately. Delays between calls are not agent work."""
    intervals=sorted((r['start'],r['end']) for r in rows)
    first=intervals[0][0] if intervals else 0
    right=first
    busy=total=0.
    for a,b in intervals:
        ensure(a<=b,'Конец операции предшествует началу')
        busy+=max(0.,b-max(right,a))
        total+=b-a
        right=max(right,b)
    return dict(observed_s=round(right-first,6),union_s=round(busy,6),sum_s=round(total,6),
                overlap_s=round(total-busy,6),between_s=round(right-first-busy,6))


def overview(scope='all',offset=0,limit=20):
    with _lock:
        rows=list(_recent)
        count=_seq
    by=defaultdict(list)
    for r in rows:by[r['tool']].append(r)
    items=[{k:v for k,v in x.items()if k!='_scope'} for x in reversed(rows) if scope=='all' or x['category']!='ok']
    return dict(version=PLUGIN_VERSION,scope='server_process',window=len(rows),discarded=count-len(rows),
                includes_background_workers=False,summary=spans(rows),outcomes=dict(Counter(x['category'] for x in rows)),
                by_tool={k:dict(calls=len(v),**spans(v)) for k,v in sorted(by.items())},
                total=len(items),items=items[offset:offset+min(200,limit)])


def running_cost(name):
    """Align the monotonic request clock to the interval of local worker jobs."""
    with _lock:
        rows=[dict(start=_origin+r['start'],end=_origin+r['end'],tool=r['tool'],category=r['category'])
              for r in _recent if r['_scope']==hash(name)]
    return rows


def cursor(name,since_build=None,known_fingerprint=None):
    """No authorization token, build results or approval can be obtained from this fast probe."""
    from . import storage as st
    from .common import loads
    with st.opened(name) as db:
        head=db.execute('SELECT id,fingerprint FROM revision ORDER BY id DESC LIMIT 1').fetchone()
        ensure(head is not None,'Нет редакции')
        version=st.version(db)
        ensure(version==st.FORMAT,'Для курсора нужен текущий формат проекта')
        passport=st.meta(db)
        latest=db.execute('SELECT id,rev,identity,engine,summary FROM build WHERE rev=? ORDER BY id DESC LIMIT 1',(head[0],)).fetchone()
        def keys(number):
            ensure(db.execute('SELECT 1 FROM build WHERE id=?',(number,)).fetchone(),'Нет сборки сравнения')
            return {r[0]:r[1] for r in db.execute('SELECT stage,key FROM dependency WHERE build=?',(number,))}
        delta={}
        if since_build and latest:
            a,b=keys(since_build),keys(latest[0])
            delta=dict(base=since_build,added=sorted(b.keys()-a.keys()),removed=sorted(a.keys()-b.keys()),
                       changed=sorted(k for k in a.keys()&b.keys() if a[k]!=b[k]),
                       same=sum(a[k]==b[k] for k in a.keys()&b.keys()))
        last=db.execute('SELECT id,rev FROM build ORDER BY id DESC LIMIT 1').fetchone()
        from .panel import engine_hash
        # A compact project and a switchboard have different calculation identities.
        from .build import engine_info
        summary=loads(latest[4]) if latest else {}
        ensure(isinstance(summary,dict),'Повреждена сводка')
        compact=isinstance(summary.get('runtime'),dict) and 'candidates' in summary
        match=latest[3]==(engine_info()['id'] if compact else engine_hash()) if latest else None
        release=summary.get('release') or {}
        ensure(type(release)is dict,'Повреждён результат проверки')
        limits=dict(release=release.get('decision'),open_questions=release.get('findings'),
                    scope=release.get('scope'),failed_checks=(summary.get('contracts') or {}).get('failed'),
                    failed_scenarios=summary.get('invalid_scenarios'),status=summary.get('status'),
                    manufacturing=False)
        cold=st.cold_status(db,latest[0],head[0]) if latest else None
        state='unbuilt' if not latest else 'archive_engine' if not match else 'readback_pending' if cold is False else 'candidate'
        return dict(project=passport['uid'],title=passport['title'],version=PLUGIN_VERSION,
                    state=state,cold_read=cold,recorded=limits if latest else None,
                    profile=('compact' if compact else 'panel') if latest else None,
                    engine_match=match,last_build=last[0] if last else None,last_compiled_revision=last[1] if last else None,
                    revision=head[0],fingerprint=head[1],
                    same_revision=known_fingerprint==head[1] if known_fingerprint else None,
                    build=latest[0] if latest else None,identity=latest[2] if latest else None,
                    engine=latest[3] if latest else None,keys=delta,metadata_only=True,verified=False,
                    next='status' if state=='readback_pending' else 'inspect' if (
                         known_fingerprint!=head[1] or not latest or not match or cold is not True) else 'read_changed_stages')


def directory(records,offset=0,limit=20):
    """Report unknown or duplicate origins. Never guess the owner by mtime."""
    import sqlite3
    entries=[]
    files=records['projects']
    limit=min(limit,100)
    for name in files[offset:offset+limit]:
        try:
            state=cursor(name)
        except (OSError,ValueError,TypeError,sqlite3.Error):
            state=dict(state='unavailable',verified=False)
        entries.append(dict(file=name,**state))
    # The canonical name must not depend on pagination. Only read the small
    # passport of files outside this page. Never open a launcher or follow a path.
    from . import storage as st
    identifiers={r['file']:r.get('project') for r in entries}
    for other in files:
        if other in identifiers:continue
        try:
            with st.opened(other) as conn:identifiers[other]=st.meta(conn)['uid']
        except (OSError,ValueError,TypeError,sqlite3.Error):
            identifiers[other]=None
    inaccessible=sum(uid is None for uid in identifiers.values())
    repeating=Counter(x.get('project')for x in entries)
    for item in entries:
        uid=item.get('project')
        twins=sorted(k for k,u in identifiers.items() if uid and u==uid and k!=item['file'])
        item.update(duplicate_in_page=bool(uid and repeating[uid]>1),duplicate_count=len(twins),
                    other_files=twins[:10],requires_disambiguation=bool(twins or inaccessible),
                    source='file' if uid else 'unavailable')
    return dict(directory=records['directory'],total=len(files),entries=entries,offset=offset,unavailable=inaccessible,
                next_offset=offset+limit if len(files)>offset+limit else None,
                scope='Открывайте файл по имени и паспорту. Совпадающие паспорта требуют сверки редакции и сборки. '
                      'Результаты из сохранённой сводки не разрешают изготовление.')

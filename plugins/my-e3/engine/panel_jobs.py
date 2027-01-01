"""Calculations run through the same job queue as compact MY E3 projects.

Only an immutable revision may reach a worker. Pre-computation reuse, identical
output blobs and a deliberately fresh verification are three different events.
"""
from __future__ import annotations

from collections import defaultdict, Counter
from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
from time import perf_counter

from . import VERSION,PLUGIN_VERSION,storage as st
from .common import digest,ensure,now,loads,canonical


_cold_report=ContextVar('cold_report',default=None)


def incoming(name,rev=None,verify_build=None):
    from .panel import state,engine_hash
    if verify_build is not None:
        ensure(rev is None,'Для воспроизведения задайте только verify_build, без revision')
        ver=engine_hash()
        with st.opened(name,True) as db:
            saved=st.build(db,build_id=verify_build,metadata_only=True)
            from .panel_regime import check_request
            check_request(st.revision(db)['intent'],saved['editor']['intent'],'verify')
            ensure(ver==saved['engine'],'Изменилось ядро. Пересоберите проект перед холодным воспроизведением')
            ticket=dict(operation='verify',verify_build=verify_build,identity=saved['identity'],
                        revision=saved['revision'],engine=ver,version=VERSION,plugin_version=PLUGIN_VERSION)
            token=st.start(db,saved['revision'],dict(ticket,phase='queued'))
        return dict(ticket,name=name,token=token,started=now(),fingerprint=saved['editor']['fingerprint'])
    row,t,it,dif,_=state(name,rev,current_reason='Компиляция возможна для актуальной редакции')
    ensure(it['kind']=='assembly','Завершите сборку модулей. Для черновика используйте panel_compose без draft.')
    ensure(not dif,'Требуется перепроверить зависимости '+str(dif[:2]))
    ver=engine_hash()
    with st.opened(name,True) as db:
        token=st.start(db,t['revision'],dict(phase='queued',revision=t['revision'],version=VERSION,plugin_version=PLUGIN_VERSION,engine=ver),
                       expected_head=t['fingerprint'])
    return dict(name=name,token=token,revision=t['revision'],started=now(),fingerprint=t['fingerprint'])


def replay_job(ticket,job):
    from .panel import verify
    meta=job['progress'].copy()
    name,token=ticket['name'],ticket['token']
    start=perf_counter()
    def progress(phase):
        if phase=='feasibility':meta['runs']=meta.get('runs',0)+1
        meta.update(phase='verify.'+phase,elapsed_s=round(perf_counter()-start,2))
        with st.opened(name,True) as db:st.update(db,token,meta)
    handle=_cold_report.set(progress)
    try:
        progress('open')
        result=verify(name,meta['verify_build'],expected=meta['identity'])
    finally:
        _cold_report.reset(handle)
    # Store a receipt on the attempt. Never append a revision, a result stage
    # or a fresh compilation merely because the original was rechecked.
    reply={k:v for k,v in result.items()if k!='summary'}
    with st.opened(name,True) as db:
        ensure(st.build(db,build_id=meta['verify_build'],metadata_only=True)['identity']==reply['identity'],
               'Во время воспроизведения изменился результат')
        reply['current']=reply['current'] and st.latest(db)==reply['revision']
        reply['passed']=reply['passed'] and reply['current']
        meta.update(phase='finished',elapsed_s=round(perf_counter()-start,2),outcome=reply)
        st.update(db,token,meta,'complete',reply['build'])
    return reply


def execute(ticket):
    from .panel import engine_hash,compile_project
    name=ticket['name']
    try:
        with st.opened(name) as db:job=st.status(db,ticket['token'])
        ensure(job['progress']['engine']==engine_hash(),'До запуска изменился решатель')
        if job['progress'].get('operation')=='verify':return replay_job(ticket,job)
        return compile_project(name,job['revision'],_token=ticket['token'],_ticket_stamp=ticket['fingerprint'])
    except BaseException as exc:
        with st.opened(name,True) as db:
            last=st.status(db,ticket['token'])
            if last['state']=='running':
                import traceback
                from pathlib import Path
                site=traceback.extract_tb(exc.__traceback__)[-1]
                st.update(db,ticket['token'],dict(last['progress'],phase='error',
                    location=dict(file=Path(site.filename).name,line=site.lineno,operation=site.name),
                    failed_stage=last['progress'].get('phase'),failure_type=type(exc).__name__,
                    first_conflict=getattr(exc,'detail',None),
                    error=str(exc)[:900] or type(exc).__name__),'error')
        raise


def core_key(intent,ver):
    # P0 and formal modules are part of the proof. A change to a later
    # diagnostic contract does not invalidate the physics or the input traces.
    from .panel_rules import policy
    # The automatic choice also depends on the independent observation set.
    # A cached winning circuit cannot be carried across a changed obligation.
    if intent.get('settings',{}).get('synthesis') or intent.get('space_studies') or intent.get('regime_log'):
        return digest([ver,'panel.search.1',intent])
    return digest([ver,'panel.core.4',intent.get('observer_log',[]),intent['registry'],intent['modules'],policy(intent['settings']),intent.get('regions',{}),intent.get('study')])


class Run:
    def __init__(self,name,ver,rev,token):
        self.name=name
        self.ver=ver
        self.rev=rev
        self.token=token
        self.pending={}
        self.hits=Counter()
        self.misses=Counter()
        self.changes=defaultdict(list)
        self.start=perf_counter()
        self.timings={}
        self.restored=set()
        self.restored_from=None
        self.phase=None
        self.db=None
        self.executor=None
        self.branch=None
        self.serial_only=False
        self.parallel={}
        self.series={}
        self.progress('input')

    def progress(self,stage,*,publishing=None,candidate=None,notify=True):
        if self.branch:stage=self.branch+'.'+stage
        if self.phase:
            self.timings[self.phase]=round(self.timings.get(self.phase,0)+perf_counter()-self.mark,3)
        self.phase=stage
        self.mark=perf_counter()
        if self.token and notify:
            p=dict(phase=stage,version=VERSION,plugin_version=PLUGIN_VERSION,engine=self.ver,
                   revision=self.rev,reuse=self.stats())
            if candidate is not None:p.update(saved_build=candidate,cold_read=False)
            if publishing is not None:
                st.update(publishing,self.token,p)
            else:
                with st.opened(self.name,True) as db:st.update(db,self.token,p)
    def stats(self):
        return dict(avoided=dict(self.hits),computed=dict(self.misses),restored_from=self.restored_from,
                    changed={k:list(v)for k,v in self.changes.items()},
                    timings_s=dict(self.timings),parallel=self.parallel,series=self.series,
                    elapsed_s=round(perf_counter()-self.start,3))

    def previous_electrical(self,it,stamp):
        # Keep the input, approvals, solver, catalogues, protections and
        # experiment roster strictly identical. Only postprocessing may differ.
        if self.branch or it.get('study') or not it.get('space_studies'):return
        from .panel import PROFILE
        with st.opened(self.name)as db:
            prev=db.execute('SELECT id FROM build WHERE rev=? ORDER BY id DESC LIMIT 1',(self.rev,)).fetchone()
            if not prev or st.cold_status(db,prev['id'],self.rev) is not True:return
            meta=st.build(db,build_id=prev['id'],metadata_only=True)
            if (meta['engine']==self.ver or 'installation' not in meta['deps'] or
                meta['deps'].get('calculation_stamp',[None])[0]!=digest([PROFILE,'calculation_stamp',stamp]) or
                digest(meta['editor']['intent'])!=stamp['intent']):return
            b=st.build(db,build_id=prev['id'],selective=True)
        self.progress('electrical_readback')
        saved={}
        for k,(finger,_) in b['deps'].items():
            if k=='installation':continue
            value=b['results'][k]
            ensure(digest([PROFILE,k,value])==finger,'Изменено основание повторного расчёта '+k)
            saved[k]=value
        ensure(saved['calculation_stamp']==stamp,'Изменены зависимости электрического расчёта')
        summary=dict(b['summary'])
        summary.pop('installation',None)
        self.restored=set(saved)
        self.restored_from=b['build']
        self.hits['electrical_stages']=len(saved)
        return summary,b['proof'],saved

    def previous(self,it):
        from .panel_campaign import original
        key=core_key(original(it),self.ver)
        with st.opened(self.name) as db:
            records=db.execute('SELECT id,rev FROM build WHERE engine=? ORDER BY id DESC',(self.ver,)).fetchall()
            visited=set()
            for row in records:
                if row['rev'] in visited:continue
                visited.add(row['rev'])
                older=st.revision(db,row['rev'])
                if older['intent'].get('kind')!='assembly':continue
                if row['rev']!=self.rev and core_key(original(older['intent']),self.ver)!=key:continue
                b=st.build(db,build_id=row['id'],selective=True)
                if 'core_summary' in b['results']:
                    return b
        return None

    @contextmanager
    def reading(self):
        # Keep each read snapshot short. Do not hold it across status writes.
        with st.opened(self.name) as conn:
            self.db=conn
            try:
                yield self
            finally:
                self.db=None

    def lookup(self,stage,inputs):
        role='pre.'+stage
        key=digest([self.ver,role,inputs])
        if key in self.pending:
            self.hits[stage]+=1
            return key,st._decode(self.pending[key][1])
        if self.db is not None:
            value=st.cache_get(self.db,key,role)
        else:
            with st.opened(self.name) as db:
                value=st.cache_get(db,key,role)
        if value is not None:
            self.hits[stage]+=1
        return key,value

    def remember(self,stage,key,label,value):
        role='pre.'+stage
        self.misses[stage]+=1
        # Retain the exact immutable JSON representation, including the
        # isolated frame history. No second object tree per input scenario.
        self.pending[key]=role,st._encode(value)
        if label and len(self.changes[stage])<128:
            self.changes[stage].append(label)
        return value

    def step(self,stage,inputs,call,label=None):
        key,value=self.lookup(stage,inputs)
        if value is not None:return value
        return self.remember(stage,key,label,call())

    def close(self):
        if self.executor is not None:
            executor=self.executor
            self.executor=None
            executor.shutdown(wait=True,cancel_futures=True)

    def prepared(self):
        while self.pending:
            key,(role,value)=self.pending.popitem()
            yield st.prepared_memo(key,role,value)


def stage(run,kind,inputs,fn,label=None):
    if run is None:
        return fn()
    return run.step(kind,inputs,fn,label)


def mark(run,name):
    if run:run.progress(name)
    elif _cold_report.get():_cold_report.get()(name)


def behaviour_contacts(pack):
    """Remove only terminal labels and renumber groups by first electrical use.

    A constant permutation on one device preserves its simulated behaviour.
    Splitting or merging poles, changing contact type, source, coil, driver,
    destination or polarity changes the key. No physical checks use this key.
    """
    seen={}
    def project(row):
        result={k:v for k,v in row.items() if k!='pins'}
        if 'group_no' in row:
            owner=row['owner'] if 'owner' in row else row['id']
            local=seen.setdefault(owner,{})
            result['group_no']=local.setdefault(row['group_no'],len(local)+1)
        return result
    return [[project(row) for row in pack.get(name,[])]for name in ('wire_contacts','repeaters')]


def experiment_signature(m,b,ctrl,pack):
    """The cache key includes all behaviour and the differential oracle."""
    k=['supply_map','circuits','coils','cell_plan','instruments','protocol_outputs']
    return digest([m['order'],m['logic'],m['inputs'],m['duties'],m['external'],m['measures'],m['resources'],m.get('mechanisms'),
                   b,ctrl['contacts'],ctrl['actions'],ctrl['receivers'],[pack.get(a) for a in k],behaviour_contacts(pack)])


def timing_context(m,b,ctrl,pack):
    """The only relaxed fields are timer settings and their derived numbers.

    Working and protective circuits, signal sources, resets, device identity,
    expected traces and the implementation fingerprint stay exact. A clock
    change cannot affect the *first* demand that could read it. A never-used
    clock can therefore be ignored for this particular experiment.
    """
    logic={}
    durations={}
    for name,rule in m['logic'].items():
        changes={k:v for k,v in rule.items() if k in ('delay_ms','release_ms')}
        logic[name]={**rule,**{k:'duration'for k in changes}}
        if changes:durations[name]=digest(changes)
    cells=[]
    for cell in pack.get('cell_plan',[]):
        if cell['signal'] not in durations:
            cells.append(cell)
            continue
        projected=dict(cell,ms='duration')
        if cell['device']:
            projected['device']={k:v for k,v in cell['device'].items() if k not in ('nominal','tolerance','lower','upper')}
        cells.append(projected)
    fingerprint=experiment_signature(dict(m,logic=logic),b,ctrl,dict(pack,cell_plan=cells))
    return dict(family=fingerprint,durations=durations)


def capture(ctrl,compute):
    """Isolate one experiment and serialize its observation stream, not only a verdict."""
    ctrl['_timer_reads']=set()
    try:
        snapshot=capture_trace(ctrl,compute)
        snapshot['timers']=sorted(ctrl['_timer_reads'])
        return snapshot
    finally:ctrl.pop('_timer_reads',None)


def capture_trace(ctrl,compute):
    parent=ctrl.get('_watch')
    if parent is None:return dict(result=compute())
    from .panel_replay import Watch
    compiled=ctrl.get('_compiled')
    before=compiled.seen if compiled else None
    if compiled:compiled.seen=Counter()
    watch=Watch(dict(inputs=parent.keys,logic={}),chronology=bool(compiled and compiled.cells))
    ctrl['_watch']=watch
    try:
        result=compute()
        delta=dict(compiled.seen)if compiled else {}
    finally:
        ctrl['_watch']=parent
        if compiled:compiled.seen=before
    samples=[[key.hex(),name,t]for key,(name,t)in watch.reports.items()]
    histories={k:[[t,key.hex()]for t,key in entries]for k,entries in watch.histories.items()}
    index={key:i for i,key in enumerate(watch.reports)}
    timeline=[[t,index[key],err]for t,key,err in watch.ordered or ()]
    return dict(result=result,frames=samples,histories=histories,samples=watch.samples,seen=delta,
                timeline=timeline,label=watch.label)


def merge(ctrl,item,kind):
    parent=ctrl.get('_watch')
    compiled=ctrl.get('_compiled')
    if parent is not None:
        parent.label=item['label']
        parent.samples+=item['samples']
        states=[]
        for bits,key,t in item['frames']:
            states.append(bytes.fromhex(bits))
            parent.reports.setdefault(states[-1],(key,t))
        if item.get('timeline'):
            parent.episodes.append((kind,item['label'],[(t,states[i],err)for t,i,err in item['timeline']]))
        for k,events in item['histories'].items():
            parent.histories[k].extend((t,bytes.fromhex(bits)) for t,bits in events)
        if compiled:compiled.seen.update(item['seen'])
    return item['result']


def worker_init(model,ctrl):
    # Spawn receives no file handles, project locations, callbacks or SQLite connections.
    global _bundle
    from .panel_replay import Watch
    if '_compiled'in ctrl:ctrl['_watch']=Watch(model)
    _bundle=(model,ctrl,{})


def worker_batch(work):
    stage,rows,plant=work
    model,ctrl,memo=_bundle
    if stage=='scenario':
        from .panel_sequence import simulate
        def compute(x):return simulate(model,ctrl,x)
    else:
        from .profiles import plant as selected_plant
        rig=selected_plant(model,required=True)
        if 'snapshot' not in memo:memo['snapshot']=rig.snapshots(ctrl['_network'],plant)
        def compute(x):return rig.experiment(model,ctrl['_network'],ctrl,plant,memo['snapshot'],*x)
    return [capture(ctrl,lambda:compute(x))for x in rows]


def available_mb():
    """Physical and commit headroom on the Windows host, read-only."""
    import sys
    if sys.platform!='win32':return None
    import ctypes as ct
    class Memory(ct.Structure):
        _fields_=[('length',ct.c_uint32),('load',ct.c_uint32)]+[
            (k,ct.c_uint64) for k in ('total','free','total_page','commit_free','virtual','remaining','extended')]
    info=Memory()
    info.length=ct.sizeof(info)
    if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(info)):return None
    return min(info.free,info.commit_free)//(1024*1024)


def worker_limit(m,count):
    import os,sys
    from pathlib import Path
    available=getattr(os,'process_cpu_count',os.cpu_count)() or 1
    selected=m['settings'].get('workers',min(4,max(1,available//2)))
    # Avoid starting a second interpreter for small formulas or from a REPL.
    if count<16 or len(m['logic'])*count<3200:return 1
    if not Path(getattr(sys.modules['__main__'],'__file__','') or '').is_file():return 1
    return min(selected,available,max(1,count//8))


def evaluate_batch(run,kind,m,ctrl,records,compute,plant=None):
    """The cold verifier uses sequential execution, without consulting the cache."""
    if run is None:
        if ctrl.get('_watch') is not None and getattr(ctrl.get('_compiled'),'cells',None):
            return [merge(ctrl,capture(ctrl,lambda:compute(arg)),kind)for _,_,arg in records]
        return [compute(arg)for _,_,arg in records]
    answers=[];missing=[];indexes={}
    signature=ctrl.get('_timing_context')
    previous=ctrl.get('_trajectory')
    reviewed=0
    if previous:
        source,certificate=previous
        start_vectors=certificate.tried
        start_different=certificate.skipped
    cross=0
    for i,(label,spec,arg)in enumerate(records):
        key,entry=run.lookup(kind,[ctrl['_basis'],spec])
        if entry is None and signature and signature['durations']:
            role='index.'+kind
            ref,hint=run.lookup(role,[signature['family'],spec])
            if hint is None:
                indexes[i]=(role,ref)
            elif all(signature['durations'].get(k)==v for k,v in hint['used'].items()):
                _,other=run.lookup(kind,[hint['exact'],spec])
                if other is not None and sorted(n for n in other.get('timers',[]) if n in signature['durations'])==sorted(hint['used']):
                    entry=other
                    cross+=1
        if entry is None and previous:
            _,saved=run.lookup(kind,[source,spec])
            if certificate.same(saved,kind):
                entry=saved
                reviewed+=1
        answers.append(entry)
        if entry is None:missing.append((i,key,label,arg))
    limit=worker_limit(m,len(missing))
    headroom=available_mb()
    if run.serial_only:limit=1
    elif limit>1 and headroom is not None and run.executor is None:
        # Reserve 2 GiB for the controller, other applications and IPC.
        # Starting a new solver process may commit more than its working set.
        limit=min(limit,max(1,(headroom-2048)//1024))
    plan=run.parallel[kind]=dict(workers=limit if missing else 0,
              computed=len(missing),reused=len(records)-len(missing),unaffected_clocks=cross)
    if previous:
        plan.update(revalidated=reviewed,changed_paths=certificate.signals,
                    new_vectors=certificate.tried-start_vectors,divergent=certificate.skipped-start_different)
    if missing and headroom is not None:plan['available_mb']=headroom
    if missing and run.serial_only:plan['recovered']=True
    run.series.setdefault(run.branch or 'BASE',{})[kind]=plan
    def save(unit,res):
        i,key,label,_=unit
        answers[i]=run.remember(kind,key,label,res)
        if i in indexes:
            role,ref=indexes[i]
            used={n:signature['durations'][n]for n in res['timers'] if n in signature['durations']}
            run.remember(role,ref,None,dict(exact=ctrl['_basis'],used=used))
    if limit>1:
        from concurrent.futures.process import BrokenProcessPool
        def resource_error(exc):
            return isinstance(exc,(MemoryError,BrokenProcessPool)) or getattr(exc,'winerror',None) in (
                8,14,1450,1451,1452,1453,1454,1455,1816) or getattr(exc,'errno',None) in (11,12,24)
        try:
            parallel(run,limit,m,ctrl,kind,missing,plant,plan,save)
        except (MemoryError,OSError,BrokenProcessPool) as exc:
            if not resource_error(exc):raise
            try:run.close()
            except (MemoryError,OSError,BrokenProcessPool) as closing:
                if not resource_error(closing):raise
            plan.update(fallback=type(exc).__name__,reason=str(exc)[:300],
                        remaining=sum(answers[x[0]] is None for x in missing))
            run.serial_only=True
    for unit in missing:
        if answers[unit[0]] is None:
            save(unit,capture(ctrl,lambda:compute(unit[-1])))
    return [merge(ctrl,x,kind)for x in answers]


def parallel(run,limit,m,ctrl,kind,missing,plant,plan,save):
    from collections import deque
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from copy import copy
    if run.executor is None:
        # Avoid shipping the registry, the evidence log and shared caches.
        model={k:v for k,v in m.items() if k not in ('sources','modules','obligations','properties','scenarios','owners')}
        payload={k:ctrl[k]for k in ('contacts','receivers','actions','_network')}
        if '_compiled'in ctrl:
            obj=payload['_compiled']=copy(ctrl['_compiled'])
            obj.seen=Counter();obj.memo={}
        run.executor=ProcessPoolExecutor(max_workers=limit,mp_context=get_context('spawn'),
                                        initializer=worker_init,initargs=(model,payload))
        run.worker_count=limit
    plan['workers']=run.worker_count
    size=min(24,max(1,len(missing)//(run.worker_count*4)))
    batches=[missing[i:i+size]for i in range(0,len(missing),size)]
    plan['batches']=len(batches)
    # Bound outstanding IPC buffers. Consume results in submission order
    # so workers never influence the sequence of observations.
    waiting=deque()
    def take():
        batch,job=waiting.popleft()
        for item,value in zip(batch,job.result(),strict=True):save(item,value)
    for batch in batches:
        args=(kind,[x[-1]for x in batch],plant)
        waiting.append((batch,run.executor.submit(worker_batch,args)))
        if len(waiting)>=run.worker_count:take()
    while waiting:take()

"""Read-only delivery check. Historical rows and project changes never grant release."""
from . import PLUGIN_VERSION, storage as st
from .common import ensure
from . import panel_release as release
from .panel_clock import report as time_report

SECTIONS=('overview','changes','contracts','equipment','priorities','points','trials','goals',
          'blockers','retries','history','reserve','controls','responses')


def adjustments(first,b):
    if not first:return []
    lo,hi=first['revision'],b['revision']
    it=b['editor']['intent']
    posts=it.get('review_log',[])+it.get('reviews',[])
    return [dict(id=q.get('id'),parent=q['parent'],reason=q.get('reason'),status=q.get('state'),
        intervention=q.get('intervention'),changed=q.get('changed',[]),fields=q.get('policy_fields',[]),
        lost_settings=q.get('removed_settings',[]))
        for q in posts if isinstance(q.get('parent'),int) and lo<=q['parent']<hi]


def responses(first,b):
    """Show why a retry was proposed, what changed and what happened at that actual address."""
    if not first:return []
    from .panel_compare import operation,changed_criteria
    positive,negative,pending=operation(b)
    changed=changed_criteria(first['editor']['intent'],b['editor']['intent'])
    history=adjustments(first,b)
    attempts=first['results'].get('retry_options',[])
    status=[]
    for q in attempts:
        target=q['target']
        eligible=set(q.get('nodes',[]))
        chosen=[]
        affected=[]
        for r in history:
            decision=r.get('intervention')or {}
            if target==decision.get('target'):chosen.append(r['id'])
            if eligible.intersection(r['changed']):affected.append(r['id'])
        current=negative.get(target)
        if target in changed:state='different_test'
        elif target in positive:state='recovered' if first['engine']==b['engine'] else 'different_engine'
        elif current:state='repeated' if current['witness']==q.get('witness') else 'changed_failure'
        elif target in pending:state='pending'
        else:state='not_observed'
        status.append(dict(target=target,before=first['build'],after=b['build'],state=state,
            selected=chosen,related=affected,category=q.get('category'),prior=q.get('witness'),
            current=current.get('witness')if current else None,example=q.get('first'),action=q.get('action'),
            immediate=q.get('immediate'),connections=q.get('connections'),sources=q.get('sources',[]),
            scope=q.get('regression_count')))
    return status


def head(b,old=None,*,current=None,cold=None):
    counters=release.counts(b)
    out=release.issue(b,counters)
    out.update(build=b.get('build'),revision=b['revision'],engine=b.get('engine'),identity=b.get('identity'),
               current=current,cold_read=cold,counters=counters,
               automatic_limits=['physical_approval','external_confirmation','manufacturing'],
               available=['model','evidence','comparison','replay'],plugin_version=PLUGIN_VERSION)
    if old:
        delta=release.difference(old,b)
        impact=delta.pop('functions')
        delta['first']=next((q for q in impact if q['lost']),None)
        delta.update(old_engine=old['engine'],engine=b['engine'])
        out['change']=delta
    return out


def inspect(name,build_id=None,since_build=None,section='overview',target=None,remaining_s=None,
            review_s=None,offset=0,limit=20):
    from .panel import engine_hash
    from .panel_records import current_sets,bottlenecks
    from .panel_delta import lost_fields
    ensure(section in SECTIONS,'Выберите вид контрольной точки')
    ver=engine_hash()
    with st.opened(name) as conn:
        last=st.latest(conn)
        if build_id is None:
            row=conn.execute('SELECT id FROM build WHERE rev=? ORDER BY id DESC LIMIT 1',(last,)).fetchone()
            if not row:
                prev=conn.execute('SELECT max(id) FROM build').fetchone()[0]
                times,budget=time_report(conn,name,ver,remaining_s,review_s)
                return dict(headline='Выпуск запрещён · нет расчёта редакции',decision='unbuilt',
                    latest_revision=last,last_build=prev,engine=ver,manufacturing=False,physical_approval=False,
                    estimate=budget,first=next((x for x in times if x['state']=='error' and x['revision']==last),None),
                    next='panel_preflight',total=0,items=[])
            build_id=row[0]
        b=st.build(conn,build_id=build_id,selective=True)
        data=b['results']
        old=release.prior(conn,b,since_build)
        same=b['engine']==ver
        cold=st.cold_status(conn,build_id,b['revision'])
        out=head(b,old,current=None,cold=cold)
        rows,budget=time_report(conn,name,ver,remaining_s,review_s)
        def installed(num):
            return next((r.get('plugin') for r in reversed(rows) if r.get('build')==num and
                         r.get('kind')=='compile' and r.get('state')=='complete'),None)
        out.update(latest_revision=last,engine_match=same,head_revision=b['revision']==last,
                   live_engine=ver,build_plugin=installed(b['build']),verified_source=False,
                   prior_plugin=installed(old['build'])if old else None,section=section)
        # A fast checkpoint never grants a verified-current flag. Full release
        # and approval queries recheck originals against the receipt.
        items=[]
        if section in ('overview','history','reserve'):
            out['estimate']=budget
            out['replay']=next(({k:r.get(k) for k in ('build','replay','passed','ended','engine','seconds')}
                                for r in rows if r.get('build')==build_id and r['kind']=='verify' and r['state']=='complete'),None)
            if section=='history':items=rows
        if section in ('overview','priorities'):
            ranking=data.get('blocking_dependencies')
            if ranking is None:ranking=bottlenecks(data)
            out['first_priority']=next(iter(ranking),None)
            if section=='priorities':items=ranking
        if section in ('overview','points'):
            bank=data if 'limit_totals'in data else current_sets(b['editor']['intent'],data)
            out.update(points=bank['limit_totals'],memberships=bank['limit_membership'])
            if section=='points':items=bank['limit_points']
        if section=='blockers':
            for key,sign in (('properties','id'),('scenarios','id'),('bench','id'),('contract_results','id')):
                for row in data.get(key,[]):
                    if row.get('retired') or row.get('passed')is True:continue
                    from .panel_retries import witness
                    first,stamp=witness(row,key)
                    items.append(dict(section=key,id=row[sign],passed=row.get('passed'),refs=row.get('refs',[row.get('ref')]),
                                      first=first,witness=stamp,use=row.get('use')))
        if section in ('retries','trials','goals'):
            stage=dict(retries='retry_options',trials='trial_sources',goals='test_origins')[section]
            out['recorded']=stage in data
            items=data.get(stage,[])
        if old:
            if section in ('overview','contracts'):
                check=release.contracts(old,b)
                parts=check.pop('items')
                out['experiments']=check
                if section=='contracts':items=parts
            if section=='changes':items=release.difference(old,b)['functions']
            if section=='equipment':items=release.equipment(old,b)
            if section=='controls':
                a,cur=old['editor']['intent'],b['editor']['intent']
                out['removed']=lost_fields(a.get('settings',{}),cur.get('settings',{}))+lost_fields(
                    a.get('regions',{}),cur.get('regions',{}),'regions')
                items=adjustments(old,b)
            if section=='responses':items=responses(old,b)
        if target is not None:
            items=[r for r in items if any(r.get(k)==target for k in ('id','signal','ref','case','target','kind','group','state'))
                or target in (r.get('tests')or[]) or target in (r.get('destinations')or[])]
        n=min(limit,100)
        return dict(out,total=len(items),offset=offset,items=items[offset:offset+n])

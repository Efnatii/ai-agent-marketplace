"""Durable search decisions. One small receipt bound to every assembly build.

The numerical budget, worker count, seed and labels are not an engineering
change. Replaying or opening the same result is not an additional experiment.
"""
from . import storage as st
from .common import digest, ensure
from .panel_retries import PASSIVE

STAGE = 'trial_register'
OBJECTIVES = ('count', 'width', 'groups', 'power')
NUMERIC = frozenset((*PASSIVE, 'seed', 'focus', 'budget', 'fault_budget',
                     'interventions', 'balance_budget'))
LIMITS = frozenset(('budget', 'replay', 'reach_budget', 'layout_budget', 'finalists'))


def goal(target):
    if target and target.startswith('goal.') and target[5:] in OBJECTIVES:
        return target[5:]


def controls(item):
    from .panel_rules import policy
    p = policy(item['settings'])
    active = {k: v for k, v in p.items() if k not in NUMERIC}
    if 'synthesis' in active:
        active['synthesis'] = {k: v for k, v in active['synthesis'].items() if k not in LIMITS}
    regions = {}
    for name, config in item.get('regions', {}).items():
        local = {k: v for k, v in config.items() if k not in NUMERIC and p.get(k) != v}
        if local:
            regions[name] = local
    return active, regions


def semantic(value):
    """Exclude descriptive metadata. Keep ordered steps and pin allocations."""
    if isinstance(value, dict):
        return {k: semantic(v) for k, v in value.items() if k not in ('title', 'note', 'refs')}
    if isinstance(value, list):
        return [semantic(q) for q in value]
    return value


def model(item):
    return digest([semantic(item['modules']), controls(item)])


def parts(item):
    """Small hashes let one fault keep its history across unrelated changes."""
    index={}
    for mod in item['modules']:
        for field in ('inputs','logic','duties','resources','measures','modes','external','properties','scenarios'):
            values=mod.get(field,())
            rows=values.items() if isinstance(values,dict) else ((q['id'],q) for q in values)
            for name, row in rows:
                index[field+'.'+name]=digest(semantic(row))
    return index,digest(controls(item))


def local_key(index, names):
    hashes,policy=index
    return digest([policy,[(n,hashes.get(n))for n in names]])


def context(item):
    # The range of measurements and independently protected expectations bind
    # the comparison. A receipt or an updated review cannot reset a retry.
    return digest([item.get(k) for k in ('registry', 'contracts', 'observer_log',
                   'clock_log', 'regime_log', 'reservation_log', 'dial_log',
                   'response_log', 'space_studies')])


def receipt(item, data, label='BASE'):
    from .panel_campaign import stamp
    from .panel_candidates import metrics
    from .panel_compare import operation
    _, failures, _ = operation(dict(results=data))
    measurements = metrics(data)
    results = {k: measurements[k] for k in OBJECTIVES if measurements[k] is not None}
    issues = {}
    index=parts(item)
    hints={h['target']:h for h in data.get('retry_options',())}
    for key, v in failures.items():
        # A shorter measured miss is progress. A different witness elsewhere
        # must not excuse a repeated failure of this receiver.
        root = digest([v.get('definition'), v.get('category'), v.get('signals')])
        issues[key] = dict(cause=root, witness=v['witness'], score=v.get('objective'))
        hint=hints.get(key,{})
        nodes=set(hint.get('nodes',()))
        nodes.update('logic.'+k for k in (*hint.get('direct',()), *hint.get('shared',())))
        nodes.update('inputs.'+k for k in hint.get('sources',()))
        nodes=sorted(nodes & index[0].keys())
        if nodes:
            issues[key].update(nodes=nodes,local=local_key(index,nodes))
    return dict(variant=label, token=stamp(item), family=model(item), observed=results, issues=issues)


def bind(it, answer):
    if not it.get('embedded'):
        return answer
    from .panel_campaign import project
    summary, proof, raw = answer
    rows = [receipt(it, raw)]
    anchor = dict(editor=dict(intent=it), identity='within-build',
                  results=raw, summary=summary, proof=proof)
    for choice in raw.get('study', {}).get('choices', ()):
        if choice.get('state') == 'computed':
            selected = project(anchor, choice['id'])
            rows.append(receipt(selected['editor']['intent'], selected['results'], choice['id']))
    from .panel_campaign import original
    raw[STAGE] = dict(version=4, context=context(it), baseline=digest(original(it)), rows=rows)
    return answer


def history(name, item):
    """Read the tiny bound stage, without decoding old waveforms or layouts."""
    from .panel import PROFILE, engine_hash
    from .panel_campaign import original
    basis = context(item)
    snapshot=digest(original(item))
    current=engine_hash()
    records = []
    prior_transfer=None
    prior_holds=None
    available=None
    with st.opened(name) as db:
        for build, key, version in db.execute('SELECT d.build,d.key,b.engine FROM dependency d JOIN build b ON b.id=d.build WHERE d.stage=? ORDER BY d.build', (STAGE,)):
            value = st.cache_get(db, key, STAGE)
            ensure(value is not None and digest([PROFILE, STAGE, value]) == key,
                   'Изменена запись проверенного варианта')
            if value['context'] == basis:
                prior_transfer=build if value.get('version',0)==2 and value.get('baseline')==snapshot else None
                prior_holds=build if value.get('version') in (2,3) and value.get('baseline')==snapshot else None
                if version==current and value.get('baseline')==snapshot:
                    available=build
                records.extend(dict(r, build=build, same_version=version==current) for r in value['rows'])
        # Older guards recorded only sampled differences. Read a single
        # authenticated stage from the last matching base, never its waveforms.
        if prior_transfer is not None:
            old=db.execute('SELECT key FROM dependency WHERE build=? AND stage=?',
                           (prior_transfer,'transfer_proof')).fetchone()
            base=next((r for r in reversed(records) if r['build']==prior_transfer and r['variant']=='BASE'),None)
            if old and base:
                from .panel_service_outcomes import transmission
                tr=st.cache_get(db,old[0],'transfer_proof')
                ensure(tr is not None and digest([PROFILE,'transfer_proof',tr])==old[0],
                       'Повреждено сопоставление физических цепей')
                base['issues']=dict(base['issues'])
                for name,result,v in transmission(dict(transfer_proof=tr)):
                    if result is False:
                        base['issues'][name]=dict(cause=digest([v['definition'],v['category'],v['signals']]),
                                                 witness=v['witness'],score=v['objective'])
        if prior_holds is not None:
            # Read only the matching base, not a trial. Recover missing
            # *negative* observations from the old authenticated subrecords.
            # No stage is rewritten and no old positive result is inferred.
            base=next((r for r in reversed(records) if r['build']==prior_holds and r['variant']=='BASE'),None)
            keys=dict(db.execute("SELECT stage,key FROM dependency WHERE build=? AND stage IN ('logic','cell_plan','service_motion')",(prior_holds,)))
            if base and len(keys)==3:
                from .panel_edge_seal import obligations
                fields={}
                for stage in ('logic','cell_plan'):
                    obj=st.cache_get(db,keys[stage],stage)
                    ensure(obj is not None and digest([PROFILE,stage,obj])==keys[stage],
                           'Изменена предыдущая запись взвода')
                    fields[stage]=obj
                base['issues']=dict(base['issues'])
                for target,status,v in obligations(fields):
                    if status is False:
                        base['issues'][target]=dict(cause=digest([v['definition'],v['category'],v['signals']]),
                                                    witness=v['witness'],score=v['objective'])
    for r in records:
        r['cached']=r['build']==available and r['variant']!='BASE'
    return records


def block(reason, message, **details):
    return dict(blocked=True, reason=reason, message=message, **details)


def stalled(rows, family, target, index=None):
    """Count distinct trials, ignoring reopens and copies under new names."""
    previous, seen = [], set()
    best=None
    indicator = goal(target)
    for row in rows:
        if row['token'] in seen:
            continue
        if row['family']!=family:
            q=row.get('issues',{}).get(target,{})
            if not (index and q.get('nodes') and q.get('local')==local_key(index,q['nodes'])):
                continue
        seen.add(row['token'])
        if indicator:
            number = row['observed'].get(indicator)
            result = dict(cause=target, score=[number]) if number is not None else None
        else:
            result = row['issues'].get(target)
        if result is None:
            # No evidence of a repeat. Do not infer recovery from absence.
            continue
        entry = dict(build=row['build'], variant=row['variant'],
                     **{k:v for k,v in result.items() if k not in ('local','nodes')})
        if previous:
            last = previous[-1]
            if last['cause'] != entry['cause']:
                best=None
                previous.clear()
            elif best is not None and entry['score'] is not None and entry['score'] < best:
                previous.clear()
        if entry['score'] is not None and (best is None or entry['score'] < best):
            best=entry['score']
        previous.append(entry)
    return previous[-2:] if len(previous) >= 2 else []


def gate(rows, item, target, *, search=True, allow_reuse=False):
    """Only a comparison may reuse an already computed variant."""
    from .panel_campaign import stamp
    if not rows:
        return {}
    base = next((r for r in reversed(rows) if r['variant'] == 'BASE'), None)
    if not base:
        return {}
    if not target:
        if search and base['issues']:
            return block('target_required', 'Выберите конкретную причину из progress.retries или измеряемую цель.',
                         targets=sorted(base['issues']), objectives=['goal.' + k for k in base['observed']])
        return {}
    indicator = goal(target)
    if (indicator and indicator not in base['observed']) or (not indicator and target not in base['issues']):
        return block('missing_target', 'В текущей основе нет такого измерения. Обновите список целей.')
    key = stamp(item)
    match = next((r for r in reversed(rows) if r['token'] == key), None)
    cached=bool(match and allow_reuse and match.get('cached'))
    if match and not cached and match.get('same_version',True):
        return block('identical', 'Вариант уже рассчитан. Используйте сохранённый результат.',
                     existing=match['build'], variant=match['variant'])
    family = model(item)
    frozen = stalled(rows, family, target, None if indicator else parts(item))
    if frozen and not cached:
        return block('two_failures', 'Два расчёта без улучшения. Измените принцип решения в связанной части модели.',
                     attempts=frozen, target=target)
    return dict(target=target, family=family, reuse=cached, blocked=False,
                existing=match['build'] if cached else None, variant=match['variant'] if cached else None)

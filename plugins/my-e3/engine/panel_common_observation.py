"""Sensitivity to two input names observing one mechanical indication.

A missing stimulus is not physical evidence of the opposite state. Replay
the same stimuli with both copies following the one explicitly scheduled
indicator. Keep originals, expectations and owner decisions immutable.
"""
from collections import Counter,defaultdict
from itertools import combinations
from .common import digest
from .panel_alias import words
from .panel_sequence import simulate
from .panel_wired import Compiled
from .panel_faults import Failure


def physical_pairs(groups):
    return [{k:p.get(k) for k in ('signal','owner','group','pins','article','domain','mode')}
            for p in groups if p.get('origin')]


def excluded_terminals(data,host):
    from .panel_inputgroups import shared_release
    rows=[]
    for dev in data.get('network',{}).get('devices',[]):
        if dev.get('service')==host and (rule:=shared_release(dev.get('release'))):
            rows.append(dict(device=dev['id'],**rule))
    return rows


def candidates(model):
    groups=defaultdict(list)
    for name,q in model['inputs'].items():
        if (q.get('kind')=='feedback' and q.get('sensing') and q.get('domain')=='DRY'
                and q.get('observe') in ('open','closed','tripped','full_gap','fast_open','fast_closed',
                                           'fast_gap','position_I','position_II','position_Z')):
            groups[q['sensing'],q['observe']].append(name)
    for (host,role),names in sorted(groups.items()):
        for a,b in combinations(sorted(names),2):
            yield host,role,a,b


def mirror(case,a,b):
    if 'field'in case or case.get('_observation'):return None,'automatic'
    keys={k for x in case['steps']for k in x.get('set',{})if k in (a,b)}
    if len(keys)!=1:return None,'both' if keys else 'neither'
    src=next(iter(keys))
    dst=b if src==a else a
    steps=[]
    for one in case['steps']:
        edits=one.get('set',{})
        if src in edits:
            if type(edits[src])not in (bool,int)or edits[src] not in (0,1):return None,'not_binary'
            one=dict(one,set={**edits,dst:edits[src]})
        steps.append(one)
    return dict(case,steps=steps),src


def select_faults(pool,model,data,case,baseline,source,dest,groups):
    # When the other signal would be borrowed from a repeater, find an
    # actual acceptance test where that coil has no supply for the whole run.
    # Only direct inputs with physical groups can be frozen in this test.
    if not any(p.get('origin') and p['signal']==source for p in groups):return
    if not any(p.get('signal')==source for p in data.get('input_demand',())):return
    active=words(baseline,[source],baseline['duration'])[source]
    if not active:return
    depend={v for u,v in model.get('arcs',[])if u==source and v in model['logic']}
    tested=depend & set(baseline.get('checked',()))
    rank=(-len(tested),len(baseline['trace']),case['id'])
    def retain(kind,rail=None):
        key=source,kind,rail
        if key not in pool or rank<pool[key][0]:
            pool[key]=rank,case,baseline,sorted(tested)
    retain('inactive')
    if active[0]>0 or len(active)>1:retain('active')
    rails={c['supply'] for c in data.get('coils',()) if c['driver']==dest and c['kind']=='interface'}
    for rail in sorted(rails):
        if rail not in model['inputs'] or model['inputs'][rail].get('kind')!='supply':continue
        if not words(baseline,[rail],baseline['duration'])[rail]:
            retain('coil_without_power',rail)


def faults(model,data,choices,remaining):
    rows=[]
    cache={}
    for (name,kind,rail),(_,case,base,tests) in sorted(choices.items()):
        if len(rows)>=remaining:break
        mode='inactive' if rail else kind
        key=name,mode,case['id']
        if key in cache:
            cache[key]['also'].append(dict(fault=kind,supply=rail))
            continue
        hook=Failure(data,0,name,'input',mode)
        ctrl={k:data[k] for k in ('receivers','contacts','actions')}
        ctrl.update(_experiment=hook,_compiled=Compiled(model,data))
        outcome=simulate(model,ctrl,case)
        before=words(base,model['logic'],base['duration'])
        after=words(outcome,model['logic'],outcome['duration'])
        changes=sorted(n for n in before if before[n]!=after[n])
        failures=[dict(t=p['t'],expr=p['expr'])for p in outcome['checks'] if not p['passed']]
        rows.append(dict(case=case['id'],signal=name,fault=kind,supply=rail,criteria=tests,
               changes=changes,targets=[x for x in changes if model['logic'][x].get('target')],
               was=all(p['passed']for p in base['checks']),failed=failures[:10],failed_count=len(failures),
               loss=base['passed'] and bool(failures),pin_ids=sorted(z['id'] for z in hook.pins),
               at={x:min(set(before[x])^set(after[x]))for x in changes},
               evidence=digest([base['trace'],outcome['trace'],outcome['checks']]),also=[],approval=False))
        cache[key]=rows[-1]
    return rows


def analyse(model,data,budget):
    if not budget or not data.get('wire_contacts'):return []
    pairs=list(candidates(model))
    if not pairs:return []
    args={k:data[k]for k in ('receivers','contacts','actions')}
    args['_compiled']=Compiled(model,data)
    samples=data['scenarios']
    labels=data.get('frame_signals',[])
    table=data.get('frames',[])
    flags=[bytes.fromhex(x['flags']) for x in table]
    trials=[]
    for host,role,a,b in pairs:
        matrix=Counter()
        if set((a,b))<=set(labels):
            x,y=labels.index(a),labels.index(b)
            matrix.update(str(v[x])+str(v[y])for v in flags)
        groups=[q for q in data.get('contact_ledger',()) if q['signal']in (a,b)]
        steps=[]
        reasons=Counter()
        pool={}
        for base in samples:
            case=model['scenarios'][base['id']]
            trial,source=mirror(case,a,b)
            if not trial:
                reasons[source]+=1
                continue
            ref=words(base,[a,b],base['duration'])
            if ref[a]==ref[b]:
                reasons['identical']+=1
                continue
            if model['inputs'][a].get('default',False)!=model['inputs'][b].get('default',False):
                reasons['different_defaults']+=1
                continue
            if budget<1:
                reasons['budget']+=1
                continue
            budget-=1
            result=simulate(model,args,trial)
            if result['passed']:
                select_faults(pool,model,data,trial,result,source,b if source==a else a,groups)
            values=words(result,[a,b],result['duration'])
            before=words(base,model['logic'],base['duration'])
            after=words(result,model['logic'],result['duration'])
            changes=sorted(n for n in before if before[n]!=after[n])
            targets=sorted(n for n in changes if model['logic'][n].get('target'))
            changes_at={n:min(set(before[n])^set(after[n]))for n in changes}
            steps.append(dict(case=base['id'],source=source,before=ref,trial=values,
                       repeated=values[a]==values[b] and values[source]==ref[source],
                       results_changed=changes,targets=targets,
                       critical=[n for n in changes if model['logic'][n].get('critical')],
                       at=changes_at,was=base['passed'],now=result['passed'],
                       agrees=result['equivalents'] and not result['uncertain'],
                       unchanged_criteria=digest(trial['expect'])==digest(case['expect']),
                       first_error=next(iter(result['errors']),None),
                       evidence=digest([base['trace'],result['trace'],result['checks']])))
        witnesses=faults(model,data,pool,budget)
        budget-=len(witnesses)
        trials.append(dict(duty=host,role=role,signals=[a,b],frames=dict(sorted(matrix.items())),
             different=sum(matrix[k] for k in ('01','10')),coverage=dict(reasons),tested=len(steps),
             lost=sum(x['was'] and not x['now'] for x in steps),
             mismatches=sum(not(x['agrees'] and x['repeated'])for x in steps),
             changes=dict(Counter(k for row in steps for k in row['results_changed'])),
             changed_commands=sorted({k for row in steps for k in row['targets']}),
             contact_assignments=physical_pairs(groups),excluded=excluded_terminals(data,host),
             faults=witnesses,faults_omitted=len(pool)-sum(1+len(p['also']) for p in witnesses),
             rows=steps,merged=False,approval=False,
             scope='Общий источник показания только в дополнительном опыте. Механизм, полюса, питание и независимость отказов проверяются отдельно.'))
    return trials

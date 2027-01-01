"""Distinguish a missing line from an open measuring fuse.

Only scenarios with pre-meter and release power coming from the same
upstream conductor qualify. Raw stimuli and acceptance remain verbatim.
"""
from copy import deepcopy
from .common import digest


def contrast(case,defaults,volts,release):
    """If meter loss meant *line* loss, the voltage behind FU-Y must fall too.

    An unavailable meter never proves which of the two conditions occurred.
    Preserve the original value of the independent fuse when the line returns.
    """
    line=bool(defaults[volts])
    healthy=bool(defaults[release])
    projected=healthy
    changes=[]
    steps=[]
    prior=False
    for step in case['steps']:
        data=step['set']
        line=bool(data.get(volts,line))
        healthy=bool(data.get(release,healthy))
        level=line and healthy
        if not line and healthy and not prior:changes.append(step['t'])
        prior=not line and healthy
        if level!=projected or release in data:
            data={**data,release:level}
        projected=level
        steps.append({**step,'set':data})
    return changes,{**case,'steps':steps}


def fuse(net,pair,service):
    paths=[a for a in net['arcs'] if a['service']==service and a['kind']=='fuse' and
           a['right']==pair[0] and a.get('gate') and a.get('when') is True]
    if len(paths)==1:return paths[0]


def common_phase(net,primary,second,measure,release):
    if not primary or not second or len(primary)!=2 or len(second)!=2 or primary[1]!=second[1]:
        return
    a,b=fuse(net,primary,measure),fuse(net,second,release)
    if a and b and a['left']==b['left'] and a['gate']!=b['gate']:
        return a,b


def line_off(case,entry):
    """A closed-loop experiment must have an actual on-to-off transition."""
    was_live=False
    for step in case.get('field',()):
        active=entry in step['live']
        if not active and was_live:return step['t']
        was_live=active


def cut_instead(case,entry,at):
    # Keep upstream voltage for exactly one missing interval. In the coupled
    # run the rest of the original field is left unchanged, including faults.
    altered=deepcopy(case)
    until=None
    for step in altered['field']:
        if step['t']<at:continue
        if entry in step['live']:
            until=step['t']
            break
        step['live'].append(entry)
    return altered,until


def level(run,names,at,defaults):
    values={k:bool(defaults.get(k,False))for k in names}
    for event in run['trace']:
        if event['t']>at:break
        for key in values.keys()&event['delta'].keys():
            values[key]=bool(event['delta'][key])
    return values


def motion(run,entry,at,until):
    return next((e['t'] for e in run.get('plant_events',()) if e['event']=='motion' and
            e['duty']==entry and not e['close'] and not e['welded'] and
            e['t']>=at and (until is None or e['t']<until)),None)


def compare(m,r,checks):
    from .panel_sequence import simulate,samples
    from .panel_wired import Compiled
    reports=[]
    outcomes={case['id']:case for case in r['scenarios']}
    defaults=samples(m)
    ctrl=None
    for q in checks:
        if not q['consistent']:continue
        release=q['supply']
        meters=[k for k,u in m['inputs'].items() if u.get('kind')=='supply' and u.get('source')==q['measure']]
        feasible=[]
        for key in meters:
            data=common_phase(r['network'],r['supply_map'][key].get('pair'),q['actual'],q['measure'],q['release'])
            if data:feasible.append((key,data))
        if len(feasible)!=1:continue
        volts,(meter,button)=feasible[0]
        if ctrl is None:
            ctrl={**r,'_network':r['network'],'_compiled':Compiled(m,r)}
        row=dict(entry=q['entry'],feed=release,signal=q['signal'],measurement=volts,phase=meter['left'],
                 terminals=q['actual'],scripted=[],field=[],approval=False,
                 scope='Проверка двух причин потери напряжения измерения. Исходные условия и оценки сохранены.')
        reports.append(row)
        keys=[volts,release,q['signal']]
        for ident,case in m['scenarios'].items():
            if ident not in outcomes:continue
            base=outcomes[ident]
            if 'field' in case:
                at=line_off(case,q['entry'])
                if at is None:continue
                probe,end=cut_instead(case,q['entry'],at)
                tests=[]
                for name,arc in [('line',None),('measuring_fuse',meter),('release_fuse',button)]:
                    result=base if not arc else simulate(m,{**ctrl,'_fuse_cut':(arc['id'],at,end)},probe)
                    values=level(result,keys,at,defaults)
                    tests.append(dict(cause=name,opening=arc['id']if arc else None,values=values,
                        match=(values[volts]==(name=='release_fuse') and
                               values[release]==(name=='measuring_fuse') and
                               (values[release] or not values[q['signal']])),
                        motion_ms=motion(result,q['entry'],at,end),equivalent=result['equivalents']))
                row['field'].append(dict(id=ident,at=at,restored=end,tests=tests))
                continue
            missing,probe=contrast(case,defaults,volts,release)
            if not missing:continue
            replay=simulate(m,ctrl,probe)
            differences=[dict(at=at,original=level(base,keys,at,defaults),outage=level(replay,keys,at,defaults))
                         for at in missing]
            row['scripted'].append(dict(id=ident,scenario=digest(case),original=base['passed'],
                outage=replay['passed'],equivalent=replay['equivalents'],samples=differences,
                before=[z['t'] for z in base['checks'] if not z['passed']],
                after=[z['t'] for z in replay['checks'] if not z['passed']]))
    return reports

"""Observe self-interrupting releases separately from their command wires.

Use the manufacturer's internal contact only for the associated device.
An open indication is a model input. It is not an insulation or current test.
"""
from .common import ensure


def contacts(m,item,duty,mechanism):
    if not mechanism or mechanism.get('interrupt_on')!='open':return
    signals={}
    for block in item.get('auxiliaries',()):
        for name in block.get('signals',()):
            q=m.get('inputs',{}).get(name,{})
            role=q.get('observe')
            if (q.get('kind')=='feedback' and q.get('sensing')==duty['id'] and
                role in ('open','closed') and role in block.get('roles',())):
                signals[name]=role
    if not signals:return
    return dict(mechanism,feedback=signals,approval=False)


def state(spec,levels):
    """Only a positive position indication can interrupt the modelled circuit."""
    observed={role for key,role in spec['feedback'].items() if levels.get(key)}
    if observed=={'open'}:return 'open'
    if observed=={'closed'}:return 'closed'
    return 'unresolved'


def segments(trace,spec,pulse):
    """Intersect a voltage window with position events, respecting simultaneous changes."""
    changes={}
    keys=set(spec['feedback'])
    for step in trace:
        evidence={k:v for k,v in step['delta'].items() if k in keys}
        if evidence:changes.setdefault(step['t'],{}).update(evidence)
    a,b=pulse['start'],pulse['end']
    ensure(0<=a<=b,'Недопустимое окно команды')
    levels={}
    points=[]
    release=None
    changed=False
    for t in sorted({*changes,a,b}):
        levels.update(changes.get(t,{}))
        if t<a:continue
        observed=state(spec,levels)
        if t<b:
            if not points or points[-1]['position']!=observed:
                if points:points[-1]['end']=t
                points.append(dict(start=t,end=b,position=observed))
        elif not pulse.get('pending') and not changed:
            if observed=='closed':
                release=t
                changed=True
    for q in points:q['ms']=q['end']-q['start']
    on=sum(q['ms'] for q in points if q['position']=='closed')
    off=sum(q['ms'] for q in points if q['position']=='open')
    unknown=sum(q['ms'] for q in points if q['position']=='unresolved')
    ensure(abs(on+off+unknown-(b-a))<1e-6,'Потерян участок команды расцепителя')
    return dict(parts=points,possible_ms=on,isolated_ms=off,unobserved_ms=unknown,
                close_at=release,margin_ms=None if release is None or on or unknown else release-b,
                source='position_indication',current_measured=False)


def bind(parts,shunts):
    result={}
    for z in shunts:
        if not z.get('cutoff'):continue
        candidates=[k for k,p in parts.items() if p['kind']=='load' and not p.get('invert')
                    and p.get('signal')==z['signal'] and p.get('supply')==z['supply']]
        if len(candidates)!=1:continue
        key=candidates[0]
        ensure(key not in result,'Два расцепителя на одной расчётной нагрузке')
        result[key]=dict(z['cutoff'],device=z['device'],article=z['article'])
    return result

"""Event-aligned witness for coupled power and mechanism sequences.

A sensor state belongs to the initial physical event. A command to a
particular actuator can be measured again at its actual issue event.
Preserve the previous assertion in full, including its original verdict.
This comparison cannot override acceptance, even if it disagrees.
"""
from copy import deepcopy
from . import formula as F
from .common import digest
from .panel_observer import observe
from .panel_prearmed import conjunction,_text


def comparison(logic,rule):
    if not rule:return
    chain=rule['chain']
    matches=[]
    for i,(now,following)in enumerate(zip(chain,chain[1:])):
        sel=following['when']
        if now['when']!={'event':'parallel','active':True} or sel['event']!='command' or sel['to']:continue
        if now['expr']!=rule['previous']['expr'] or now.get('hold') or now.get('maintain'):continue
        commands=list(conjunction(F.parse(following['expr'])))
        atoms=list(conjunction(F.parse(now['expr'])))
        moved=[]
        positions=[]
        for atom in atoms:
            n=atom if isinstance(atom,str)else atom[1] if atom[0]=='!' and isinstance(atom[1],str)else None
            r=logic.get(n,{})
            if r.get('role')=='monitor' and not r.get('target'):positions.append(atom)
            elif (r.get('role')in ('command','trip')and r.get('target')==sel['duty'] and atom in commands):
                moved.append(atom)
            else:break
        else:
            if (positions and moved and all(z in atoms for z in commands) and
                    any(logic[n].get('strategy')==sel['role']for a in moved for n in F.names(a))):
                matches.append((i,positions,moved))
    if len(matches)!=1:return
    index,part,terms=matches[0]
    recheck=deepcopy(rule)
    first,second=recheck['chain'][index:index+2]
    second['expr']=first['expr']
    if second.get('hold'):
        second['maintain']=chain[index+1]['expr']
        second.pop('hold')
    first['expr']=' & '.join(_text(x)for x in part)
    first['hold']=True
    return recheck,index,[*sorted({n for q in terms for n in F.names(q)})]


def witness(logic,rule,run,initial):
    rec=comparison(logic,rule)
    if not rec:return
    candidate,index,output=rec
    names=set().union(*(F.names(F.parse(o[k]))for o in candidate['chain']for k in ('expr','maintain') if k in o))
    revised,_=observe(candidate,run['plant_events'],run['trace'],names,initial)
    seen=revised['events']
    on,cmd=seen[index:index+2]
    t=on['observed_ms']
    clock=cmd['observed_ms']
    off=[q['observed_ms'] for q in seen if q['when']==dict(event='parallel',active=False)]
    end=off[0] if len(off)==1 else None
    dt=lambda a,b: b-a if a is not None and b is not None else None
    results=run['event_observation']
    return dict(original=results['passed'],baseline=digest(rule),signal=output,comparison=revised,
                entered=t,issued=clock,cleared=end,delay_ms=dt(t,clock),work_ms=dt(clock,end),
                parallel_ms=dt(t,end),strict=results['events'][index]['passed'],
                projected=bool(revised['passed'] and end is not None and clock is not None and
                               t is not None and t<=clock<end),
                changed_criterion=False,approval=False)

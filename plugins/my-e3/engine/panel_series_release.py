"""Propose a normally energized loop only for an already joint stop predicate.

The input devices stay separate. An ordinary NO reading means continuity on
each released NC. Never wire a new field source, bypass a local trip path or
infer a separate output from a single loop. The comparison below concerns
stable levels. Actual timing, terminal current and coil independence remain
obligations of the selected assembly.
"""
import z3
from collections import defaultdict
from . import formula as F,formal
from .common import ensure,digest
from .panel_control import body,query


def prove(name,original,rail,contacts):
    expression=body(name,original)
    names=F.names(expression)
    if set(contacts)|{rail}!=names or rail in contacts or len(contacts)!=len(set(contacts)):
        return dict(equal=False,reason='different_terminals')
    env={n:z3.Bool(n) for n in sorted(names)}
    permission=z3.And(env[rail],*(env[k] for k in contacts))
    required=F.parse(original.get('intent',original['expr']))
    if not F.names(required)<=names:return dict(equal=False,reason='other_obligations')
    result,case=query(z3.Or(formal.expr(expression,env)!=z3.Not(permission),
                            formal.expr(required,env)!=z3.Not(permission)),env)
    return dict(equal=result=='unsat',solver=result,counterexample=case,source=rail,
                members=list(contacts),levels=2**len(names),time_proven=False)


def candidates(data,settings):
    logic=data['logic']
    inputs=data['inputs']
    separate={k for group in settings.get('separate',()) for k in group}
    users=defaultdict(set)
    for k,r in logic.items():
        for field in ('expr','required','intent','admit','reset'):
            if r.get(field):
                for n in F.names(F.parse(r[field])):users[n].add(k)
    for name,q in sorted(logic.items()):
        if (q.get('role')!='trip' or q.get('behavior','comb')!='comb' or not q.get('refs')
                or len(users[name])<2 or name in separate
                or any(q.get(x) for x in ('target','strategy','reset','supply','required','group','admit'))):
            continue
        terms=F.names(F.parse(q['expr']))
        if not terms<=inputs.keys():continue
        rails=[k for k in terms if inputs[k]['kind']=='supply']
        if len(rails)!=1 or len(terms)<3 or len(terms)>9 or terms&separate:continue
        line=rails[0]
        if inputs[line].get('domain','DC24')!=q['domain'] or q['domain']=='DRY':continue
        signals=sorted(terms-{line})
        def allowed(k):
            r=inputs[k]
            form=r.get('contact_form') or {}
            return (users[k]=={name} and r.get('kind') in ('button','external')
                    and form.get('sense')=='released' and form.get('counts',{}).get('nc',0)>=1
                    and r.get('contact_policy','auto') in ('open_repeater','direct','auto')
                    and not r.get('group') and not r.get('feedback_supply'))
        if not all(map(allowed,signals)):continue
        proof=prove(name,q,line,signals)
        if proof['equal']:yield name,signals,line,proof,sorted(users[name])


def prepare(data,modules,owners,settings):
    changes=[]
    logic=data['logic']
    for name,signals,line,proof,uses in list(candidates(data,settings)):
        old=logic[name]
        owner=owners['logic.'+name][0]
        key='LPR_'+digest([name,line,signals])[:12].upper()
        ensure(key not in logic and key not in data['inputs'],'Конфликт имени шлейфа разрешения')
        # The positive rail itself is the source. No contact is used to
        # pretend an independent measurement of the health of that rail.
        gate=dict(title='Разрешение · '+old['title'],role='interlock',critical=True,
                  domain=old['domain'],behavior='comb',supply=line,expr=' & '.join(signals),
                  refs=list(old['refs']))
        after=dict(old,expr='~'+key,intent=old.get('intent',old['expr']))
        logic[key]=gate
        logic[name]=after
        owners['logic.'+key]=[owner]
        modules[owner]['functions']=sorted([*modules[owner]['functions'],key])
        changes.append(dict(signal=name,permission=key,rule=gate,source=line,contacts=signals,
                before=old,after=after,consumers=uses,proof=proof,approval=False,
                required=['contact_ratings','loop_current','recipient_delays','independent_outputs']))
    return changes

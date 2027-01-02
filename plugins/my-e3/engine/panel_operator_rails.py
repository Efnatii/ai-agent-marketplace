"""Keep a command's cancellation live while its initiating rail is absent.

A de-energized follower behind a closed push-button is not an observation
of a press. If the device has another eligible pole, the compiler may move
an auxiliary, non-actuating permissive behind its local bank. Both input
sensing loops remain isolated and use a different physical group on the same
operator. No additional slots, no authority to alter its configuration.
"""
from .common import ensure
from .panel_control import parse,traverses
from . import formula as F


def _interrupts_latch(key,leg,origin,circuits,contacts):
    """Check that the NC interrupts BOTH pickup and retention, in this rail."""
    if not circuits or leg.get('kind')!='nc':return False
    row=circuits.get(leg['load'],{})
    if not row.get('self_hold') or row.get('supply')!=origin:return False
    legs=[x for x in contacts if x['output']==leg['load'] and x['branch']=='SET']
    if not any(t['id']==row['holding_contact'] for t in legs):return False
    cut=[p for p in legs if p['id'] in leg.get('points',())]
    if len(cut)!=1 or cut[0]['drive']!=key or cut[0]['kind']!='nc':return False
    def connected(edges):
        return traverses([(x['left'],x['right']) for x in edges],row['source'],row['request'])
    return connected(legs) and not connected(x for x in legs if x not in cut)


def split(model,lines,key,spec,origin,assigned,indirect,gate,*,circuits=None,contacts=()):
    cfg=model['inputs'][key]
    if (not gate or gate['gate']!='nc' or cfg.get('kind')!='button'
            or cfg.get('feedback_supply') or not spec.get('actuator')
            or spec.get('sense')=='released' or not spec.get('kit')):
        return assigned,indirect,{}
    additional={}
    for use in indirect:
        if use['supply']==origin:continue
        output=use['load']
        rule=model['logic'].get(output,{})
        power=lines.get(use['supply'],{})
        abstract=(rule.get('behavior')=='hold' and use['kind']=='no' and use.get('branch')=='RESET')
        sealed=(rule.get('behavior')=='latch' and use.get('branch')=='SET'
                and _interrupts_latch(key,use,use['supply'],circuits,contacts))
        if sealed:
            # A prequalified holding circuit has a derived admission
            # contact. Use its traced source, never a signal-name heuristic.
            source=next((r['before'] for r in model.get('edge_seals',())
                         if r['signal']==output and r['proof']['inductive'] and r['after']==rule),None)
            if source:rule=source
        if (not (abstract or sealed) or rule.get('role')!='state'
                or not rule.get('critical') or rule.get('target')
                or rule.get('supply')!=use['supply'] or not power.get('found')
                or power.get('measurement') or not power.get('pair')
                or power.get('domain') not in ('AC220IT','AC240','DC24')
                or not rule.get('reset') or key not in F.names(parse(rule['reset']))
                or not rule.get('required') or origin not in F.names(parse(rule['required']))):
            continue
        additional.setdefault(use['supply'],set()).add(output)
    if not additional:return assigned,indirect,{}
    used={s['number'] for u,s in assigned}|{gate['number']}
    pool=[(None,s) for s in spec['slots'] if s['number'] not in used and s['kind']=='nc']
    for leg,slot in assigned:
        rule=model['logic'].get(leg['load'],{})
        # The complementary RESET pole already uses this local bank. The
        # commissioning report must still flag its response and common point.
        paired=any(t['load']==leg['load'] and t['kind']=='no' and t['supply']==origin
                   and t.get('branch')=='RESET' for t in indirect)
        # A common NC in a physical holding circuit replaces the two
        # complementary logical uses. The direct trip/permit must still
        # exist and the common break must dominate the entire local path.
        protected=any(model['logic'].get(t['load'],{}).get('target')==spec['actuator']
            and model['logic'][t['load']].get('role')=='permit' and t['supply']==origin
            and t['kind']=='nc' for t,_ in assigned)
        scoped=(rule.get('behavior')=='latch' and rule.get('role')=='interlock'
                and leg.get('branch')=='SET' and (paired or
                (protected and _interrupts_latch(key,leg,origin,circuits,contacts))))
        if (slot['kind']=='nc' and leg['supply']==origin and (not rule.get('critical') or scoped)
                and not rule.get('target') and rule.get('behavior','comb') in ('comb','latch')
                and rule.get('role') in ('permit','interlock','state','monitor')):
            pool.append((leg,slot))
    spare=[(u,z)for u,z in pool if z.get('pins') and z['pins'][0] and z['pins'][1]]
    if len(spare)<len(additional):return assigned,indirect,{}
    direct=list(assigned);rest=list(indirect);split_gates={}
    for rail,(leg,slot) in zip(sorted(additional),spare):
        if leg is not None:
            direct.remove((leg,slot))
            rest.append(leg)
        split_gates[rail]=dict(**slot,gate='nc',loads=sorted(additional[rail]),
             reassigned=leg['load'] if leg else None,former_supply=origin,
             critical=bool(leg and model['logic'][leg['load']].get('critical')),
             confirm=['insulation','actuation_time','fault_isolation'],approved=False)
    # A released group may cease to be direct only if the original sensing
    # channel also remains in use.
    if not any(z['supply'] not in split_gates for z in rest):return assigned,indirect,{}
    ensure(len({z['number']for z in split_gates.values()}|{gate['number']})==1+len(split_gates),
           'Контакт кнопки уже использован для питания')
    return direct,rest,split_gates

"""Typed interfaces derived from active checks. No extra parts inferred from tag names."""
from .common import ensure, pick

INPUTS=('terminal','push_no','push_nc','switch_no','switch_nc')
LOADS=('resistive','indicator','lighting','receiver')


def check_inputs(check):
    parts=check.get('operators',{})
    ensure(type(parts) is dict and set(parts)<=set(check['signals']),
           'Орган управления должен относиться к своему входу')
    for kind in parts.values():
        pick(kind,INPUTS)


def bindings(decls,selectors,bands):
    assigned={}
    reserved={s for item in selectors for s in item['signals']}|set(bands)
    for req in decls:
        for key,kind in req.get('operators',{}).items():
            ensure(key not in reserved, 'Порог или селектор уже определяет вход '+key)
            ensure(assigned.get(key,kind)==kind, 'Конфликт органов управления для '+key)
            assigned[key]=kind
    return assigned


def interfaces(history,active):
    """Each selector is one multi-position object. A timer is a function, not another coil."""
    rows=[dict(history[k]['check'],ref=k) for k in active]
    def of(kind):
        return [r for r in rows if r['kind']==kind]
    decls=of('inputs')
    selectors=of('selector')
    bands={s['signal']:s for s in of('analog')}
    operators=bindings(decls,selectors,bands)
    groups={s for row in selectors for s in row['signals']}
    parts=[]
    def put(kind,ref,ports,model,**opts):
        parts.append(dict(kind=kind,ref=ref,ports=ports,model=model,**opts))
    for r in of('supply'):
        put('source',r['ref'],['24V','0V'],'dc',mv=r['mv'],limit_ma=r['limit_ma'],
            min_mv=r['min_mv'],feed_mohm=r['feed_mohm'])
    for r in selectors:
        put('selector',r['ref'],['IN.'+key for key in r['signals']],'one_hot',signals=r['signals'])
    for key in sorted({s for r in decls for s in r['signals']}-groups):
        if key in bands:
            r=bands[key]
            put('sensor',r['ref'],['IN.'+key],'hysteresis',signal=key,units=r['units'],
                off_at=r['off_at'],on_at=r['on_at'],noise=r['noise'],tolerance=r['tolerance'])
        else:
            kind=operators.get(key,'terminal')
            base=next(r for r in decls if key in r.get('operators',{}) or key not in operators and key in r['signals'])
            put(kind,base['ref'],['IN.'+key] if kind=='terminal' else ['24V','IN.'+key],
                'logic_input' if kind=='terminal' else 'ideal_contact',signal=key)
    for r in of('function'):
        key=r['output']
        put(r.get('receiver','resistive'),r['ref'],['Y.'+key,'0V'],'dc_load',
            output=key,role=r['role'],ma=r['load_ma'])
    for r in of('pulse'):
        put('timer',r['ref'],['Y.'+r['output']],'time_window',output=r['output'])
    return parts


def inventory(m,net):
    """Electrical terminals and non-electrical function references have separate roles."""
    parts=interfaces(m['history'],m['active'])
    for name,dev in net['devices'].items():
        c=m['lib'][dev['code']]
        parts.append(dict(kind='relay',family=c['family'],model='coil_contacts',device=name,
                          code=dev['code'],ports=dev['coil'],pins=dev['pins'],groups=dev['uses']))
    return parts

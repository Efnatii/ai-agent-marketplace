"""Read-only, process-isolated engineering checks. Workers never open a project."""
from __future__ import annotations
from . import continuity,dc,formal,matrix,waves,transfers,sensors,separation
from .common import digest


def stage_inputs(m,net,rows,timers,bands=None):
    """Inputs really used by each check. Irrelevant setting changes stay local."""
    devices=net['devices']
    codes=sorted({d['code'] for d in devices.values()})
    coils={k:{j:m['lib'][k].get(j) for j in ('umin','umax','ma_typ','lower_ma','upper_ma','min_signal_mv')}for k in codes}
    nominal={k:[m['lib'][k].get(j) for j in ('operate_typ_ms','release_typ_ms','time_basis')] for k in codes}
    loads={k:v['load_ma'] for k,v in m['functions'].items()}
    roles={k:v['role'] for k,v in m['functions'].items()}
    truth=[dict(inputs=y['inputs'],expected=y['expected']) for y in rows]
    shared=digest([net,m['order'],truth])
    # For an electrically identical assignment, reordering goals does not require simulation.
    times=digest([shared,waves.delays(m,net),roles,m['settle'],m['mutex'],m['inputs']])
    return dict(pins=[shared,m['selectors'],{k:v['expr'] for k,v in m['functions'].items()},m['expected_order']],
                continuity=[shared,m['guards']],dc=[shared,coils,m['supply'],loads],waves=times,
                transfers=[times,m['guards'],m['options']['transition_limit'],coils,m['supply'],loads],
                separation=[times,nominal,m['guards'],m['options']['transition_limit'],coils,m['supply'],loads,m['separation']],
                matrix=[times,{k:v['selected'] for k,v in timers.items()}],
                **(dict(analog=[times,bands,m['successors']]) if bands else {}))


def check(m,net,rows,timers,required,stored,bands=None):
    """Evaluate missing stages. The independent rerun asks for every applicable stage."""
    out={}
    if 'pins' in required:
        pin=formal.prove_pins(m,net)
        out['pins']=dict(ok=all(s['ok'] for s in pin.values()),outputs=pin)
    if 'continuity' in required:
        out['continuity']=continuity.validate(m,net,rows)
    if 'dc' in required:
        steady=(out.get('continuity') or stored['continuity'])['normal']
        out['dc']=dc.evaluate(m,net,rows,steady)
    if 'waves' in required:
        out['waves']=waves.check(m,net,rows)
    if 'matrix' in required:
        events=out.get('waves') or stored['waves']
        cases=[matrix.joint(events,timers,p) for p in (range(2) if timers else range(1))]
        out['matrix']=dict(ok=all(q['ok'] for q in cases),modes=cases)
    if 'analog' in required:
        out['analog']=sensors.route(m,net,rows,bands)
    if 'transfers' in required:
        out['transfers']=transfers.sweep(m,net,rows,{**stored,**out})
    if 'separation' in required:
        out['separation']=separation.audit(m,net,rows,{**stored,**out})
    return out


def fault_list(entries):
    issues=[]
    for k,v in entries['pins']['outputs'].items():
        if not v['ok']:
            issues.append(dict(reason='not_equivalent',output=k,witness=v.get('witness')))
    for k in ('continuity','waves','dc','transfers'):
        if not entries[k]['ok']:
            issues+=entries[k]['issues'][:8]
    issues+=entries.get('analog',{}).get('issues',[])[:8]
    issues+=entries.get('separation',{}).get('issues',[])[:8]
    for part in entries['matrix']['modes']:
        issues+=part['issues'][:3]
    return issues

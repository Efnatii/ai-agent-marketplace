"""Two-source transfer with measured release, charging and stored energy.

This optional profile preserves the legacy 'rig'/'apparatus' schema.
Its fixed probes are never part of a role-driven field-only experiment.
"""
def capabilities(model):
    categories={v.get('category') for v in model.get('modes',{}).values()}
    measures=model.get('measures',{})
    energy=({'AC_LINE','AIR_LOAD','BUFFER','UPS_UNIT','LOAD_NAMES'}<=measures.keys() and
            {'duty','climate','grid','panel','charge'}<=categories)
    return dict(id='transfer-pair/1',rig='rig' in categories,energy=energy)


def histories(m):
    from ...panel_electric import values
    return {c.id+'_'+p.id:c.TEST=='blackout_cap' for c in values(m,'rig')
            if c.TEST.startswith('blackout') for p in values(m,'apparatus')}


def reserve_inputs(m,voltages):
    status=capabilities(m)
    if not (status['rig'] or status['energy']):return None
    fed={'EPO'}|{k for k,v in m.get('duties',{}).items() if v.get('zone')=='EPO' and v.get('domain')=='DC24'}
    rails=sorted(k for k,v in voltages.items() if v.get('source') in fed and v.get('domain')=='DC24')
    return dict(rails=rails,grid=('PRE_A','PRE_B'),enable='EPO_ARM',bus='VEP',
                cases=('CUT_','INIT_','RUN_','DARK_'))

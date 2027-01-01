"""Synthesize simultaneous residual-voltage observations, without assigning a trip setting.

The comparison unit is the as-yet-unselected limit of a pair. A reading is
the RMS norm of the difference on the same interval. The triangle bound is
sharp: distance from a far vertex is itself a possible scalar potential.
Different time windows or a broken sensing conductor invalidate the proof.
"""
from itertools import combinations


def compare(n, edges):
    distance=[[0 if i==j else n for j in range(n)]for i in range(n)]
    for i,j in edges:
        distance[i][j]=distance[j][i]=1
    for k in range(n):
        for row in distance:
            for j in range(n):
                row[j]=min(row[j],row[k]+distance[k][j])
    diameter,i,j=max((d,x,y)for x,row in enumerate(distance)for y,d in enumerate(row))
    linked=diameter<n
    # With unit thresholds every measured difference is <= 3/4.
    # For an unobserved component its potential is not bounded.
    witness=None
    if diameter>1:
        v=[d*.75 for d in distance[i]] if linked else [1.5 if d==n else 0 for d in distance[i]]
        witness=dict(pair=[i,j],potentials=v,actual=abs(v[i]-v[j]),
                     measured=max([abs(v[x]-v[y])for x,y in edges]or[0]))
    return dict(pairs=[list(e) for e in edges],count=len(edges),connected=linked,
                divisor=diameter if linked else None,
                exact=diameter==1,counterexample=witness)


def scan(n):
    if not 2<=n<=4:
        return dict(pins=n,error='unsupported_pin_count',variants=[])
    pairs=list(combinations(range(n),2))
    variants=[compare(n,q) for r in range(1,len(pairs)+1) for q in combinations(pairs,r)]
    front=[]
    for v in variants:
        if not v['connected']:continue
        if any(u['connected'] and u['count']<=v['count'] and u['divisor']<=v['divisor']
               and (u['count']<v['count'] or u['divisor']<v['divisor']) for u in variants):
            continue
        front.append(v)
    # Losing the wire upstream of all taps cannot be detected by a second
    # threshold on those same taps. This is an observability counterexample,
    # not a failure probability or a prediction of an open-circuit reading.
    blind=[dict(pin=i,downstream=[0]*n,source=[1.5 if j==i else 0 for j in range(n)]) for i in range(n)]
    return dict(pins=n,variants=variants,front=front,wire_loss=blind,
                explored=len(variants),connected=sum(v['connected'] for v in variants),
                exact=sum(v['exact'] for v in variants))


def synthesize(results):
    models={}
    channels=[]
    ports={q['id']:q for q in results.get('network',{}).get('ports',[])}
    for d in results.get('instrument_channels',[]):
        if d.get('role')!='low_voltage':continue
        pins=d['pins']
        key=str(len(pins))
        if key not in models:models[key]=scan(len(pins))
        port=ports.get(d['service'],{})
        checks=[]
        if pins!=port.get('conductors'):checks.append('port_mismatch')
        if len(set(pins))!=len(pins):checks.append('shorted_pins')
        if 'error'in models[key]:checks.append(models[key]['error'])
        if not d.get('device'):checks.append('no_supervision')
        channels.append(dict(signal=d['signal'],service=d['service'],source=d['duty'],pins=pins,
                             supervision=d['device'],model=key,refs=d['refs'],errors=checks))
    if not channels:return
    defects=sum(bool(z['errors'])for z in channels)
    return dict(models=models,channels=channels,
                conditions=['common_time_window','all_pair_limits','threshold_error','hysteresis',
                            'sample_age','independent_supply','measurement_continuity','release_delay'],
                summary=dict(channels=len(channels),invalid=defects,
                             explored=sum(d.get('explored',0)for d in models.values()),
                             exact_pairs=sum(len(q['pins'])*(len(q['pins'])-1)//2 for q in channels if not q['errors']),
                             conductors=sum(len(d['pins']) for d in channels),
                             model_only=True,approval=False))

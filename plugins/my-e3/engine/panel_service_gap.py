"""Compare the release winding request with the opening port of the same switch.

This is an observation of two electrical quantities, not a mechanical delay.
Do not infer an interlock, a required dead time or a closed contact from a tag.
"""
from . import formula as F
from .panel_service_order import spans
from .panel_holdoff import positive


def properties(model,trip,hold):
    for key,item in model.get('properties',{}).items():
        if item.get('mode','instant')!='instant' or 'unless' in item or 'cases' in item:continue
        if (trip in positive(F.normalize(F.parse(item['given'])),'|','no') and
            hold in positive(F.normalize(F.parse(item['must'])),'&','nc')):
            yield key


def overlap(pulses,enabled):
    """Compare half-open intervals including any re-energisation during the pulse."""
    pairs=[]
    for p in pulses:
        for y in enabled:
            a=max(0,p['start'],y['start'])
            b=min(p['end'],y['end'])
            if a<b:pairs.append(dict(start=a,end=b,ms=round(b-a,8)))
    return pairs


def compare(model,data,path,row):
    branch=[q for q in data.get('service_release',())if q['duty']==row['duty']]
    if len(branch)!=1:return
    q=branch[0]
    signal=q['signal']
    if signal not in data.get('frame_signals',()):return
    left=path['source']['at']
    enabled=spans(path['signal_trace'],signal,left,path['end'])
    # A winding in parallel is not used as a substitute for the declared release.
    # This is its voltage demand, not an observation of the device position.
    signal_pulse=row['events']['command']['open']
    port=row['events']['output']['open']
    lead=overlap(signal_pulse,enabled)
    out=overlap(port,enabled)
    closed=(len(port)==1 and not port[0]['pending'] and port[0]['start']>=0
            and 'routing' not in row['flags'])
    rises=[v['start']for v in enabled if closed and v['start']>=port[0]['start']]
    first=min(rises) if rises else None
    delta=round(first-port[0]['end'],8) if first is not None else None
    state=('unobserved' if not closed else 'overlap' if out else 'coincident' if delta==0
           else 'later' if delta is not None else 'no_return')
    indices=[dict(id=a['id'],owner=a['owner'],kind=a['kind'])for a in data.get('wire_contacts',())
             if a['output']==signal and a['drive']==row['signal']]
    return dict(permit=signal,command=row['signal'],duty=row['duty'],port_owner=row['output'],
                command_overlap=lead,output_overlap=out,enabled=enabled,
                properties=sorted(properties(model,row['signal'],signal)),
                related_contacts=indices,feed=q['same_supply'],measured=closed,
                state=state,return_ms=first,gap_ms=delta,off_ms=port[0]['end'] if closed else None,
                simultaneous_ms=round(sum(z['ms']for z in out),8) if closed else None,
                approval=False,mechanical_time=None,margin_verified=False)


def attach(model,data,paths):
    rows=[]
    for path in paths:
        for item in path['orders']:
            if row:=compare(model,data,path,item):
                item['release_comparison']=row
                rows.append(row)
    return dict(releases_compared=sum(x['measured'] for x in rows),
                releases_unobserved=sum(not x['measured'] for x in rows),
                release_intersections=sum(x['state']=='overlap' for x in rows),
                release_coincidences=sum(x['state']=='coincident' for x in rows))

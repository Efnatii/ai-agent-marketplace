"""Locate observed switching delays on the emitted contact paths.

Use the recorded states on both sides of the edge. A path is a witness of
continuity, not a claim that other simultaneous actions were immaterial.
"""
from collections import defaultdict

from .panel_service_energy import powered, frames, conductor_set, path_witness


def travel_time(events,case,owner,at,begin,body):
    edge=None
    on=moved=False
    for row in events.get(owner,()):
        if row['case']!=case:continue
        if row['t']>at:break
        if on!=row['conducting']:
            on=row['conducting']
            edge=row['t']
        if row['t']==at and moved!=row['moved'] and row['moved']==on and edge is not None:
            if edge<begin or row['reported']!=on:return
            delay=round(at-edge,8)
            nominal=body.get('make' if on else 'release')
            return dict(coil_ms=edge,before_ms=round(edge-begin,8),travel_ms=delay,
                        excited=on,catalog_ms=nominal,agrees=None if nominal is None else delay==nominal)
        moved=row['moved']


def explain(data,spans):
    """Annotate measured edges, leaving the original acceptance verdict intact."""
    events={c['id']:c['events'] for c in data.get('service_energy',{}).get('coils',())}
    if not events:return
    branches={c['signal']:c for c in data['circuits']}
    units={b['id']:b for b in data['bodies']}
    index=defaultdict(lambda:defaultdict(list))
    for span in spans:
        if span['end']=='met' and span['levels']:
            index[span['period']][span['until']].append(span)
    for name,trace,windings,travel,end in powered(data):
        targets=index.get(name)
        if not targets:continue
        # Only two recorded frames per target are needed. frames() reuses
        # state dictionaries, so copy the previous one before advancing.
        prev=None
        for at,following,state,positions,_,_ in frames(trace,windings,travel,end):
            if at in targets and prev:
                before=conductor_set(data,*prev)
                after=conductor_set(data,state,positions)
                for span in targets[at]:
                    changes=[]
                    for signal,level in span['levels'].items():
                        row=branches.get(signal)
                        if not row or prev[0].get(signal,False)!=bool(level) or bool(state[signal])==bool(level):continue
                        for branch,terminal in [('SET','request'),('RESET','reset'),('TRIGGER','trigger')]:
                            left,right=row.get('source'),row.get(terminal)
                            if not left or not right:continue
                            was=before[0][left]==before[0][right]
                            now=after[0][left]==after[0][right]
                            if was==now:continue
                            path=path_witness((after if now else before)[1],left,right)
                            for p in path:
                                owner=p['owner']
                                if p['via']!='pole' or owner not in positions or positions[owner]==prev[1][owner]:continue
                                closed=positions[owner]==(p['kind']=='no')
                                if closed!=now:continue
                                effect=travel_time(events,name,owner,at,span['start'],units.get(owner,{}))
                                if effect is None:continue
                                changes.append(dict(signal=signal,level=int(bool(state[signal])),branch=branch,
                                    contact=p['contact'],pins=p['pins'],owner=owner,drive=p['signal'],
                                    closed=closed,source=left,node=right,
                                    path=[q['contact'] for q in path],**effect))
                    if changes:span['switches']=changes
            prev=(state.copy(),positions.copy()) if following in targets else None
    count=sum(bool(q.get('switches')) for q in spans)
    return dict(traced=count,untraced=len(spans)-count,
                edges=sum(len(q.get('switches',())) for q in spans),
                differences=sum(z['agrees'] is False for q in spans for z in q.get('switches',())))

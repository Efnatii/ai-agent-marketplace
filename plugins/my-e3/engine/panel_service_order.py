"""Clock-domain evidence for a declared operator request on a selected operating path.

Keep zero-time logical expectations. A physical edge never changes those
expectations and a quiet opposite port cannot prove arbitration.
"""
from . import formula as F
from .common import ensure


def literals(t):
    if isinstance(t,str):yield t,True
    elif t[0]=='!' and isinstance(t[1],str):yield t[1],False
    elif t[0]=='&':
        for k in t[1:]:yield from literals(k)


def spans(trace,name,left,end):
    """Half-open high intervals, plus an explicit indication of inherited or pending states."""
    first=None
    previous=-1
    active=[]
    for tick in trace:
        t=tick['t']
        ensure(previous<=t<=end,'Событие за пределом проверки')
        previous=t
        if name not in tick['delta']:continue
        level=tick['delta'][name]
        ensure(level in (0,1),'Недостоверный уровень выхода')
        if level and first is None:first=t
        if not level and first is not None:
            if t>left and t>first:active.append(dict(start=first-left,end=t-left,width=t-first,pending=False))
            first=None
    if first is not None:
        active.append(dict(start=first-left,end=end-left,width=end-first,pending=True))
    return active


def measure(case,source,logic,timed,ports,faces,feedback):
    """Only a positive OPEN and an explicit negative CLOSE during the action are examined."""
    start=source['at']
    width=source['width']
    end=case['duration']
    states={}
    for spec in case['expect']:
        if spec['t']!=start or spec.get('until',start)<start+width-1:continue
        for name,value in literals(F.parse(spec['expr'])):
            states.setdefault(name,set()).add(value)
    rows=[]
    for q in faces:
        op=q['commands']['open'];cl=q['commands']['close']
        if states.get(op)!={True} or states.get(cl)!={False}:continue
        flags=[]
        if not q.get('routed') or not {op,cl}<=ports.keys():flags.append('routing')
        signals={}
        for scope,trace in [('reference',logic['trace']),('command',timed['trace']),
                            ('output',timed['pole_events']['terminal_trace'])]:
            pos=spans(trace,op,start,end)
            neg=spans(trace,cl,start,end)
            signals[scope]=dict(open=pos,close=neg)
            if neg:flags.append(scope+'.close')
            if len(pos)!=1 or pos[0]['start']<0 or pos[0]['pending'] or pos[0]['start']>=width:
                flags.append(scope+'.open')
        pos=signals['output']['open']
        cmd=signals['command']['open']
        on=pos[0] if len(pos)==1 else None
        demand=cmd[0] if len(cmd)==1 else None
        if on and demand and not (demand['start']<=on['start']<demand['end']<=on['end']):
            flags.append('clock_order')
        actual=[x for x in feedback if x['duty']==q['duty'] and x['action']==op]
        outcome=actual[0] if len(actual)==1 else {}
        if (outcome.get('status') not in ('arrived','already') or not on or
            outcome.get('from_button')!=on['start']):flags.append('position')
        rows.append(dict(duty=q['duty'],signal=op,opposite=cl,source=source['button'],
             common=q.get('common'),open=q.get('open'),close=q.get('close'),output=ports.get(op),
             width=width,events=signals,issue_ms=demand['start'] if demand else None,
             arrival_ms=on['start'] if on else None,release_ms=on['end'] if on and not on['pending'] else None,
             pulse_ms=on['width'] if on and not on['pending'] else None,
             status=outcome.get('status'),motion_ms=outcome.get('motion_ms'),
             result_ms=outcome['time']-start if outcome.get('time') is not None else None,
             clear=bool('routing' not in flags and not signals['output']['close']),
             flags=flags,matched=not flags,observe_ms=end-start,
             arbitration_tested=False,verified=False))
    return rows

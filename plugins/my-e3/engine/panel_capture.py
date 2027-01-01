"""Check whether a real, timed pole can pick up an actual holding coil.

The input levels are those of a replay at two coupled equipment limits.
Only the latch contact moves independently here. No earlier partial result
is promoted to a guarantee about coil, motion, cabinet or transfer times.
"""
from collections import Counter, defaultdict

from .common import ensure
from .panel_latch_trial import series


def measure(history, expected, make, release, end):
    """Compare the two possible event orders at the same timestamp."""
    if not make or not release:
        return dict(state='unknown',windows=[],complete=False)
    first=series({},history,make,release,end,contact_first=True)
    other=series({},history,make,release,end,contact_first=False) if first['ties'] else first
    def high(trace,t):
        return bool(next((level for when,level in reversed(trace) if when<=t),0))
    windows=[]
    for begin,required in expected:
        if not required:continue
        present=next((x for x in reversed(history)if x[0]<=begin),None)
        if not present or not present[2] or present[4] or not present[3]:
            windows.append(dict(begin=begin,state='path_disagreement'))
            continue
        change=next((x for x in history if x[0]>begin and (not x[2] or not x[3] or x[4])),None)
        stop=change[0] if change else end
        width=round(stop-begin,9)
        due=round(begin+make,9)
        motion=[high(t['position'],min(stop,due))for t in (first,other)]
        at_risk=bool(change and change[2] and not change[4] and high(expected,stop))
        if not change and width<make:result='horizon'
        elif not at_risk and width<=make and change:result='cancelled'
        elif motion[0]!=motion[1] or width==make:result='race'
        elif width<make and at_risk:result='lost'
        elif all(motion):result='made'
        else:result='path_disagreement'
        windows.append(dict(begin=begin,until=stop,ms=width,margin_ms=round(width-make,9),
            coil_due=due,required_after=at_risk,first=motion[0],last=motion[1],state=result))
    counts=Counter(x['state']for x in windows)
    state=next((k for k in ('path_disagreement','lost','race','horizon','made','cancelled')if counts[k]),'inactive')
    return dict(state=state,windows=windows,complete=state=='made' and set(counts)<=set(('made','cancelled')),
        first=first['position'],last=other['position'],coil=first['coil'])


def capture(data,compiled,test,signal):
    timed=data.get('integrated_timers',{}).get(signal)
    if not timed:return []
    target=timed['receiver']
    row=compiled.rows[target]
    own=compiled.parts[row['holding_contact']]
    body=next(x for x in data['bodies'] if x['id']==own['owner'])
    ensure(own['drive']==target and body['driver']==target and
           own['kind']=='no' and own['owner'] in compiled.coils and
           compiled.parts[timed['contact']]['owner']==timed['owner'],
           'Нет однозначной связи таймера с собственным контактом')
    make,back=body.get('make'),body.get('release')
    values=defaultdict(bool)
    expected=[]
    history=[]
    for step in test['trace']:
        t=step['t']
        values.update(step['delta'])
        if target in step['delta']:
            expected.append([t,int(bool(values[target]))])
        # These are the two armature positions of this one pole only. The
        # excitation is obtained from the emitted network, including gates.
        prior=values[target]
        values[target]=False
        request=compiled.conduct(target,'SET',values)
        values[target]=True
        hold=compiled.conduct(target,'SET',values)
        values[target]=prior
        ensure(not request or hold,'Подхват не может разрывать собственную цепь')
        slice_=[t,0,values[row['supply']],request,not hold,request]
        if not history or history[-1][2:]!=slice_[2:]:history.append(slice_)
    result=measure(history,expected,make,back,test['duration'])
    result.update(source=signal,sink=target,part=body['id'],article=body['article'],
        contact=own['pins'],pole=timed['pole'],make_ms=make,release_ms=back,
        gates=history,expected=expected,physical_approval=False)
    return [result]


def summarize(pairs):
    groups=[]
    for pair in pairs:
        for trial in pair.get('trials',[]):
            reviewed=[]
            for sample in trial.get('samples',[]):
                for v in sample.get('capture',[]):
                    reviewed.append((sample,v))
            if not reviewed:continue
            counts=Counter(v['state']for _,v in reviewed)
            gaps=[(w['margin_ms'],s['case'],w) for s,v in reviewed for w in v['windows']
                  if w.get('required_after') and 'margin_ms' in w]
            worst=min(gaps,key=lambda v:v[:2]) if gaps else None
            first=reviewed[0][1]
            groups.append(dict(source=pair['source'],timer=pair['sink'],sink=first['sink'],
                part=first['part'],article=first['article'],make_ms=first['make_ms'],basis=trial['basis'],
                counts=dict(counts),tested=len(reviewed),event_margin=trial['reserve_ms'],
                least_ms=worst[0] if worst else None,case=worst[1] if worst else None,
                example=worst[2] if worst else None,
                faults=sum(counts[k]for k in ('lost','race','path_disagreement')),
                coherent=sum(bool(s.get('event',{}).get('matched')) for s,_ in reviewed)))
    if not groups:return None
    return dict(groups=groups,failures=sum(x['faults'] for x in groups),approval=False,
        scope='Реальный путь через выход таймера и контакт подхвата. Учтено время катушки. '
              'Остальные аппараты следуют расчётной трассе. Совместимость границ и работа на стенде требуют подтверждения.')

"""Per-command timing evidence. Equipment envelopes, trace observations and
conditional combinations of tolerances have different meanings and units.
"""
from __future__ import annotations

from collections import Counter,defaultdict
from . import formula as F
from .panel_control import body
from .panel_sequence import simulate
from .common import ensure


def _edges(case,watch):
    # Cases encode all states relative to the initial unenergized vector.
    active={}
    output=defaultdict(list)
    for evt in case['trace']:
        for signal,value in evt['delta'].items():
            if signal not in watch:continue
            if value:
                active[signal]=evt['t']
            elif signal in active:
                output[signal].append([active.pop(signal),evt['t']])
    for signal,start in active.items():
        output[signal].append([start,None])
    return output


def _envelope(key,q,cell):
    style=q.get('behavior','comb')
    ms=q.get('delay_ms') if style in ('ton','tof','qualify','watchdog') else q.get('release_ms',1 if style=='edge' else None)
    selected=cell.get('device') if cell else None
    return dict(signal=key,kind=style,nominal=ms,source='candidate' if selected else 'formal',
                low=selected['lower'] if selected else None,high=selected['upper'] if selected else None,
                tolerance=selected['tolerance'] if selected else None,additional=selected['additional'] if selected else None,
                device=selected['device'] if selected else None,article=selected['article'] if selected else None)


def event_windows(model,data):
    cells={x['signal']:x for x in data.get('cell_plan',[])}
    timers={n:_envelope(n,q,cells.get(n))for n,q in model['logic'].items()
            if q.get('delay_ms') is not None or q.get('release_ms') is not None or q.get('behavior')=='edge'}
    rules={n:body(n,model['logic'][n])for n in timers}
    clear={n:F.parse(model['logic'][n]['reset'])for n in timers if 'reset' in model['logic'][n]}
    names={n:F.names(term) for n,term in rules.items()}
    rows=[]
    index=defaultdict(list)
    for case in data.get('scenarios',[]):
        state=dict.fromkeys(set(model['logic'])|set(model['inputs']),False)
        active={}
        falling={}
        since={}
        ready={}
        for frame in case['trace']:
            t=frame['t']
            diff=frame['delta']
            state.update(diff)
            for n,p in timers.items():
                if t and n not in diff and not names[n].intersection(diff):
                    continue
                demand=bool(F.ref(rules[n],state))
                old=ready.get(n,False)
                ready[n]=demand
                if demand and not old:since[n]=t
                elif not demand and old:falling[n]=t
                if n not in diff:continue
                style=p['kind']
                if diff[n]:
                    active[n]=t
                    if style not in ('ton','qualify','watchdog'):continue
                    a=since.get(n)
                    mode='pickup'
                else:
                    a=active.pop(n,None)
                    if style in ('ton','qualify','watchdog'):continue
                    if style=='tof':a=falling.get(n)
                    q=model['logic'][n]
                    mode='supply_loss' if q.get('supply') and not state[q['supply']] else (
                         'reset' if n in clear and F.ref(clear[n],state) else 'release' if style=='tof' else 'width')
                delta=None if a is None else t-a
                if mode in ('reset','supply_loss'):status='cancelled'
                elif delta is None:status='unobserved'
                elif p['low'] is None:status='unbounded'
                elif p['low']<=delta<=p['high']:status='inside'
                else:status='outside'
                margin=min(delta-p['low'],p['high']-delta) if status in ('inside','outside')else None
                item=dict(signal=n,case=case['id'],begin=a,end=t,kind=mode,ms=delta,low=p['low'],high=p['high'],
                          margin=round(margin,6) if margin is not None else None,status=status)
                if status=='cancelled':
                    reason=q['supply'] if mode=='supply_loss' else q['reset']
                    item['cancel']=dict(condition=reason,values={k:bool(state[k])for k in sorted(F.names(F.parse(reason)))},
                                        affected=sorted(k for k in F.names(F.parse(reason)) if k in diff))
                item['physical_approval']=False
                index[n].append(len(rows))
                rows.append(item)
        for n,t in active.items():
            if timers[n]['kind'] in ('hold','edge','latch'):
                index[n].append(len(rows))
                rows.append(dict(signal=n,case=case['id'],kind='width',begin=t,end=None,ms=case['duration']-t,
                                 status='open',low=timers[n]['low'],high=timers[n]['high'],margin=None))
    for n,slot in timers.items():
        observed=[rows[i]for i in index[n]]
        vals=[r['ms']for r in observed if r['status'] in ('inside','outside','unbounded')]
        slot.update(observed=len(observed),complete=len(vals),minimum=min(vals,default=None),maximum=max(vals,default=None),
                    results=dict(Counter(y['status']for y in observed)),refs=model['logic'][n]['refs'])
    return dict(command_windows=rows,command_limits=list(timers.values()))


def _sample(cell,limit,include_lag):
    d=cell['device']
    ms=d['nominal']+limit*(d['tolerance']+(d['additional'] if include_lag else 0))
    if d.get('buffer'):
        ms+=limit*d['buffer']['make_ms' if limit<0 else 'open_ms']
    ensure(ms>0,'Отрицательное время срабатывания за пределом модели')
    return round(ms,6)


def _test_pair(m,data,ctrl,case,sender,receiver,width,delay,starts,monitors=(),observations=None):
    # A temporary runtime takes only calculated equipment corners. It cannot
    # override a path, a coil assignment, an input or an expected outcome.
    runner={k:ctrl[k] for k in ('receivers','contacts','actions')}
    from .panel_wired import Compiled
    runner['_compiled']=Compiled(m,data)
    runner['_hardware_time']={sender:width,receiver:delay}
    test=simulate(m,runner,m['scenarios'][case['id']])
    if observations is not None:
        from .panel_order_windows import evaluate_case
        observations.extend(evaluate_case(q,test) for q in monitors if test['id'] in q['cases'])
    observed=_edges(test,{sender,receiver})
    missed=[v for v in test['checks'] if not v['passed']]
    # A transition elsewhere in the run cannot stand in for the requested
    # pulse. An earlier reset that suppresses it is reported, never ignored.
    offered={t:u for t,u in observed[sender]}
    answers=[t for t,_ in observed[receiver]]
    aligned=[dict(start=t,stop=offered.get(t),request=t in offered,expected=round(t+delay,6),
              received=t in offered and any(abs(s-t-delay)<1e-6 and (offered[t] is None or s<offered[t])
                                            for s in answers)) for t in starts]
    response=bool(aligned) and all(q['received'] for q in aligned)
    from .panel_capture import capture
    holds=capture(data,runner['_compiled'],test,receiver)
    return dict(case=case['id'],producer_ms=width,receiver_ms=delay,
                **({'capture':holds} if holds else {}),
                reserve_ms=round(width-delay,6),producer_edges=observed[sender],receiver_edges=observed[receiver],
                responded=response,baseline=case['passed'],failed=len(missed),alignment=aligned,
                replay=test.get('clock_replay'),
                first=next(iter(missed),None),missed=missed,
                transitions=[dict(t=p['t'],delta={k:v for k,v in p['delta'].items() if k in test['checked']})
                             for p in test['trace'] if not p['delta'].keys().isdisjoint(test['checked'])],
                equivalents=test.get('equivalents'),uncertain=bool(test.get('uncertain')),
                accepted=bool(width>delay and response and not missed and test['passed']))


def tandem(model,data,ctrl,contracts=()):
    """A direct hold→TON cascade is sensitive to the difference, not the sum."""
    if not data.get('cell_plan') or not data.get('scenarios'):
        return []
    cells={p['signal']:p for p in data['cell_plan']}
    rows=[]
    from .panel_timers import pairs
    for a,b in pairs(model,cells):
        src,dst=cells[a],cells[b]
        item=dict(source=a,sink=b,nominal=src['ms']-dst['ms'],status='missing',trials=[],
                  refs=sorted(set(src['refs']+dst['refs'])),
                  scope='Прямой импульс и задержка срабатывания. Разброс промежуточной цепи проверяется в двух допущениях.')
        rows.append(item)
        if not (src['device'] and dst['device']):continue
        candidates=[]
        for case in data['scenarios']:
            if not case['passed']:continue
            wave=_edges(case,{a,b})
            starts=[t for t,e in wave[a] if e is not None and e-t==src['ms'] and any(s==t+dst['ms']for s,z in wave[b])]
            if starts:candidates.append((case,starts))
        item['cases']=[case['id']for case,_ in candidates]
        owners=[q for q in contracts if q['kind']=='ownership' and
                any(r['command']in (a,b) for r in q['channels'])]
        for mode in (False,True):
            low=_sample(src,-1,mode)
            high=_sample(dst,1,mode)
            if mode and item['trials'] and item['trials'][0]['producer_ms']==low and item['trials'][0]['receiver_ms']==high:
                continue
            valid_input=low>=dst['device']['minimum']
            row=dict(basis='separate_edges' if mode else 'device_only',valid_input=valid_input,
                     producer_ms=low,receiver_ms=high,reserve_ms=round(low-high,6))
            if candidates and 'timing' in model['settings']['passes']:
                clocked=[]
                trials=[_test_pair(model,data,ctrl,case,a,b,low,high,starts,owners,clocked)
                        for case,starts in candidates]
                if owners:
                    from .panel_order_windows import conclude
                    row['ownership']=conclude(owners,clocked,model,data,ctrl,{a:low,b:high})
                from .panel_cells import pulse_spec
                from .panel_clock_replay import evaluate
                pulse=pulse_spec(model,model['logic'][a])
                threshold=pulse['values']['LIMIT'] if pulse else None
                for test in trials:
                    test.update(valid_input=valid_input,accepted=bool(valid_input and test['accepted']))
                    test['event']=evaluate(test,dst['device']['minimum'],threshold)
                worst=max(trials,key=lambda q:(not q['responded'],q['failed'],len(q['alignment'])))
                row.update(worst)
                row['samples']=trials
                row['accepted']=all(q['accepted']for q in trials)
                row['violations']=sum(not q['accepted']for q in trials)
            item['trials'].append(row)
        gaps=[x['reserve_ms'] for x in item['trials']]
        item.update(minimum=min(gaps),maximum=max(gaps),
                    status='ordering_depends' if min(gaps)<=0<max(gaps) else 'no_margin' if max(gaps)<=0 else 'positive',
                    observed=bool(candidates and 'timing'in model['settings']['passes']))
        item['verified']=all(x.get('accepted')for x in item['trials']) if item['observed'] else None
    return rows

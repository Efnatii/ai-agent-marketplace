"""Separate mechanical motion, output qualification and return indications."""
from collections import Counter,defaultdict
from .common import fields,integer,string,ensure
from .panel_windows import _edges


def check_basis(card):
    b=card['motion_basis']
    ensure(card.get('category')=='motor_drive','Профиль хода относится к моторному приводу')
    fields(b,('source','make_lt_ms','open_lt_ms'),('open_min_ms','reset_ms'))
    string(b['source'],400)
    for k in ('make_lt_ms','open_lt_ms','open_min_ms','reset_ms'):
        if k in b:integer(b[k],0 if k=='open_min_ms' else 1,10**7)
    for cmd in ('make','open'):
        step=card['limits'].get(cmd+'_ms')
        integer(step,1,10**7)
        ensure(step<b[cmd+'_lt_ms'],'Точка модели должна быть строго ниже верхней границы '+cmd)
    if 'open_min_ms' in b:
        ensure(card['require'].get('kind')=='pulse','Длительность импульса применима к импульсному приводу')


def configure(card,spec):
    ensure(card and card['category']=='motor_drive' and not card.get('verified'),
           'Для изменения нужен проектный профиль моторного привода')
    fields(spec,('make_ms','open_ms','basis'))
    prior=card.get('motion_basis')
    ensure(not prior or spec['basis']==prior,'Меняйте точки внутри закреплённого диапазона. Для новой редакции обновите основание.')
    updated=dict(card,limits=dict(card['limits'],make_ms=spec['make_ms'],open_ms=spec['open_ms']),
                 motion_basis=spec['basis'].copy() if type(spec['basis']) is dict else spec['basis'])
    check_basis(updated)
    card.update(updated)


def events(model,data):
    cards=model.get('resources',{})
    drives={name:cards[q['drive_resource']]for name,q in model.get('duties',{}).items()
            if q.get('drive_resource') in cards}
    links={n:(q['target'],q['strategy']) for n,q in model.get('logic',{}).items()
           if q.get('target') in drives and q.get('strategy') in ('open','close')}
    if not links:return []
    out=[]
    lookup={(r['case'],r['signal'],r['begin']):r for r in data.get('command_windows',())}
    for case in data.get('scenarios',()):
        emitted=_edges(case,links)
        moves=defaultdict(list)
        for x in case.get('plant_events',()):
            if x['event']=='motion' and x.get('mechanism','motor')=='motor':
                moves[x['duty'],x['close'],x['t']-x['duration']].append(x)
        for n in sorted(emitted):
            device,role=links[n]
            make=role=='close'
            what='make' if make else 'open'
            card=drives[device];cfg=card.get('limits',{});b=card.get('motion_basis',{})
            threshold=cfg.get('min_ms') if make else b.get('open_min_ms')
            if card['require'].get('kind')!='pulse':threshold=None
            upper=b.get(what+'_lt_ms')
            reset=b.get('reset_ms')
            last=None
            for start,end in emitted[n]:
                window=lookup.get((case['id'],n,start),{})
                t=end if end is not None else case['duration']
                width=t-start
                x=moves[device,make,start]
                move=x[0] if len(x)==1 else None
                duration=move['duration'] if move else None
                pulse_ok=(None if threshold is None or start==0 or end is None and width<=threshold
                          else width>threshold)
                interrupted=window.get('status')=='cancelled'
                valid=not case.get('uncertain') and case.get('equivalents',True)
                if not valid:pulse_ok=None
                reset_gap=start-last if last is not None else None
                step=cfg.get(what+'_ms')
                out.append(dict(signal=n,target=device,role=role,resource=card['id'],case=case['id'],start=start,
                    end=end,span_ms=width,complete=start>0 and end is not None,observed_from_start=start==0,
                    limit_exclusive_ms=threshold,qualification=pulse_ok,interrupted=interrupted,
                    motion_ms=duration,motion_at=move['t'] if move else None,model_ms=step,
                    earlier_than_min=duration is not None and threshold is not None and duration<=threshold,
                    short_with_motion=duration is not None and pulse_ok is False,
                    basis=b.get('source') or card['source'],rated_v=cfg.get('rated'),service_v=cfg.get('coil_v'),
                    nominal_applies=cfg.get('rated') is not None and cfg.get('coil_v')==cfg.get('rated'),
                    upper_exclusive_ms=upper,within_model_range=None if upper is None or duration is None else duration<upper,
                    repeat_gap_ms=reset_gap,reset_ms=reset,reset_confirmed=None,
                    review_repeat=bool(reset_gap is not None and reset is not None and reset_gap<reset),
                    source='computed' if 'plant_events' in case else 'external',
                    unknown=not valid,cutoff=window.get('cancel'),physical_approval=False))
                last=end
    return out


def statistics(rows):
    return dict(observations=len(rows),qualified=sum(r['qualification'] is True for r in rows),
                short=sum(r['qualification'] is False for r in rows),
                incomplete=sum(r['qualification'] is None for r in rows),roles=dict(Counter(r['role'] for r in rows)),
                calculated=sum(r['motion_ms'] is not None for r in rows),
                early=sum(r['earlier_than_min'] for r in rows),early_cut=sum(r['short_with_motion'] for r in rows),
                review_gaps=sum(r['review_repeat'] for r in rows),physical_approval=False)

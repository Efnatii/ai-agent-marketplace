"""Independent measurements on replayed edge sequences. No change to an electric path."""
from collections import defaultdict,Counter
from ...common import ensure

def runs(samples,end):
    active={};events=defaultdict(list)
    for p in samples:
        for key,value in p['delta'].items():
            if value:active.setdefault(key,p['t'])
            elif key in active:
                start=active.pop(key)
                events[key].append((start,p['t'],p['t']-start))
    for key,t in active.items():events[key].append((t,None,end-t))
    return events

def metrics(m,g):
    if not g.get('bench'):return {}
    rows=[];bins=defaultdict(list);unproved=[];harm=[];drives=defaultdict(list)
    m0=m['modes']
    for q in g['bench']:
        c=m0[q['profile']]['values'];case=m0[q['case']]['values'];s=q['id']
        tracks=runs(q['trace'],q['duration'])
        def add(label,a,z,low=None,high=None,origin='оценка',valid=True,critical=False):
            ms=None if a is None or z is None else z-a
            margin=None if ms is None or (low is None and high is None) else min(x for x in
               (ms-low if low!=None else None,high-ms if high!=None else None)if x!=None)
            fit=ms!=None and (margin==None or margin>=0)
            state='расхождение'if not valid else'опасно'if critical else'проверено'if fit and margin!=None else'измерено'if fit else'вне окна'
            item=dict(id=s,case=q['case'],kind=q['kind'],profile=q['profile'],title=label,begin=a,end=z,ms=ms,
                      minimum=low,maximum=high,margin=margin,source=origin,state=state)
            rows.append(item);bins[q['kind'],label].append(item)
        kind=q['kind']
        # The input drive is sampled in integer milliseconds. A stopped pulse has a different objective.
        abort=kind in ('stop','fire','drive_loss')
        for key,word in [('M3_CLOSE','Секция'),('M1_CLOSE','Ввод I'),('M2_CLOSE','Ввод II')]:
            for a,z,l in tracks[key]:
                a0=abort and key=='M3_CLOSE'
                add(word+(' · отзыв'if a0 else' · включение'),a,z,0 if a0 else c['ACCEPT_MS']+1,c['ACCEPT_MS']if a0 else None,
                    'Условие опыта с отменой до порога'if a0 else'ЭСМО § 4.4.1 · шаг 1 мс')
                if key=='M3_CLOSE'and not a0:
                    end=next((t for t,_,_ in tracks['Qc']if t>=a),None)
                    add('Привод до замыкания',a,end,c['DRIVE_MS'],c['DRIVE_MS'],'Расчёт по профилю привода')
                    k=next((t for t,_,_ in tracks['K']if t>=a),None)
                    request=next((t for t,_,_ in tracks['FAST_RUN']if t>=a),None)
                    add('Контактор до замыкания',request,k,c['MAKE_MS'],c['MAKE_MS'],'Расчёт по профилю контактора')
                    add('Порядок QF → KM',end,k,0,None,'Последовательность включения')
        for a,z,l in tracks['PAR']:
            # The total is a measured effect. Timer setting alone is not an upper bound on the physical process.
            add('Параллель источников',a,z,origin='Наблюдаемый интервал, предельное время требует согласования',critical=z is None)
            if z is None:unproved.append(s)
        if kind=='epo':
            a=next((a for a,z,t in tracks['EM_STOP']),None)
            off=next((z for t,z,l in tracks['LOAD']if a!=None and t<=a and (z==None or z>=a)),None)
            broken=case.get('FAULT')=='all_stuck'
            if broken:
                harm.append(dict(id=s,source=case['MODE'],event='Три отказа разрыва',detected=bool(q['terminal'].get('STILL_LIVE')),live=bool(q['terminal']['LOAD'])))
            add('EPO до снятия напряжения',a,off,0,2600-a if a is not None else None,'Контрольная точка испытания, не норматив',valid=a is not None,critical=broken)
        for k in ('M3_CLOSE','M1_CLOSE','M2_CLOSE','FAST_RUN','M3_OPEN','YV_C','EM_STOP','LOAD','VIT','VDRV','PAR','K','Qc'):
            for a,z,l in tracks[k]:
                drives[k].append([s,a,z,l])
    stats=[]
    for (kind,label),block in sorted(bins.items()):
        ok=[x for x in block if x['ms']!=None]
        lo=min(ok,key=lambda a:a['ms']) if ok else None
        hi=max(ok,key=lambda a:a['ms']) if ok else None
        stats.append(dict(kind=kind,title=label,measured=len(ok),samples=len(block),min=lo['ms']if lo else None,max=hi['ms']if hi else None,
            first=lo['id']if lo else None,last=hi['id']if hi else None,by_state=dict(Counter(a['state']for a in block))))
    wrong=[x for x in rows if x['state']in ('расхождение','вне окна')]
    return dict(time_checks=rows,time_matrix=stats,command_edges=dict(drives),known_hazards=harm,
      measured_windows=dict(samples=len(rows),deviations=len(wrong),failures=len(harm),open_intervals=unproved,
        diagnosed=all(q['live']and q['detected']for q in harm),profiles=len(set(q['profile']for q in g['bench'])),
        criterion='Расчёт по заданным точкам. Измеренная параллель не подтверждает допустимость длительности у смежника.'))

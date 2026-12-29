"""Necessary conditions, evaluated before topology enumeration.

For two valid steady input words requiring different outputs, some relay must
observe at least one changed primary input. A combinational relay network with
the same observed primary inputs cannot distinguish the two words. Enumerate
subsets of at most eight input names, not hardware implementations. A minimum
is only a relaxation: independent cheapest widths, independent lowest currents,
one relay per observed signal, no wiring loss beyond the specified minimum.
"""
from __future__ import annotations
from . import packing,timer


def key(m,facts,timers,bands):
    opt=m['options']
    return [[z['check']for z in m['active'].values()if z["check"]["kind"]=="equipment"],facts['rows'],m['functions'],m['supply'],m['hardware'],m['lib'],m['inputs'],
            m['bands'],m['pulses'],opt['timer'],opt['bands'],
            {x:opt[x] for x in ('catalog','products','families','width_mm','objectives')},
            {n:(t['ok'],t['examined'],t['ref'])for n,t in timers.items()},
            {n:(t['ok'],t['valid'],t['ref']) for n,t in bands.items()}]


def distinguish(m,rows):
    signals=m['inputs']
    words=[sum((1<<i) for i,n in enumerate(signals) if row['inputs'][n]) for row in rows]
    pairs={}
    for i,left in enumerate(words):
        for j in range(i+1,len(words)):
            diff=left^words[j]
            if diff not in pairs and rows[i]['expected']!=rows[j]['expected']:
                pairs[diff]=(i,j)
    simple=[]
    for bits in sorted(pairs,key=lambda n:(n.bit_count(),n)):
        if not any((bits&prior)==prior for prior in simple):
            simple.append(bits)
    def decode(mask):
        return [n for i,n in enumerate(signals) if (1<<i)&mask]
    constraints=[dict(changing=decode(bits),start=pairs[bits][0],end=pairs[bits][1]) for bits in simple]
    minima=[]
    for mask in sorted(range(1<<len(signals)),key=lambda n:(n.bit_count(),n)):
        if all(mask&bits for bits in simple) and not any((mask&other)==other for other in minima):
            minima.append(mask)
    return constraints,[decode(mask) for mask in minima]


def timing_window(spec,options):
    """Eliminate d in the two affine timing inequalities, in integer ms.

    For a fixed policy every end bound is unit-slope in the setting d.
    Therefore the intersection is an exact interval for this timing model.
    The simulator still checks the actual events independently.
    """
    limits=timer.check_time(spec['limits'])
    left,right=options.get('ms',limits['setting_ms'])
    priority=1 in options.get('priority',[0,1])
    result=[]
    for mode in options.get('policies',timer.POLICY):
        low,high=left,right
        constraints=[]
        for pause in (False,True):
            bound=timer.envelope(limits,mode,left,pause)
            cutoff=limits['gap_max_ms' if pause else 'normal_max_ms']
            continuous=left+limits['min_ms']+1-bound[3][4][0]
            position=left-bound[2][4][0]
            deadline=left+cutoff-bound[0][5][1]
            constraints.append(dict(mode='gap' if pause else 'normal',
                                   continuous=continuous,position=position,deadline=deadline))
            low=max(low,continuous,position)
            high=min(high,deadline)
        result.append(dict(policy=mode,low=low,high=high,stop_first=priority,
                           count=max(0,high-low+1) if priority else 0,conditions=constraints))
    return dict(ref=spec['ref'],allowed=[left,right],alternatives=result,
                count=sum(x['count'] for x in result),unit='мс')


def sensor_window(spec,options):
    """The largest possible H-L uses the smallest allowed L and largest H."""
    s={**spec,**options}
    slack=s['noise']+s['tolerance']
    low=max(s['low'][0],s['off_at']+slack)
    high=min(s['high'][1],s['on_at']-slack)
    gap=high-low
    minimum=2*slack+1
    return dict(ref=spec['ref'],low=low,high=high,minimum=minimum,gap=gap,unit=s['units'],
                ok=low<=s['low'][1] and high>=s['high'][0] and gap>=minimum)


def analyze(m,facts,timers,bands):
    rows=facts['rows']
    opts=m['options']
    dc=m['supply']
    conflicts=[]
    windows={k:timing_window(s,opts['timer'].get(k,{}))for k,s in m['pulses'].items()}
    thresholds={k:sensor_window(s,opts['bands'].get(k,{}))for k,s in m['bands'].items()}
    for target,info in windows.items():
        if not info['count'] or (target in timers and not timers[target]['ok']):
            conflicts.append(dict(reason='timer_domain',ref=info['ref'],output=target,
                                  examined=timers.get(target,{}).get('examined',0)))
    for name,info in thresholds.items():
        if not info['ok'] or (name in bands and not bands[name]['ok']):
            conflicts.append(dict(reason='sensor_domain',ref=info['ref'],input=name,valid=0))
    constraints,sets=distinguish(m,rows)
    forced={q['signal']for q in m['hardware']}
    domains={k:packing.card_candidates(m,k,opts['objectives']) for k in sorted(set(m['inputs'])|forced)}
    # Load current is specified at rated voltage. It scales down linearly for resistive loads.
    voltage=dc['min_mv']/dc['mv']
    loads=[sum(m['functions'][key]['load_ma'] for key,bit in row['expected'].items() if bit)
           for row in rows]
    width_limit=min(dc['width_mm'],opts['width_mm'])
    possibilities=[]
    for signals in sets:
        active=sorted(set(signals)|forced)
        missing=[k for k in active if not domains[k]]
        if missing:
            possibilities.append(dict(signals=active,missing=missing,feasible=False))
            continue
        floor={}
        for item in active:
            parts=[m['lib'][c]for c in domains[item]]
            floor[item]=dict(width=min(c['mm'] for c in parts),ma=min(c['ma_typ'] for c in parts))
        width=round(sum(v['width']for v in floor.values()),6)
        peaks=[]
        for i,row in enumerate(rows):
            bits=row['inputs']|row['expected']
            peaks.append((loads[i]+sum(v['ma']for key,v in floor.items() if bits[key]))*voltage)
        worst=max(range(len(peaks)),key=peaks.__getitem__)
        peak=peaks[worst]
        possibilities.append(dict(signals=active,minimum=floor,minimum_width=width,
                                  minimum_peak=round(peak,8),peak_row=worst,missing=[],
                                  feasible=width<=width_limit+1.e-7 and peak<=dc['limit_ma']+1.e-7))
    candidates=[p for p in possibilities if not p['missing']]
    width=min((v['minimum_width'] for v in candidates),default=None)
    peak=min((v['minimum_peak'] for v in candidates),default=None)
    if not candidates:
        conflicts.append(dict(reason='no_observer',signals=sorted({k for p in possibilities for k in p['missing']}),
                              demands_price='price' in opts['objectives']))
    elif not any(r['feasible'] for r in candidates):
        if width>width_limit+1.e-7:
            conflicts.append(dict(reason='width_floor',minimum=width,limit=width_limit,unit='мм',
                                  ref=dc['ref'] if width>dc['width_mm']+1.e-7 else None))
        if peak>dc['limit_ma']+1.e-7:
            conflicts.append(dict(reason='current_floor',minimum=peak,limit=dc['limit_ma'],unit='мА',
                                  ref=dc['ref']))
        if width<=width_limit+1.e-7 and peak<=dc['limit_ma']+1.e-7:
            conflicts.append(dict(reason='incompatible_floors',width_limit=width_limit,current_limit=dc['limit_ma']))
    from . import device_checks
    conflicts.extend(device_checks.conflicts(m))
    return dict(ok=not conflicts,conflicts=conflicts,minimum_width=width,minimum_peak=peak,
                timer_windows=windows,sensor_windows=thresholds,
                max_width=width_limit,max_current=dc['limit_ma'],distinguish=constraints,
                observers=possibilities,minimum_signals=min(map(len,sets),default=0),
                scope='Необходимые условия для разрешённой модели. Нижние оценки ширины и тока могут относиться к разным наборам.')

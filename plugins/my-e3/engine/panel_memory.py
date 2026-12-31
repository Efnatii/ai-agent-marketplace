"""Independent chronological audit from electrical terminal levels.

The input here is the conducting component at a cell's terminals in the
whole circuit, not the state of the memory or its output. The latter is
read only as a comparison point. Simultaneous mechanical samples stay
ordered, including multiple samples at one time and repeated states.
"""
from collections import Counter,defaultdict
from .panel_cells import pulse_spec


class Interval:
    """Reconstruct a state from the beginning and end of its active interval."""
    def __init__(self,cell):
        self.kind=cell['kind']
        self.width=cell.get('ms')
        self.needs_edge=cell.get('edge',False)
        self.prepared=False
        self.begin=None
        self.end=None
        self.high=False

    def evaluate(self,t,powered,start,cancel,trigger,offset=0):
        can_start=start and (not self.needs_edge or (trigger and self.prepared))
        self.prepared=powered and not trigger
        if not powered or cancel:
            self.begin=self.end=None
        elif self.kind in ('ton','qualify','watchdog'):
            if not start:self.begin=None
            elif self.begin is None:self.begin=t+self.width
        elif self.kind=='tof':
            if start:self.begin,self.end=t,None
            elif self.begin is not None and self.end is None:self.end=t+self.width
        elif can_start:
            self.begin=t
            self.end=None if not self.width else t+self.width+offset
        if self.end is not None and self.end<=t:self.begin=self.end=None
        previous=self.high
        self.high=self.begin is not None and t>=self.begin
        reason=None
        if self.high!=previous:
            if self.high:reason='delayed' if self.kind in ('ton','qualify','watchdog') else 'pickup'
            elif not powered:reason='loss'
            elif cancel:reason='cancel'
            elif self.kind in ('ton','qualify','watchdog'):reason='release'
            else:reason='expired'
        return self.high,reason


def check(model,cells,relays,watch,frames):
    """Check complete episodes. A constant trace is not a demonstrated pickup."""
    by_signal=defaultdict(list)
    for cid,c in relays.items():by_signal[c['driver']].append(cid)
    tracks=[]
    rows=[]
    events=[]
    cases=watch.episodes
    for name,cell in sorted(cells.items()):
        coils=sorted(by_signal[name])
        pulse=bool(pulse_spec(model,model['logic'][name]))
        counts=Counter()
        bad=0
        checked=0
        observed=set()
        evidence=[]
        for group,case,steps in cases:
            clock=Interval(cell)
            prior=None
            timeline=[]
            differences=0
            for t,state,offset in steps:
                idx,data=frames[state]
                powered,start,cancel,trigger,recorded,active=data[name]
                expected,why=clock.evaluate(t,powered,start,cancel,trigger,offset if pulse else 0)
                if why:counts[why]+=1
                ok=expected==recorded and len(active)==int(expected)*len(coils)
                observed.add(int(recorded))
                checked+=1
                if not ok:
                    bad+=1
                    differences+=1
                    if len(evidence)<8:
                        evidence.append(dict(group=group,case=case,t=t,frame=idx,expected=expected,
                                             observed=recorded,energized=active))
                current=(powered,start,cancel,trigger,expected,recorded,len(active))
                if current!=prior or not ok:
                    timeline.append([t,idx,*map(int,current),why])
                    prior=current
            if not timeline:continue
            # Keep frames within their own experiment. Equal timestamps alone
            # do not imply equal states at a mechanical transition.
            tracks.append(dict(signal=name,case=case,group=group,steps=len(steps),
                           failed=differences,offset_ms=steps[0][2] if pulse else 0,changes=timeline,end_ms=steps[-1][0]))
        row=dict(signal=name,kind=cell['kind'],ms=cell['ms'],supply=cell['supply'],
                 pair=cell['pair'],start=cell['start'],reset=cell.get('stop'),trigger=cell.get('raw'),
                 output=cell['output'],coils=coils,cases=len(cases),points=checked,
                 levels=sorted(observed),edges=dict(counts),errors=bad,first=evidence,
                 passed=not bad if checked else None,physical_approval=False)
        rows.append(row)
        events.extend(evidence[:1])
    stats=dict(cells=len(rows),coils=sum(len(r['coils']) for r in rows),
               cases=len(cases),points=sum(r['points'] for r in rows),
               coil_points=sum(r['points']*len(r['coils']) for r in rows),
               changed=sum(len(r['levels'])>1 for r in rows),errors=sum(r['errors'] for r in rows),
               failed=[r['signal']for r in rows if r['errors']],
               unknown=sorted(set(by_signal)-set(cells)),physical_approval=False,
               first=events[:4],
               scope='Уровни входов сняты с общего графа. Память восстановлена с начала каждого опыта. '
                     'Сравнены выход и питание катушек. Наблюдения не доказывают паспортное исполнение, отказоустойчивость или работу вне заданных режимов.')
    return dict(memory_scope=stats,memory_paths=rows,memory_episodes=tracks)

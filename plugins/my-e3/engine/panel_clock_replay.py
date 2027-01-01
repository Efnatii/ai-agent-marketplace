"""Replay a physical timing corner in an independent copy of the formal state machine.

The nominal reference, all source checkpoints and the incoming stimulus remain
unchanged. This read-only observer has its own timers and never schedules a
transition on the actuator. It can expose an omitted wake between two samples.
"""
from .common import ensure


class ClockReplay:
    def __init__(self,model,actual):
        from .panel_sequence import Runtime
        logic=model['logic'].copy()
        for k,ms in actual.items():
            rule=logic[k]
            key='release_ms' if rule.get('behavior')in ('hold','edge','latch')else 'delay_ms'
            ensure(ms>0 and (key in rule or rule.get('behavior')=='edge'),
                   'Не определено время модельного прибора '+k)
            logic[k]=dict(rule,**{key:ms})
        self.runtime=Runtime(dict(model,logic=logic),dict(contacts=[],receivers=[]),False)
        self.previous={}
        self.samples=0
        self.first=None
        self.actual=actual.copy()
        self.keys=sorted(logic)

    def check(self,t,update,observed):
        self.runtime.sample(t,update)
        self.samples+=1
        if self.first is None:
            diffs=[dict(signal=k,reference=int(self.runtime.context[k]),actual=int(observed.get(k,False)))
                   for k in self.keys if bool(observed.get(k,False))!=self.runtime.context[k]]
            if diffs:self.first=dict(t=t,signals=diffs[:8],count=len(diffs))

    def observe(self,t,update,observed):
        # Events exactly at the deadline are resolved together. A stop at t
        # can therefore still cancel a pickup that would occur at t.
        while self.runtime.wakes and min(self.runtime.wakes)<t:
            at=min(self.runtime.wakes)
            self.check(at,{},self.previous)
        self.check(t,update,observed)
        self.previous=observed.copy()

    def result(self):
        return dict(samples=self.samples,first=self.first,actual_ms=self.actual,
                    matched=bool(self.samples and self.first is None))


def evaluate(sample,minimum,pulse):
    rows=sample['alignment']
    complete=bool(rows and all(p['request'] and p['stop']is not None for p in rows))
    widths=[round(p['stop']-p['start'],6)for p in rows if p['request'] and p['stop'] is not None]
    shortest=min(widths) if complete else None
    strict=(shortest>pulse if pulse is not None and complete else None)
    matched=sample.get('replay',{}).get('matched')
    viable=bool(sample['responded'] and complete and shortest>=minimum and matched is True
                and (pulse is None or strict is True) and not sample.get('uncertain'))
    return dict(observed=complete,matched=matched,shortest_ms=shortest,min_input_ms=minimum,
                strict_ms=pulse,exceeds=strict,responded=sample['responded'],
                valid=viable,nominal=sample['accepted'],physical_approval=False)


def summary(couplings):
    rows=[s['event']for t in couplings for p in t.get('trials',())for s in p.get('samples',()) if 'event'in s]
    if not rows:return {}
    strict=[p for p in rows if p['strict_ms'] is not None]
    times=[x['shortest_ms'] for x in strict if x['shortest_ms'] is not None]
    return dict(experiments=len(rows),same_time=sum(p['matched'] is True for p in rows),
                responded=sum(p['responded'] for p in rows),conformant=sum(p['valid'] for p in rows),
                short_or_equal=sum(p['exceeds'] is False for p in strict),
                incomplete=sum(not p['observed'] for p in rows),minimum_ms=min(times,default=None),
                failed_nominal=sum(not p['nominal'] for p in rows),approval=False,
                scope='Выдержки выбранного сочетания применены к формальной логике и к назначенным контактам. '
                      'Контрольные точки исходного опыта показаны отдельно. Не измерение напряжения на зажимах.')

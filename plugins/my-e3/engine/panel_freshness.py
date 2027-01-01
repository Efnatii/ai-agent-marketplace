"""A receiver-owned lease. Only independently witnessed source samples renew it.

Every group is evaluated after validity, separately from the physical
safe value on loss of communication. Time is an experiment argument.
No time allowance is derived from a port name or from historical traces.
"""
import math
from .common import ensure


class Lease:
    def __init__(self,channels,limit):
        ensure(type(limit) in (int,float) and math.isfinite(limit) and limit>0,
               'Не задано положительное время актуальности сообщения')
        self.limit=limit
        self.off=dict.fromkeys(channels,False)
        self.word=self.off.copy()
        self.seq=-1
        self.captured=-1
        self.now=-1
        self.clear=True

    def read(self,now):
        ensure(type(now) in (int,float) and math.isfinite(now) and now>=0 and now>=self.now,
               'Нарушена монотонность времени приёмника')
        self.now=now
        if now-self.captured>=self.limit:self.clear=True
        return (self.off if self.clear else self.word).copy()

    def push(self,now,seq,captured,word,*,valid):
        self.read(now)
        ok=(valid is True and type(seq) is int and seq>=0 and type(captured) in (int,float)
            and math.isfinite(captured) and 0<=captured<=now and now-captured<self.limit
            and type(word) is dict and word.keys()==self.off.keys()
            and all(type(v) in (int,bool) and v in (0,1) for v in word.values()))
        if not ok:
            self.clear=True
            return False
        if seq<=self.seq or captured<=self.captured:
            if seq!=self.seq or captured!=self.captured or word!=self.word:self.clear=True
            return False
        self.seq=seq
        self.captured=captured
        self.word=word.copy()
        self.clear=False
        return True


def adversaries(frame,conduct,blocked):
    """Normalised time. t=1 is expiry, not a delay in seconds or ms."""
    unit=Lease(frame,1)
    unit.push(0,1,0,frame,valid=True)
    # Bus live, producer stale. A repeated read or write is not progress.
    for now in (.25,.5,.75,1):
        unit.push(now,1,0,frame,valid=True)
    after=conduct(unit.read(1))
    late=[s for s in blocked if after[s]]
    # A local resequencer must not be able to attest the age of remote data.
    unit.push(1.25,2,0,frame,valid=True)
    relabel=conduct(unit.read(1.25))
    # If the producer re-dates *and* re-numbers a stale sample, the consumer
    # cannot distinguish it from a genuinely new, unchanged observation.
    unit.push(1.5,3,1.5,frame,valid=True)
    lied=conduct(unit.read(1.5))
    return dict(at_expiry=late,number_only=[s for s in blocked if relabel[s]],
                false_origin=[s for s in blocked if lied[s]])


def windows(tests,card):
    """Conditional upper budget before the next *observed* edge, not a setpoint."""
    results=[]
    for key,item in sorted(tests.get('shortest',{}).items()):
        state=item['previous']
        delay=card.get('operate_max_ms' if state else 'release_max_ms')
        results.append(dict(id=key,**item,card_max_ms=delay,
          remaining_ms=round(item['ms']-delay,5) if delay is not None else None,
          includes_link=False,includes_sensor=False,includes_receiver=False,approved=False))
    return results

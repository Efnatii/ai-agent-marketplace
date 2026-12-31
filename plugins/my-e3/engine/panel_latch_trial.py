"""Local experiment for an untimed latch with one NO holding contact.

This alternative is a test instrument. It consumes a trace of electrical
conditions from the compiler. It never writes to the graph or presumes a
holding contact has actually been installed.
"""
from collections import Counter
import simpy


def series(cell,history,make,release,end,*,contact_first):
    env=simpy.Environment()
    edge=cell.get('edge')
    trace=[]
    decisions=[]
    actual=False
    energized=False
    prepared=False
    gate=False
    power=False
    reset=False
    generation=0
    due=None
    ties=0
    at={r[0] for r in history}

    def move(n,position,delay):
        nonlocal due,actual,ties
        yield env.timeout(delay)
        if env.now in at and generation==n:ties+=1
        if not contact_first:yield env.timeout(0)
        if generation==n:
            actual=position
            trace.append([env.now,int(position)])
            due=None

    def drive():
        nonlocal energized,generation,due
        new=power and not reset and (gate or actual)
        if new==energized:return
        energized=new
        decisions.append([env.now,int(energized)])
        generation+=1
        if actual==energized:due=None
        else:
            width=make if energized else release
            due=env.now+width
            env.process(move(generation,energized,width))

    def inputs():
        nonlocal power,reset,prepared,gate
        for t,_,live,request,cancel,trigger,*_ in history:
            yield env.timeout(t-env.now)
            if contact_first:yield env.timeout(0)
            power,reset=bool(live),bool(cancel)
            enabled=bool(live and not cancel and request)
            if edge:gate=enabled and bool(trigger) and (gate or prepared)
            else:gate=enabled
            prepared=bool(live and not trigger)
            drive()

    env.process(inputs())
    # No post-horizon transitions are observations.
    while env.peek()<=end:
        env.step()
    return dict(position=trace,coil=decisions,pending=due,ties=ties)


def compare(cell,history,make,back,end,ideal):
    first=series(cell,history,make,back,end,contact_first=True)
    # A mechanical transition and a change of excitation on the same tick
    # are not ordered by the observations. Re-evaluate the opposite order.
    other=series(cell,history,make,back,end,contact_first=False) if first['ties'] else first
    a,b=first['position'],other['position']
    why=None
    if a!=b:why='equal_time'
    elif ideal!=a:
        why='missing_pickup' if len([v for t,v in a if v])<len([v for t,v in ideal if v]) else 'retention'
    return dict(reason=why,ideal=ideal,physical=a,contact_last=b,coil=first['coil'],pending=first['pending'])


def assessment(cell,episodes,make,back):
    from .panel_winding import replay,contact
    counts=Counter()
    examples={}
    for row in episodes:
        steps=row['changes']
        end=row.get('end_ms',steps[-1][0])
        wave=replay(cell,steps,0)
        counts['episodes']+=1
        if not wave:continue
        counts['activated']+=1
        ideal=contact(wave,make,back,end)[0]
        trial=compare(cell,steps,make,back,end,ideal)
        reason=trial['reason']
        if trial['pending'] is not None:counts['unfinished']+=1
        if reason is None:continue
        counts[reason]+=1
        examples.setdefault(reason,dict(case=row['case'],group=row['group'],end_ms=end,**trial))
    # Short interruptions distinguish a logical reset from mechanical release.
    gap=back/2
    t=make+3
    trials=[]
    for reason,duration in [('short_start',make/2),('short_reset',gap),('short_outage',gap),
                            ('coincident',back),('long_outage',back+1)]:
        start=1
        end=t+duration+back+make+1
        off=not reason.endswith('reset')
        steps=[[0,0,1,0,0,0],[start,1,1,1,0,1],
               [start+(duration if reason=='short_start' else make+1),2,1,0,0,0]]
        if reason!='short_start':
            steps.extend([[t,3,int(not off),0,int(not off),0],[t+duration,4,1,0,0,0]])
        ideal=contact(replay(cell,steps,0),make,back,end)[0]
        trials.append(dict(test=reason,width=duration,end_ms=end,**compare(cell,steps,make,back,end,ideal)))
    return dict(counts=dict(counts),examples=examples,tests=trials,physical_approval=False,assigned=False,
                scope='Опыт с одним собственным замыкающим контактом. Подхват, развязка и возврат питания в шкафу требуют проверки.')

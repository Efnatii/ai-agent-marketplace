"""Independent input bands with hysteresis, noise and threshold uncertainty."""
import itertools

def analogue(a):
    if a is None:return dict(ok=True,kind='not_used',variants=[])
    r=[];n=a['noise'];q=a['tolerance']
    for l in range(a['low'][0],a['low'][1]+1):
        for h in range(a['high'][0],a['high'][1]+1):
            # y resets at x<=L and sets at x>=H. Offset is fixed, noise may alternate.
            sl=l-q-(a['off_at']+n);sh=(a['on_at']-n)-(h+q);sg=h-q-(l+q)-2*n
            reason=[]
            if sl<0:reason.append('off')
            if sh<0:reason.append('on')
            if sg<=0:reason.append('chatter')
            r.append(dict(low=l,high=h,ok=not reason,cause=reason,score=min(sl,sh,sg-1)))
    ok=[x for x in r if x['ok']]
    result=dict(ok=bool(ok),kind='hysteresis',variants=r,valid=len(ok))
    if ok:
        winner=min(ok,key=lambda w:(-w['score'],w['high']-w['low'],w['low']))
        paths=[]
        for a1,b1 in itertools.product((-q,q),repeat=2):
            lo=winner['low']+a1;hi=winner['high']+b1
            for state in (False,True):
                readings=[a['off_at']+n,a['on_at']-n,(hi+lo)/2,(hi+lo)/2,a['off_at']+n]
                z=state;walk=[]
                for x in readings:
                    z=False if x<=lo else True if x>=hi else z
                    walk.append(int(z))
                if walk!=[0,1,1,1,0]:raise ValueError('Не пройдено испытание гистерезиса')
                paths.append([lo,hi,state,readings,walk])
        result.update(pick=winner,paths=paths)
    return result

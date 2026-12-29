"""Paired analysis for the four orders. Recalculate from each stored observation."""
import math,statistics,random,itertools
cases=('direct','code','native','tables')
def quantile(values,q):return sorted(values)[math.ceil(len(values)*q)-1]
def summary(rows):
    med=statistics.median
    out={}
    for k in cases:
        a=[r['stats'][k] for r in rows]
        durations=[v['ms'] for v in a]
        out[k]=dict(median=round(med(durations),3),p90=quantile(durations,.9),**{x:med(p[x]for p in a) for x in ('calls','argBytes','outBytes')})
    def comp(ia,ib):
        rng=random.Random(142)
        def delta(ids):
            a,b=(med(rows[i]['stats'][x]['ms']for i in ids)for x in (ia,ib))
            return round(100*(a-b)/a,2)
        ids=range(len(rows))
        dist=[delta(rng.choices(ids,k=len(rows)))for _ in range(4000)]
        return dict(base=ia,target=ib,improvement=delta(ids),ci95=[quantile(dist,q) for q in (.025,.975)],p90Change=round(100*(out[ib]['p90']/out[ia]['p90']-1),2))
    return out,[comp(a,b)for a,b in itertools.combinations(cases,2)]

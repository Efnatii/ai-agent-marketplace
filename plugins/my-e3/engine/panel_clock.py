"""Wall time for the local server and its real build receipts. No approval or billing logic."""
from collections import Counter
from datetime import datetime
from .common import loads
from .activity import running_cost,spans


def jobs(db):
    rows=[]
    for revision,start,end,state,raw,build in db.execute(
            'SELECT revision,started,finished,state,progress,build FROM attempt ORDER BY rowid DESC'):
        p=loads(raw)
        saved=p.get('outcome',{})
        purpose='verify' if p.get('operation')=='verify' else 'reopen' if saved.get('reused_build') else 'compile'
        delta=None
        if start and end:
            left,right=datetime.fromisoformat(start).timestamp(),datetime.fromisoformat(end).timestamp()
            if right>=left:delta=dict(start=left,end=right,seconds=round(right-left,3))
        rows.append(dict(revision=revision,build=build or p.get('saved_build'),state=state,kind=purpose,
            engine=p.get('engine') or saved.get('engine'),plugin=p.get('plugin_version')or saved.get('plugin_version'),
            core=p.get('version'),stage=p.get('failed_stage')or p.get('phase'),began=start,ended=end,
            replay=saved.get('replay'),passed=saved.get('passed',saved.get('summary',{}).get('passed')),
            checked=saved.get('cold_read'),failure=p.get('failure_type'),address=p.get('location'),
            error=p.get('error'),first_conflict=p.get('first_conflict'),**(delta or {})))
    return rows


def reserve(rows,calls,engine,remaining=None,review=None):
    """Plan one last correction and build plus a final build and a fresh verification.
    Never turn missing measurements into zero, or report a typical time as a guarantee.
    """
    finished=[r for r in rows if 'seconds'in r and r.get('state')=='complete']
    parts={}
    for role,amount in (('compile',2),('verify',1)):
        available=[r for r in finished if r['kind']==role]
        same=[r for r in available if r.get('engine')==engine]
        recent=(same or available)[:5]
        parts[role]=dict(multiplier=amount,samples=len(recent),seconds=max((r['seconds']for r in recent),default=None),
                         same_engine=bool(same),builds=[r.get('build')for r in recent])
    html=[r for r in calls if r['tool'] in ('my_e3_report','my_e3_view') and r.get('category')=='ok']
    observed=max((r['end']-r['start']for r in html[-5:]),default=None)
    parts['generation']=dict(multiplier=1,seconds=round(observed,3)if observed is not None else None,
                             samples=min(5,len(html)),origin='current_server')
    parts['review']=dict(multiplier=1,seconds=review,origin='declared' if review is not None else 'unmeasured')
    missing=[k for k,q in parts.items() if q['seconds'] is None]
    floor=round(sum(q['multiplier']*q['seconds']for q in parts.values() if q['seconds']is not None),3)
    margin=round(remaining-floor,3) if remaining is not None else None
    wall=[r for r in rows if 'seconds'in r]
    errors=Counter(x['category']for x in calls if x.get('category')!='ok')
    return dict(parts=parts,remaining_s=remaining,known_s=floor,unmeasured=missing,historical=any(
        parts[role].get('samples') and not parts[role]['same_engine']for role in ('compile','verify')),
        suggested_s=None if missing else floor,margin_s=None if missing else margin,
        fits=False if margin is not None and margin<0 else None if margin is None or missing else True,
        jobs=spans(wall),attempts=len(rows),job_errors=sum(r.get('state')=='error'for r in rows),
        server=spans(calls),combined=spans(wall+calls),request_errors=dict(errors),guaranteed=False)


def report(db,name,engine,remaining=None,review=None):
    rows=jobs(db)
    return rows,reserve(rows,running_cost(name),engine,remaining,review)

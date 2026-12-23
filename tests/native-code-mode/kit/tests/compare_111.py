"""Recompute both task series from the anonymous, per-turn App Server observations.
Each block keeps the warm and cold measurement on the same process together for resampling.
"""
from statistics import median
from random import Random
from math import ceil, isfinite
from pathlib import Path
import json

ARMS=('before','after')
def paired(series):
    """Use the same paired estimator as the three-route control for both revision comparisons."""
    from benchmark_report import pair
    return {case:pair(*[[v for b in range(10) for row in series['trials']
            if row['case']==case and row['block']==b and row['arm']==arm for v in row['turns']]
            for arm in ARMS]) for case in ('kns','e7')}
def stats(pairs):
    def measure(rows):
        return 100*(1-median(v[1] for v in rows)/median(v[0] for v in rows))
    assert len(pairs) in (10,20) and all(isfinite(v) and v>0 for row in pairs for v in row)
    stride=len(pairs)//10
    groups=[pairs[i:i+stride]for i in range(0,len(pairs),stride)]
    random=Random(111)
    ci=sorted(measure([r for block in random.choices(groups,k=10) for r in block]) for _ in range(10000))
    result={arm:dict(median=round(median(p[i]for p in pairs),3),
                   p90=sorted(p[i]for p in pairs)[ceil(len(pairs)*.90)-1])for i,arm in enumerate(ARMS)}
    gain=measure(pairs)
    return dict(pairs=len(pairs),**result,gain=round(gain,3),interval=[round(x,3)for x in (ci[249],ci[9749])],
                speedup=len(pairs)==20 and gain>=15 and ci[249]>0 and result['after']['p90']<=1.1*result['before']['p90'])

def validate(turn,case):
    assert turn['passed'] and turn['requests']==2 and turn['ms']>0
    calls=turn['calls']
    assert all(q['status']=='completed' and q['duration']>=0 for q in calls)
    if case=='kns':
        assert [q['tool'] for q in calls]==['js','kompas3d_search_catalog','kompas3d_search_sdk','kompas3d_read_catalog']
        assert turn['pages']==6 and turn['item']=='template.api7-object-access' and turn['detailBytes']>0
        x={e['name']:e for e in turn['events']}
        assert len(x)==len(turn['events'])==4 and all(e['end']>=e['start']>=0 and e['bytes']>0 for e in x.values())
        a,b=x['catalog'],x['sdk']
        assert turn['overlap']==min(a['end'],b['end'])-max(a['start'],b['start'])>0
        assert x['detail']['start']>=max(a['end'],b['end']) and x['detail']['bytes']==turn['detailBytes']
    else:
        assert [q['tool']for q in calls]==['js']*11
        assert turn['rows']==turn['last']==100 and turn['unique'] and turn['amount']==56761
        assert turn['aux']=='ON' and turn['position']=='SQ-S'
        assert [x[0] for x in turn['timing']]==list(range(11))

def compare(pilot,series,old,new):
    p=series['pinned']
    assert pilot['pinned']==p and p['native']==[old,new]
    assert p['approval']=='never' and p['sandbox']=='readOnly' and p['speed']=='standard'
    assert p['model']=='openrouter/openrouter-free' and not p['inference'] and p['provider']=='local fixture'
    assert len(pilot['trials'])==4 and len(series['trials'])==40
    trials=pilot['trials']+series['trials']
    assert len({q['profile'] for q in trials})==1
    result={}
    for case in ('kns','e7'):
        assert p['inputs'][case+'-before']==p['inputs'][case+'-after']
        selected=[t for t in trials if t['case']==case]
        assert len(selected)==22
        pairs=[]; total=[]; calls=0; setup=[]
        for block in range(-1,10):
            a=[t for t in selected if t['block']==block]
            assert len(a)==2 and [x['place']for x in a]==[0,1]
            assert [x['arm']for x in a]==list(ARMS)[::(-1 if block%2 else 1)]
            a.sort(key=lambda t:ARMS.index(t['arm']))
            assert [x['engine']for x in a]==['native-ae2d98ebd8f01acb','native-2a24616c33fa7e51']
            assert [x['version']for x in a]==['1.0.10','1.0.11']
            for trial in a:
                assert trial['ok'] and trial['setupMs']>0 and trial['elapsedMs']>=sum(t['ms']for t in trial['turns'])
                assert [t['heat']for t in trial['turns']]==['cold','warm']
                for t in trial['turns']:
                    validate(t,case)
                    if block>=0:calls+=len(t['calls'])
            if block<0:continue
            total.append([t['elapsedMs']for t in a])
            setup.append([t['setupMs']for t in a])
            for i in range(2):pairs.append([t['turns'][i]['ms']for t in a])
        if case=='e7':assert len({z['match']for t in selected for z in t['turns']})==1
        result[case]=dict(turn=stats(pairs),cold=stats(pairs[::2]),warm=stats(pairs[1::2]),
                          process=stats(total),setup=stats(setup),calls=calls)
    return result
if __name__=='__main__':
    assert __debug__
    folder=Path(__file__).resolve().parents[1]/'evidence'
    pilot,series=(json.loads((folder/(n+'-111.json')).read_bytes())for n in ('pilot','pairs'))
    print(json.dumps(compare(pilot,series,*series['pinned']['native']),ensure_ascii=False,indent=2))
    print(json.dumps(paired(series),ensure_ascii=False,indent=2))

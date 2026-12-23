"""Recompute every paired measurement. Local operation, never runs a model or CAD."""
from pathlib import Path
import sys,hashlib,statistics as st, math,random,json
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def percentile(xs,p):return sorted(xs)[math.ceil(len(xs)*p)-1]
def comparison(records,case,baseline,candidate):
    def series(a):
        trials=sorted([q for q in records if q['arm']==a and q['case']==case],key=lambda q:q['block'])
        assert len(trials)==10 and [t['block']for t in trials]==list(range(10))
        return trials,[x['ms']for q in trials for x in q['turns']]
    old,x=series(baseline);new,y=series(candidate)
    assert sum(o['place']<n['place'] for o,n in zip(old,new,strict=True))==5
    assert len(x)==len(y)==20 and all(v>0 for v in x+y)
    # The unit of resampling is one connection with both the first and second turn.
    pct=[(a-b)/a for a,b in zip(x,y,strict=True)]
    r=random.Random(4373)
    sim=[st.median([pct[i]for j in r.choices(range(10),k=10)for i in (j*2,j*2+1)])for _ in range(50000)]
    low,high=[percentile(sim,q)for q in (.025,.975)]
    a90,b90=percentile(x,.9),percentile(y,.9)
    gain=st.median(pct)
    ratio=lambda a,b:round((1-b/a)*100,5)
    m=lambda x:round(st.median(x),4)
    name={'before':'1.0.9 · main','after':'1.0.10 · main','auto':'1.0.10 · auto'}
    return dict(layer='Сеансы',test='КНС V643'if case=='kns'else'Э7/AUX',control=name[baseline],target=name[candidate],
      medianBefore=m(x),medianAfter=m(y),p90Before=a90,p90After=b90,gain=round(gain*100,5),delta=-ratio(a90,b90),
      interval=[round(100*low,5),round(100*high,5)],wins=sum(v>0 for v in pct),source='evidence/paired-110.json',pairs=20,
      cold=round(100*st.median(pct[::2]),5),warm=round(100*st.median(pct[1::2]),5),
      coldTimes=[m(x[::2]),m(y[::2])],warmTimes=[m(x[1::2]),m(y[1::2])],gainOfMedians=ratio(st.median(x),st.median(y)),
      setup=[m([r['setupMs']for r in records])for records in (old,new)],passPaired=gain>=.15 and low>0 and b90/a90<=1.10,
      passed=gain>=.15 and low>0 and b90/a90<=1.10)
def validate(a):
    p=a['pinned']
    assert p['inference']==False and p['provider']=='local fixture'and p['speed']=='standard'
    assert p['approval']=='never'and p['sandbox']=='readOnly'
    assert p['native']==['598e0cbacafdcb8ce1a058e8ea89faf61cd7d7afdb18c449070f1c115e44d32b','aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5']
    for k in ['kns','e7']:assert p['inputs'][k+'-before']==p['inputs'][k+'-after']
    assert p['inputs']['e7-auto']['files']==p['inputs']['e7-after']['files']
    arms={'kns':['before','after'],'e7':['before','after','auto']}
    trials=a['trials']
    assert len(trials)==50 and len({(q['block'],q['case'],q['arm'])for q in trials})==50
    for key in arms:
        for block in range(10):
            order=[q for q in trials if q['case']==key and q['block']==block]
            assert [q['place']for q in order]==list(range(len(arms[key])))
            assert [q['arm']for q in order if q['arm']!='auto']==['before','after'][::(1 if block%2==0 else -1)]
    assert len({s['profile'] for s in trials if s['arm']=='before'})==len({s['profile'] for s in trials if s['arm']!='before'})==1
    assert len({s['engine']for s in trials})==2
    assert len({s['match']for t in trials if t['case']=='e7'for s in t['turns']})==1
    for trial in trials:
        assert trial['ok']and trial['arm']in arms[trial['case']] and trial['setupMs']>0
        assert trial['version']==('1.0.9'if trial['arm']=='before'else'1.0.10')
        assert [s['heat']for s in trial['turns']]==['cold','warm']
        for row in trial['turns']:
            assert row['passed']and row['requests']>=2 and all(c['status']=='completed'for c in row['calls'])
            if trial['case']=='kns':
                assert row['item']=='template.api7-object-access'and row['detailBytes']==11144 and row['pages']==6
                assert {v['tool']for v in row['calls']}=={'js','kompas3d_search_sdk','kompas3d_search_catalog','kompas3d_read_catalog'}
                t={s['name']:s for s in row['events']}
                assert t['detail']['start']>=max(t[k]['end']for k in ('catalog','sdk','rg'))
                assert row['overlap']==min(t[k]['end']for k in ('catalog','sdk'))-max(t[k]['start']for k in ('catalog','sdk'))
                assert t['detail']['bytes']==row['detailBytes'] and t['rg']['bytes']==43
            else:
                assert len(row['calls'])>=11 and len(row['timing'])==11 and row['amount']==56761 and row['last']==100
                assert row['position']=='SQ-S'and row['aux']=='ON' and row['unique'] and row['rows']==100
                assert [x[0]for x in row['timing']]==list(range(11))
    return dict(trials=50,turns=100,realMcpCalls=sum(len(r['calls'])for q in trials for r in q['turns']),
        knsOverlaps=sum(r['overlap']>0 for q in trials if q['case']=='kns' for r in q['turns']),
        stats=[comparison(trials,c,a,b)for c,a,b in [('kns','before','after'),('e7','before','after'),('e7','before','auto'),('e7','after','auto')]])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run with assertions enabled.')
    d=Path(__file__).resolve().parent
    f=(d.parent/'evidence/paired-110.json') if len(sys.argv)==1 else Path(sys.argv[1])
    result=validate(read(f))
    if len(sys.argv)==1:
        ref=read(f.with_name('summary-paired-110.json'))
        assert all(result[k]==ref[k]for k in result)and ref['source']==sha(f)
    print('100 ходов, вызовов MCP',result['realMcpCalls'],'проверено сравнений',len(result['stats']))
    for s in result['stats']:print(s['test'],s['control'],'->',s['target'],s['gain'],s['interval'],s['delta'],s['passed'])

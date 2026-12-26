"""Recompute the matched MCP and App Server observations. Never invokes a provider or a tool."""
from pathlib import Path
from statistics import median
import hashlib, json, math, random, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
OLD='6d6dd65baa997cec0ea4d65af2a890ea5a680aee4863d9444219222bcf1469d1'
NEW='4f3bf886124dcdf2f01ceae8a6dd0b8fea0760e17ddd9ea0b018c3bee5bcf3ac'
ENG='native-81f49bcd3a90e39e'
PREVIOUS='native-e2183f1191b2d713'
EARLY='028bba28bf313e7cc118e7ad154169daf662c8afc75e26a8df7bd4a00b18013d'
def load(f):return json.loads(f.read_bytes())
def dig(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def quantile(data,q):
    p=(len(data)-1)*q
    a=sorted(data)
    t=p%1
    return a[math.floor(p)]*(1-t)+a[math.ceil(p)]*t
def recalc(rows,field):
    left,right=[[row[k][field]['ms']for row in rows]for k in ['old','new']]
    assert all(0<v<60000 for v in left+right)
    reduction=[1-b/a for a,b in zip(left,right)]
    rng=random.Random(120)
    dist=sorted(median(rng.choices(reduction,k=len(rows)))for _ in range(10000))
    lo,hi=[quantile(dist,p)for p in (.025,.975)]
    p90=quantile(right,.9)/quantile(left,.9)-1
    delta=1-median(right)/median(left)
    def times(values):return [round(median(values),4),round(quantile(values,.9),4)]
    summary=dict(old=times(left),new=times(right),relative_median=delta,paired_median=median(reduction),
                 confidence_95=[lo,hi],p90_delta=p90,
                 faster=len(rows)>=20 and delta>=.15 and median(reduction)>=.15 and lo>0 and p90<=.10)
    if field!='gap':
        for p in ('tx','rx','calls'):
            summary[p]=[median(r[k][field][p] for r in rows)for k in ('old','new')]
    return summary
def report(root=ROOT):
    if not __debug__:raise ValueError("Run with checks enabled (no -O).")
    e=root/'evidence'
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-119.json')==OLD
    packages=load(e/'catalog-pairs-120.json')
    assert packages['inventories']==[OLD,NEW]and packages['model_turns']==0 and packages['endpoint']=='localhost'
    assert packages['count']==20==len(packages['rows']) and not packages['failures']
    versions=packages['selected']
    assert [v[0]for v in versions]==['write-excel-file','unified','mathjs','ml-matrix','prettier','highlight.js','postcss']
    assert all(v[2]=='isolated'and v[1]for v in versions)
    for i,p in enumerate(packages['rows']):
        assert p['pair']==i+1 and p['warm']==bool(i%2)and p['order']==(['old','new']if i%4<2 else['new','old'])
        for side,code,num in [('old',PREVIOUS,7),('new',ENG,1)]:
            r=p[side]
            assert r['engine']==code and r['catalog']['calls']==num and len(r['proof'])==64
    summary=recalc(packages['rows'],'catalog')
    assert summary==packages['stats'] and summary['faster'] and summary['tx'][1]<summary['tx'][0]
    names=('bridge','short','archive','gap','status','range','tail')
    def compute(rows):return {k:recalc(rows,k)for k in names}
    def initial(source,h):
        d=load(e/source)
        assert d['archive_bytes']==4194304 and d['archive_sha256']==hashlib.sha256(bytes(range(256))*16384).hexdigest()
        assert d['inventory']==dict(old=OLD,new=h) and d['provider_calls']==0 and d['policy']=='workspace-read-v1'
        assert d['script']==dig(root/'verification/bench120/compare120.py')
        assert len(d['rows'])==d['planned_pairs']==20
        for i,r in enumerate(d['rows']):
            assert r['pair']==i+1 and r['order']==(['new','old']if i%2 else ['old','new']) and r['warm']==(i%4 in(1,2))
        ok=[r for r in d['rows']if all('failure'not in r[s]for s in ['old','new'])]
        assert d['failures']==20-len(ok) and compute(ok)==d['metrics']
        return d
    assert not initial('paired-early-120.json',EARLY)['failures']
    current=initial('paired-120.json',NEW)
    extra=load(e/'paired-recovery-120.json')
    assert extra['base']==dig(e/'paired-120.json')and extra['script']==dig(root/'verification/bench120/continue120.py')
    rows=current['rows']
    missing=[(r['pair'],s)for r in rows for s in r['order']if 'failure'in r[s]]
    assert current['failures']==2 and missing==[(18,'new'),(18,'old'),(19,'old'),(19,'new')]
    assert missing==[(r['pair'],r['side'])for r in extra['attempts']]
    for row in extra['attempts']:
        assert row['afterSize']>row['initialSize'] and row['diskFreeBefore']>2**30
        rows[row['pair']-1][row['side']]=row['result']
    for row in rows:
        for side,engine in [('old',PREVIOUS),('new',ENG)]:
            rec=row[side]
            assert rec['engine']==engine and rec['warm']==row['warm']and rec['status']['calls']==1
            for k in ('range','tail'):
                assert len(rec[k]['all_ms'])==7 and median(rec[k]['all_ms'])==rec[k]['ms']
    metrics=compute(rows)
    assert metrics==extra['metrics_after_recovery']
    return {'catalog':summary,**metrics}
if __name__=='__main__':
    print('Native 1.0.19 -> 1.0.20, milliseconds. No model or desktop timing.')
    print('Catalog: 20 paired turns. Local MCP: 18 full pairs plus retries of 18 and 19.')
    for name,rec in report().items():
        print(f"{name:9} {rec['old'][0]:9.3f} -> {rec['new'][0]:9.3f}   p90 {rec['p90_delta']:+.1%}   {rec.get('rx','')}")

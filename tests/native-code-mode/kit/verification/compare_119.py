"""Recompute the 20 paired MCP measurements. Never invokes a provider or a tool."""
from pathlib import Path
from statistics import median
import hashlib, json, math, random, sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
OLD='f7113988e526261c42458858f26b13c8d518a6245483fafea46c7b1be29993e7'
CORE='128edf01bd5f9eeae0192c21c1d07160e62062eef87199aa13117b0a54b7d52a'
NEW='6d6dd65baa997cec0ea4d65af2a890ea5a680aee4863d9444219222bcf1469d1'
ENG='native-e2183f1191b2d713'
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
    rng=random.Random(119)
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
    if not __debug__:raise SystemExit('Требуется Python без -O')
    evidence=root/'evidence'
    if dig(root/'inventory.json')!=NEW:
        # Reconstruct only the files pinned by the previous manifest. Never mix measurements.
        import tempfile
        sys.path.insert(0,str(root/'tests'))
        import snapshot119
        assert dig(root/'evidence/inventory-119.json')==NEW
        with tempfile.TemporaryDirectory(prefix='native-report-119-') as temp:
            restored=Path(temp).resolve()
            snapshot119.check(root,materialize=restored)
            return report(restored)
    assert dig(evidence/'inventory-118.json')==OLD and dig(evidence/'inventory-core119.json')==CORE
    before=load(evidence/'inventory-core119.json')
    now=load(root/'inventory.json')
    # Measurement and final builds differ only by operator documentation.
    assert set(now)-set(before)=={'plugins/native-code-mode/skills/native-execution/references/guide.md'}
    expected={'plugins/native-code-mode/README.md','plugins/native-code-mode/skills/native-execution/SKILL.md'}
    assert {k for k,v in before.items() if now.get(k)!=v}==expected
    for p in expected:assert dig(evidence/('instructions-119-rc-'+Path(p).name+'.txt'))==before[p]
    for name,h in now.items():assert dig(root/name)==h,name
    data=load(evidence/'paired-119.json')
    blob=hashlib.sha256(bytes(range(256))*(4*4096)).hexdigest()
    assert data['archive_bytes']==4194304 and data['archive_sha256']==blob
    assert data['inventory']==dict(old=OLD,new=CORE) and data['provider_calls']==data['failures']==0
    assert data['script']==dig(root/'verification/bench119/compare119.py')
    assert data['policy']=='workspace-read-v1'and data['speed']=='local'
    rows=data['rows']
    assert len(rows)==data['planned_pairs']==20
    for i,row in enumerate(rows):
        assert row['pair']==i+1 and row['order']==(['new','old']if i%2 else ['old','new'])
        assert row['warm']==(i%4 in (1,2))
        for side,eng in [('old','native-0f09a30e681bd83c'),('new',ENG)]:
            shot=row[side]
            assert 'failure'not in shot and shot['engine']==eng and shot['warm']==row['warm']
            for key in ('range','tail'):
                sample=shot[key]
                assert len(sample['all_ms'])==7 and median(sample['all_ms'])==sample['ms']
            assert shot['status']['calls']==(6 if side=='old'else 1)
    metrics={k:recalc(rows,k)for k in ('bridge','short','archive','gap','status','range','tail')}
    assert metrics==data['metrics']
    assert {k for k,v in metrics.items()if v['faster']}=={'gap','range','status'}
    assert metrics['archive']['p90_delta']>.10
    return metrics
if __name__=='__main__':
    print('20 пар на локальном MCP. Длительность в мс. Ответ в байтах.')
    for name,k in report().items():
        print(f"{name:9} {k['old'][0]:9.3f} -> {k['new'][0]:9.3f}   p90 {k['p90_delta']:+.1%}   {k.get('rx','')}  {'выигрыш подтверждён' if k['faster'] else 'нет заявления об ускорении'}")

"""Compute observed medians, linearly interpolated p90 and paired bootstrap bounds."""
import hashlib,math,statistics,random,json,re
from measures_147 import percentile
CASES=('control','project','batch')
PROJECT=["bpy","Открыть файл .blend без запуска графического окна","Создать сцену Blender для рендера в Cycles","Загрузить библиотеку bpy","скульптинг в Blender без графического интерфейса","Blender как модуль Python для работы со сценой"]
EXPECTED=['julia','r','rust','lua','c','cpp','csharp','wasm','sql']
def digest(queries):return hashlib.sha256(json.dumps(queries,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def summarize(rows,queries):
    assert len(rows)==120 and {(r['index'],r['case'])for r in rows}=={(i,k)for i in range(40)for k in CASES}
    output={}
    for case in CASES:
        sample=sorted((r for r in rows if r['case']==case),key=lambda r:r['index'])
        used=PROJECT if case=='project' else queries[48:57]
        expected=['bpy']*len(PROJECT) if case=='project' else EXPECTED
        sample_hash=digest(used)
        for i,r in enumerate(sample):
            assert r['order']==('AB'if(i+CASES.index(case))%2==0 else 'BA')
            for side in 'AB':
                o=r[side]
                assert o['version']==('1.0.48'if side=='A'and case!='batch'else '1.0.49')
                assert o['queriesSha']==sample_hash and len(o['answers'])==len(expected)
                if side=='B' or case!='project':assert o['answers']==expected
                else:assert o['answers']==sample[0]['A']['answers'] and all(isinstance(s,str)and len(s)<=100 for s in o['answers'])
                assert o['matched']==sum(a==b for a,b in zip(o['answers'],expected))
                assert o['calls']==(9 if side=='A'and case=='batch'else 1)
                assert 0<o['ms']<60000 and math.isfinite(o['ms'])
                assert 0<o['argsBytes']<100000 and 0<o['cellBytes']<100000 and re.fullmatch('[a-f0-9]{64}',o['cellSha'])
            assert (r['A']['cellSha']==r['B']['cellSha'])==(case!='batch')
        record={}
        for side in 'AB':
            a=[r[side]for r in sample]
            t=[o['ms']for o in a]
            assert len(set(o['cellSha']for o in a))==1
            record[side]=dict(median=round(statistics.median(t),3),p90=round(percentile(t,.90),3),
                successful=sum(o['matched']==len(expected) for o in a),matched=a[0]['matched'],calls=a[0]['calls'],
                args=statistics.median(o['argsBytes']for o in a),cell=a[0]['cellBytes'])
        if case!='project' or record['A']['successful']==len(sample):
            rng=random.Random(149+CASES.index(case))
            def gain(v):
                return 100*(1-statistics.median(r['B']['ms']for r in v)/statistics.median(r['A']['ms']for r in v))
            gains=[gain(rng.choices(sample,k=40))for _ in range(3000)]
            record['medianSavingPercent']=round(gain(sample),2)
            record['paired95']=[round(percentile(gains,q),2)for q in (.025,.975)]
            record['p90ChangePercent']=round((record['B']['p90']/record['A']['p90']-1)*100,2)
            record['threshold']=record['medianSavingPercent']>=15 and record['paired95'][0]>0 and record['p90ChangePercent']<=10
        output[case]=record
    return output

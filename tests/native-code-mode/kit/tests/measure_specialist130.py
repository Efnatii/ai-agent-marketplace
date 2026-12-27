"""Pair two implementations of the same calculation. No model, network or Desktop timings."""
import sys,time
def ns():return time.perf_counter_ns()

def lev(x,y):
    # Two rows and common-prefix/suffix removal, same unit edit costs as RapidFuzz.
    if x==y:return 0
    k=0
    while k<min(len(x),len(y))and x[k]==y[k]:k+=1
    x,y=x[k:],y[k:]
    while x and y and x[-1]==y[-1]:x=x[:-1];y=y[:-1]
    if not x or not y:return len(x)+len(y)
    if len(x)<len(y):x,y=y,x
    prev=list(range(len(y)+1))
    for i,c in enumerate(x,1):
        row=[i]
        for j,v in enumerate(y,1):
            row.append(min(prev[j]+1,row[-1]+1,prev[j-1]+(c!=v)))
        prev=row
    return prev[-1]

def inputs(case):
    if case=='typos':
        return 'Кабель медынй ВВГ 3×2,5',['Кабель '+('медный','силовой','КВВГ','монтажный')[i%4]+' '+('ВВГ','ВВГнг','NYM')[i%3]+' '+str(1+i%7)+'×'+str(1+i%13)+',5' for i in range(1750)]+['Кабель медный ВВГ 3×2,5','', 'Кабель медынй ВВГ 3×2,5']
    if case in ('small','large'):
        from array import array
        return array('q',(i%19-9 for i in range(12 if case=='small'else 120000)))
    raise ValueError(case)

def execute(case,which,work):
    if case=='typos':
        needle,haystack=work
        if which=='library':
            from rapidfuzz.distance.Levenshtein import distance
        else:distance=lev
        return [distance(needle,item)for item in haystack]
    if which=='library':
        import numpy
        a=numpy.frombuffer(work,dtype=numpy.int64)
        return int(numpy.dot(a,a))
    return sum(v*v for v in work)

def measure(case,which):
    data=inputs(case)
    start=ns()
    answer=execute(case,which,data)
    duration=ns()-start
    import hashlib
    return dict(impl=which,ns=duration,signature=hashlib.sha256(repr(answer).encode()).hexdigest(),size=len(data[1]) if case=='typos'else len(data))

def cold(case,which):
    start=ns()
    result=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--once',case,which],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
    wall=ns()-start
    item=json.loads(result.stdout)
    return dict(item,process_ns=wall)

def main(dest):
    from importlib.metadata import version
    from statistics import median
    import hashlib,platform,random,math
    assert __debug__ and not dest.exists()
    before=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    allRows={}
    for case in ('typos','small','large'):
        for name in ('builtin','library'):
            measure(case,name)
        rows=[]
        for i in range(20):
            kind='cold' if i%4 in (0,3) else 'warm'
            order=['builtin','library'] if i%2==0 else ['library','builtin']
            results=[(cold if kind=='cold'else measure)(case,method) for method in order]
            assert len({r['signature']for r in results})==1 and all(r['ns']>0 for r in results)
            rows.append(dict(i=i,mode=kind,results=results))
        assert len({r['signature']for p in rows for r in p['results']})==1
        summary={}
        for kind,metric in [('cold','process_ns'),('cold','ns'),('warm','ns')]:
            pairs=[{r['impl']:r[metric]for r in row['results']}for row in rows if row['mode']==kind]
            assert len(pairs)==10
            body={}
            for label in ('builtin','library'):
                a=sorted(x[label]/1e6 for x in pairs)
                body[label]=dict(median_ms=round(median(a),6),p90_ms=round(a[math.ceil(.9*len(a))-1],6))
            body['wins']=sum(pair['library']<pair['builtin'] for pair in pairs)
            summary[kind+'-'+metric]=body
        allRows[case]=dict(rows=rows,summary=summary)
        print(case,[(k,[round(x[e]['median_ms'],4) for e in ('builtin','library')]) for k,x in summary.items()],flush=True)
    with dest.open('x',encoding='utf8')as out:
        json.dump(dict(script=before,kind='local-python',version=platform.python_version(),libs={k:version(k) for k in ['RapidFuzz','numpy']},desktop=False,
                       inference=False,inputs=allRows),out,ensure_ascii=False,indent=2)

if __name__=='__main__':
    import json
    if sys.argv[1]=='--once':
        print(json.dumps(measure(*sys.argv[2:])))
    else:
        from pathlib import Path
        import subprocess
        main(Path(sys.argv[1]))

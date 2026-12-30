"""Reproduce the warm, read-only Blender dependency lookup comparison on Windows."""
from pathlib import Path
from contextlib import ExitStack
import sys, json, hashlib, argparse, time, statistics, random, math
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
raw="Найти установленный Python пакет bpy для headless Blender Cycles, версию пакета и интерпретатор проекта"
first='Найти Python пакет и путь интерпретатора'
paths=['mixed','name','plain']
def summarize(data,old='1.0.54',new='1.0.55'):
    assert set(data)==set(paths)
    result={}
    for n,kind in enumerate(paths):
        rows=data[kind]
        assert len(rows)==20
        group={}
        for i,row in enumerate(rows):
            assert row['order']==([0,1]if (i+n)%2==0 else [1,0])
            assert set(row)=={'order',old,new}
        for key in [old,new]:
            for r in rows:
                t,count,size=r[key]
                assert all(type(k)is int and k>0 for k in (t,count,size))
                assert count==(2 if kind=='mixed' and key==old else 1)
            elapsed=sorted(r[key][0] for r in rows)
            group[key]=dict(median_us=statistics.median(elapsed),p90_us=elapsed[math.ceil(len(rows)*.9)-1],
                calls=sum(r[key][1]for r in rows),structured_bytes=statistics.median(r[key][2] for r in rows))
        rand=random.Random(155)
        delta=[100*(1-r[new][0]/r[old][0])for r in rows]
        boot=sorted(statistics.median(rand.choices(delta,k=20))for _ in range(10000))
        group.update(median_percent=round(statistics.median(delta),2),paired95=[round(boot[i],2)for i in (249,9749)],wins=sum(d>0 for d in delta))
        result[kind]=group
    return result

def sample(c,expected,kind):
    queries=[raw,'bpy']if kind=='mixed'else ['bpy' if kind=='name'else 'Проверить версию интерпретатора проекта']
    size=0
    start=time.perf_counter_ns()
    for i,q in enumerate(queries,1):
        val=c.run(op='help',title=first,inputs={'query':q,'project':True})
        elapsed=(time.perf_counter_ns()-start)//1000
        assert not val.get('isError')
        st=val['structuredContent']
        assert st['version']==expected and not st.get('proposal') and not st.get('projectError')
        count=len(json.dumps(st,ensure_ascii=False,separators=(',',':')).encode())
        size+=count
        pick=st.get('selection')
        if kind=='plain':
            assert not pick and st['field']['name']=='project'
            break
        if not pick:
            assert kind=='mixed'and i==1 and st['field']['name']=='project'
            continue
        assert pick['name']=='bpy'and pick['version']==package_version and Path(pick['launch']['interpreter'])==interp
        break
    else:raise AssertionError('No result')
    return [elapsed,i,size]
def measure():
    from session_client import Client
    data={}
    with ExitStack() as stack:
        clients=[stack.enter_context(Client(home,proj,p/'agent.mjs')) for p,_ in cases]
        for kind in paths:
            for c,(_,v)in zip(clients,cases):sample(c,v,kind)
        for ix in range(20):
            for offset in range(3):
                k=(ix+offset)%3
                kind=paths[k]
                order=[0,1]if (ix+k)%2==0 else [1,0]
                row={'order':order}
                for i in order:row[cases[i][1]]=sample(clients[i],cases[i][1],kind)
                data.setdefault(kind,[]).append(row)
    return data

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--base',type=Path,required=True,help='Extracted 1.0.54 kit')
    ap.add_argument('--home',type=Path,required=True,help='Dedicated local Native test profile')
    ap.add_argument('--project',type=Path,required=True,help='Project with .runtime/python and bpy')
    args=ap.parse_args()
    home=args.home.resolve(strict=True)
    proj=args.project.resolve(strict=True)
    assert home!=(Path.home()/'.codex').resolve()and not (home/'auth.json').exists()
    interp=proj/'.runtime/python/Scripts/python.exe'
    assert interp.is_file()
    metadata,=list((proj/'.runtime/python/Lib/site-packages').glob('bpy-*.dist-info/METADATA'))
    import email.parser
    package_version=email.parser.BytesHeaderParser().parsebytes(metadata.read_bytes())['Version']
    cases=[]
    for root,v,pin in [(args.base.resolve(strict=True),'1.0.54','ca23384226ecbb8d1ffbada3c76d08fdb78cf1d925d8c31534a99340a3e41ede'),(HERE.parent,'1.0.55','42812ac72889d54d94020b0deeb8a2bbbda0e57e990699161f15271f3bce8420')]:
        src=(root/'inventory.json').read_bytes()
        assert hashlib.sha256(src).hexdigest()==pin
        for k,digest in json.loads(src).items():
            assert hashlib.sha256((root/k).read_bytes()).hexdigest()==digest,k
        cases.append((root/'plugins/native-code-mode',v))
    data=measure()
    print(json.dumps({'rows':data,'summary':summarize(data)},indent=4))

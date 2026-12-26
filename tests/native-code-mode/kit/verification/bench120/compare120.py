"""Paired, real Windows stdio workloads. One launch per version in each pair.
Cold means first operation after a new bridge. Warm means one preconditioning
operation of the same class. It never means OS page-cache eviction."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
ENGINE=HERE.parent/'bench119' if HERE.parent.name=='verification' else HERE.parent/'Native-Code-Mode/verification/bench119'
sys.path.insert(0,str(ENGINE))
from control19 import *
b.B=HERE
from statistics import median
import random, math, shutil
PAYLOAD=bytes(range(256))*16384
SHORT=b.py("print(sum(i*i for i in range(101)))")
def cost(wires,ms):
    return dict(ms=round(ms,4),calls=len(wires),tx=sum(q['request']for q in wires),rx=sum(q['response']for q in wires))
def short(c):
    t=b.tick();o,r,w=raw(c,SHORT);ms=b.ms(t)
    assert o['exit_code']==0 and o['stdout']['text'].strip()=='338350'
    return cost([w],ms)
def big(c):
    command=b.py('import sys\nfor _ in range(64):sys.stdout.buffer.write(bytes(range(256))*256)\nsys.stderr.write("ok")',yield_after_ms=15000)
    t=b.tick();o,r,w=raw(c,command);ms=b.ms(t)
    assert o['exit_code']==0 and o['streams']['stdout']['bytes']==len(PAYLOAD)
    assert o['streams']['stdout']['sha256']==b.sha(PAYLOAD)
    assert o['streams']['stderr']['sha256']==b.sha(b'ok')
    return o['job_id'],cost([w],ms)
def states(c,jobs,modern):
    args=[dict(job_ids=jobs,wait_ms=0)] if modern else [dict(job_id=job_id,wait_ms=0)for job_id in jobs]
    start=b.tick()
    pairs=c.many([c.send('tools/call',b.submit_args(a,'raw'))for a in args])
    answers=[];wires=[]
    for r,w in pairs:
        assert not r.get('isError'),b.content(r)[:100]
        o=r['structuredContent'];wires.append(w)
        answers.extend(o['jobs'] if modern else [o])
    status=[(j['job_id'],j['state'],j['exit_code'])for j in answers]
    elapsed=b.ms(start)
    assert status==[(j,'completed',0)for j in jobs],status[:1]
    return cost(wires,elapsed)
def slice_bytes(c,job,modern,tail=False):
    # Give the old client the best available position even for the tail.
    n=117 if tail else 81
    data=[]
    for i in range(7):
        offset=len(PAYLOAD)-n if tail else 65532+i*20002
        opts=dict(offset=offset)
        if modern:opts=dict(tail_bytes=n)if tail else dict(offset=offset,limit_bytes=n)
        t=b.tick()
        o,r,w=raw(c,dict(job_id=job,stream='stdout',preview=False,**opts))
        p=json_link(r,'stdout')
        result=base64.b64decode(p['base64'],validate=True)[:n]
        elapsed=b.ms(t)
        assert p['offset']==offset and p['bytes']==len(PAYLOAD)and result==PAYLOAD[offset:offset+n]
        if modern:assert len(base64.b64decode(p['base64']))==n
        data.append(cost([w],elapsed))
    return {**{k:median(d[k]for d in data)for k in data[0]},'all_ms':[d['ms']for d in data]}
def measure(path,tag,warm):
    configure(path,tag)
    new=b.js(b.P/'plugin.json')['version']!='1.0.18'
    assert b.js(b.P/'plugin.json')['version'] in ('1.0.18','1.0.19','1.0.20')
    data={'engine':b.E.name, 'warm':warm}
    assert shutil.disk_usage(b.B).free>1024**3
    with b.Client(telemetry=True)as c:
        data['bridge']={**cost([c.init,c.tools],b.ms(c.start)),'tool_count':len(c.spec)}
        if warm:short(c)
        data['short']=short(c)
        # All jobs persist before their IDs return. Medium messages use the cooperative writer.
        if warm:big(c)
        job,data['archive']=big(c)
        jobs=[]
        for i in range(6):
            o,r,_=raw(c,b.py(f'print(("фрагмент {i} — таблица "*140))'))
            assert o['exit_code']==0 and 'фрагмент'in o['stdout']['text']
            jobs.append(o['job_id'])
        if warm:states(c,jobs,new)
        data['status']=states(c,jobs,new)
        data['range']=slice_bytes(c,job,new)
        data['tail']=slice_bytes(c,job,new,True)
    timing=b.js(b.HOME/'timings.json')
    idx=2+2*int(warm)
    info=timing[idx]
    assert abs(info['elapsed']-data['archive']['ms'])<max(50,.33*data['archive']['ms']),(info['elapsed'],data['archive']['ms'])
    data['gap']={'ms':round(info['maxMs'],4),'rss':info['rss'],'js_heap':info['heapUsed']}
    return data
def quantile(val,p):
    v=sorted(val);z=(len(v)-1)*p
    return v[math.floor(z)]*(1-z%1)+v[math.ceil(z)]*(z%1)
def summary(pairs,k):
    rng=random.Random(120)
    a=[p['old'][k]['ms']for p in pairs];d=[p['new'][k]['ms']for p in pairs]
    ratio=[1-y/x for x,y in zip(a,d)]
    boot=[median(rng.choices(ratio,k=len(ratio))) for _ in range(10000)]
    ci=[quantile(boot,p)for p in (.025,.975)]
    tail=quantile(d,.9)/quantile(a,.9)-1
    change=1-median(d)/median(a)
    base=lambda s:[round(median(s),4),round(quantile(s,.9),4)]
    wire={n:[median(p[tag][k][n] for p in pairs)for tag in ('old','new')] for n in ('tx','rx','calls')if n in pairs[0]['old'][k]}
    return dict(old=base(a),new=base(d),relative_median=change,paired_median=median(ratio),confidence_95=ci,p90_delta=tail,
                faster=len(a)>=20 and change>=.15 and median(ratio)>=.15 and ci[0]>0 and tail<=.10,**wire)
def compare(old,new,tag,N):
    assert __debug__ and N in (2,20) and tag.replace('-','').isalnum()
    assert b.js(old/'plugin.json')['version']in ('1.0.18','1.0.19') and b.js(new/'plugin.json')['version']=='1.0.20'
    dst=b.B/(tag+'.json')
    meta={'id':tag,'script':b.sha(Path(__file__).read_bytes()),'archive_bytes':len(PAYLOAD),'archive_sha256':b.sha(PAYLOAD),'rows':[],
          'policy':'workspace-read-v1','provider_calls':0,'speed':'local','planned_pairs':N,
          'inventory':{k:b.sha((f.parents[1]/'inventory.json').read_bytes())for k,f in [('old',old),('new',new)]},
          'host':b.sha((b.H/'packages/native/runtimes.json').read_bytes())}
    if dst.exists():
        prior=b.js(dst)
        assert all(meta[k]==prior[k] for k in meta if k!='rows')
        meta=prior
    for i in range(N):
        order=['old','new']if i%2==0 else['new','old']
        warm=i%4 in (1,2)
        row=dict(pair=i+1,warm=warm,order=order)
        if len(meta['rows'])>i:
            row=meta['rows'][i]
            assert row['warm']==warm and row['order']==order
        else:meta['rows'].append(row)
        for side in order:
            if side in row:continue
            try:row[side]=measure(new if side=='new'else old,tag+'-'+side,warm)
            except Exception as e:
                row[side]={'failure':type(e).__name__,'message':str(e)[:160]}
                if N==2:
                    b.save(tag,meta)
                    raise
            b.save(tag,meta)
    ok=[row for row in meta['rows']if all('failure'not in row[side]for side in ('old','new'))]
    meta['failures']=N-len(ok)
    if ok:
        meta['metrics']={k:summary(ok,k)for k in ['bridge','short','archive','gap','status','range','tail']}
        for key,metric in meta['metrics'].items():print(key,metric['old'],metric['new'],metric['faster'],metric.get('rx'))
    print('pairs',len(ok),'failed',N-len(ok))
    b.save(tag,meta)
    assert len(ok)==N
if __name__=='__main__':compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]))

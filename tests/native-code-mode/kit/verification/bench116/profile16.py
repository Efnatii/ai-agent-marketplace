"""A/B warm protocol latency, source reuse, no model. Keep wall times, wire bytes and the result of each request."""
import sys,os,uuid,statistics,random,math
sys.dont_write_bytecode=True
from contextlib import ExitStack
from pathlib import Path
import bench as b
from pilot import want, model, price, get
from mapped import runtime, digest

def trial(a,bvals):
    assert len(a)==len(bvals) and len(a)>0
    med=statistics.median
    p90=lambda xs:sorted(xs)[math.ceil(len(xs)*.90)-1]
    pairs=[100*(x-y)/x for x,y in zip(a,bvals)]
    rnd=random.Random(20261225)
    boot=sorted(med(rnd.choices(pairs,k=len(pairs)))for _ in range(10000))
    delta=100*(1-med(bvals)/med(a))
    tail=100*(p90(bvals)/p90(a)-1)
    return dict(n=len(a),before=round(med(a),4),after=round(med(bvals),4),
        p90=[p90(a),p90(bvals)],ratioGain=round(delta,2),pairedGain=round(med(pairs),2),p90Increase=round(tail,2),
        ci95=[round(boot[249],2),round(boot[9749],2)],wins=sum(f>0 for f in pairs),
        meetsThreshold=bool(len(a)>=20 and delta>=15 and tail<=10 and boot[249]>0))
def stats(rows):
    totals={}
    for label in dict.fromkeys(i['label']for i in rows):
        groups=[[e for e in rows if e['label']==label and e['side']==key]for key in ('old','new')]
        assert [r['i']for r in groups[0]]==[r['i']for r in groups[1]]
        assert [r['value']for r in groups[0]]==[r['value']for r in groups[1]]
        pairs=trial(*[[q['ms'] for q in g]for g in groups])
        for field in ('calls','request','response','visible'):
            pairs[field]=[statistics.median(r[field]for r in k)for k in groups]
        totals[label]=pairs
    return totals

def measure(c,name,side,i,fn,expected):
    start=b.tick()
    cases=fn()
    elapsed=b.ms(start)
    value=get(cases[-1][0])
    assert value==expected,(name,side,i,value[:100],expected)
    wire=lambda f:sum(w[f]for r,w in cases)
    visible=sum(len(b.encode([r.get('content'),r.get('structuredContent')]))for r,w in cases)
    return dict(label=name,side=side,i=i,ms=elapsed,calls=len(cases),request=wire('request'),response=wire('response'),
                visible=visible,value=value,session_ms=cases[-1][0].get('_meta',{}).get('native-execution/session-timing',{}))
class Route:
    def __init__(self,c,side,both):
        self.c,self.side=c,side
        self.current=side=='new'
        self.both=both
        self.ver=0
        self.sources={}
        self.root=uuid.uuid4().hex[:10]
    def seed(self):
        c=self.c
        t=price(0)
        r,_=c.call(b.py('native_send('+repr(t)+')',save_as='rows'))
        self.ver=r['structuredContent']['transfer']['saved']['version']
        for n in [0,720]:
            ref='r'+str(n)+self.root
            src=model(n)
            d,wire=c.call(b.py(src,load_values=['rows'],code_ref=ref))
            assert get(d)==want(t,n)
            ar='arg'+ref
            argcode=src.replace('t=native_values["rows"]','import json,sys\nt=json.loads(sys.argv[1])')
            d,wire=c.call(b.py(argcode,args=[b.encode(t).decode()],code_ref=ar))
            assert get(d)==want(t,n)
            self.sources[n]=ref,ar
        if self.both:
            for field in self.named(0).values():
                assert get(c.call(field)[0])=='0'
    def named(self,i):
        return dict(inline=b.py('print('+str(i%10)+')'),ps={'language':'powershell','code':'[Console]::WriteLine('+str(i%10)+')'},
                    bun={'language':'bun','source_type':'typescript','code':'console.log(('+str(i%10)+' as number))'},
                    node={'code':'nodeRepl.write(String('+str(i%10)+'))'})
    def one(self,name,i):
        c=self.c
        if name in ('inline','ps','bun','node'):
            item=self.named(i)[name]
            return measure(c,name,self.side,i,lambda:[c.call(item)],str(i%10))
        route,ns=name.split('-')
        n=int(ns)
        ref,ar=self.sources[n]
        replay=dict(action='rerun',ref=ref)
        t=price(i)
        def send():
            out=[]
            if route=='pinned':
                return [c.call(dict(edit=replay,**({'load_versions':{'rows':self.ver}} if self.current else {'load_values':['rows']})))]
            if route=='same':
                return [c.call(dict(edit=replay,load_values=['rows']))]
            if route=='named' and not self.current:
                z=c.call(b.py('native_send('+repr(t)+')',save_as='rows',if_version=self.ver))
                self.ver=z[0]['structuredContent']['transfer']['saved']['version']
                return [z,c.call(dict(edit=replay,load_values=['rows']))]
            if route=='args' and not self.current:
                return [c.call(dict(edit=dict(action='rerun',ref=ar),args=[b.encode(t).decode()]))]
            return [c.call(dict(edit=replay,inputs={'rows':t}))]
        return measure(c,name,self.side,i,send,want(t if route not in ('pinned','same') else price(0),n))
def run(tag,prev,pairs,both):
    assert tag.isalnum() and pairs%2==0 and __debug__
    label='pairs-'+tag
    assert not (b.B/(label+'.json')).exists()
    p=b.P
    data=dict(policy='workspace-read-v1',inference=False,clock='perf_counter_ns',engines={},rows=[],complete=False,
              scripts={i:digest(b.B/i)for i in ['profile16.py','bench.py','mapped.py','pilot.py']})
    with ExitStack() as stack:
        data['bun']=stack.enter_context(runtime())
        routes={}
        try:
            for side,plugin in [('old',prev),('new',p)]:
                b.P=plugin;b.E=next((b.P/'native-releases').iterdir())
                client=stack.enter_context(b.Client())
                data['engines'][side]=dict(name=b.E.name,server=client.version,
                    source={q.name:digest(q)for q in sorted(b.E.iterdir()) if q.suffix in ('.mjs','.py','.ps1')})
                routes[side]=Route(client,side,both)
                routes[side].seed()
            plans=(['inline','ps','bun','node'] if both else [])+[k+'-'+str(n) for k in ('same','pinned','args','named')for n in (0,720)]
            for ix,name in enumerate(plans):
                for i in range(1,pairs+1):
                    order=['new','old'] if (i+ix)%2 else ['old','new']
                    for side in order:
                        data['rows'].append(routes[side].one(name,i))
                b.save(label,data)
            data['stats']=stats(data['rows'])
            data['complete']=True
        finally:
            b.save(label,data)
    for k,v in data['stats'].items():print(k,v['before'],v['after'],v['ratioGain'],v['p90Increase'],v['ci95'],v['meetsThreshold'])
if __name__=='__main__':run(sys.argv[1],Path(sys.argv[2]),int(sys.argv[3]),'--all' in sys.argv[4:])

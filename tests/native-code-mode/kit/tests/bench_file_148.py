"""Real stock App Server. The provider is a deterministic local protocol fixture.
Keep useful work, input, and order explicit. No attempt is made to simulate LLM latency.
"""
import hashlib,contextlib,json
from local_host import pack
from roundtrip import result
from measures_148 import CASES,EXPECTED
def compare(host,plugins,work,queries,start,stop):
    assert 0<=start<stop<=120
    with contextlib.ExitStack() as stack:
        pairs={}
        for side,plugin in zip(('A','B'),plugins):
            host.native=plugin
            c,fx,tid=stack.enter_context(host.instance('native','FileGuide148'+side,work))
            pairs[side]=(c,tid)
        def one(side,name):
            ver='B' if name=='batch' else side
            separate=name=='batch'and side=='A'
            c,tid=pairs[ver]
            group=queries[0:9] if name=='intent' else queries[48:57]
            title='Определить среду для девяти файлов расчёта'
            pre='// @exec: {"yield_time_ms":60000}\nconst queries='+pack(group)+', title='+pack(title)+';\n'
            body="""const run=async inputs=>{
const r=await tools.mcp__native_js__js({title,op:'help',output_format:'raw',inputs});
const z=r.structuredContent;
if(r.isError||!z) throw Error('MCP returned no decision');
return z;
};
const choices=[],versions=new Set();
const add=x=>choices.push(x.selection?.language??(Object.keys(x.operations??{}).join(',')||'none'));
"""
            if separate:body+="""
for (const query of queries){const x=await run({query});versions.add(x.version);add(x)}
"""
            else:body+="""
const batch=await run({queries});versions.add(batch.version);batch.results.forEach(add)
"""
            src=pre+body+"text(JSON.stringify({choices,versions:[...versions]}));"
            response,calls,dt=host.run_cell(c,tid,title,src)
            v=result(response)
            assert v['versions']==['1.0.47' if ver=='A'else '1.0.48'],v
            assert len(calls)==(9 if separate else 1)
            assert all(z['status']=='completed' and z['arguments']['op']=='help'for z in calls)
            assert v['choices']==(['calc.update']*9 if name=='intent'and side=='A' else EXPECTED),v
            vector=[(v['choices'][i]==lang)for i,lang in enumerate(EXPECTED)]
            return dict(ms=round(dt,3),calls=len(calls),version=v['versions'][0],answers=v['choices'],
                matched=sum(vector),argsBytes=sum(len(pack(q['arguments']).encode())for q in calls),
                cellBytes=len(src.encode()),cellSha=hashlib.sha256(src.encode()).hexdigest(),
                queriesSha=hashlib.sha256(pack(group).encode()).hexdigest())
        for side in 'AB':one(side,'control')
        for order in range(start,stop):
            idx,pos=divmod(order,3)
            case=CASES[(idx+pos)%3]
            ab='AB' if (idx+CASES.index(case))%2==0 else 'BA'
            pair=dict(case=case,index=idx,order=ab)
            for side in ab:pair[side]=one(side,case)
            yield pair

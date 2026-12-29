"""Real stock App Server. The provider is a deterministic local protocol fixture.
Keep useful work, input, and order explicit. No attempt is made to simulate LLM latency.
"""
import hashlib,contextlib,json
from local_host import pack
from roundtrip import result
from measures_149 import EXPECTED
def balance(host,plugins,work,queries,start,stop):
    assert 0<=start<stop<=40
    with contextlib.ExitStack() as stack:
        pairs={}
        sides=list(zip(('A','B'),plugins))
        for side,plugin in (sides if start%16==0 else sides[::-1]):
            host.native=plugin
            c,fx,tid=stack.enter_context(host.instance('native','EqualFile149'+side,work))
            pairs[side]=(c,tid)
        def one(side):
            c,tid=pairs[side]
            group=queries[48:57]
            title= 'Определить среду для девяти файлов расчёта'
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
            body+="""
const batch=await run({queries});versions.add(batch.version);batch.results.forEach(add)
"""
            src=pre+body+"text(JSON.stringify({choices,versions:[...versions]}));"
            response,calls,dt=host.run_cell(c,tid,title,src)
            v=result(response)
            assert v['versions']==['1.0.48' if side=='A'else '1.0.49'],v
            assert len(calls)==1
            assert all(z['status']=='completed' and z['arguments']['op']=='help'for z in calls)
            wanted=EXPECTED
            assert len(v['choices'])==len(wanted),v
            assert v['choices']==wanted,v
            vector=[x==y for x,y in zip(v['choices'],wanted)]
            return dict(ms=round(dt,3),calls=len(calls),version=v['versions'][0],answers=v['choices'],
                matched=sum(vector),argsBytes=sum(len(pack(q['arguments']).encode())for q in calls),
                cellBytes=len(src.encode()),cellSha=hashlib.sha256(src.encode()).hexdigest(),
                queriesSha=hashlib.sha256(pack(group).encode()).hexdigest())
        for side in 'AB':one(side)
        for i in range(start,stop):
            order='BA'if i%2 else 'AB'
            row=dict(index=i,order=order)
            for s in order:row[s]=one(s)
            yield row

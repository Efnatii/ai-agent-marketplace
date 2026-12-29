"""Isolate the three observed tails. Does not replace the mixed workload or its denominator."""
from contextlib import ExitStack
from pathlib import Path
import json, sys, tempfile, time
sys.dont_write_bytecode = True
home, parent, old, new, dest = [Path(x).resolve() for x in sys.argv[1:6]]
sys.path.insert(0,str(new.parents[1]/'tests'))
import paired_146 as common
from session_client import Client, pack, digest
assert __debug__ and not (home/'auth.json').exists() and not dest.exists()
versions=['1.0.52','1.0.53']
plugins=[old,new]
def shot(client,arm):
    meta=client.run(op='profile',inputs={'limit':4})['structuredContent']
    assert meta['version']==versions[arm] and not meta['failed']
    return {k:meta[k] for k in ('startup','recent','tool_calls')}
def rows(n, keys):
    return [dict(order=[i%2,1-i%2],measurements={k:[None,None] for k in keys},internal=[None,None]) for i in range(n)]
warm=rows(60,['node','powershell'])
cold=rows(20,['open'])
with tempfile.TemporaryDirectory(dir=parent,prefix='tails-') as temp:
    w=Path(temp)
    tasks=common.tasks(w)
    with ExitStack() as stack:
        clients=[stack.enter_context(Client(home,w,p/'agent.mjs')) for p in plugins]
        for i,c in enumerate(clients):
            assert common.init(c)==versions[i]
            for k in warm[0]['measurements']:
                req,_,target=tasks[k]
                common.run(c,req,target)
        for n,r in enumerate(warm):
            sequence=list(r['measurements'])
            if (n//2)%2:sequence.reverse()
            for key in sequence:
                for arm in r['order']:
                    req,_,target=tasks[key]
                    r['measurements'][key][arm]=common.run(clients[arm],req,target)
            for arm in r['order']:
                meta=shot(clients[arm],arm)
                r['internal'][arm]=[[x['operation'],x['language'],x['ms']] for x in meta['recent'][-2:]]
    req=common.request({'query':'PowerShell Get-Content'})
    for r in cold:
        for arm in r['order']:
            t=time.perf_counter_ns()
            with Client(home,w,plugins[arm]/'agent.mjs') as c:
                first=(time.perf_counter_ns()-t)/1e6
                response=c.call(**req)
                ms=(time.perf_counter_ns()-t)/1e6
                assert response['structuredContent']['version']==versions[arm]
                r['measurements']['open'][arm]=[round(ms,3),1,len(pack(req).encode()),len(pack(response).encode())]
                r['internal'][arm]=dict(handshake=round(first,3),lookup=round(ms-first,3),**shot(c,arm)['startup'])
result=dict(versions=versions,model=False,profile='workspace-read-v1',inventory=digest(new.parents[1]/'inventory.json'),
    engines=[next((p/'native-releases').iterdir()).name for p in plugins],rows=warm,cold=cold,
    statistics={**common.stats(warm),**common.stats(cold)})
with dest.open('x',encoding='utf8') as out:
    json.dump(result,out,separators=(',',':'))
print({k:(v['median'],v['p90'],v['paired95']) for k,v in result['statistics'].items()})
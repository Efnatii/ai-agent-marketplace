"""Before/after using the same MCP requests, expected answers and data as the historical harness."""
from contextlib import ExitStack
from pathlib import Path
import json, sys, tempfile, time
sys.dont_write_bytecode = True

def bench(home, parent, old, new, dest, count):
    sys.path.insert(0, str(new.parents[1]/"tests"))
    import paired_146 as common
    from session_client import Client, digest, pack
    assert __debug__ and count in (2, 20)
    assert not dest.exists() and not (home/'auth.json').exists()
    versions = ['1.0.52', '1.0.53']
    sources = [old, new]
    engines = []
    for source in sources:
        folder, = (source/'native-releases').iterdir()
        engines.append(folder.name)
    rows = [dict(order=[i % 2, 1 - i % 2], measurements={"open":[None,None]}) for i in range(count)]
    ledger = dest.with_suffix('.jsonl')
    with ledger.open('x',encoding='utf-8') as stream, tempfile.TemporaryDirectory(dir=parent,prefix='pairs-') as temp:
        work = Path(temp)
        cases = common.tasks(work)
        def record(i, arm, case, values):
            if i >= 0:
                rows[i]['measurements'].setdefault(case,[None,None])[arm] = values
                print(pack([i,arm,case,values]),file=stream,flush=True)
        class Completion:
            def __init__(self, client):
                self.client = client
                self.invoke = client.invoke
                self.extra = [0,0,0]
            def wait(self, call):
                result = self.client.wait(call)
                job = None
                while (data := (result.get("structuredContent") or {})).get("state") in ("running","stopping"):
                    job = job or data['job_id']
                    assert job and data['job_id'] == job and self.extra[0] < 4
                    wait = dict(job_id=job, wait_ms=15000, output_format="raw", title="Дождаться текущего измерения")
                    self.extra[0] += 1
                    self.extra[1] += len(pack(wait).encode())
                    self.extra[2] += len(pack(result).encode())
                    result = self.client.call(**wait)
                return result
            def measure(self, seq, expected):
                ms, *counts = common.run(self,seq,expected)
                return [ms, *(n+m for n,m in zip(counts,self.extra))]

        def warm_trial(i, arm, client):
            for name, (a,b,want) in cases.items():
                assert a == b
                try:
                    record(i, arm, name, Completion(client).measure(a,want))
                except Exception as exc:
                    raise RuntimeError((versions[arm],name,i,str(exc)[:240])) from exc

        # Warm workers first. A broken task fails during warm-up, before collecting a series.
        with ExitStack() as stack:
            clients = [stack.enter_context(Client(home,work,s/'agent.mjs')) for s in sources]
            assert [common.init(c) for c in clients] == versions
            for arm in (1,0):
                warm_trial(-1,arm,clients[arm])
            for i,row in enumerate(rows):
                for arm in row['order']:
                    warm_trial(i,arm,clients[arm])
        # New bridge per measurement. Keep the OS cache and include initialization,
        # listing the tools and the first result, without shutdown latency.
        query = common.request({'query':'PowerShell Get-Content'})
        for i,row in enumerate(rows):
            for arm in row['order']:
                start = time.perf_counter_ns()
                with Client(home,work,sources[arm]/'agent.mjs') as client:
                    reply = client.call(**query)
                    elapsed = time.perf_counter_ns() - start
                    assert not reply.get('isError') and reply['structuredContent']['version']==versions[arm]
                    record(i,arm,'open',[round(elapsed/1e6,3),1,len(pack(query).encode()),len(pack(reply).encode())])
                    project, _, expected = cases["projects"]
                    record(i,arm,"projects_first",Completion(client).measure(project,expected))
    stats = common.stats(rows)
    for v in stats.values():
        v['p90Change'] = round((v['p90'][1]/v['p90'][0]-1)*100,2)
        v['win'] = v['improvement'] >= 15 and v['paired95'][0] > 0 and v['p90Change'] <= 10
    receipt = dict(engines=engines, versions=versions, profile='workspace-read-v1',
                   model=False, pairs=count, pilot=count<20, tasks=digest(common.__file__),
                   driver=digest(Path(__file__)), schema=2,
                   units=['ms','calls','request_bytes','response_bytes'],rows=rows,statistics=stats)
    with dest.open('x',encoding='utf8') as f:
        json.dump(receipt,f,separators=(',',':'))
    print({k:v['median'] for k,v in stats.items()})

if __name__ == '__main__':
    bench(*(Path(x).resolve() for x in sys.argv[1:6]),int(sys.argv[6]))

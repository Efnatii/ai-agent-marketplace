"""Check physical project boundaries and live metadata over the actual restricted agent."""
from pathlib import Path
import sys, json, tempfile
sys.dont_write_bytecode = True
home, parent, addon, dest = (Path(x).resolve() for x in sys.argv[1:5])
sys.path.insert(0,str(addon.parents[1]/'tests'))
from paired_146 import Client, tasks, request, NAME, digest, pack
assert __debug__ and not dest.exists()
with tempfile.TemporaryDirectory(dir=parent, prefix='project-list-') as tmp:
    root = Path(tmp)
    cases = tasks(root)
    inputs = cases['projects'][0][0]['inputs']['queries']
    folder = root/'Работа 0'
    manifest = folder/'node_modules'/NAME/'package.json'
    missing = {**inputs[0],'project':str(root/'Нет такого проекта')}
    rows = [inputs[3],missing,inputs[0],inputs[2],inputs[1]]
    checks = []
    with Client(home,root,addon/'agent.mjs') as client:
        def read(queries):
            result = client.call(**request({'queries':queries}))
            assert not result.get('isError'),str(result)[:150]
            values = result['structuredContent']['results']
            assert len(values)==len(queries)
            seen = []
            for arg,row in zip(queries,values):
                if arg==missing:
                    assert row.get('projectError') and not row.get('selection')
                    seen.append('unavailable')
                    continue
                s = row['selection']
                assert s['name']==NAME and s['launch']['project']==arg['project']
                seen.append(s['language']+'@'+s['version'])
            return seen
        a = ['bun@7.0.3','unavailable','node@2.0.1','node@7.0.3','bun@2.0.1']
        assert read(rows)==a
        checks += ['separate error','row order','scope','two runtimes per root']
        meta = json.loads(manifest.read_bytes())
        meta['version']='2.0.2'
        manifest.write_text(pack(meta),'utf8')
        b = [v.replace('2.0.1','2.0.2') for v in a]
        assert read(rows[::-1])==b[::-1]
        checks += ['local manifest changed','no stale match']
        assert read([inputs[3]]*12)==['bun@7.0.3']*12
        result = client.call(**request({'queries':[inputs[0]]*13}))
        assert result.get('isError')
        checks += ['limit accepted','over limit rejected']
    engine, = (addon/'native-releases').iterdir()
    summary = dict(checks=checks, results=[a,b], versions=['2.0.1','2.0.2','7.0.3'],
                   sources={p:digest(engine/p) for p in ('native-execution.mjs','native-project-probe.mjs','native-help-list.mjs')})
    with dest.open('x',encoding='utf8') as f:
        json.dump(summary,f)
    print(checks)
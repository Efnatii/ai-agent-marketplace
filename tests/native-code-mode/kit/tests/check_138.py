"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot137 as prior
V='1.0.38'
ENG='native-d64c5ccca751343f'
NEW='31543e481d0bc22e7dfc5372f907448ef52aca6cda235d91a90ab93e174eb197'
OLD='9d8941398a2f80feba643adb39ec75edf20d5c2b2e0d1a1c31b614a01089509b'
TRACKED=frozenset("""
README.md docs/release-1.0.38.md docs/architecture-138.md docs/verification-138.md tools/package_release.py docs/architecture-137.md
tests/check_release.py tests/check_138.py tests/snapshot137.py tests/stamp_138.py tests/measures_138.py
tests/auto138.py tests/batch138.py tests/cli_lifecycle138.py tests/harness138.py
tests/known_packages138.py tests/new_packages138.py tests/real_routes138.py
tests/catalog-wave-138.mjs tests/layout-parser-138.mjs tests/layout-tokens-138.ps1 tests/layout-view-138.mjs
tests/routes-138.mjs tests/search-eval-138.mjs tests/search-holdout-138.mjs tests/search-independent-138.mjs
tests/search-tasks-138.mjs tests/source-selection-138.mjs tests/layout-archive-138.mjs
""".split())
RECEIPTS=frozenset("""
inventory-137.json regression-138.json visual-138.json pressure-138.json operations-138.json archive-layout-138.json
engineering-138.json packages-138.json desktop-138.json desktop-live-138.json choices-138.json format-138.json widget-build-118.json
latency-138.json
preview-clean138.json commands-clean138.json injection-clean138.json marketplace-clean138.json
routes-clean138.json benchmarks-138.json coverage-138.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_138.py','evidence/release-138.json','evidence/manifest-137.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-137.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==186 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-138')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    assert verify_examples(root)
    for key in ('benchmarks','coverage'):
        v=proof(key+'-138')
        assert v['inventory']==NEW and v.get('previous',v.get('old'))==OLD and not v['inference']
    b=proof('benchmarks-138')
    assert b['method']==dig(t/'measures_138.py') and b['script']==dig(t/'reuse-136.js')
    assert b['pages']['encoding']=='o200k_base'
    for k,size in [('kns',200),('pages',160)]:
        assert b[k]['entry']==dig(plugin/'server.mjs')
        assert len(b[k]['records'])==size and all(r['ms']>0 for r in b[k]['records'])
    assert b["turns"] == 320 + b["waits"] and b["waits"] >= 0
    from measures_138 import verify as verify_measurements
    assert verify_measurements(root) == b["metrics"]
    extended = proof("latency-138")
    assert extended["inventory"] == NEW and extended["previous"] == OLD
    assert len(extended["events"]) == len(b["kns"]["records"])
    for raw, row in zip(extended["events"], b["kns"]["records"]):
        assert (raw["arm"], raw["slot"], raw["phase"]) == (row["arm"], row["connection"], row["phase"])
        sequence = raw["timeline"]
        assert set(sequence) == {"local", "catalog", "sdk", "read"}
        for role, (begin, end, duration) in sequence.items():
            assert 0 <= begin <= end <= row["ms"] + 5 and duration == row[role+"Ms"]
        tail = max(0, sequence["local"][1] - max(v[1] for k,v in sequence.items() if k != "local"))
        assert abs(tail - row["localTail"]) < .002
    compared = extended["layout"]
    assert compared["sameInput"] == 93 and len(compared["cases"]) == 93 and not compared["ignoredInputs"]
    assert all(all(item["after"].values()) for item in compared["cases"])
    assert [frame["version"] for frame in extended["frames"]] == ["1.0.37", V]
    assert all(len(frame["shots"]) == 93 for frame in extended["frames"])
    return True
def verify_examples(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    assert dig(root/'inventory.json')==NEW
    engine=plugin/'native-releases'/ENG
    catalog=load(root/'inventory.json')
    for name in ('commands','injection','marketplace','routes'):
        r=proof(name+'-clean138')
        assert r['inventory']==NEW
        if name=='commands':
            assert len(r['commands'])==22 and r['unchanged'] and not r['modelRequests']
        elif name=='injection':
            assert not r['failures'] and r['unchanged'] and len(r['rows'])==23 and not r['model_requests']
        elif name=='marketplace':
            assert r['files']==r['checkedAgain']==185 and r['unchanged'] and r['accepted'] and r['sessions']==2
            assert len(r['steps'])==5 and all(x['ok']for x in r['steps'])and r['calls']>=20
        else:
            assert r['test']==dig(t/'real_routes138.py') and r['verified'] and r['ranks']==[1]*13 and r['actions']['ref']==['42','63','42']
    m=proof('regression-138')
    assert m['inventory']==NEW and m['passed'] and len(m['suite'])==39
    for name,d in m['suite'].items():
        stats=d['summary']
        assert d['ok']and stats['tests']==stats['pass']==len(d['cases'])and not any(stats[k]for k in ('fail','skipped','todo','cancelled'))
        assert d['file']==dig(t/(name+'.mjs'))
    assert sum(d['summary']['tests']for d in m['suite'].values())==727
    assert r['inference'] is False and r['calls']==36 and len(r['boundary'])==10 and len(r['workbench'])==6
    for topic in ('choices','format','operations','engineering','packages','pressure','visual','desktop','desktop-live'):
        assert proof(topic+'-138')['inventory']==NEW
    p=proof('pressure-138')['tests']
    assert set(p)=={'final','tight'}
    assert p['final']['seed']['measured']==proof('pressure-136')['tests']['old1']['seed']['measured']==[
        ['output',{'n':64,'bytes':319701}],['archive',{'n':10698,'bytes':134196513}],
        ['view-wave',{'n':701,'bytes':4193660}]]
    for key,c in p.items():
        assert c['test']==dig(t/'capacity-calls-136.js') and c['scenario']==dig(t/'capacity-scenario-136.mjs')
        assert c['overlap']>0 and len(c['actors'])==2
        report=c['verify']
        assert report['oldOutput'] and report['oldArchive'] and report['oldTabs']
        assert c['engine']==ENG and report['ok'] and c['hard']==(key=='tight')
        if key=='tight':
            assert [r['bytes']for _,r in c['seed']['measured']]==[64*2**20,128*2**20,4*2**20]
        for a in c['actors']:
            assert a['attempts']==a['done']==58 and not a['failures'] and a['reads']==4
        released=dict(report['released'])
        assert released['output']['n']==1 and released['archive']['n']==3
    ops=proof('operations-138')
    for key,n in [('operations',6),('more',5),('runtime',4)]:
        d=ops[key]
        assert d['script']==dig(t/d['test']) and d['engine']==ENG and not d['inference'] and d['shell']==0
        assert len(d['groups'])==n and d['calls']==sum(g['count']for g in d['groups'])
        for g in d['groups']:
            for event in g['steps']:
                assert event['ok'] and event['ms']>=0
                if 'waits' in event:
                    assert type(event['waits'])is int and event['waits']>=0 and event['bytes']>=0
                else:
                    assert key=='more' and type(event['negative']) is bool
            assert sum(1+o.get('waits',0) for o in g['steps'])==g['count']
    o=ops['operations']
    declared=set(o['declared'])
    assert len(declared)==46 and declared <= {v for g in o['groups']for v in g['ops']}
    assert o['groups'][2]['facts']['missingUnitRejected']
    rt={name:f for g in ops['runtime']['groups']for name,f in g['facts'].items()}
    assert set(rt)==set('node python powershell bun typescript c cpp rust csharp wasm sql r julia octave lua matlab'.split())
    assert all(v['value']==('Native result 42' if k in ('matlab','octave') else '42') for k,v in rt.items())
    x=proof('engineering-138')
    assert x['probe']==dig(t/'proof_data_136.py')
    assert x['after']==x['checks']==len(x['rows'])==85 and x['before']==85
    assert sum(row[0] for row in x['rows'].values())==85 and all(row[1] for row in x['rows'].values())
    tested=x['examples']
    assert len(tested['calls'])==27
    assert tested['csv']==dict(total=100,withQuantity=95,missing=[63,95,96,97,100],knownSubtotal=137,unknownAtEnd=True,
                               tablePages=10,issues=5,removed=1,changed=1)
    assert tested['estimate']==dict(base='8221.3',updated='10411.5',full='10411.5',recomputed=1,reused=1)
    assert tested['review']==dict(files=2,hits=3,related=1,sources=True)
    z=proof('packages-138')
    assert z['setupTest']==dig(t/'prepare_restricted_136.py')and len(z['setup'])==10 and all(z['setup'].values())
    assert [[x['action'],x['sourceHash']] for x in z['transaction']]==[['start',OLD],['upgrade',NEW],['idempotence',NEW],['rollback',OLD],['candidate',NEW]]
    assert all(x['verified']==(180 if x['sourceHash']==OLD else 186) and x['registered']==1 for x in z['transaction'])
    for k,n in {'automatic':8,'locked':47,'novel':25,'program':11,'combined':6}.items():
        s=z['scenarios'][k]
        assert s['harness']==dig(t/'harness138.py')and s['test']==dig(t/s['testFile'])
        assert s['accepted'] and s['unchanged'] and s['version']==V and not s['inference'] and not s['shell']
        assert s['checked']==len(s['ids'])==n
    novel=z['scenarios']['novel']
    assert novel['modules']==4 and not any(x['imported'] for x in novel['restrictedImports'].values())
    assert novel['bunImports']['workspace']['imported'] and not novel['bunImports']['read-only']['imported']
    preview=proof('preview-clean138')
    assert preview['total']==2400 and preview['accepted'] and not (preview['failures'] or preview['errors'])
    ui=proof('visual-138')
    assert ui['sources']['gallery']['result']==dig(e/'preview-clean138.json')
    assert all(x['stable']for x in ui['observations']) and len(ui['observations'])==17
    assert ui['frameRace']['heightDelta']==ui['frameRace']['contentDelta']==ui['idle']['sizeChanges']==0
    assert len(ui['widths'])==6 and len(ui['interrupt'])==1
    assert {v['scale']for v in ui['widths']}=={1,1.25,1.5,2}
    for screen in ui['widths']:
        assert screen['frames']==['native','summary','first','last','closed','again','return']
    assert z['scenarios']['combined']['calls']==2 and z['scenarios']['combined']['sizes']==[12,12]
    desk = proof("desktop-138")
    assert desk["engine"] == ENG and desk["desktop"] == "Win+Tab"
    assert desk["scale"] == 1.25 and desk["preserved"] and desk["processes"] == 0
    assert desk["restored"] == 15 and desk["revisited"] == 27 and len(desk["warm"]) == 12
    assert all(row["frames"] == 1 and row["stable"] and not row["arrived"] for row in desk["warm"].values())
    scenes = desk["scenes"]
    assert len(scenes) == 46 and desk["visible"] == 1
    assert all(v["match"] and v["frames"] <= 1 for v in scenes.values())
    first = scenes["history-view-first"]
    assert first["peak"] == 1 and first["tabs"] == 35
    nav = desk["navigation"]
    assert all(x["range"] and x["controls"] == 1 for x in nav.values())
    assert nav["unfold-all"]["last"] and not nav["fold-part"]["last"]
    assert nav["unfold-all"]["height"] > nav["fold-part"]["height"] == nav["tab10-tail"]["height"]
    live = proof("desktop-live-138")
    assert live["app"] == desk["app"] and live["cli"] == desk["cli"] and live["engine"] == ENG
    assert live["unchanged"] and not live["inference"] and live["requests"] == 18
    assert len(live["images"]) == 55 and live["results"] == len(live["actions"]) == 9
    assert set(live["actions"]) == {"dict","loop","fix","format","libs","batch","job","problem","table"}
    assert all(r["confirmed"] and r["checks"] for r in live["actions"].values())
    archived = proof("archive-layout-138")
    assert archived["test"] == dig(t / "layout-archive-138.mjs") and archived["engine"] == ENG
    assert len(archived["matrix"]) == 17 and sum(len(row["fields"]) for row in archived["matrix"]) == 65
    for row in archived["matrix"][:7]:
        assert row["priorArchiveFormatted"] is False
        assert all(x["changed"] and x["tokens"] and x["clean"] for x in row["fields"].values())
        page = row["long"]
        assert page["pages"] >= 2 and page["maxChars"] <= 24576 and page["controls"] == 1
        assert all(page[k] for k in ("layout", "copy", "previewCopy", "highlighted"))
    for row in archived["matrix"][7:]:
        assert all(row['fields'][k]['clean'] and (row["language"] == "ansi" or row["fields"][k]["tokens"])
                   for k in ("output", "archive", "extra"))
    layout = proof("format-138")
    assert layout["test"] == dig(t/"layout-view-138.mjs") and layout["engine"] == ENG
    assert layout["guards"] and len(layout["parser"]) == 92 and all(x["ok"] for x in layout["parser"])
    assert len(layout["matrix"]) == 93 and all(all(x["checks"].values()) for x in layout["matrix"])
    assert len(layout["original"]) == 31
    raw = [x for x in layout["original"].values() if x["kind"] == "raw_view"]
    assert len(raw) == 9 and all(x["exact"] and x["source"] == x["rendered"] for x in raw)
    choices = proof("choices-138")
    assert choices["previous"] == OLD and choices["waveTest"] == dig(t/"catalog-wave-138.mjs")
    assert not choices["inference"] and choices["wave"]["equal"] == 111
    groups = choices["checks"]
    assert {k: v["checked"] for k, v in groups.items()} == {
        "saveFinal":30, "saveRestrictedFinal":31, "saveOther":11,
        "projectFinal":12, "projectLimitedFinal":16, "inputsFinal":20}
    assert all(len(set(v["names"])) == v["checked"] for v in groups.values())
    for name, count, controls in (("main",64,15), ("holdout",26,6)):
        sample = choices["search"][name]
        now = sample["new"]
        assert now["cases"] == sample["old"]["cases"] and now["controls"] == controls
        assert now["requests"] == now["hits"] == count and not now["undesired"]
        assert len(now["rows"]) == count + controls and all(row["ok"] for row in now["rows"])
    def relative(name):
        trimmed = name.removeprefix("plugins/native-code-mode/")
        return re.sub("^native-releases/native-[a-f0-9]{16}/", "", trimmed)
    def tree(inv):
        return {relative(k): v for k, v in inv.items() if k.startswith("plugins/native-code-mode/")}
    old, fresh = tree(proof("inventory-137")), tree(catalog)
    changes = choices["changes"]
    assert len(old) == 179 and len(fresh) == 185
    assert changes["addition"] == sorted(fresh.keys() - old.keys())
    assert changes["dropped"] == sorted(old.keys() - fresh.keys())
    assert changes["changed"] == sorted(k for k in old.keys() & fresh.keys() if fresh[k] != old[k])
    market = ".agents/plugins/marketplace.json"
    assert catalog[market] == proof("inventory-137")[market]
    assert changes["unchanged"] == 1 + sum(fresh[k] == old[k] for k in old.keys() & fresh.keys())
    assert changes["files"] == len(fresh) + 1 == len(catalog)
    injected=proof('injection-clean138')['rows']
    assert {x['key'] for x in injected}=={'baseline'}|{k.name for k in (plugin/'skills').iterdir()if (k/'SKILL.md').is_file()}
    for row in injected:
        k=row['key']
        assert row['received']==([]if k=='baseline'else[k])
        if k=='baseline':continue
        body=row['body'][k]
        assert row['selected'] and body['full'] and body['complete_body'] and body['matched']==body['lines'] and not body['missing']
        assert len((plugin/'skills'/k/'SKILL.md').read_text('utf8').split('---',2)[2].strip().encode())==body['body_bytes']
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.38 OK')

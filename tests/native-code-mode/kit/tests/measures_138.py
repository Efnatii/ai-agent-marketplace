"""Recompute paired results offline. First and repeat are clustered by connection.
No API, model generation, network request, hidden preparation time or external dependency."""
import sys, json, hashlib, statistics
from collections import Counter
from pathlib import Path
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from measures_136 import describe,comparison
def series(records,arms,fields):
    x={k:[z for z in records if z['arm']==k]for k in arms}
    assert all([(r['connection'],r['phase'])for r in g]==[(i,j) for i in range(20)for j in ('first','repeat')]for g in x.values())
    assert len(set(r['response']for r in records))==1
    assert all(abs(r['total']-r['ms']-(r['ready']if r['phase']=='first'else 0))<=.002 for r in records)
    assert all(r['toolText']==r['tx']+r['rx']and r['requestJsonTokens']>0 for r in records)
    stats={k:{f:describe([row[f]for row in rows])for f in fields}for k,rows in x.items()}
    phases={k:{p:describe([row['ms']for row in rows if row['phase']==p])for p in ('first','repeat')}for k,rows in x.items()}
    def compare(k,l,f='ms'):
        return comparison([r[f]for r in x[k]],[r[f]for r in x[l]],2)
    contrasts={k+'-c':compare(k,'c')for k in arms if k!='c'}
    contrasts['a-b']=compare('a','b')
    if 'd'in arms:contrasts['e-d']=compare('e','d')
    firstEnd={k:describe([row['total']for row in rows if row['phase']=='first'])for k,rows in x.items()}
    endToEnd={k:compare(*k.split('-'),f='total')for k in contrasts}
    perPhase={}
    for p,field in [('first','total'),('repeat','ms')]:
        paired={k:[r[field]for r in group if r['phase']==p]for k,group in x.items()}
        perPhase[p]={key:comparison(*(paired[k] for k in key.split('-')))for key in contrasts}
    return dict(stats=stats,phases=phases,contrasts=contrasts,firstEnd=firstEnd,includingStartup=endToEnd,perPhase=perPhase)
def attempts(kns,arms='abcde'):
    rows=kns['records']
    delays=Counter()
    for f in kns.get('failedConnections',[]):
        assert f['ms']>=0 and f['stage'] in arms and 0<=f['slot']<20
        assert isinstance(f['type'],str) and f['type']
        delays[(f['stage'],f['slot'])]+=f['ms']
    total={a:[row['total']+(delays[a,row['connection']]if row['phase']=='first'else 0)
              for row in rows if row['arm']==a]for a in arms}
    return dict(count=len(arms)*20+len(kns.get('failedConnections',[])),lostMs=sum(delays.values()),
                times={k:describe(v) for k,v in total.items()},
                contrasts={k+'-c':comparison(v,total['c'],2) for k,v in total.items() if k!='c'})
def score(data):
    assert not data['inference'] and data['version']=='1.0.38'
    common='ms total ready requests tx rx toolText requestJsonTokens requestBytes'.split()
    kns=data['kns']['records']
    pages=data['pages']['records']
    assert len(kns)==200 and len(pages)==160
    for row in kns:
        assert row['lines']==208 and row['catalogBytes']==8399 and row['proof']==data['kns']['catalog']
        assert row['localTail']>=0 and row['done']==4
    assert all(row['pages']==11 and row['rows']==100 and row['last']and row['mcpBytes']==56761 for row in pages)
    assert all(r['requests']==(3 if r['arm']=='a'else 2)for r in kns)
    assert all(r['requests']==(12 if r['arm']=='a'else 2)for r in pages)
    for group,arms in ((kns,'abcde'),(pages,'abce')):
        for i in range(20):
            for phase in ('first','repeat'):
                rows=[r for r in group if r['connection']==i and r['phase']==phase]
                assert sorted(r['slot']for r in rows)==list(range(len(arms)))
                assert sorted(r['arm']for r in rows)==list(arms)
        assert all(r['requestBytes']>=r['requestJsonTokens'] and r['toolText']>0 for r in group)
    calculated={'kns':series(kns,'abcde',common+['localMs','sdkMs','catalogMs','readMs','afterCatalog','localTail']),
                'pages':series(pages,'abce',common+['mcpBytes','schema'])}
    calculated['kns']['includingFailures']=attempts(data['kns'])
    calculated['pages']['includingFailures']=attempts(data['pages'],'abce')
    for lang,items in data['reuse'].items():
        assert [(r['connection'],r['phase']) for r in items]==[(i,k)for i in range(20)for k in ('cold','warm')]
        assert len(items)==40 and all(x['equal'] and x['counter'] and (x['pid'] or lang=='node') for x in items)
        tests={}
        for p in ('cold','warm','both'):
            v=[r for r in items if p=='both' or r['phase']==p]
            assert Counter(r['order']for r in v)=={'AB':len(v)//2,'BA':len(v)//2}
            tests[p]=comparison([r['a']for r in v],[r['b']for r in v],2 if p=='both' else 1)
        calculated.setdefault('reuse',{})[lang]=tests
    assert set(calculated['reuse'])=={'python','powershell','node','bun'}
    return calculated
def coverage(data,names):
    assert len(names)==46 and not data['inference'] and set(data['methods'])==set(names)
    assert data['plan']==[r['order'] for r in data['samples']]==['ab','ba']*10
    for arm in 'ab':
        assert sum(s[arm]['calls']for s in data['samples'])==data['counts'][arm]
        for sample in data['samples']:
            a=sample[arm]
            assert len(a['rows'])==54 and a['calls']==sum(1+r['waits']for r in a['rows'])
            assert all(r['ms']>=0 for r in a['rows'])
        for name,task in data['methods'].items():
            groups=[[r for r in sample[arm]['rows']if r['method']==name]for sample in data['samples']]
            assert task[arm]['ms']==describe([statistics.median(r['ms']for r in rows)for rows in groups])
            wrong=sum(1 for g in groups for r in g if not r['correct'])
            assert wrong==task[arm]['wrong']==0
            assert task[arm]['waits']==sum(r['waits'] for g in groups for r in g)
            assert task['equivalent']
    return True

def same_score(a, b, expected):
    result = comparison(a, b)
    assert result.pop("connections") == len(a)
    assert result == expected, (result, expected)


def check_aux(b):
    inv = b["inventory"]
    langs = {"node", "python", "bun", "powershell"}
    old = b["previous"]
    launch = b["launch"]
    assert launch["previous"] == old and launch["inventory"] == inv
    records = launch["records"]
    assert [r["slot"] for r in records] == list(range(24))
    for r in records:
        x, y = [r["values"][k] for k in ("old", "new")]
        assert r["order"] == (["old", "new"] if r["slot"] % 2 == 0 else ["new", "old"])
        assert x["status"] == y["status"] == 0 and x["names"] == y["names"]
        assert x["resourceCount"] == y["resourceCount"] and x["capabilities"] == y["capabilities"]
    for key in ["initialize", "tools", "resources"]:
        same_score(*([r["values"][arm][key] for r in records] for arm in ["old", "new"]), launch["summary"][key])

    for name, fields in [("saving", ["total", "internal", "sent", "response"]),
                         ("edit", ["ms", "args", "sent", "reply"])]:
        info = b[name]
        assert info["inventory"] == inv and info["cli"] == b["kns"]["cli"]
        assert not info["inference"] and set(info["summary"]) == langs
        assert len(info["rows"]) == 80
        for lang in sorted(langs):
            sample = [r for r in info["rows"] if r["language"] == lang]
            assert [r.get("n", r.get("connection")) for r in sample] == list(range(20))
            assert Counter(r["order"] for r in sample) == {"ab": 10, "ba": 10}
            for r in sample:
                a, c = r["a"], r["b"]
                assert a["value"] == c["value"]
                if name == "edit":
                    assert r["lines"] == 82 and r["first"]["value"] + 7 == a["value"]
                else:
                    assert a["value"] == 3 * (r["n"] + 17) and a["hash"] == c["hash"]
                    assert a["events"]["mcpToolCall"] == 2 and c["events"]["mcpToolCall"] == 1
            for key in fields:
                same_score(*([r[arm][key] for r in sample] for arm in "ab"), info["summary"][lang][key])

    assert b["waits"] >= 0 and b["turns"] == 320 + b["waits"]
    for kind, baseline in (("queries", old), ("scope", inv)):
        q = b[kind]
        assert q["inventory"] == inv and q["baseline"] == baseline and not q["inference"]
        if kind == "scope":
            assert q["scope"] == ["current", "shared"] and q["expected"] == b["queries"]["expected"]
            for row in q["rows"]:
                for name in q["summary"]:
                    assert row["a"][name]["hash"] == row["b"][name]["hash"]
        assert len(q["expected"]) == len(set(q["expected"])) == 8
        assert [r["order"] for r in q["rows"]] == ["ab", "ba"] * 10
        for name in ("parallel", "batch", "sequential", "operation"):
            for arm in "ab":
                trace = q["trace"][arm][name]
                assert sum(trace["counts"].values()) == trace["calls"]
                for row in q["rows"]:
                    r = row[arm][name]
                    assert len(r["warm"]) == 6 and r["names"] == trace["names"]
                    if name != "operation":
                        assert r["names"] == q["expected"]
                    assert row[arm]["parallel"]["hash"] == row[arm]["sequential"]["hash"]
            same_score(*([statistics.median(row[k][name]["warm"]) for row in q["rows"]] for k in "ab"), q["summary"][name])


def verify_readiness(bench):
    trace = bench["readiness"]
    assert trace["inventory"] == bench["inventory"] and trace["old"] == bench["previous"]
    assert not trace["model"] and len(trace["rows"]) == 20
    names = ["help", "api", "kit", "profile"]
    for i, pair in enumerate(trace["rows"]):
        assert list(pair) == (["a", "b"] if i % 2 == 0 else ["b", "a"])
        for arm, label in (("a", "1.0.37"), ("b", "1.0.38")):
            observation = pair[arm]
            assert observation["version"] == label and observation["executed"] == 28
            assert observation["order"] == names[i % 4:] + names[:i % 4]
            assert 0 < observation["listed"] <= observation["first"]["fromStart"]
            assert observation["first"]["fromStart"] <= observation["repeat"]["fromStart"]
            for stage in ("first", "repeat"):
                item = observation[stage]
                assert set(item["calls"]) == set(names)
                assert min(item["calls"].values()) > 0
                assert item["sinceCall"] == max(item["calls"].values())
            assert set(observation["single"]) == set(names)
            assert all(len(row) == 5 and min(row) > 0 for row in observation["single"].values())
    def check(name, measure):
        a, b = ([measure(pair[arm]) for pair in trace["rows"]] for arm in ("a", "b"))
        same_score(a, b, trace["summary"][name])
    check("listed", lambda r: r["listed"])
    check("first", lambda r: r["first"]["sinceCall"])
    check("total", lambda r: r["first"]["fromStart"])
    check("repeat", lambda r: r["repeat"]["sinceCall"])
    for method in names:
        check(method, lambda r: statistics.median(r["single"][method]))

def verify(root=ROOT):
    def read(k):return json.loads((root/'evidence'/(k+'-138.json')).read_bytes())
    b=read('benchmarks')
    assert b['inventory']==read('coverage')['inventory']==hashlib.sha256((root/'inventory.json').read_bytes()).hexdigest()
    assert b['method']==hashlib.sha256((root/'tests/measures_138.py').read_bytes()).hexdigest()
    assert score(b)==b['metrics']
    assert b['pages']['encoding']=='o200k_base'
    assert all(set(r)>=set(('arm','slot','ms'))and 0<=r['slot']<4 and r['ms']>0 for r in b['pages']['records'])
    check_aux(b)
    verify_readiness(b)
    assert coverage(read('coverage'),read('operations')['operations']['declared'])
    return b['metrics']
if __name__=='__main__':
    if not __debug__:raise SystemExit('Запустите без -O')
    m=verify()
    for name in ('kns','pages'):
        print(name,'ms', {k:stats['ms']['median']for k,stats in m[name]['stats'].items()})
        print('B to C',m[name]['contrasts']['b-c'])
    print('Warm ms', {k:res['warm']['new']['median']for k,res in m['reuse'].items()})

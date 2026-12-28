"""Validate a sealed kit, including all preceding files and proof from the selected build."""
from pathlib import Path
from collections import Counter
import json,hashlib,re,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot138 as prior
V='1.0.39'
ENG='native-9b86c1502bcd989c'
NEW='d1a318d8716d8fcb0ebe86573215e69c2bd587a9044159bd2a5ffaf9e8f4e479'
OLD='31543e481d0bc22e7dfc5372f907448ef52aca6cda235d91a90ab93e174eb197'
TRACKED=frozenset("""
README.md docs/architecture-137.md docs/release-1.0.39.md docs/verification-139.md docs/architecture-139.md
tests/check_139.py tests/check_release.py tests/snapshot138.py tests/stamp_139.py tests/measures_139.py tests/repeat_139.py
tests/harness138.py tests/real_routes138.py
tests/display-139.mjs tests/display-input-139.mjs tests/display-exec-139.py tests/gutter-139.mjs
tests/range-check-139.mjs tests/range-input-139.mjs tests/reselect-139.mjs
tools/package_release.py tools/science-languages.py
""".split())
RECEIPTS=frozenset("""
inventory-138.json widget-build-118.json benchmarks-139.json regression-139.json desktop-139.json repeat-139.json
display-139.json packages-139.json search-139.json commands-ship139.json injection-ship139.json marketplace-ship139.json routes-ship139.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def verify(root=ROOT):
    if not __debug__:raise RuntimeError('Запустите без -O')
    root=root.resolve()
    e=root/'evidence';t=root/'tests';plugin=root/'plugins/native-code-mode'
    def proof(name):return load(e/(name+'.json'))
    if root!=ROOT:
        for f in ['tests/check_139.py','evidence/release-139.json','evidence/manifest-138.txt']:
            assert dig(root/f)==dig(ROOT/f)
        prior.check(root)
    assert dig(root/'inventory.json')==NEW and dig(e/'inventory-138.json')==OLD
    assert load(plugin/'plugin.json')['version']==V==load(plugin/'.codex-plugin/plugin.json')['version']
    catalog=load(root/'inventory.json')
    assert len(catalog)==187 and prior.engine(root)==ENG
    assert all(dig(root/n)==v for n,v in catalog.items())
    engine=plugin/'native-releases'/ENG
    data={p.relative_to(engine).as_posix():dig(p) for p in engine.rglob('*')if p.is_file()and '__pycache__' not in p.parts}
    assert 'native-'+hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]==ENG
    receipt=proof('release-139')
    assert receipt==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={n:dig(root/n)for n in TRACKED},receipts={n:dig(e/n)for n in RECEIPTS})
    def checked(n):
        value=proof(n)
        assert value['inventory']==NEW,n
        return value
    bench=checked('benchmarks-139')
    visual=checked('display-139')
    search=checked('search-139')
    # Receipts are reusable only while the executed modules remain byte-identical.
    reuse=bench['used']
    assert reuse==visual['used']==search['used'] and reuse['engine']==ENG
    assert reuse['priorEngine']=='native-bd89da84f318e934' and reuse['previous']=='9e87f64d8b05c3046e21d7c5f81b4b2b03b24c037a149ab8b991cc49ce75a77a'
    assert reuse['search']==bench['search']['inventory']=='353116125277d1f6fa7645755735cd853797e6f626e83b7df788b177d703200f'
    assert bench['previous']==OLD==bench['search']['baseline'] and not bench['inference']
    assert bench['method']==dig(t/'measures_139.py') and bench['search']['tasks']==dig(t/'search-tasks-138.mjs')
    assert bench['kns']['entry']==bench['pages']['entry']
    def index_digest(index):
        return hashlib.sha256((json.dumps(index,indent=2,ensure_ascii=False)+'\n').encode('utf8')).hexdigest()
    def revert(name):
        b=(root/name).read_bytes()
        if name.endswith('/native-raw-view.html'):
            start=b'display:block; min-height:1lh; position:relative;'
            assert b.count(start)==1
            b=b.replace(start,start+b' margin-inline-start:-6px;')
        elif name in ('plugins/native-code-mode/'+i for i in ('agent.mjs','prepare.py','server.mjs')):
            assert b.count(ENG.encode())==1
            b=b.replace(ENG.encode(),reuse['priorEngine'].encode())
        return hashlib.sha256(b).hexdigest()
    old={k.replace(ENG,reuse['priorEngine']):revert(k) for k in catalog}
    assert index_digest(old)==reuse['previous']
    assert old['plugins/native-code-mode/server.mjs']==bench['kns']['entry']
    assert set(bench['earlierSkill'])=={'plugins/native-code-mode/skills/native-execution/SKILL.md'}
    assert index_digest({**old,**bench['earlierSkill']})==reuse['search']
    import measures_139
    assert measures_139.recalc(bench)==bench['statistics']
    assert visual['widget']==proof('widget-build-118')['html']
    assert visual['formatter']==dig(engine/'native-raw-view.mjs')
    assert len(visual['gutter'])==12
    assert {x['zoom'] for x in visual['gutter']}=={0.8,1,1.25,1.5}
    assert all(x['old']<0<=x['new'] and x['before']!=x['after'] for x in visual['gutter'])
    assert len(visual['browser'])==93
    assert Counter(x['width'] for x in visual['browser'])=={342:31,728:31,976:31}
    assert len({(x['name'],x['width']) for x in visual['browser']})==93
    assert all(len(x['checks'])==12 and all(x['checks'].values()) for x in visual['browser'])
    assert len(visual['archive'])==17 and sum(1 for x in visual['archive'] if x['long'])==7
    for x in visual['archive']:
        assert all(a['clean'] for a in x['fields'].values())
        if x['long']:
            p=x['long']
            assert p['pages']>1 and p['copy'] and p['previewCopy'] and p['controls']==1
    expected=set('node typescript python powershell sql c cpp rust csharp r julia lua matlab octave wasm'.split())
    assert set(visual['executions'])==expected=={x['language']for x in visual['panes']}
    assert all(t['checked']for t in visual['executions'].values())
    assert len(visual['panes'])==len(visual['signals'])==15
    assert all(t['expected']==t['observed'] for t in visual['signals']) and visual['controls']==11
    for x in visual['panes']:
        assert all(x['rule'].values()) and x['overflow']==[0,0]
        assert set(x['blocks'])==set('code cell archiveCode output extra archive automatic autoArchive'.split())
        for trow in x['blocks'].values():
            assert trow['matches'] and trow['copy'] and trow['colors']>=2 and trow['tokens']>0
    assert len(visual['parser'])==92 and all(t['match'] for t in visual['parser'])
    assert sum(x['before']!=x['after'] for x in visual['parser'])==87
    for k,n,h,c in [('previous',15,1,24),('range',15,15,24),('common',64,64,15),('additional',26,26,6)]:
        tset=search[k]
        assert [tset[n] for n in ('requested','matched','negative','falsePositives')]==[n,h,c,0]
        assert len(tset['rows'])==n+c and sum(bool(x['ok'])for x in tset['rows'])==h+c
    assert len(search['catalog'])==19 and all(x['expected']==x['observed']==x['full']for x in search['catalog'])
    market=checked('marketplace-ship139')
    assert market['accepted'] and market['unchanged'] and not market['inference'] and market['version']==V
    assert market['checkedAgain']==market['files']==186 and market['sessions']==2 and market['calls']==26
    assert len(checked('commands-ship139')['commands'])==22
    routes=checked('routes-ship139')
    assert routes['verified'] and routes['calls']==36 and not routes['inference']
    choices=checked('injection-ship139')
    assert not choices['failures'] and choices['unchanged'] and not choices['model_requests']
    injected=choices['rows']
    assert len(injected)==23
    assert {x['key'] for x in injected}=={'baseline'}|{k.name for k in (plugin/'skills').iterdir()if (k/'SKILL.md').is_file()}
    for row in injected:
        k=row['key']
        assert row['received']==([]if k=='baseline'else[k])
        if k=='baseline':continue
        body=row['body'][k]
        assert row['selected'] and body['full'] and body['complete_body'] and body['matched']==body['lines'] and not body['missing']
        assert len((plugin/'skills'/k/'SKILL.md').read_text('utf8').split('---',2)[2].strip().encode())==body['body_bytes']
    pkg=checked('packages-139')
    assert not pkg['inference']
    assert [a['action'] for a in pkg['transaction']]==['start','upgrade','idempotence','rollback','candidate']
    assert [a['sourceHash'] for a in pkg['transaction']]==[OLD,NEW,NEW,OLD,NEW]
    for s,k,n,c in [('auto','automatic',8,14),('known_packages','locked',47,78),('new_packages','novel',25,54),('cli_lifecycle','program',11,16)]:
        case=pkg['groups'][k]
        assert dig(t/(s+'138.py'))==case['script'] and len(case['names'])==n and case['calls']==c
    test=checked('regression-139')
    assert len(test['tests'])==39 and test['total']==sum(a['summary']['pass']for a in test['tests'].values())==727
    for suite,r in test['tests'].items():
        assert r['ok'] and r['file']==dig(t/(suite+'.mjs')) and r['summary']['tests']==r['summary']['pass']
    assert [a[0]for a in test['past']]==list(range(38,17,-1))

    desk=checked('desktop-139')
    assert not desk['errors'] and desk['isolated'] and desk['unchanged'] and not desk['inference'] and desk['requests']==22
    assert len(desk['profiles'])==12 and sum(desk['profiles'].values())==63
    frames=desk['frames']
    assert len(frames)==45 and len({x['source']for x in frames.values()})==45
    assert all(re.fullmatch('[a-f0-9]{64}',x['png'])and x['visible']in (0,1)for x in frames.values())
    assert {k for k,v in frames.items()if not v['visible']}=={'problem-view-a','problem-detail-op','problem-err-ps','unnamed-view-a','named-view-a'}
    assert max(v['peak']for v in frames.values())==9
    assert desk['profiles']['history']==36
    a=frames['history-view-a']
    assert a['peak']==a['retained']==1 and a['tabs']==35
    repeated=[v for k,v in frames.items()if k.endswith(('-second','-third','-fourth','-reload'))]
    assert len(repeated)==7 and all(v['retained']==9 and v['guests']['arrived']==v['guests']['left']==0 for v in repeated)
    for k in 'view-second view-third view-fourth repeat-reload'.split():
        v=frames['history-'+k]
        assert v['height']==254 and v['tabs']==16
    for k,q in [('history-unfold-last','QF85'),('history-tab12-wait','QF85'),('history-align-code','Код ячейки'),
                ('history-align-edits','+1'),('history-align-edits','−1'),('history-align-final','Нет позиции QF5'),('problem-err-ps','Нет позиции QF5')]:
        assert q in frames[k]['matched']
    assert 'QF85' not in frames['history-fold-last']['matched'] and frames['history-unfold-last']['height']>frames['history-fold-last']['height']
    probes=desk['turns']
    assert set(probes)==set('node python julia typ auto edits mixed lib parallel parts fail'.split())
    for v in probes.values():
        assert v['overflow']==0 and v['height']>0 and v['width']>0 and v['tabs'] and v['panels']
        assert all(row['hasText']and row['length']>0 for row in v['panels'])
    assert any('Дочитать' in s for s in probes['parts']['tabs'])
    assert 'stderr' in probes['fail']['panels'][-1]['title']
    for k,idx,lang in [('node',0,'javascript'),('python',0,'python'),('julia',1,'julia'),('typ',0,'typescript'),
                       ('typ',1,'json'),('mixed',1,'text + json'),('auto',1,'json'),('lib',0,'json'),('parallel',0,'typescript')]:
        b=probes[k]['panels'][idx]
        assert lang in b['title'] and b['colors']>=2 and b['tokens']>0
    import repeat_139
    assert repeat_139.verify()
    return True
if __name__=='__main__':
    verify()
    print('Native 1.0.39 OK')

"""Verify exact candidate, retained evidence, paired measurements and delivered prompts offline."""
from pathlib import Path
import hashlib,json,re,statistics,math,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot150 as prior
V='1.0.51'
ENG='native-c2ca4def2e231a26'
NEW='51a278652e008700bb23c263dc42f494eca3c1adf2cd2c5b8d386acfd6540470'
OLD='9de847ee8a9034c70933d6731c8b0f0d77910719b3d86c16a46afd2b1bdfee21'
PILOT='cb8409c36215c01bc06c40f422f442cf2514cf834de45c43c5de96c95877cf29'
SUITES='01a66b6e64c418f9446ece87a2b757834e71c2214fb8609a350ae2ef9a6e7c3d'
TRACKED=frozenset("""
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
README.md docs/architecture-151.md docs/release-1.0.51.md docs/verification-151.md
tests/check_151.py tests/negative_151.py tests/snapshot150.py tests/table_audit_151.py
tests/guidance-151.mjs tests/check_release.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-150.json regression-151.json desktop-151.json choices-151.json market-151.json
paired-151.json paired-inventory-151.json suites-inventory-151.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def sig(v):return isinstance(v,str)and bool(re.fullmatch('[a-f0-9]{64}',v))
def signature(rows):
    return {re.sub(r'/native-releases/native-[a-f0-9]{16}/','/native-releases/active/',k):v for k,v in rows.items()}
def changed(root,ref):
    a,b=[signature(load(p))for p in (root/'inventory.json',root/'evidence'/ref)]
    assert set(a)==set(b) and len(a)==188
    return {k.split('plugins/native-code-mode/',1)[-1] for k in a if a[k]!=b[k]}
def samples(d):
    assert d['inventory']==NEW and d['testedInventory']==PILOT and d['before']==OLD
    assert d['inference'] is False and len(d['rows'])==20 and len(set(d['input']))==2 and all(map(sig,d['input']))
    assert d['route']['action']==V and d['oldRoute']['action']=='1.0.50'
    assert d['route']['picked']=='bpy' and d['route']['launch']=='python' and d['route']['interpreter']
    assert d['initial'][0]['hint'] and not d['oldInitial'][0]['hint']
    for i,row in enumerate(d['rows']):
        assert row['number']==i+1 and row['order']==('AB' if i%2==0 else 'BA')
    for name,count in [('A',3),('B',1)]:
        values=[r[name]for r in d['rows']]
        assert all(v.get('correct') is True and v['calls']==count and v['args']>0 and v['code']>0 and math.isfinite(v['ms'])and v['ms']>0 for v in values+[d['first'+name]])
        x=sorted(v['ms']for v in values)
        assert d['summary'][name]==dict(calls=len(x)*count,median=round(statistics.median(x),3),p90=x[17])
def choices(d):
    assert d['inventory']==NEW and d['testedInventory']==PILOT and d['before']==OLD
    assert d['model_runs_per_case_per_version']==1 and set(d['cases'])=={'project','tables'}
    for task,r in d['cases'].items():
        a,b=r['A'],r['B']
        assert a['engine']=='native-65041eac22457d5c' and b['engine']=='native-5f57e41e7d6f9ebf'
        assert all(a[k]==b[k] for k in ['cli','prompt','provider','sandbox','effort','model','tier'])
        assert a['model']=='gpt-6.1-terra' and a['tier']=='default' and a['effort']=='medium'and sig(a['prompt'])
        for t in (a,b):
            assert not t['fallback']and t['elapsed']>0 and sig(t['answer'])
            u=t['usage']
            assert u['totalTokens']==u['inputTokens']+u['outputTokens']and 0<=u['cachedInputTokens']<=u['inputTokens']
            assert all(sig(i['argHash']) and sig(i['replyHash']) for i in t['calls'])
        assert not any(q['isError']for q in b['calls'])
        if task=='project':
            assert len(a['calls'])==5 and len(b['calls'])==2
            h,p=b['calls']
            assert h['op']=='help' and h['hasProject'] and 'bpy' in h['picked']
            assert p['lang']=='python' and 'interpreter'in p['keys'] and p['hasProject']
            assert b['python']=='3.13.12' and b['bpy']==a['bpy']=='5.3.1'
        else:
            assert len(a['calls'])==10 and len(b['calls'])==1
            assert b['calls'][0]['op']=='table.diff'and b['calls'][0]['audit']
            assert a['keys']==b['keys']==[3,7,8,13,16,18,28,35,38,39,44,45,46,47,49,51,55,56,57]
def market(d):
    m,r,c,i=[d[x]for x in ('marketplace','routes','commands','injection')]
    assert all(t['inventory']==NEW for t in [m,r,c,i,d])
    assert m['version']==V and m['accepted'] and m['files']==m['checkedAgain']==187 and m['unchanged']
    assert not m['inference']and m['sessions']==2 and m['calls']>0
    assert r['verified'] and r['calls']==36==sum(len(o['calls'])for o in r['probes']) and not r['inference']
    for row in r['probes']:assert len(row['status'])==len(row['calls']) and all(v=='completed'for v in row['status'])
    labels={k['registered'].split(':')[-1] for k in c['commands']}
    assert len(c['commands'])==len(labels)==22 and c['unchanged'] and not c['modelRequests']
    assert not i['failures']and i['unchanged']and not i['model_requests']and len(i['rows'])==23
    assert {x['key']for x in i['rows']}==labels|{'baseline'}
    for x in i['rows']:
        k=x['key']
        assert x['received']==([]if k=='baseline'else[k])
        if k!='baseline':
            y=x['body'][k]
            assert y['complete_body'] and y['full'] and not y['missing'] and y['matched']==y['lines']>0
def desktop(d):
    assert d['inventory']==NEW and d['version']==V and d['calls']==44 and d['history']==36 and not d['treeAfter']
    assert not d['modelRequests']and d['sameDesktop']and sig(d['app'])and sig(d['cli'])
    frames=d['records']
    assert len(frames)==20 and all(x['active']==1 and x['h']>0 and x['tabs']>0 and sig(x['png'])and sig(x['receipt'])for x in frames.values())
    assert {frames[k]['lang']for k in frames if re.match(r'batch-tab[1-4]-',k)}=={'javascript','powershell','typescript','python'}
    assert frames['history-view-initial']['peak']==frames['history-view-initial']['firstSeen']==1
    assert frames['history-repeat-return']['firstSeen']==0 and frames['history-repeat-last']['firstSeen']==0
    assert frames['timeout-expand-only']['h']>frames['timeout-tab3-read']['h'] and 'table-align-source'in frames and 'table-repeat-delta'in frames
def regression(root,d):
    assert d['inventory']==NEW and d['engine']==ENG and d['testedInventory']==SUITES
    assert d['auditTests']==dig(root/'tests/table_audit_151.py')
    assert len(d['suites'])==48 and sum(x['result']['pass'] for x in d['suites'].values())==1296
    for key,x in d['suites'].items():
        assert x['file']==key+'.mjs'and x['sha']==dig(root/'tests'/x['file'])
        assert x['result']['pass']==x['result']['tests']==len(x['names'])>0
        assert not any(x['result'][k]for k in ['fail','skipped','todo','cancelled'])
    assert len(d['view'])==3
    for k,h in d['view'].items():assert h==dig(root/'plugins/native-code-mode/native-releases'/ENG/k)
    tx=d['transaction']
    assert [x['action']for x in tx]==['start','upgrade','idempotence','rollback','candidate']
    assert [x['sourceHash']for x in tx]==[OLD,NEW,NEW,OLD,NEW]
    for item in tx:
        assert item['version']==(V if item['sourceHash']==NEW else '1.0.50') and item['registered']==1 and item['verified']==188
def verify(root=ROOT):
    assert __debug__ and root.resolve(strict=True)==root and root.is_dir()
    assert prior.check(root)=={name for name in RECEIPTS if name=='manifest-150.txt'or name.startswith('prior-150-')}
    folder=root/'evidence'
    rel=load(folder/'release-151.json')
    assert rel==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(folder/f)for f in RECEIPTS})
    assert NEW==dig(root/'inventory.json')and prior.engine(root)==ENG and OLD==dig(folder/'inventory-150.json')
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for p,h in inventory.items():assert dig(root/p)==h
    assert all(load(root/'plugins/native-code-mode'/n)['version']==V for n in ('plugin.json','.codex-plugin/plugin.json'))
    assert PILOT==dig(folder/'paired-inventory-151.json') and SUITES==dig(folder/'suites-inventory-151.json')
    assert changed(root,'suites-inventory-151.json')=={'skills/native-find/SKILL.md'}
    assert changed(root,'paired-inventory-151.json')=={'agent.mjs','prepare.py','server.mjs','native-releases/active/native-inline-routing.mjs','skills/native-find/SKILL.md'}
    get=lambda k:load(folder/(k+'-151.json'))
    samples(get('paired'))
    choices(get('choices'))
    regression(root,get('regression'))
    market(get('market'))
    desktop(get('desktop'))
    assert get('desktop')['cli']==get('market')['marketplace']['cli']==get('paired')['cli']
    return True
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    verify()
    print('Native 1.0.51 - verified')

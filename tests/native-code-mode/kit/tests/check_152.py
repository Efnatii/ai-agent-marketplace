"""Verify the shipped recommendation policy, retained UI checks and installation history offline."""
from pathlib import Path
import hashlib,json,re,statistics,math,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot151 as prior
V='1.0.52'
ENG='native-501bcf72ca456e41'
NEW='a997dfa947dfe7dc7dc71db7bd2958e9548dbf0d0037e419921f20f0021c3f79'
OLD='51a278652e008700bb23c263dc42f494eca3c1adf2cd2c5b8d386acfd6540470'
TRACKED=frozenset("""
docs/architecture-137.md docs/architecture-141.md docs/architecture-144.md docs/architecture-145.md
README.md docs/architecture-152.md docs/release-1.0.52.md docs/verification-152.md
tests/check_152.py tests/negative_152.py tests/snapshot151.py
tests/compare-152.mjs tests/check_release.py tools/package_release.py
""".split())
RECEIPTS=frozenset("""
inventory-151.json regression-152.json market-152.json routing-152.json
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
    assert d['inventory']==OLD and d['version']=='1.0.51' and d['calls']==44 and d['history']==36 and not d['treeAfter']
    assert not d['modelRequests']and d['sameDesktop']and sig(d['app'])and sig(d['cli'])
    frames=d['records']
    assert len(frames)==20 and all(x['active']==1 and x['h']>0 and x['tabs']>0 and sig(x['png'])and sig(x['receipt'])for x in frames.values())
    assert {frames[k]['lang']for k in frames if re.match(r'batch-tab[1-4]-',k)}=={'javascript','powershell','typescript','python'}
    assert frames['history-view-initial']['peak']==frames['history-view-initial']['firstSeen']==1
    assert frames['history-repeat-return']['firstSeen']==0 and frames['history-repeat-last']['firstSeen']==0
    assert frames['timeout-expand-only']['h']>frames['timeout-tab3-read']['h'] and 'table-align-source'in frames and 'table-repeat-delta'in frames
def regression(root,d):
    assert d['inventory']==NEW and d['engine']==ENG and d['testedInventory']==NEW
    assert d['auditTests']==dig(root/'tests/table_audit_151.py')
    assert len(d['suites'])==49 and sum(x['result']['pass'] for x in d['suites'].values())==1299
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
        assert item['version']==(V if item['sourceHash']==NEW else '1.0.51') and item['registered']==1 and item['verified']==188
def routing(root,data):
    assert data['inventory']==NEW and data['previous']==OLD and sig(data['node'])
    assert data['test']==dig(root/'tests/compare-152.mjs')
    a,b=data['runs']
    assert (a['engine'],b['engine'])==(prior.OLD,ENG) and (a['version'],b['version'])==('1.0.51',V)
    source=(root/'tests/compare-152.mjs').read_text('utf8')
    queries=json.loads(source.split('const matrix=',1)[1].split(';\nconst ask=',1)[0])
    assert len(queries)==len({q for q,w in queries})==26
    assert {t:sum(w==t for q,w in queries)for t in ('diff+','diff','check','within','query')}=={'diff+':12,'diff':5,'check':5,'within':3,'query':1}
    for run in a,b:
        rows=run['rows']
        assert [[x['query'],x['want']]for x in rows]==queries
        for row in rows:
            def expected(actual):
                return actual not in {'diff','diff+'} if row['want']=='within' else actual==row['want']
            assert row['ok'] is (expected(row['seen'])and expected(row['grouped']))
            assert row['same'] is True and row['seen']==row['grouped']
        assert run['passed']==sum(row['ok']for row in rows)
        assert run['equal']==sum(row['same']for row in rows)
    assert a['passed']==5 and b['passed']==26
    assert a['rows'][0]['seen']=='check'and b['rows'][0]['seen']=='diff+'
def verify(root=ROOT):
    assert __debug__ and root.resolve(strict=True)==root and root.is_dir()
    assert prior.check(root)=={name for name in RECEIPTS if name=='manifest-151.txt'or name.startswith('prior-151-')}
    folder=root/'evidence'
    rel=load(folder/'release-152.json')
    assert rel==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(folder/f)for f in RECEIPTS})
    assert NEW==dig(root/'inventory.json')and prior.engine(root)==ENG and OLD==dig(folder/'inventory-151.json')
    inventory=load(root/'inventory.json')
    assert len(inventory)==188
    for p,h in inventory.items():assert dig(root/p)==h
    assert changed(root,'inventory-151.json')=={
        '.codex-plugin/plugin.json','agent.mjs','plugin.json','prepare.py','README.md','server.mjs',
        'native-releases/active/native-help-list.mjs','native-releases/active/native-operation-help.mjs',
        'native-releases/active/native-task-choices.mjs','native-releases/active/native-workbench.mjs',
        'native-releases/active/native_lab/__init__.py','skills/native-compare/SKILL.md',
        'skills/native-execution/references/workbench.md','skills/native-find/SKILL.md'}
    get=lambda k:load(folder/(k+'-152.json'))
    regression(root,get('regression'))
    market(get('market'))
    routing(root,get('routing'))
    assert get('regression')['view']==load(folder/'regression-151.json')['view']
    desktop(load(folder/'desktop-151.json'))
    return True
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    verify()
    print('Native 1.0.52 - verified')

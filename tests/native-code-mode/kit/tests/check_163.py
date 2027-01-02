"""Read and cross-check the packaged release receipts without running the examined files."""
import json
from hashlib import sha256
from check_162 import manifest


def verify(root):
    if not __debug__:
        raise ValueError('Use Python without -O')
    records = manifest(root)

    def digest(name):
        p = root / name
        assert p.resolve() == p and p.is_file() and name in records, name
        value = sha256(p.read_bytes()).hexdigest()
        assert value == records[name], name
        return value

    def load(name):
        digest(name)
        return json.loads((root / name).read_bytes())

    def evidence(name):
        return load('evidence/' + name + '.json')

    plugin = 'plugins/native-code-mode/'
    inventory = load('inventory.json')
    stamp = digest('inventory.json')
    assert {p for p in records if p.startswith('plugins/')} == {p for p in inventory if p.startswith('plugins/')}
    assert all(digest(p) == h for p, h in inventory.items())
    for path in ['plugin.json', '.codex-plugin/plugin.json']:
        assert load(plugin + path)['version'] == '1.0.63'
    assert sum(p.startswith(plugin + 'skills/') and p.endswith('/SKILL.md') for p in inventory) == 22
    account = evidence('rules63-e2e')
    assert account['version'] == '1.0.63' and account['inventory'] == stamp
    engine = account['active']
    prefix = plugin + 'native-releases/' + engine + '/'
    tree = {p[len(prefix):]: h for p, h in inventory.items() if p.startswith(prefix)}
    assert tree and engine == 'native-' + sha256(json.dumps(tree, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:16]
    assert all(account[k] for k in ('passed', 'rollback', 'instructions_received', 'selection_ok',
        'versions_ok', 'parsed', 'inspection', 'wrong_branch_refused', 'unchanged_source',
        'source_errors', 'image_ocr', 'previous_report'))
    assert not any(account[k] for k in ('errors', 'external_requests', 'live_model', 'terminal', 'missing'))
    assert account['op_count'] == 47 and account['edits'] == 9 and account['corrected'] == [10, 15, 21]
    assert account['tool_calls'] == 7
    assert all(s['unchanged'] for s in account['steps'])
    steps = [(s['action'], s['version']) for s in account['steps']]
    assert steps == [('install','1.0.63'), ('rollback',None), ('install','1.0.62'),
        ('install','1.0.63'), ('install','1.0.63'), ('verify','1.0.63'), ('rollback',None), ('verify','1.0.62')]
    assert account['steps'][4]['alreadyInstalled']
    report = evidence('suite-63')
    assert report['inventory'] == stamp and len({r['name'] for r in report['results']}) == len(report['results'])
    assert sum(r['passed'] for r in report['results']) == report['passed'] == 755
    for t in report['results']:
        assert t['passed'] > 0 and digest('tests/'+t['name']+'.mjs') == t['sha256']
    assert any(t['name'] == 'inspection-162' and t['passed'] == 12 for t in report['results'])

    compare = evidence('routes-63')
    assert digest('tests/inspection-cases-163.mjs') == compare['corpus']
    assert digest('tests/inspection-cases-162.mjs') == compare['baseCorpus'] == evidence('routes-62')['corpus']
    assert compare['projectFile'] in ('verified-python','missing-python-protected') and compare['browserVerified'] == 4
    old, new = compare['previous'], compare['candidate']
    assert (old['version'], new['version'], new['tag']) == ('1.0.62','1.0.63',engine)
    assert old['tag'] == evidence('routes-62')['candidate']['tag']
    assert new['batch'] == new['single'] == new['project'] == new['passed'] == compare['count'] == 343
    assert [r['id'] for r in old['rows']] == [r['id'] for r in new['rows']]
    for side, ok, matched, unsafe in [(old,293,298,2), (new,343,343,0)]:
        assert len(side['rows']) == len({r['id'] for r in side['rows']}) == 343
        assert sum(r['ok'] for r in side['rows']) == ok
        assert sum(r['useful'] for r in side['rows']) == side['matched'] == matched
        assert sum(r['unsafe'] for r in side['rows']) == side['unsafe'] == unsafe
    projects = evidence('projects-63')
    assert projects['engine'] == engine and len(projects['results']) == 44
    assert all(x['pass'] for x in projects['results']) and all(projects['contract'].values())
    for name, size in [('language-63',96),('regression-63',97)]:
        test = evidence(name)
        assert len(test['rows']) == size and all(row['ok'] for row in test['rows'])
    assert evidence('regression-63')['tag'] == engine
    for name, size in [('help-63',17),('help-audit-63',24)]:
        test = evidence(name)
        assert len(test['ordinary']) == size and len(test['negative']) == 11
        assert all(row['good'] and set(row) == {'id','good','choices'} for row in test['ordinary']+test['negative'])

    parsers, data, tools = (evidence(k+'-63') for k in ('analyzers','local','installed-tools'))
    assert all(row['inventory']==stamp for row in (parsers,data,tools))
    assert tools['engine'] == engine
    assert data['active'] == parsers['active'] == {'engine':engine, 'version':'1.0.63'}
    assert parsers['external_requests'] == 0 and len(set(parsers['tests'])) == len(parsers['tests']) == 29
    assert {'TS7 Node','TS7 Bun','PSScriptAnalyzer','ParseInput','tree-sitter-cpp','WAT','SQL'} <= set(parsers['tests'])
    assert parsers['type_check'] == {'syntax':0,'type_code':2322,'emit':False,'unchanged':True}
    for name in ['sqlparse','av','ruff','segno','zxing-cpp','sqlglot']:
        assert data['shared'][name] == tools[name]['version'] and tools[name]['launch'] == {'language':'python'}
    for key in ['ocr','png']:
        assert data[key]['locations'] and data[key]['digits']=='4262' and data[key]['unchanged']
    assert data['ocr']['without'] == 0 < data['ocr']['with']
    assert data['qr'] == {'generated':'segno','verified':['zxing-cpp','jsqr'],'unchanged':True}
    assert data['lint']=={'rule':'F841','line':2} and data['dialect']['candidates']==['duckdb','postgres']
    assert data['sql']=={'statements':2,'transpiled':True} and data['video']=={'fps':12,'seconds':2,'size':[96,64]}
    assert data['html']['pdf'] and data['html']['bytes']>=1000
    assert all(data['system'][k] for k in ('services','self','eventQuery'))

    time = evidence('timing-63')
    assert [h['tag'] for h in time['hosts']] == [old['tag'],engine] and time['hosts'][1]['inventory']==stamp
    assert time['pairs']==20 and len(time['scenarios'])==7
    for s in time['scenarios'].values():
        assert len(s['raw'])==20 and s['stats'][1]['correct']==len(s['ids'])
        for i, summary in enumerate(s['stats']):
            values=sorted(row[i] for row in s['raw'])
            assert values[0]>0 and abs((values[9]+values[10])/2-summary['median'])<0.000051
            assert values[17]==summary['p90']
    shared = evidence('flow-build-162')
    assert shared['input_sha256']==digest('tools/native-flow-source.mjs') and shared['output_sha256']==digest(prefix+'native-flow.mjs')
    assert shared['script_sha256']==(root/(prefix+'flow.sha256')).read_text('ascii').strip()
    client = evidence('widget-build-163')
    assert client['sha256']==evidence('widget-build-162')['sha256']==digest(prefix+client['emitted'])
    digest('docs/verification-1.0.63.md')
    return ('plugin','mcp','registration','rollback','contracts','routes','projects','agents',
            'comparisons','typecheck','ocr','qr','lint','sql','windows','media','flow','widget')

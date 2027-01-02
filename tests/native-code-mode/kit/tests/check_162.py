"""Verify the release evidence offline. This does not drive a model or re-run the tests."""
from hashlib import sha256
from pathlib import PurePosixPath
import json
import re


def manifest(root):
    records = {}
    seen = {'sha256sums.txt'}
    for row in (root / 'SHA256SUMS.txt').read_text('utf8').splitlines():
        digest, name = row.split('  ', 1)
        rel = PurePosixPath(name)
        if (not re.fullmatch('[a-f0-9]{64}', digest) or not rel.parts or rel.is_absolute() or
                rel.as_posix() != name or '..' in rel.parts or ':' in name or '\\' in name or
                name.casefold() in seen or any(x.endswith((' ', '.')) for x in rel.parts)):
            raise ValueError('Некорректная запись описи')
        records[name] = digest
        seen.add(name.casefold())
    return records


def verify(root):
    if not __debug__:
        raise RuntimeError('Проверка требует включённых assert')
    expected = manifest(root)

    def digest(name):
        path = root / name
        assert name in expected and path.resolve().is_relative_to(root), name
        value = sha256(path.read_bytes()).hexdigest()
        assert value == expected[name], name
        return value

    def load(name):
        digest(name)
        return json.loads((root / name).read_bytes())

    def proof(name):
        return load('evidence/' + name + '.json')

    version = '1.0.62'
    plugin = 'plugins/native-code-mode/'
    index = load('inventory.json')
    assert {n for n in expected if n.startswith('plugins/')} == {n for n in index if n.startswith('plugins/')}
    assert all(digest(name) == val for name, val in index.items())
    for spec in ('plugin.json', '.codex-plugin/plugin.json'):
        assert load(plugin + spec)['version'] == version
    assert len([n for n in index if n.startswith(plugin+'skills/') and n.endswith('/SKILL.md')]) == 22
    install = proof('rules62-e2e')
    assert install['version'] == version and install['passed'] and install['rollback']
    assert install['inventory'] == digest('inventory.json') and install['instructions_received']
    assert not install['missing'] and not install['terminal'] and install['corrected'] == [10, 15, 21]
    assert any(s['version'] == '1.0.61' and s['action'] == 'verify' for s in install['steps'])
    assert all(s['unchanged'] for s in install['steps'])
    assert install['op_count'] == 47 and install['edits'] == 9
    prefix = plugin + 'native-releases/' + install['active'] + '/'
    engine = {k[len(prefix):]: v for k, v in index.items() if k.startswith(prefix)}
    assert engine and 'native-' + sha256(json.dumps(engine,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16] == install['active']
    assert install['inspection'] and install['wrong_branch_refused'] and install['unchanged_source']
    assert install['errors']==0 and not install['live_model'] and install['external_requests']==0
    assert install['tool_calls']==7 and all(install[k] for k in ('selection_ok','versions_ok','parsed'))
    active={'version':version,'engine':install['active']}
    inventory=digest('inventory.json')
    for name in ('local-62','analyzers-62'):
        row=proof(name)
        assert row['active']==active and row['inventory']==inventory
    tools=proof('installed-tools-62')
    local=proof('local-62')
    assert tools['inventory']==inventory and tools['engine']==active['engine']
    for name in ('sqlparse','av'):
        assert tools[name]['version']==local['shared'][name] and tools[name]['launch']=={'language':'python'}
    assert local['sql']=={'statements':2,'transpiled':True}
    assert local['video']=={'seconds':2,'fps':12,'size':[96,64]}
    assert all(local['system'][k] for k in ['services','self','eventQuery'])
    assert local['html']['pdf'] and local['html']['bytes']>=1000
    ocr=local['ocr']
    assert ocr['without']==0 and ocr['with']>0 and ocr['digits']=='4262' and ocr['unchanged'] and ocr['locations']
    parsers=proof('analyzers-62')
    assert len(parsers['tests'])==len(set(parsers['tests']))==27 and parsers['external_requests']==0
    assert {'PSScriptAnalyzer','ParseInput','SQL','TSX','WAT','tree-sitter-c'}<=set(parsers['tests'])
    report=proof('suite-62')
    assert report['inventory']==inventory and sum(x['passed'] for x in report['results'])==report['passed']==754
    assert len(set(x['name'] for x in report['results']))==len(report['results'])
    for test in report['results']:
        assert test['sha256']==digest('tests/'+test['name']+'.mjs') and test['passed']>0
    assert any(t['name']=='inspection-162' and t['passed']==11 for t in report['results'])
    compare=proof('routes-62')
    count=compare['count']
    assert compare['corpus']==digest('tests/inspection-cases-162.mjs') and count==274
    assert compare['browserVerified']==4 and compare['projectFile'] in ('verified-python','missing-python-protected')
    prev,cur=compare['previous'],compare['candidate']
    assert cur['version']==version and cur['tag']==active['engine'] and prev['version']=='1.0.61'
    assert cur['passed']==cur['matched']==cur['batch']==cur['single']==cur['project']==count
    assert len(prev['rows'])==len(cur['rows'])==len(set(x['id'] for x in cur['rows']))==count
    assert [x['id'] for x in prev['rows']]==[x['id'] for x in cur['rows']]
    for batch in [prev,cur]:
        assert sum(x['useful'] for x in batch['rows'])==batch['matched']
        assert sum(x['unsafe'] for x in batch['rows'])==batch['unsafe']
    assert prev['matched']==99 and prev['unsafe']==22 and cur['unsafe']==0 and all(x['ok'] for x in cur['rows'])
    regression=proof('regression-62')
    assert regression['tag']==cur['tag'] and regression['passed']==len(regression['rows'])==97
    assert all(x['ok'] for x in regression['rows'])
    legacy=proof('language-62')
    assert len(legacy['rows'])==96 and all(x['ok'] for x in legacy['rows'])
    for name,n in [('help-62',17),('help-audit-62',24)]:
        check=proof(name)
        assert len(check['ordinary'])==n and len(check['negative'])==11
        assert all(x['good'] and set(x)=={'id','good','choices'} for x in check['ordinary']+check['negative'])
    decisions=proof('projects-62')
    assert decisions['engine']==active['engine'] and len(decisions['results'])==44
    assert all(x['pass'] for x in decisions['results']) and all(decisions['contract'].values())
    times=proof('timing-62')
    assert times['hosts'][1]['inventory']==inventory and times['hosts'][1]['tag']==cur['tag']
    assert times['hosts'][0]['tag']==prev['tag'] and times['pairs']==20
    assert len(times['scenarios'])==5
    for r in times['scenarios'].values():
        assert len(r['raw'])==20 and r['stats'][1]['correct']==len(r['ids'])
        for i,k in enumerate(r['stats']):
            points=sorted(p[i] for p in r['raw'])
            assert points[0]>0 and abs((points[9]+points[10])/2-k['median'])<0.000051
            assert points[17]==k['p90']
    build=proof('flow-build-162')
    assert build['input_sha256']==digest('tools/native-flow-source.mjs') and build['output_sha256']==digest(prefix+'native-flow.mjs')
    assert (root/(prefix+'flow.sha256')).read_text('ascii').strip()==build['script_sha256']
    widget=proof('widget-build-162')
    assert digest(prefix+widget['emitted'])==widget['sha256']==proof('widget-build-161')['sha256']
    digest('docs/verification-1.0.62.md')
    return ('plugin','registration','mcp','rollback','routing','projects','catalog','contracts','formats','ocr','media','comparisons','flow','widget')

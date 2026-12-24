"""Cross-check the archived 1.0.7 evidence against its own pinned inventory."""
from pathlib import Path
import hashlib,json,re,sys

def sha(f):
    with f.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def current(root):
    if not __debug__:raise SystemExit('Запустите без -O')
    e=root/'evidence'
    def get(name):return json.loads((e/(name+'.json')).read_bytes())
    rel=get('release-107')
    catalog=get('inventory-107')
    inv=sha(e/'inventory-107.json')
    assert inv=='918377d9299439cfc58fb42fa96910258e478557624fa3c545e97302b43ae599' and len(catalog)==78
    assert rel['version']=='1.0.7' and inv==rel['inventory'] and rel['installer']==sha(root/'evidence/installer-107-111.py.txt')
    assert len(rel['receipts'])>=25
    for name,digest in rel['receipts'].items():
        assert re.fullmatch(r'[\w-]+\.(json|tap)',name) and sha(e/name)==digest,name
    for name,size in [('architecture-v107a',12),('contract-v107a',10)]:
        tap=(e/(name+'.tap')).read_text('utf-8')
        assert len(re.findall(r'^ok ',tap,re.M))==size
        for key,expected in [('tests',size),('pass',size),('fail',0),('cancelled',0),('skipped',0)]:
            assert re.search('^# '+key+' '+str(expected)+'$',tap,re.M),key
    for name in ['runtime-v107','installer-hold107','upgrade-hold107','client-python-v107','sdk-js-v107','guide-v107','decisive-v107','example-pages-v107a','pages-107','history-107','ui-107']:
        assert get(name)['ok'],name
    for name in ['live-upgrade-v107','pressure-v107','roles-v107','preview-v107']:
        assert get(name)['accepted'],name
    for name in ['ui-107','history-107','machine-107','working-107','pages-107','upgrade-hold107','example-pages-v107a','decisive-v107']:
        assert get(name)['inventory']==inv,name
    for name in ['installer-hold107','sdk-js-v107']:
        assert get(name)['index']==inv
    for name,script in [('installer-hold107','install_safety.py'),('live-upgrade-v107','live_upgrade.py'),
                        ('example-pages-v107a','verify_pages_example.py'),('guide-v107','guide_check.py'),
                        ('decisive-v107','decisive_page.py')]:
        original=root/'evidence/before-115-guide_check.py.txt' if name=='guide-v107' else root/'tests'/script
        assert get(name)['test']==sha(original),name
    assert len(get('runtime-v107')['checks'])==7
    assert len(get('installer-hold107')['checks'])==21
    assert get('guide-v107')['markdown']==sha(e/'usage-109.source')
    assert len(get('upgrade-hold107')['stages'])==7
    upgrade=get('live-upgrade-v107')
    assert upgrade['target']==inv and upgrade['installer']==get('installer-hold107')['installer']==rel['installer']
    a,b,c,d=upgrade['observations']
    assert a['connection']==b['connection']==d['connection']!=c['connection']
    assert a['page']==b['page']==d['page']!=c['page']
    assert a['values']==['A1']*4 and b['values']==d['values']==['A2']*4 and c['values']==['B1']*4
    assert [x['retainedFiles']for x in (a,b,c,d)]==[76,76,77,76]
    for name in ['marketplace-local107','marketplace-remote107']:
        if name.endswith('remote107') and name+'.json' not in rel['receipts']:continue
        r=get(name)
        assert r['accepted'] and r['inventory']==inv and r['version']==rel['version']
        assert r['test']==sha(root/'tests/marketplace_install.py')
        assert r['files']==r['checkedAgain']==77 and r['sessions']==2 and r['calls']==26
        assert all(x['ok']for x in r['steps']) and all(x['exit']==0 for x in r['flight'])
        assert r['skills']==[1]*4 and not r['inference'] and r['unchanged']
    work=get('working-107')
    assert work['configIntact'] and work['samePolicy'] and work['unchangedServerCatalog']==19
    assert all(work['requestedFlags'].values()) and work['after']==[dict(active=rel['engine'],installed=rel['engine'])]
    assert work['passed'] and work['layout'] and not work['granted'] and not work['inference']
    assert c['page']==work['resource']
    rt=work['runtimeCalls']
    assert len(rt)==12 and all(x['ok'] for x in rt)
    for i in range(3):
        assert {x['language'] for x in rt if x['phase']==i}=={'node','python','powershell','bun'}
    assert [x['sample']for x in rt[:8]]==['42']*4+['49']*4
    assert all(x['sample'].endswith(' 17 тест 42 a+b&c')for x in rt[8:])
    restricted=work['restricted']
    assert {x['file']for x in restricted['scripts'] if not x['ok']}=={'read.ts','read.ps1'}
    assert {k for k,v in restricted['imports'].items() if not v}=={'bun','powershell'}
    recovered=restricted['recovered']
    assert recovered['marker'] and recovered['contents'] and recovered['digest']==restricted['source']
    assert restricted['capacity']['finished']==36 and sum(recovered['lengths'])==recovered['bytes']==66295
    assert all(v['ok']for v in get('roles-v107')['checks'])
    p=get('pressure-v107')['checking']
    assert len(p)==8 and all(r['ok']and len(r['values'])==4 for r in p)
    sdk=get('sdk-js-v107');py=get('client-python-v107')
    assert py['entry']==catalog['plugins/native-code-mode/agent.mjs']
    assert sdk['sdkLock']==sha(root/'examples/javascript/package-lock.json')
    assert len(sdk['cases'])==23 and len(py['groups'])==27 and all(x['ok']for x in py['groups'])
    machine=get('machine-107')
    assert machine['passed']==240 and len(machine['cases'])==len(machine['expected'])==48
    assert len(machine['observed'])==5 and all(v==machine['expected']for v in machine['observed'].values())
    example=get('example-pages-v107a')
    assert example['example']==sha(root/'examples/pages-in-code-mode.js') and len(example['checks'])==10
    cut=get('decisive-v107');left,right=cut['variants']
    assert left['firstFive']==right['firstFive'] and left['expected']!=right['expected']
    assert cut['changedByte']//32768==5 and cut['cut']['answer']['decision'] is None
    for item,outcome in [(left,'принять'),(right,'повторить')]:
        rsp=item['received']
        assert rsp['bytes']==item['bytes']==184816 and rsp['pages']==6
        assert rsp['decision']==outcome and rsp['digest']==item['expected']
    print('1.0.7 · Подтверждены целостность, 22 теста, 50 сценариев клиентов MCP, 12 операций рабочего профиля.')
    print('В профиле MXC только для чтения сохранены отказы импорта и файлов .ps1 и .ts.')
    ui=get('ui-107');pages=get('pages-107');history=get('history-107')
    assert ui['renderer']==sha(e/'renderer-109.source')
    assert ui['archive']==sha(e/'history-107.json') and ui['pages']==sha(e/'pages-107.json')
    assert pages['count']==184816 and len(pages['seen'])==6 and pages['source']==pages['agent']==pages['widget']
    assert len(ui['windows'])==8 and all(w['signed']and w['desktopsMatch'] and w['accepted'] and w['currentDesktopPreserved'] and not w['testFocused']for w in ui['windows'])
    assert len({s['name']for s in ui['cases']})==len(ui['cases'])==24
    assert {s['name']for s in ui['cases']if s['hostOnly']}=={'absent','timeout'}
    views=[t for s in ui['cases']for t in s['views']]
    assert len(views)==96 and all(t['width']>0 and t['height']>0 and t['png']for t in views)
    assert all(f['controls']<=1 and f['horizontal']<=1 for t in views for f in t['fields'])
    assert any(t['images'] for t in views) and any(t['errors'] for t in views)
    assert len(ui['dense'])==3 and all(s['peak']==1 and s['tabs']==40 for s in ui['dense'])
    assert sum(len(r['rows'])for r in history['scenes'])==history['verified']==97
    assert all(all(row['checks'].values()) for s in history['scenes']for row in s['rows'])
    old=get('stability-106');fresh=get('stability-107')
    assert old['errors'] and old['browser']==fresh['browser'] and old['observations'][0]['key']=='powershell'
    assert len(old['observations'][0]['rows'])>=50 and not old['observations'][0]['stable']
    assert fresh['sha256']==work['resource'] and not fresh['errors'] and fresh['version']==rel['version']
    assert len(fresh['observations'])==17 and all(x['stable']for x in fresh['observations'])
    assert len({v['width']for v in fresh['actions']})==4
    for row in fresh['actions']:
        for key in ['Код','Вывод']:
            opened=row[key]['open'];closed=row[key]['close']
            assert opened['textSha']==closed['textSha'] and opened['to']>opened['from']==closed['to']
            assert opened['hostChanges']==closed['hostChanges']==1
    assert fresh['idle']['frames']>=60 and fresh['idle']['sizeChanges']==0
    assert len(ui['openings'])==4 and all(v['frames']>=200 and not v['deltaCount']and v['heights']==[383]for v in ui['openings'])
    preview=get('preview-v107')
    assert preview['engine']==rel['engine'] and not preview['failures'] and not preview['errors'] and not preview['external']
    assert len({tuple(row[:6])for row in preview['frames']})==preview['total']==2400
    print('1.0.7 · Сверены 4 открытия списка, 96 вкладок, 97 старых строк, 6 страниц и 2 400 вариантов предпросмотра.')
    runs=get('bench-transport107');report=get('summary-bench-transport107')
    assert runs['version']==report['version']==rel['version'] and runs['engine']==report['engine']==rel['engine']
    assert runs['pinned']['script']==sha(root/'tests/benchmark.py') and runs['pinned']['transport']==sha(root/'tests/local_host.py')
    assert runs['complete'] and not runs['failures'] and not runs['inference'] and not report['failures']
    assert report['source']==sha(e/'bench-transport107.json')
    turns=[t for group in runs['cases']for t in group['results']]
    assert len(turns)==120 and all(x['ok'] for x in turns)
    for k,v in report['matrix'].items():
        for label in ('vsDirect','vsParallel'):
            score=v[label]
            assert score['pairs']==20 and score['speed']==(score['gain']>=.15 and score['interval'][0]>0 and score['p90Ratio']<=1.10)
            assert score['speed']==(k=='bundle')
    print('1.0.7 · Сверены 120 ходов App Server. Порог ускорения достигнут для пакета. Одиночный вызов его не достиг.')

if __name__=='__main__':
    current(Path(__file__).resolve().parents[1])

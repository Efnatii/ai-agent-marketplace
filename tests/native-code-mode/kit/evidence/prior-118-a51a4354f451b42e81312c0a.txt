"""Verify the integrity and internal consistency of the shipped proof. No install or remote calls."""
from pathlib import Path,PurePosixPath
import json,re,sys,hashlib,collections
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
def sha(f):
    with f.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def get(name):return json.loads((root/'evidence'/(name+'.json')).read_bytes())
def run():
    if not __debug__:raise SystemExit('Запустите без -O')
    checks=(root/'SHA256SUMS.txt').read_text('utf8').splitlines()
    listed=set()
    for line in checks:
        digest,part=line.split('  ',1)
        name=PurePosixPath(part)
        assert not name.is_absolute() and '..' not in name.parts and '\\' not in part and ':' not in part and name.as_posix()==part
        assert part.casefold()not in listed and (root/part).resolve().is_relative_to(root)
        assert sha(root/part)==digest,part
        listed.add(part.casefold())
    inventory=sha(root/'inventory.json')
    content=json.loads((root/'inventory.json').read_bytes())
    assert all(sha(root/name)==val and name.casefold()in listed for name,val in content.items())
    print('Целостность поставки подтверждена. В описи',len(listed),'позиций. В плагине',sum(k.startswith('plugins/') for k in content),'файлов.')
    sys.path.insert(0,str(root/'tests'))
    from check_118 import verify as verify_current
    verify_current()
    print('Далее приведены исторические результаты 1.0.17 и прежних выпусков.')
    from check_117 import verify as verify_117
    verify_117()
    from check_116 import verify as verify_116
    verify_116()
    from check_115 import verify as verify_115
    verify_115()
    from check_114 import verify as verify_114
    verify_114()
    from check_113 import verify as verify_113
    verify_113(root)
    from check_112 import verify as verify_112
    verify_112(root)
    from check_111 import verify as verify_111
    verify_111(root)
    from check_110 import verify as verify_110
    verify_110(root)
    from check_109 import verify as verify_109
    verify_109(root)
    from check_108 import verify as verify_patch
    verify_patch(root)
    from check_107 import current
    current(root)
    # The following receipts were made on their original distributions.
    inventory=sha(root/'evidence/inventory-102.json')
    assert inventory=='caa127e5e8fb1047e2d4701c4a7393b86365a745c3452e2c51c41002f1eca1b8'
    content=get('inventory-102')
    print('Исторические серии до 1.0.2 сверяются отдельно.')
    tests=0
    for name in ('contract-102','architecture-102'):
        receipt=(root/'evidence'/(name+'.tap')).read_text('utf8')
        size=int(re.search(r'^# tests (\d+)$',receipt,re.M)[1])
        assert re.search(r'^# fail 0$',receipt,re.M) and len(re.findall('^ok ',receipt,re.M))==size
        tests+=size
    assert tests==22
    legacy=sha(root/'evidence/inventory-100.json')
    assert legacy=='34f5a32e2c3c2a1e0e03ab27a5ef33627a42bc2a9131795f5f4f4ad5a6cc4cd0'
    def normalized(data):
        return {re.sub('native-[0-9a-f]{16}/','native-version/',name):value for name,value in data.items()}
    left=normalized(get('inventory-100'));right=normalized(content)
    assert left.keys()==right.keys() and len(left)==len(right)==len(content)
    changed=[name for name in right if left[name]!=right[name]]
    assert sorted(s.split('/')[-1]for s in changed)==sorted(('plugin.json','plugin.json','native-execution.mjs','native-repl-runtime.mjs','agent.mjs','prepare.py','server.mjs','SKILL.md','outputs-and-packages.md'))
    index101=sha(root/'evidence/inventory-101.json')
    assert index101=='d39eea4eff15d6551fe667b39ebd82b8fc5c43cab77eef27b7787e16090a4646'
    intermediate=normalized(get('inventory-101'))
    assert intermediate.keys()==right.keys()
    assert sorted(n.split('/')[-1]for n in right if right[n]!=intermediate[n])==sorted(('plugin.json','plugin.json','native-repl-runtime.mjs','agent.mjs','prepare.py','server.mjs'))
    migration=get('migration-verified')
    assert migration['ok'] and migration['oldKernel']!=migration['registeredKernel'] and len(migration['results'])==6
    old,*cases=migration['results']
    assert old['package']==index101 and old['exit']==1 and 'does not match' in old['reason']
    assert all(r['package']==inventory for r in cases)
    declined,=[r for r in cases if r['choice']=='unknown']
    assert declined['exit']==1 and 'outside the expected' in declined['reason']
    assert [r['commands']for r in cases if r.get('passed')]==[['42','43']]*4
    assert [r['sha'] for r in cases if r['choice']=='old']==[old['sha']]*3
    for name in ('installer-final','upgrade-v102','agent-flow-v102','sdk-js-v102','guide-v102','pages-30','history-37','opening-39-40-41','gallery-check-open'):
        assert get(name)['ok'],name
    for name in ('roles-v102','preview-matrix-final','pressure-v102b','motion-27'):
        assert get(name)['accepted'],name
    for name in ('machine-observations','upgrade-final','history-37','opening-39-40-41','motion-27','pages-30','gallery-open','e2e-summary'):
        assert get(name)['inventory']==legacy,name
    assert get('typing-101')['inventory']==index101
    for name in ('upgrade-v102','machine-102','ui-102'):
        assert get(name)['inventory']==inventory,name
    assert get('sdk-js-v102')['index']==get('guide-v102')['build']==inventory
    assert get('installer-final')['installer']=='68ed720c8279dd5ac2a81a785b3d56180025efdb16554ad87128e272edfe4c73'
    assert get('sdk-js-v102')['sdkLock']==sha(root/'examples/javascript/package-lock.json')
    assert get('guide-v102')['markdown']==sha(root/'evidence/usage-109.source')
    assert len(get('pressure-v102b')['checking'])==8 and all(x['ok'] and len(x['values'])==4 for x in get('pressure-v102b')['checking'])
    assert len(get('sdk-js-v102')['cases'])==23 and len(get('agent-flow-v102')['groups'])==27
    assert all(v['ok']for v in get('agent-flow-v102')['groups'])
    machine=get('machine-102')
    assert len(machine['observed'])==5 and len(machine['expected'])==48 and machine['passed']==240
    assert all(test==machine['expected']for test in machine['observed'].values())
    ui=get('ui-102')
    assert ui['ok'] and len(ui['cases'])==21 and not ui['issues'] and set(ui['hostOnly'])=={'timeout','absent'}
    assert sum(s['calls']for s in ui['cases'])==71 and sum(s['tabs']for s in ui['cases'])==81
    assert all(v['signed'] and v['match'] and v['activePreserved'] for v in ui['windows'])
    assert all(f['controls']<=1 and f['horizontal']<=1 for s in ui['cases'] for v in s['views'] for f in v['fields'])
    assert ui['settings']['visible'] and ui['settings']['standard']=='report'
    assert [ui['settings'][k] for k in ('languages','scenarios','views')]==[5,15,4]
    original=get('pages-190')
    assert original['ok'] and original['source']==original['agent']==original['widget']==ui['pages']['sha256']
    assert ui['pages']['receipt']==sha(root/'evidence/pages-190.json') and original['count']==184816
    pages=get('pages-30')
    assert pages['count']==184816 and pages['source']==pages['widget']==pages['agent']and pages['retained']['confirmed']
    arch=get('e2e-summary')['retention']
    assert arch['streamVerified'] and arch['capacity']['finished']==36
    assert arch['control']['sha']==arch['retained']['digest'] and arch['control']['bytes']==sum(arch['retained']['lengths'])==66295
    assert not arch['ok'] and {e['file']for e in arch['scriptAccess']if not e['ok']}=={'read.ps1','read.ts'}
    print('Проверено тестов архитектуры и контрактов',tests,'и результатов вычислений',machine['passed'])
    print('Сохранены ограничения запуска .ps1 и .ts в эксперименте MXC только для чтения.')
    hist=get('history-37')
    assert len(hist['scenes'])==hist['mounted']==3
    assert sum(len(s['rows'])for s in hist['scenes'])==97
    assert all(all(v['checks'].values())for s in hist['scenes']for v in s['rows'])
    gallery=get('gallery-open');opened=get('gallery-check-open');preview=get('preview-matrix-final')
    assert gallery['file']==opened['file'] and not opened['failures']and not opened['external']
    assert gallery['screens']==len(gallery['links'])==max(v['count']for v in opened['checks'])
    assert gallery['distinct']==len({r['sha'] for r in gallery['links']})
    assert len({tuple(row[:6]) for row in preview['frames']})==preview['total']==2400
    print('Проверены отчёты для',gallery['screens'],'состояний интерфейса и',preview['total'],'вариантов предпросмотра.')
    ledger=get('origin-83')['entries']
    assert [r['n']for r in ledger]==list(range(1,84)) and len({r['id']for r in ledger})==83
    matrix=(root/'docs/acceptance.md').read_text('utf8')
    assert all(matrix.count("| "+str(x['n'])+" | "+x['id']+" · "+x['title']+" |")==1 for x in ledger)
    local=get('bench-transport-102')
    report=get('summary-bench-transport-102')
    assert report['source']==sha(root/'evidence/bench-transport-102.json') and not report['failures']
    turns=[t for group in local['cases'] for t in group['results']]
    assert len(turns)==120 and all(x['ok'] for x in turns)
    for scenario,result in report['matrix'].items():
        for key in ('vsDirect','vsParallel'):
            score=result[key]
            assert score['pairs']==20 and score['speed']==(score['gain']>=.15 and score['interval'][0]>0 and score['p90Ratio']<=1.10)
    challenge=get('decisive-v102')
    left,right=challenge['variants']
    assert challenge['inventory']==inventory and challenge['test']==sha(root/'tests/decisive_page.py')
    assert challenge['ok'] and left['firstFive']==right['firstFive'] and left['expected']!=right['expected']
    assert challenge['changedByte']//32768==5
    for row,decision in ((left,'принять'),(right,'повторить')):
        out=row['received']
        assert row['calls']==7 and row['bytes']==out['bytes']==184816 and out['pages']==6
        assert out['digest']==row['expected'] and out['decision']==decision
    assert challenge['cut']['answer']['decision'] is None and challenge['cut']['calls']==6
    cancelled=get('cancel-contrast-observed')
    early=get('cancel-contrast-updated')
    assert early['package']==cancelled['package']=='1.0.2'
    assert all(r['state']=='cancelled' and r['same'] for r in early['states'])
    assert all(r['beforeCancelSHA256'] in {hashlib.sha256(('Контроль 17'+end).encode()).hexdigest()for end in ('\n','\r\n')} and r['writtenMs']>0 for r in cancelled['states'])
    stopped=get('pressure-v102')
    assert not stopped['accepted'] and stopped['memory'][-1]['freeMiB']<1650 and stopped['requested']==8
    assert stopped['engine']==get('pressure-v102b')['engine'] and stopped['version']==get('pressure-v102b')['version']
    assert cancelled['package']=='1.0.2' and cancelled['server']==content['plugins/native-code-mode/agent.mjs']
    assert cancelled['server']==get('agent-flow-v102')['entry']
    demo=get('example-pages-v102')
    assert demo['ok'] and demo['inventory']==inventory and not demo['inference']
    assert demo['example']==sha(root/'examples/pages-in-code-mode.js') and demo['test']=='64977a31f61fd9a5ac3498a90fe4ebe8ac4ceeef9fcff77e9918c439ee153632'
    assert len(demo['checks'])==10 and all(f['branches']==2 for f in demo['checks'])
    assert [f['answer']['quantity']for f in demo['checks']if 'answer'in f]==[0,None,7]
    assert sum(bool(f.get('rejected'))for f in demo['checks'])==7
    assert all(x['ownerIsError'] for x in get('cancel-contrast-original')['states'])
    assert {q['mode']for q in cancelled['states']}=={'raw','report','raw_view'}
    assert all((not q['ownerIsError'])and (not q['repeatIsError'])and q['readIsError']and q['denied']and q['private']and q['partial']and q['same'] for q in cancelled['states'])
    assert cancelled['late']==dict(isError=True,state='failed',exit=7)
    choice=get('free-selection-v101')
    assert choice['valid']and choice['correct']==len(choice['judgments'])==15 and all(q['ok']for q in choice['judgments'])
    assert choice['api']=='openrouter/openrouter/free' and choice['commandsExecuted']==choice['providedTools']==0
    editor=get('typing-101')
    assert editor['history']==legacy and editor['mountCount']==editor['peak']==2
    assert [q['calls']for q in editor['observations']]==[1,280,1,280]
    assert all(q['readback']==33 and q['peakVisible']==1 and q['verifiedEmpty']for q in editor['observations'])
    interruption=get('summary-desktop-R2')
    assert interruption['abort']['restored']and len(interruption['rows'])==56 and len(interruption['missing'])==9
    assert [f['n']for f in interruption['failures']]==[154,155,180]
    assert not interruption['complete'] and interruption['suite']['inventory']==index101
    for key in ('R1','R3','R4'):
        d=get('summary-desktop-'+key)
        assert d['suite']['inventory']==dict(R1=legacy,R3=index101,R4=inventory)[key]
        if key in ('R1','R3'):
            assert not d['missing'] and len(d['rows'])+len(d['failures'])*2==80
        else:
            assert not d['complete'] and d['frozenWindows']==len(d['inputs'])==13
            assert d['plannedWindows']==len(d['cohort'])==40 and d['missing']==list(range(313,340))
            assert sorted(map(int,d['inputs']))==list(range(300,313))
            assert [v['n']for v in d['cohort']]==list(range(300,340))
            assert [v['n']for v in d['failures']]==[311,312]
            assert all(v['responderRequests']==0 and v['observer'] and v['pidExited'] for v in d['failures'])
            assert [v['n']for v in d['delays']]==[304,309]
            assert len(d['rows'])==22 and all(r['seen'] for r in d['rows'])
            assert len(d['rows'])+2*(len(d['failures'])+len(d['missing']))==80
        assert len({r['turn']for r in d['rows']})==len(d['rows'])
        for scenario in ('kns','e7'):
            paired=d['results'][scenario]['wall']
            failed={(f['n']-dict(R1=100,R3=200,R4=300)[key])//4 for f in d['failures'] if f['kind']==scenario}
            if key=='R4':
                failed.update((q['n']-300)//4 for q in d['cohort'] if q['kind']==scenario and q['n'] in d['missing'])
                assert not paired['speed'] and paired['pairs']=={'kns':4,'e7':6}[scenario]
            assert paired['pairs']==20-2*len(failed)
            assert paired['speed']==(paired['pairs']==20 and paired['gain']>=.15 and paired['interval'][0]>0 and paired['p90Ratio']<=1.10)
    assert d['suite']['cli']==interruption['abort']['now']!=interruption['suite']['cli']
    assert d['suite']['example']==sha(root/'examples/pages-in-code-mode.js')
    assert all(v['tools']==(4 if v['kind']=='kns'else 2 if v['route']=='cell' else 11)for v in d['rows'])
    assert all(v['sourceBytes']==56761 for v in d['rows']if v['kind']=='e7')
    print('Сверены отмена, повторное ожидание и ввод. Дополнительная серия Desktop 1.0.2 не пройдена. Окон с отказом',len(d['failures']),'за границей отчёта',len(d['missing']))
    reduction=get('pages-summary-P2')
    assert reduction['suite']['inventory']==inventory and not reduction['suite']['inference']
    assert reduction['suite']['sources']['pages-in-code-mode.js']==sha(root/'examples/pages-in-code-mode.js')
    assert reduction['pages']==11 and reduction['bytes']==56761 and len(reduction['inputs'])==30
    assert all(q['wallMs']['n']<=20 for q in reduction['data'].values())
    assert sum(q['wallMs']['n']for q in reduction['data'].values())+2*len(reduction['failed'])==60
    assert not reduction['failed']
    for arm in ('direct','cell'):
        paired=reduction['comparisons'][arm]['wallMs']
        assert paired['pairs']==20 and paired['speed']==(paired['gain']>=.15 and paired['interval'][0]>0 and paired['p90Ratio']<=1.10)
        assert paired['base']['median']==reduction['data'][arm]['wallMs']['median']
        assert paired['proposed']['median']==reduction['data']['reduced']['wallMs']['median']
    print('Э7 и AUX прошли 60 проверок по 11 частям каждого ответа. Сравнение Desktop учитывается отдельно.')
    printed=[]
    for run in get('desktop-benchmarks')['trials']:
        pairs=collections.defaultdict(list)
        for t in run['rows']:pairs[t['pair']].append(t)
        assert len(pairs)==20 and len(run['rows'])==run['summary']['attempts']==40
        assert sum(t['warm']for t in run['rows'])==20 and all(len(g)==2 and g[0]['warm']==g[1]['warm'] for g in pairs.values())
        strict=sum(all(t['strict']for t in g)for g in pairs.values())
        assert strict==run['summary']['strictPairs'] and not run['summary']['speedClaim']
        printed.append(run['case']+' '+str(strict)+'/20')
    print('Локальные измерения 120/120. Прежние серии Desktop',', '.join(printed))
    print('Проверка записей пройдена. Она не устанавливает плагин и не заменяет живую приёмку.')
if __name__=='__main__':run()

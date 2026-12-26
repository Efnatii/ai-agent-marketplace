"""Verify the shipped code, results, regression chain and the offline HTML against one manifest."""
from pathlib import Path
import os,json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'verification'),str(ROOT/'tools')]
import snapshot120
V='1.0.21'
ENG='native-9173d79a7d9eb094'
OLD='4f3bf886124dcdf2f01ceae8a6dd0b8fea0760e17ddd9ea0b018c3bee5bcf3ac'
NEW='d507b91f97fab103f0d7cac7e0324926883b337e29a351576a94cbbf660ef8b7'
TRACKED=frozenset("""
README.md docs/commands.md docs/workbench.md docs/native-1.0.21.html docs/release-1.0.21.md
evidence/inventory-120.json
examples/locate-python-error.js examples/project-in-code-mode.js examples/step_geometry.py examples/verified-quote.py
tools/package_release.py tools/report121.py tools/report121.html.in
verification/compare_121.py verification/changed_121.py verification/repeated_121.py
tests/snapshot120.py tests/check_121.py tests/check_release.py tests/command_skills.py tests/explicit_commands.py
tests/roundtrip.py tests/data-bridge.mjs tests/data_bridge.py tests/documents_121.py tests/recipes_121.py tests/languages_121.py
tests/flow.mjs tests/window_grants.mjs tests/workbench.py tests/lab_views.mjs tests/report_121.mjs
""".split())
RECEIPTS=frozenset("""
commands-121.json compare-121.json injection-121.json market-ui-121.json marketplace-local121.json
regression-121.json repeated-121.json wintab-121.json widget-build-118.json preview-final21.json report-121.json
""".split())|snapshot120.check(ROOT)
def need(ok,message):
    if not ok:raise ValueError(message)
def load(p):return json.loads(p.read_bytes())
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root=ROOT):
    root=root.resolve()
    need(__debug__,'Запускайте проверки без -O.')
    if root!=ROOT:
        need(dig(root/'tests/check_121.py')==dig(Path(__file__)),'Другая версия проверки')
        need(dig(root/'evidence/release-121.json')==dig(ROOT/'evidence/release-121.json'),'Другая версия комплекта')
        need(dig(root/'evidence/manifest-120.txt')==snapshot120.INDEX,'Разные предыдущие версии')
        snapshot120.check(root)
    e=root/'evidence';plug=root/'plugins/native-code-mode'
    def read(name):return load(e/(name+'.json'))
    manifest=load(root/'inventory.json')
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-120.json')==OLD,'Опись')
    need(len(manifest)==174 and all(dig(root/f)==v for f,v in manifest.items()),'Полнота плагина')
    need(snapshot120.engine(root)==ENG and load(plug/'plugin.json')['version']==V,'Версия сервера')
    checked=read('release-121')
    for p in list(root/f for f in TRACKED)+list(e/f for f in RECEIPTS):
        need(p.is_file()and p.resolve()==p and p.is_relative_to(root),str(p))
    need(checked==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(e/f)for f in RECEIPTS}),'Состав выпуска 1.0.21')
    substitutions=set(snapshot120.previous(root))&TRACKED
    for name,h in snapshot120.previous(root).items():
        if name.startswith('plugins/') or name in substitutions or name in ('inventory.json','SHA256SUMS.txt')or name in {'evidence/'+n for n in RECEIPTS}:continue
        need(dig(root/name)==h,'Незапланированная замена '+name)
    app=read('marketplace-local121')
    need(app['accepted'] and app['files']==173 and app['sessions']==2 and app['calls']==26 and app['unchanged'] and not app['inference'],'Маркетплейс')
    c=read('commands-121');run=read('injection-121');views=read('market-ui-121');regs=read('regression-121')
    need(all(v['inventory']==NEW for v in [c,run,views,regs,app]),'Выпуск другой версии')
    need(len(c['commands'])==22 and sum(t['exclusive']for t in c['commands'])==21 and not c['modelRequests'],'Команды')
    skill={t['command'][1:]:t for t in c['commands']}
    need(len(skill)==22 and all(dig(plug/'skills'/name/'SKILL.md')==row['hash']for name,row in skill.items()),'Хеш навыка')
    turn=run['rows']
    need(len(turn)==23 and not run['failures']and not run['model_requests']and not turn[0]['received'],'Подключение команд')
    need(set(v['key']for v in turn[1:])==set(skill)and all(v['received']==[v['key']]and v['selected']and v['body'][v['key']]['full'] for v in turn[1:]),'Примесь другой команды')
    need(len(regs['node'])==18 and sum(v['tests']for v in regs['node'].values())==180 and sum(v['tests']for v in regs['python'].values())==32,'Тесты')
    for ext in ('mjs','py'):
        for name,v in regs['node' if ext=='mjs'else 'python'].items():need(dig(root/'tests'/(name+'.'+ext))==v['file'],name)
    old=read('wintab-121');w=read('widget-build-118');preview=read('preview-final21')
    need(old['same_runtime']and old['release_inventory']==NEW and old['captures']==36,'Первый прогон в Desktop')
    need(views['engine']==ENG and views['calls']==68 and views['threads']==24 and views['captures']==43 and views['interactive']==8,'Проверка Win+Tab')
    need(len(views['cases'])==23 and set(views['unrendered'])=={'negative'}and views['source_edit']==[30,45],'Проверка негативного пути')
    need(views['closed'] and views['different_desktop'] and views['restored'] and views['output']['num_bytes']==65 and views['output']['last']=='QF500','Изолированное окно')
    need(len(preview['frames'])==2400 and not any(preview[k]for k in ('errors','failures','external')),'Отрисовка')
    need(len(regs['browser']['lab'])==45 and regs['browser']['stability']==17 and w['html']==regs['browser']['runtime'],'Представления')
    need(dig(plug/'native-releases'/ENG/w['emitted'])==w['sha256'],'Код виджета')
    need(regs['workflow']['negative']['amount']is None and views['quote_minor']==822130 and len(regs['languages'])==10,'КОМПАС и рантаймы')
    import compare_121, repeated_121, report121
    compare_121.validate(read('compare-121'))
    repeated_121.validate(read('repeated-121'))
    report=read('report-121')
    need(report['paths']==6 and report['measurements']==324 and report['shots']==93 and not report['errors']and not report['external'],'Проверка автономного HTML')
    need(report121.report(root)==(root/'docs/native-1.0.21.html').read_bytes()and report121.model(root)['newCommands']==12,'Пересборка отчёта')
    docs=(root/'docs/release-1.0.21.md').read_text('utf8')
    need(list(map(int,re.findall(r'^\| (\d+) \|',docs,re.M)))==list(range(1,47)),'Карта изменений')
    return True
if __name__=='__main__':verify()

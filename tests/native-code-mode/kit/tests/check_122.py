"""Verify the shipped code, results, regression chain and the offline HTML against one manifest."""
from pathlib import Path
import os,json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'verification'),str(ROOT/'tools')]
import snapshot121
V='1.0.22'
ENG='native-66892d099cb51888'
OLD='d507b91f97fab103f0d7cac7e0324926883b337e29a351576a94cbbf660ef8b7'
NEW='7db2f0ce62a9d734494f34905b12188342c7595d53bff924586f920dcb3e76f3'
TRACKED=frozenset("""
README.md docs/commands.md docs/workbench.md docs/native-1.0.22.html docs/release-1.0.22.md evidence/inventory-121.json
tools/package_release.py tools/report122.py tools/report122.html.in
verification/compare_122.py verification/repeated_122.py verification/starts_122.py
tests/snapshot121.py tests/check_122.py tests/check_release.py tests/command_skills.py tests/explicit_commands.py
tests/window_grants.mjs tests/lab_views.mjs tests/report_122.mjs
""".split())
RECEIPTS=frozenset("""
commands-122.json compare-122.json injection-122.json market-ui-122.json marketplace-local122.json
regression-122.json repeated-122.json replication-122.json widget-build-118.json preview-final22.json
report-122.json parts-122.json desktop-extra-122.json
""".split())|snapshot121.check(ROOT)
def need(ok,message):
    if not ok:raise ValueError(message)
def load(p):return json.loads(p.read_bytes())
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root=ROOT):
    root=root.resolve()
    need(__debug__,'Запускайте проверки без -O.')
    if root!=ROOT:
        need(dig(root/'tests/check_122.py')==dig(Path(__file__)),'Другая версия проверки')
        need(dig(root/'evidence/release-122.json')==dig(ROOT/'evidence/release-122.json'),'Другая версия комплекта')
        need(dig(root/'evidence/manifest-121.txt')==snapshot121.INDEX,'Разные предыдущие версии')
        snapshot121.check(root)
    e=root/'evidence';plug=root/'plugins/native-code-mode'
    def read(name):return load(e/(name+'.json'))
    manifest=load(root/'inventory.json')
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-121.json')==OLD,'Опись')
    need(len(manifest)==174 and all(dig(root/f)==v for f,v in manifest.items()),'Полнота плагина')
    need(snapshot121.engine(root)==ENG and load(plug/'plugin.json')['version']==V,'Версия сервера')
    checked=read('release-122')
    for p in list(root/f for f in TRACKED)+list(e/f for f in RECEIPTS):
        need(p.is_file()and p.resolve()==p and p.is_relative_to(root),str(p))
    need(checked==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(e/f)for f in RECEIPTS}),'Состав выпуска 1.0.22')
    substitutions=set(snapshot121.previous(root))&TRACKED
    for name,h in snapshot121.previous(root).items():
        if name.startswith('plugins/') or name in substitutions or name in ('inventory.json','SHA256SUMS.txt')or name in {'evidence/'+n for n in RECEIPTS}:continue
        need(dig(root/name)==h,'Незапланированная замена '+name)
    app=read('marketplace-local122')
    need(app['accepted'] and app['files']==173 and app['sessions']==2 and app['calls']==26 and app['unchanged'] and not app['inference'],'Маркетплейс')
    c=read('commands-122');run=read('injection-122');views=read('market-ui-122');regs=read('regression-122')
    need(all(v['inventory']==NEW for v in [c,run,views,regs,app]),'Выпуск другой версии')
    need(len(c['commands'])==22 and sum(t['exclusive']for t in c['commands'])==21 and not c['modelRequests'],'Команды')
    skill={t['command'][1:]:t for t in c['commands']}
    need(len(skill)==22 and all(dig(plug/'skills'/name/'SKILL.md')==row['hash']for name,row in skill.items()),'Хеш навыка')
    turn=run['rows']
    need(len(turn)==23 and not run['failures']and not run['model_requests']and not turn[0]['received'],'Подключение команд')
    need(set(v['key']for v in turn[1:])==set(skill)and all(v['received']==[v['key']]and v['selected']and v['body'][v['key']]['full'] for v in turn[1:]),'Примесь другой команды')
    need(len(regs['node'])==18 and sum(v['tests']for v in regs['node'].values())==181 and sum(v['tests']for v in regs['python'].values())==32,'Тесты')
    for ext in ('mjs','py'):
        for name,v in regs['node' if ext=='mjs'else 'python'].items():need(dig(root/'tests'/(name+'.'+ext))==v['file'],name)
    extra=read('desktop-extra-122');w=read('widget-build-118');preview=read('preview-final22')
    need(views['engine']==ENG and views['calls']==68 and views['threads']==24 and views['captures']==54,'Проверка Win+Tab')
    need(len(views['cards'])==24 and {k for k,v in views['cards'].items()if not v['widgets']}=={'negative'},'Проверка пути отказа')
    need(views['closed'] and views['different_desktop'] and views['restored'] and views['focus_preserved_at_launch'],'Изолированное окно')
    need(views['tail']==dict(bytes=65,start=492,last=500) and not views['live_model'] and views['visible_peers']==1,'Дочитывание')
    target=views['targeted'];nav=target['after_navigation']
    need(target['rows']==1000000 and target['pageSize']==12 and target['last']==target['rows'] and target['middle']==499995,'Навигация по таблице')
    need(nav==dict(before='1.0.21',after=V,old_missing=True,plan=792,source=True),'Сохранение источника и плана SQL')
    need(target['pdf']==[2,1,2]and target['cell']=='Э7!D2'and target['formula']=='=B2*C2','Просмотр подтверждений')
    need(len(views['live'])==6 and all(v['mounts']==1 for v in views['live']),'Новые задания')
    need(extra['plugin']==NEW and not extra['public_pixels']and len(extra['shots'])+len(target['snapshots'])==49,'Подписи кадров')
    need(len(preview['frames'])==2400 and not any(preview[k]for k in ('errors','failures','external')),'Отрисовка')
    need(len(regs['browser']['lab'])==45 and regs['browser']['stability']==17 and w['html']==regs['browser']['runtime'],'Представления')
    need(dig(plug/'native-releases'/ENG/w['emitted'])==w['sha256'],'Код виджета')
    need(regs['workflow']['negative']['amount']is None and regs['workflow']['positive']['solid_occurrences']==1010
         and str(regs['workflow']['positive']['amount']).rstrip('0')=='8221.3' and len(regs['languages'])==10,'КОМПАС и среды')
    parts=read('parts-122')
    need(parts['inventory']==NEW and parts['verified_rollback']and parts['installed_twice']and parts['shared']==3,'Подбор библиотек')
    for key,count,size in [('tables-before',5,59065311),('readers-before',21,108012780),('both-before',23,154228933),('readers-delta',18,95163622),('full-before',246,646416191),('reinstalled',0,0)]:
        need((parts['files'][key],parts['wheel_bytes'][key])==(count,size),key)
    trial=parts['trial']
    need(trial['answer']==42 and trial['before']==['failed'] and trial['after']==['completed']and all(trial['missing'].values())and not trial['network_fetch'],'Установка при запросе')
    import starts_122, repeated_122, report122
    starts_122.validate(read('compare-122'),read('replication-122'))
    repeated_122.validate(read('repeated-122'))
    report=read('report-122')['reports']
    need(set(report)=={'public','desktop'},'Две версии HTML')
    for key,n in [('public',0),('desktop',49)]:
        b=report[key]
        need(b['pages']==5 and b['combinations']==36 and b['rows']==720 and b['shots']==n and b['features']==46 and b['commands']==22 and not b['errors']and not b['network'],'Проверка HTML '+key)
    data=root/'docs/native-1.0.22.html'
    need(dig(data)==report['public']['sha256']and report122.report(root)==data.read_bytes(),'Пересборка отчёта')
    docs=(root/'docs/release-1.0.22.md').read_text('utf8')
    need(all(k in docs for k in ('1.0.20','1.0.21',ENG,'# Библиотеки','20 пар','ограничения','Win+Tab','49 кадров')),'Описание выпуска')
    return True
if __name__=='__main__':verify()

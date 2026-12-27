"""Verify the shipped code, results, regression chain and the offline HTML against one manifest."""
from pathlib import Path
import os,json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'verification'),str(ROOT/'tools')]
import snapshot122
V='1.0.23'
ENG='native-1d1fd6686b11c7ab'
OLD='7db2f0ce62a9d734494f34905b12188342c7595d53bff924586f920dcb3e76f3'
NEW='5d168bf05c5568393c862ed27b9f928de91209b0b56ac5081014734b45f787a1'
TRACKED=frozenset("""
README.md docs/commands.md docs/workbench.md docs/architecture.md docs/native-1.0.23.html docs/release-1.0.23.md evidence/inventory-122.json
tools/package_release.py tools/report123.py tools/report123.html.in
verification/matched_123.py verification/connect_123.py
tests/snapshot122.py tests/check_123.py tests/check_release.py tests/command_skills.py tests/explicit_commands.py
tests/complete_choice_123.py tests/discovery_surface.mjs tests/free_action_123.py tests/intent_123.mjs tests/lab_views.mjs
tests/focus_123.mjs tests/route_choice_123.py tests/scaling_123.mjs tests/report_123.mjs
""".split())
RECEIPTS=frozenset("""
commands-ready123.json injection-ready123.json marketplace-ready123.json geometry-123.json agents-123.json
desktop-123.json matched-123.json connect-123.json regression-123.json widget-build-118.json pixels-123.json report-123.json guide-123.json
""".split())|snapshot122.check(ROOT)
def need(ok,message):
    if not ok:raise ValueError(message)
def load(p):return json.loads(p.read_bytes())
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def verify(root=ROOT):
    root=root.resolve()
    need(__debug__,'Запускайте проверки без -O.')
    if root!=ROOT:
        need(dig(root/'tests/check_123.py')==dig(Path(__file__)),'Другая версия проверки')
        need(dig(root/'evidence/release-123.json')==dig(ROOT/'evidence/release-123.json'),'Другая версия комплекта')
        need(dig(root/'evidence/manifest-122.txt')==snapshot122.INDEX,'Разные предыдущие версии')
        snapshot122.check(root)
    e=root/'evidence';plug=root/'plugins/native-code-mode'
    def read(name):return load(e/(name+'.json'))
    manifest=load(root/'inventory.json')
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-122.json')==OLD,'Опись')
    need(len(manifest)==175 and all(dig(root/f)==v for f,v in manifest.items()),'Полнота плагина')
    need(snapshot122.engine(root)==ENG and load(plug/'plugin.json')['version']==V,'Версия сервера')
    checked=read('release-123')
    for p in list(root/f for f in TRACKED)+list(e/f for f in RECEIPTS):
        need(p.is_file()and p.resolve()==p and p.is_relative_to(root),str(p))
    need(checked==dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
        files={f:dig(root/f)for f in TRACKED},receipts={f:dig(e/f)for f in RECEIPTS}),'Состав выпуска 1.0.23')
    substitutions=set(snapshot122.previous(root))&TRACKED
    for name,h in snapshot122.previous(root).items():
        if name.startswith('plugins/') or name in substitutions or name in ('inventory.json','SHA256SUMS.txt')or name in {'evidence/'+n for n in RECEIPTS}:continue
        need(dig(root/name)==h,'Незапланированная замена '+name)
    app=read('marketplace-ready123')
    need(app['accepted'] and app['files']==174 and app['sessions']==2 and app['calls']==26 and app['unchanged'] and not app['inference'],'Маркетплейс')
    c=read('commands-ready123');run=read('injection-ready123');views=read('geometry-123');regs=read('regression-123')
    need(all(v['inventory']==NEW for v in [c,run,views,regs,app]),'Выпуск другой версии')
    need(len(c['commands'])==22 and sum(t['exclusive']for t in c['commands'])==21 and not c['modelRequests'],'Команды')
    skill={t['command'][1:]:t for t in c['commands']}
    need(len(skill)==22 and all(dig(plug/'skills'/name/'SKILL.md')==row['hash']for name,row in skill.items()),'Хеш навыка')
    turn=run['rows']
    need(len(turn)==23 and not run['failures']and not run['model_requests']and not turn[0]['received'],'Подключение команд')
    need(set(v['key']for v in turn[1:])==set(skill)and all(v['received']==[v['key']]and v['selected']and v['body'][v['key']]['full']and v['body'][v['key']]['complete_body'] for v in turn[1:]),'Примесь другой команды')
    need(len(regs['node'])==19 and sum(v['tests']for v in regs['node'].values())==258 and sum(v['tests']for v in regs['python'].values())==32,'Тесты')
    for ext in ('mjs','py'):
        for name,v in regs['node' if ext=='mjs'else 'python'].items():need(dig(root/'tests'/(name+'.'+ext))==v['file'],name)
    import report123, matched_123, connect_123
    w=read('widget-build-118')
    need(dig(plug/'native-releases'/ENG/w['emitted'])==w['sha256'] and w['html']==views['compiled'],'Код виджета')
    pix=read('pixels-123');agents=read('agents-123');guide=read('guide-123')
    matched=read('matched-123');connect=read('connect-123')
    report=read('report-123')
    need(all(s['inventory']==NEW for s in (pix,agents,guide,matched,connect,report)),'Опись свидетельств')
    need(all(s['server']==dig(plug/'server.mjs') and s['engine']==ENG for s in (agents,regs,views)),'Сервер')
    need(matched['new_server']==dig(plug/'server.mjs') and not matched['pilotIncluded'],'Испытана чужая версия')
    need(matched_123.stats(matched)==matched['summary'] and matched['summary']['calls']==420,'Пересчёт пар')
    need(connect_123.stats(connect['pairs'])==connect['summary'],'Пересчёт подключений')
    need(agents['provider']=='openrouter/free'and agents['tier']=='default' and agents['examplesPassed'],'Маршрут')
    need(dig(root/'tests/complete_choice_123.py')==agents['probe'],'Проверка выбора модели')
    body=(plug/'skills/native-execution/SKILL.md').read_text(encoding='utf-8-sig').split('---',2)[2].strip().encode()
    need(hashlib.sha256(body).hexdigest()==agents['skillBody'] and len(body)<=7000,'Текст навыка')
    rows=agents['releasedPrompt']
    need(len(rows)==4 and all(v['http']==200 and v['usage']['cost']==0 for v in rows),'Результаты OpenRouter')
    need(sum(t['exact'] for t in rows)==2 and sum(t['selected']for t in rows)==3 and rows[3]['finish']=='length','Состав ответов')
    need(agents['executed'][0]['ok'] and agents['executed'][1]['version']==ENG,'Подтверждение выбора в Codex')
    need(len(guide['assist'])==2 and all(v['selected']and not v['exact'] and v['wire']=='openrouter/free' for v in guide['assist']),'Сохранены ошибки подсказок')
    docs=(root/'docs/release-1.0.23.md').read_text('utf8')
    example=docs.split('\x60\x60\x60javascript\n')[1].split('\n\x60\x60\x60')[0]
    need(hashlib.sha256(example.encode()).hexdigest()==guide['code'],'Подмена примера')
    need([v['scenario'] for v in guide['verified']]==['ok','sum','count'],'Отрицательные сценарии')
    for r in guide['verified']:
        t=r['table'];name=r['scenario']
        need(r['catalog']['found']==6 and r['calls']==[['native_js','js','completed']]*2,'Вызовы примера')
        need(t['ok']==(name=='ok') and t['sums']=={'qty':'0'} and t['count']==1 and
             [v['kind'] for v in t['issues']]==([]if name=='ok'else [name]),'Условия примера')
    wf=regs['workflow']['positive']
    need(len(wf['calls'])==12 and all(v[2]=='completed'for v in wf['calls'])and
         sum(v[0]=='kompas3d'for v in wf['calls'])==3 and wf['amount']=='8221.3','КНС и Э7')
    need(regs['workflow']['negative']==dict(missing='KM2',amount=None,blocked=True),'Пропущенный элемент')
    need(regs['parts']['count']==23 and regs['parts']['before']==['failed'] and regs['parts']['after']==['completed'] and
         regs['parts']['answer']==42 and len(regs['languages'])==10 and regs['languages']['csharp']==[0,0,1,0] and
         all(codes[-1]==0 for codes in regs['languages'].values()) and regs['lab']['reused'],'Среды и повтор')
    need([x[1] for x in regs['install']]==['1.0.22',V,V,'1.0.22',V],'Откат и обновление')
    need(views['compiled']==pix['compiled']and views['browser']==pix['browser'],'Источник кадров')
    kinds={'table','pdf','gallery','timeline','mesh','sql','diff','error','trace','source','json','index.source','index.search','edit','query'}
    ids={f'{theme}-{width}-{scale}-{k}'for theme in ('light','dark')for width in (384,736)for scale in (80,100,125,150,175,200)for k in kinds}
    shots=views['frames']
    valid={f"{v['theme']}-{v['base']}-{v['z']}-{v['k']}" for v in shots if v['stable']and not v['over'] and v['clip']<=0 and not v['clipped']}
    need(len(shots)==360 and ids==valid==set(pix['shots']),'Полнота масштабов')
    need(sum(bool(t['previousClipped'])for t in shots)==views['before']['oldSortCases']==48,'Воспроизведение обрезания')
    need(len(views['live'])==4 and all(len(t['frames'])==5 and t['frames'][0]['height']==t['frames'][-1]['height'] for t in views['live']),'Возврат масштаба')
    need(len(views['cycles'])==144 and all(v['ok']for v in views['cycles']),'Смена масштаба')
    need(len(views['interactions'])==45 and len(views['observations'])==17 and all(v['stable']for v in views['observations']),'Устойчивость')
    need(views['focus']['returned'] and all(views['focusBefore'][k] and not views['focus'][k]for k in ('background','synthetic','fallback')),'Фокус')
    need(views['idle']['sizeChanges']==0 and views['aborted']['completed']==30,'Границы проверки')
    window=read('desktop-123')
    need(window['codeUnderTest']=='pre-focus'and not window['desktopBuildIsRelease'] and
         window['engine']!=ENG and window['focusHandoff']=='paused','Не приписывать промежуточные замеры итоговому клиенту')
    need(len(window['at100'])==24 and sum(x['calls']for x in window['at100'].values())==68 and
         {k for k,x in window['at100'].items()if not x['visible']}=={'negative'},'Карточки Codex App')
    need(len(window['at125'])==8 and all(x['motion']['count']==20 and len(x['motion']['arr'])==1 for x in window['at125'].values()),'Окно при 125%')
    need(window['tail']['last']=='QF500' and window['actions']['sheet-end']['last'].split('\t')[0]=='1000000'and
         window['actions']['mag-zoom']['zoom']=='true'and window['actions']['mag-reset']['zoom']=='false','Действия в окне')
    for name,count in [('public',360),('desktop',421)]:
        item=report[name]
        need(item['caps']==dict(frames=count,zoom=True,skills=22,operations=46),'Полнота HTML')
    pub=report['public']
    need(not report['desktop']['included'] and not pub['errors']and not pub['net'] and
         all(not s['over'] and not s['defects'] for s in pub['states']) and
         {s['w']for s in pub['states']}=={256,320,384,736,920,1260,1280},'Галерея')
    data=root/report123.PUBLIC
    need(dig(data)==pub['sha'] and report123.render(root)==data.read_bytes(),'Побайтная сборка отчёта')
    need(all(k in docs for k in ('1.0.22',ENG,'20 пар','проверка','Win+Tab','OpenRouter','table.check')),'Описание выпуска')
    return True
if __name__=='__main__':verify()

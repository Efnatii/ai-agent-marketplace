"""Cross-check the runtime, command injection, operation selection and zoom evidence offline."""
from pathlib import Path
from itertools import product
import json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot124 as prior
V='1.0.25'
ENG='native-e7398049b418ace7'
OLD='5f1f227f1e8d8fd02956ff7e0dfd54c3b5d19121d2f441c5398f0bc2294463c8'
NEW='f95a157df7ba82910dc8f3e3c94f94e61b03b55de1971afb3853ae0c2464a4cb'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.25.md evidence/inventory-124.json
tools/package_release.py tests/measure_help125.mjs
tests/snapshot124.py tests/check_125.py tests/check_release.py tests/command_skills.py
tests/explicit_commands.py tests/intent_125.mjs tests/intent_extra125.mjs tests/real_routes125.py
""".split())
RECEIPTS=frozenset("""
commands-local125.json injection-local125.json marketplace-local125.json routes-local125.json
regression-125.json viewport-125.json time-help-125.json model-samples-125.json
""".split())|prior.check(ROOT)
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def need(ok,explain):
    if not ok:raise ValueError(explain)
def verify(root=ROOT):
    need(__debug__,'Запустите без -O.')
    root=root.resolve()
    e=root/'evidence'
    q=root/'plugins/native-code-mode'
    t=root/'tests'
    if root!=ROOT:
        for f in ('tests/check_125.py','evidence/release-125.json','evidence/manifest-124.txt'):
            need(dig(root/f)==dig(ROOT/f),f)
        prior.check(root)
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-124.json')==OLD,'Описи версий')
    actual=load(root/'inventory.json')
    need(len(actual)==175 and prior.engine(root)==ENG,'Состав')
    for name,value in actual.items():need(dig(root/name)==value,name)
    for p in [q/'plugin.json',q/'.codex-plugin/plugin.json']:
        v=load(p)
        need(v['version']==V and v['name']=='native-code-mode',p)
    for name,val in prior.previous(root).items():
        if name.startswith('plugins/')or name in TRACKED or name in ('inventory.json','SHA256SUMS.txt'):continue
        need(dig(root/name)==val,name)
    expected=dict(version=V,engine=ENG,previous=OLD,inventory=NEW,
                  files={f:dig(root/f) for f in TRACKED},receipts={f:dig(e/f)for f in RECEIPTS})
    need(load(e/'release-125.json')==expected,'Сводная опись выпуска')
    reg=load(e/'regression-125.json')
    c=load(e/'commands-local125.json')
    i=load(e/'injection-local125.json')
    m=load(e/'marketplace-local125.json')
    r=load(e/'routes-local125.json')
    need(all(d['inventory']==NEW for d in (c,i,m,r,reg)),'Версии проверок')
    need(m['test']==dig(t/'marketplace_install.py') and m['version']==V and m['catalog']=='efnatii-ai-agent-marketplace'and
         m['files']==m['checkedAgain']==174 and m['accepted']and m['sessions']==2 and m['calls']==26 and
         all(step['exit']==0 for step in m['flight']),'Установка в отдельном профиле')
    need(c['unchanged'] and i['unchanged'] and m['unchanged'] and not m['inference'] and not r['inference'] and
         c['modelRequests']==i['model_requests']==0 and not i['failures'],'Изоляция')
    commands={x['command'][1:]:x for x in c['commands']}
    need(len(c['commands'])==len(commands)==22 and len(i['rows'])==23 and not i['rows'][0]['received']and
         set(commands)=={x['key']for x in i['rows'][1:]}=={s.parent.name for s in (q/'skills').glob('*/SKILL.md')},'Команды')
    for row in i['rows'][1:]:
        key=row['key']
        entry=commands[key]
        need(entry['exclusive']==(key!='native-execution') and entry['registered']=='native-code-mode:'+key and entry['hash']==dig(q/'skills'/key/'SKILL.md'),key)
        body=row['body'][key]
        need(row['selected'] and row['received']==[key]and body['complete_body']and body['full'] and
             body['lines']==body['matched'] and body['lines']>0 and not body['missing'],key)
    need(r['test']==dig(t/'real_routes125.py')and r['verified']and r['ranks']==[1]*13 and r['cli']==m['cli']==reg['prior']['runtime']
         and r['prompts']==reg['prior']['samePrompts'] and len(set(r['prompts']))==13 and r['discovery']['entry']==1
         and r['discovery']['available']and reg['prior']['inventory']==OLD and
         reg['prior']['observed']==[1]*13 and reg['prior']['evidence']==dig(e/'routes-local124.json'),'Поиск по формулировке')
    need(r['calls']==sum(len(p['calls'])for p in r['probes'])==30 and all(s=='completed'for p in r['probes']for s in p['status'])
         and r['actions']==dict(file='apply_patch',read='---\nname: native-execution',ref=['42','63','42'],powershell='language',cell='edit'),
         'Расчёт, замена строки и повтор')
    for group in (reg['suites'],reg['python']):
        for key,item in group.items():need(item['file']==dig(t/key),key)
    need(len(reg['suites'])==21 and sum(i['tests'] for i in reg['suites'].values())==435 and
         all(i['pass']==i['tests'] and not any(i[f]for f in ('fail','cancelled','skipped','todo')) for i in reg['suites'].values()),'Набор Node')
    need({k:i['cases']for k,i in reg['python'].items()}=={'documents_121.py':9,'recipes_121.py':8,'workbench.py':15},'Набор Python')
    for role,version,passed,engine,inventory in [('old','1.0.24',214,prior.OLD,load(e/'inventory-124.json')),('new',V,254,ENG,actual)]:
        s=reg['selection'][role]
        need(s['release']==version and s['node']==reg['node']and s['tests']==254 and s['pass']==passed and
             s['fail']==len(s['examples'])==254-passed and all(s[k]==0 for k in ['skipped','todo','cancelled']) and
             s['entry']==inventory['plugins/native-code-mode/native-releases/'+engine+'/native-operation-help.mjs']and
             s['sources']=={n:dig(t/n)for n in ('intent_123.mjs','intent_124.mjs','intent_125.mjs')},'Сравнение '+role)
    need([x['action']for x in reg['install']]==['start','upgrade','idempotence','rollback','candidate'],'Сценарий отката')
    for x,old in zip(reg['install'],[True,False,False,True,False]):
        inv=load(e/'inventory-124.json')if old else actual
        need(x['registered']==1 and x['verified']==175 and x['version']==('1.0.24'if old else V) and
             x['sourceHash']==(OLD if old else NEW)and x['engine']==(prior.OLD if old else ENG)and
             x['entryHash']==inv['plugins/native-code-mode/server.mjs'],'Обновление и откат')
    labels=['script_path','job_ids','load_parts','table.page','service_mcp','code_mode','save_as','object.page','language','apply_patch']
    need(r['boundary']==[dict(version=V,choice=n)for n in labels],'Похожие задания')
    advice=reg['advice']
    need(advice['verified']and not advice['inference']and advice['host']==m['cli']and advice['source']==NEW and
         len({item['prompt']for item in advice['rows']})==len(advice['rows'])==30,'Запрос справки в ячейке')
    additional=reg['additional']
    for tag,who,passed in [('previous','old',17),('current','new',30)]:
        record=additional[tag]
        need(record['entry']==reg['selection'][who]['entry'] and record['passed']==passed==
             sum(o['expected']==o['value']for o in record['rows']) and len(record['rows'])==record['total']==30,tag)
    need(all((a['query'],a['expected'])==(b['query'],b['expected']) for a,b in
         zip(additional['previous']['rows'],additional['current']['rows'])),'Сопоставимость заданий')
    history=load(e/'zoom-124.json')
    shape=load(e/'viewport-125.json')
    checks=reg['zoom']
    need(checks['html']==history['versions'][1]['sha']==load(e/'geometry-123.json')['compiled']and
         checks['previous']==dig(e/'zoom-124.json'),'Версия карточек')
    all_views=list(history['labels'])
    need(set(shape)=={'tab-local','tab-measure','tab-edge'}and len(all_views)==15,'Наборы кадров')
    for name,levels,kinds in [('tab-local',[80,100,125,150,175,200],['table','edit','query']),
                              ('tab-measure',[75,90,110,135,225],all_views),('tab-edge',[75,90],all_views)]:
        s=shape[name]
        need(s['version']==V and s['engine']==ENG and s['html']==checks['html']and s['zoomControl']=='chrome.tabs.setZoom',name)
        expect={'-'.join(map(str,k))for k in product(('dark','light'),(736,384),levels,kinds)}
        need(set(s['items'])==expect and len(expect)==checks['counts'][name],name)
        need(len(s['resize'])==4 and all(len(y['frames'])==5 and y['frames'][0]['height']==y['frames'][-1]['height']
             for y in s['resize']),'Возврат к исходному масштабу')
        for key,x in s['items'].items():
            theme,base,z,kind=key.split('-')
            need(x['stable'] and x['width']>0 and abs(x['dpr']-int(z)/100)<.001 and x['over']<=1 and x['clip']<=1 and
                abs(x['width']*x['dpr']-int(base))<=2.05 and (x['selected']is None or x['selected']>=24),key)
            if name=='tab-edge':need(x['gap']>=0 and key in shape['tab-measure']['items'],key)
            if name=='tab-measure':need(re.fullmatch('[a-f0-9]{64}',x['sha']),key)
    for zoom in [75,90]:
        need(min(x['gap']for k,x in shape['tab-edge']['items'].items()if k.split('-')[2]==str(zoom))==checks['gaps'][str(zoom)],str(zoom))
    samples=load(e/'model-samples-125.json')
    need(set(samples)=={'survey-125','concise-124','concise-125','guided-125','syntax-125'},'Серии модели')
    for key,group in samples.items():
        need(len(group)==(1 if key=='syntax-125'else 3),key)
        for pos,q in enumerate(group):
            need(q['wire']=='openrouter/free'and q['model']=='openrouter/openrouter-free'and q['tier']=='default'and
                 q['usage']['cost']==0 and not q['toolExecution']and q['synthetic']and q['group']==pos,key)
            if q['ok']:
                need(len(q['cases'])==10 and q['correct']==sum(v['accepted']for v in q['cases']),key)
            else:need('failure'in q and 'cases'not in q,key)
    need(all(not q['ok']and q['finish']=='length'for q in samples['survey-125'])and
         sum(q['correct']for q in samples['concise-125'])==24 and not samples['guided-125'][0]['ok']and
         sum(q['correct']for q in samples['guided-125'][1:]+samples['syntax-125'])==29,'Результаты выбора')
    from statistics import median
    import random
    speed=load(e/'time-help-125.json')
    need(len(speed['pairs'])==20 and speed['hashes']['node']==reg['node'] and not speed['timeouts']and
         speed['hashes']['measure']==dig(t/'measure_help125.mjs')and speed['hashes']['old']==load(e/'inventory-124.json')['plugins/native-code-mode/server.mjs']
         and speed['hashes']['new']==dig(root/'plugins/native-code-mode/server.mjs'),'Среда сравнения')
    for idx,pair in enumerate(speed['pairs'],1):
        need(pair['i']==idx and pair['order']==(['old','new']if idx%2 else['new','old']) and pair['hashes']==speed['hashes']
             and all(pair[n]['tasks']==30 and pair[n]['repetitions']==24 and pair[n]['version']==v
                     for n,v in [('old','1.0.24'),('new',V)]),'Порядок пар')
    for key in ['cold','warm','wall','bytes']:
        a,b=([p[who][key]for p in speed['pairs']] for who in ['old','new'])
        changes=[(1-y/x)*100 for x,y in zip(a,b)]
        rnd=random.Random(125)
        estimates=sorted(median(rnd.choices(changes,k=20)) for _ in range(8000))
        actual=[round(val,4) for val in [median(a),median(b),sorted(a)[17],sorted(b)[17],median(changes),estimates[199],estimates[7799]]]
        need(speed['stats'][key]==actual,key)
if __name__=='__main__':verify()

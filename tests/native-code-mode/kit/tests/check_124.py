"""Cross-check the runtime, command injection, operation selection and zoom evidence offline."""
from pathlib import Path
from itertools import product
import json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot123 as prior
V='1.0.24'
ENG='native-70f511ae2c651ca1'
OLD='5d168bf05c5568393c862ed27b9f928de91209b0b56ac5081014734b45f787a1'
NEW='5f1f227f1e8d8fd02956ff7e0dfd54c3b5d19121d2f441c5398f0bc2294463c8'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.24.md evidence/inventory-123.json
tools/package_release.py tools/report123.py
tests/snapshot123.py tests/check_124.py tests/check_release.py tests/command_skills.py
tests/explicit_commands.py tests/intent_124.mjs tests/real_routes124.py
""".split())
RECEIPTS=frozenset("""
commands-local124.json injection-local124.json marketplace-local124.json routes-local124.json
regression-124.json zoom-124.json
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
        for f in ('tests/check_124.py','evidence/release-124.json','evidence/manifest-123.txt'):
            need(dig(root/f)==dig(ROOT/f),f)
        prior.check(root)
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-123.json')==OLD,'Описи версий')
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
    need(load(e/'release-124.json')==expected,'Сводная опись выпуска')
    reg=load(e/'regression-124.json')
    c=load(e/'commands-local124.json')
    i=load(e/'injection-local124.json')
    m=load(e/'marketplace-local124.json')
    r=load(e/'routes-local124.json')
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
    need(r['test']==dig(t/'real_routes124.py')and r['verified']and r['ranks']==[1]*13 and r['cli']==m['cli']==reg['prior']['runtime']
         and r['prompts']==reg['prior']['samePrompts'] and len(set(r['prompts']))==13 and r['discovery']['entry']==1
         and r['discovery']['available']and reg['prior']['inventory']==OLD and
         reg['prior']['observed']==[int(n not in (7,10))for n in range(13)],'Поиск по формулировке')
    need(r['calls']==sum(len(p['calls'])for p in r['probes'])==20 and all(s=='completed'for p in r['probes']for s in p['status'])
         and r['actions']==dict(file='apply_patch',read='---\nname: native-execution',ref=['42','63','42'],powershell='language',cell='edit'),
         'Расчёт, замена строки и повтор')
    for group in (reg['suites'],reg['python']):
        for key,item in group.items():need(item['file']==dig(t/key),key)
    need(len(reg['suites'])==20 and sum(i['tests'] for i in reg['suites'].values())==334 and
         all(i['pass']==i['tests'] and not any(i[f]for f in ('fail','cancelled','skipped','todo')) for i in reg['suites'].values()),'Набор Node')
    need({k:i['cases']for k,i in reg['python'].items()}=={'documents_121.py':9,'recipes_121.py':8,'workbench.py':15},'Набор Python')
    for role,version,passed,engine,inventory in [('old','1.0.23',117,prior.OLD,load(e/'inventory-123.json')),('new',V,153,ENG,actual)]:
        s=reg['selection'][role]
        need(s['release']==version and s['node']==reg['node']and s['tests']==153 and s['pass']==passed and
             s['fail']==len(s['examples'])==153-passed and all(s[k]==0 for k in ['skipped','todo','cancelled']) and
             s['entry']==inventory['plugins/native-code-mode/native-releases/'+engine+'/native-operation-help.mjs']and
             s['sources']=={n:dig(t/n)for n in ('intent_123.mjs','intent_124.mjs')},'Сравнение '+role)
    need([x['action']for x in reg['install']]==['start','upgrade','idempotence','rollback','candidate'],'Сценарий отката')
    for x,old in zip(reg['install'],[True,False,False,True,False]):
        inv=load(e/'inventory-123.json')if old else actual
        need(x['registered']==1 and x['verified']==175 and x['version']==('1.0.23'if old else V) and
             x['sourceHash']==(OLD if old else NEW)and x['engine']==(prior.OLD if old else ENG)and
             x['entryHash']==inv['plugins/native-code-mode/server.mjs'],'Обновление и откат')
    z=load(e/'zoom-124.json')
    a,b=z['versions']
    checks=reg['zoom']
    need(a['version']=='1.0.22'and b['version']==V and b['inventory']==NEW and b['engine']==ENG and
         b['sha']==load(e/'geometry-123.json')['compiled'] and a['narrow']==48 and b['narrow']==0 and
         a['width'][1]<12 and b['width'][0]>=24 and b['minGap']>0 and b['widthCases']==48,'Сортировка')
    need(z['tab']=='chrome.tabs.setZoom' and z['levels']==[80,100,125,150,175,200] and checks['states']==64 and
         checks['scenes']==z['cases']==360 and len(z['labels'])==15 and checks['images']==720 and
         z['tests']['transitions']==144 and z['tests']['fast']==48 and z['tests']['engine']==ENG,'Смена масштаба')
    expect={'-'.join(map(str,k))for k in product(('dark','light'),(736,384),z['levels'],z['labels'])}
    need(set(z['items'])==expect,'Набор карточек')
    for name,sides in z['items'].items():
        need(len(sides)==2 and all(re.fullmatch('[0-9a-f]{64}',x['sha'])and x['w']>0 and x['h']>0 for x in sides),name)
        x=sides[1]
        need(0<=x.get('edge',0)<=1 and x.get('gap',1)>=0 and x.get('n',24)>=24,name)
    need({n for n,v in z['items'].items()if v[1].get('edge')}==set(b['rounding'])and len(b['rounding'])==10 and
         all('-80-'in k for k in b['rounding']) and sum(x[1]['checked']for x in z['items'].values())==b['checks']==2424,'Расхождения рамок')
if __name__=='__main__':verify()

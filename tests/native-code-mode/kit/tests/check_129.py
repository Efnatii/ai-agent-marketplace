"""Cross-check the runtime, command injection, operation selection and zoom evidence offline."""
from pathlib import Path
from itertools import product
import json,hashlib,sys,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import snapshot128 as prior
V='1.0.29'
ENG='native-5a894a63a29a009b'
OLD='a5d2800ca2f2e221f112ce96e0a0cdc92d0c24eb49dcd4b6780368eb05ba5fef'
NEW='467cb8652d72b2ef7947bb33efa9a6387c6836197d47d62f095a7871bc0d825f'
TRACKED=frozenset("""
README.md docs/commands.md docs/release-1.0.29.md evidence/inventory-128.json
tools/package_release.py tools/version.py
tests/snapshot128.py tests/check_129.py tests/check_release.py tests/roundtrip.py
tests/real_routes129.py tests/harness129.py tests/libraries129.py tests/locked_sources129.mjs
tests/extensions129.py tests/matrix129.py tests/desktop_cases129.py tests/desktop_recovery129.py
tests/desktop_repeat129.mjs tests/permissions129.py tests/titles_129.mjs tests/title_flow129.py
tests/choice129.py tests/selection129.py tests/live_choice129.py tests/widget_identity129.mjs
tests/paired129.py tests/project129.py tests/limits129.py tests/bun_plugin129.py
tests/extra129.py tests/extra129.json tests/stamp_129.py tests/skills_129.py
""".split())
RECEIPTS=frozenset("""
commands-local129.json injection-local129.json marketplace-local129.json routes-local129.json
regression-129.json interface-129.json desktop-129.json features-129.json paired-129.json
routes-model-129.json blind-129.json marketplace-bench129.json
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
        for f in ('tests/check_129.py','evidence/release-129.json','evidence/manifest-128.txt'):
            need(dig(root/f)==dig(ROOT/f),f)
        prior.check(root)
    need(dig(root/'inventory.json')==NEW and dig(e/'inventory-128.json')==OLD,'Описи версий')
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
    need(load(e/'release-129.json')==expected,'Сводная опись выпуска')
    reg=load(e/'regression-129.json')
    c=load(e/'commands-local129.json')
    i=load(e/'injection-local129.json')
    m=load(e/'marketplace-local129.json')
    r=load(e/'routes-local129.json')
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
    need(r['test']==dig(t/'real_routes129.py')and r['verified']and r['ranks']==[1]*13 and r['cli']==m['cli']==reg['prior']['runtime']
         and r['prompts']==reg['prior']['samePrompts'] and len(set(r['prompts']))==13 and r['discovery']['entry']==1
         and r['discovery']['available']and reg['prior']['inventory']==OLD and
         reg['prior']['observed']==[1]*13 and reg['prior']['evidence']==dig(e/'routes-local128.json'),'Поиск по формулировке')
    need(r['calls']==sum(len(p['calls'])for p in r['probes'])==36 and all(s=='completed'for p in r['probes']for s in p['status'])
         and r['actions']==dict(file='apply_patch',read='---\nname: native-execution',ref=['42','63','42'],powershell='language',cell='edit'),
         'Расчёт, замена строки и повтор')
    for group in (reg['suites'],reg['python']):
        for key,item in group.items():need(item['file']==dig(t/key),key)
    need(len(reg['suites'])==23 and sum(i['tests'] for i in reg['suites'].values())==514 and
         all(i['pass']==i['tests'] and not any(i[f]for f in ('fail','cancelled','skipped','todo')) for i in reg['suites'].values()),'Набор Node')
    need({k:i['cases']for k,i in reg['python'].items()}=={'documents_121.py':9,'recipes_121.py':8,'workbench.py':15},'Набор Python')
    need([x['action']for x in reg['install']]==['start','upgrade','idempotence','rollback','candidate'],'Сценарий отката')
    for x,old in zip(reg['install'],[True,False,False,True,False]):
        inv=load(e/'inventory-128.json')if old else actual
        need(x['registered']==1 and x['verified']==175 and x['version']==('1.0.28'if old else V) and
             x['sourceHash']==(OLD if old else NEW)and x['engine']==(prior.OLD if old else ENG)and
             x['entryHash']==inv['plugins/native-code-mode/server.mjs'],'Обновление и откат')
    labels=['script_path','job_ids','load_parts','table.page','service_mcp','code_mode','save_as','object.page','language','apply_patch']
    need(r['boundary']==[dict(version=V,choice=n)for n in labels],'Похожие задания')
    from skills_129 import validate
    need(validate(root)==22,'Навыки и выбор действия')
    for field,expected in [('native-workbench.mjs',"const VERSION='"+V+"';"),('native_lab/__init__.py',"VERSION='"+V+"'")]:
        need(expected in (q/'native-releases'/ENG/field).read_text('utf8'),field)
    need((q/'skills/native-execution/references/workbench.md').read_text('utf8').count(V)==2,'Устаревшая версия в навыке')
    history=load(e/'zoom-124.json')
    shape=load(e/'viewport-128.json')
    checks=reg['zoom']
    need(checks['html']==history['versions'][1]['sha']==load(e/'geometry-123.json')['compiled']and
         checks['previous']==dig(e/'zoom-124.json'),'Версия карточек')
    all_views=list(history['labels'])
    need(set(shape)=={'tab-local','tab-measure','tab-edge'}and len(all_views)==15,'Наборы кадров')
    for name,levels,kinds in [('tab-local',[80,100,125,150,175,200],['table','edit','query']),
                              ('tab-measure',[75,90,110,135,225],all_views),('tab-edge',[75,90],all_views)]:
        s=shape[name]
        need(s['version']=='1.0.28' and s['engine']==prior.OLD and s['html']==checks['html']and s['zoomControl']=='chrome.tabs.setZoom',name)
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
    transitions=load(e/'transition-128.json')
    need(transitions['html']==checks['html'] and not transitions['errors'] and transitions['zoomControl']=='chrome.tabs.setZoom'
         and transitions['version']=='1.0.28' and transitions['rel']==prior.OLD,'Изменение масштаба')
    movement=transitions['results']
    need(len(movement)==144 and all(m['ok'] and m['focus']for m in movement),'Фокус в редакторе')
    from collections import Counter
    need(Counter((m['theme'],m['base'],m['k'],m['burst']) for m in movement)==
         Counter({(theme,width,kind,b):6 if b else 12 for theme,width,kind,b in product(['dark','light'],[384,736],['edit','query'],[True,False])}),'Сценарии изменения масштаба')

    need(reg['view']['count']==checks['counts'] and reg['view']['html']==checks['html']and reg['view']['rel']==ENG and
         reg['view']['version']==V and reg['view']['transitions']==len(movement),'Идентичность скомпилированной разметки')
    for key,value in reg['zoomSources'].items():need(dig(e/key)==value,key)
    features=load(e/'features-129.json')
    need(features['test']==dig(t/'harness129.py')and features['inventory']==NEW and features['cli']==m['cli']and features['offline'],'Версия App Server')
    groups=features['groups']
    sizes={'install':12,'use':27,'module':14,'sessions':5,'argv':4,'edits':1,'output':3,'exchange':4,'pages':2,'jobs':2,
           'titles':11,'permissions':8,'plugin':13,'project':8,'capacity':9}
    need(sizes=={k:len(g['rows'])for k,g in groups.items()},'Сценарии')
    cells=calls=failed=hosts=0
    values={}
    for k,g in groups.items():
        need(g['accepted']and g['unchanged']and g['shell']==0 and g['test']==dig(t/g['script']) and g['fixture']==dig(t/'local_host.py'),k)
        if 'deps'in g:need(all(dig(t/p)==v for p,v in g['deps'].items()),k)
        need(len({x['key']for x in g['rows']})==sizes[k] and all(x['ok']and x['observed']==x['want']for x in g['rows']),k)
        values[k]={x['key']:x['observed']for x in g['rows']}
        events=0
        for c0 in g['connections']:
            hosts+=1
            cases=[s for cell in c0['cells']for s in cell['steps']]
            cells+=len(c0['cells'])
            need(len(cases)==c0['verifiedTitles']and bool(cases)and all(0<len(s['title'].strip())<=80 and s['title']!='Native'and
                 s['status'] in {'completed','failed'}for s in cases),k)
            events+=len(cases)
            failed+=sum(s['status']=='failed'for s in cases)
        need(events==g['calls'],k)
        calls+=events
    need([hosts,cells,calls,failed]==[29,92,211,11],'События')
    need(groups['install']['fetch']==dig(t/'locked_sources129.mjs') and
         set(groups['install']['distributions'])=={'papaparse','decimal.js','openpyxl','et-xmlfile','ImportExcel'},'Источники архивов')
    need(values['install']['reconnected-catalog']=={'node':'5.7.2','bun':'10.6.0','python':'3.1.5','powershell':'7.8.10'},'Установка')
    for lang in ['node','bun','python','powershell']:
        for action in ['imports','reuse']:
            need(values['use']['fresh-'+action+'-'+lang]==values['use']['reconnected-'+action+'-'+lang],lang)
    for k,expected in [('module',{'use-extension':'13','reload-extension':'13','retired-module-not-loadable':'False'}),
                       ('plugin',{'compiled-0':'true/1/11','compiled-1':'true/1/33','disable-1':'false'}),
                       ('project',{'pipeline-1':['70.40','3/QS2/11/70.40'],'pipeline-2':['78.70','3/QS2/13/78.70'],'reconnected-file':'78.70'}),
                       ('capacity',{'blocked-no-execution-and-once':[True,True,True,True,'9090',False]}),
                       ('permissions',{'readonly-disk-check':[False,False],'workspace-disk-check':[True,False]}),
                       ('titles',{'no-extra-replayed-calls':12,'all-labels-after-resume':True})]:
        for label,x in expected.items():need(values[k][label]==x,label)
    need(groups['pages']['pages']==3 and values['pages']['paged-bytes'][0]==80581,'Постраничное чтение')
    perms=groups['permissions']['imports']
    need(perms['readonly']['bun']['list']=='EPERM'and perms['workspace']['bun']['value']=='27.00'and
         all(perms[v]['powershell']==[False,'PSSecurityException,SecurityException']for v in ('readonly','workspace')),'Реальные границы прав')
    resumed=features['resumed']
    need(resumed['test']==dig(t/'roundtrip.py') and [v['expected']for v in resumed['steps']]==['A1','A2','B1','A2','B2']and
         all(len(v['values'])==4 and set(v['values'].values())=={v['expected']}for v in resumed['steps']),'Два диалога')
    ui=load(e/'desktop-129.json')
    need(ui['version']==V and ui['inventory']==NEW and ui['cli']==r['cli'] and ui['test']==dig(t/'desktop_repeat129.mjs')and
         ui['ended']and ui['focusPreserved'] and not ui['inference'] and len(ui['sessions'])==12 and ui['injectedTurns']==4,'Win+Tab')
    need(sum(c['calls']for c in ui['sessions'].values())==63 and set(c['script']for c in ui['sessions'].values())==
         {dig(t/'desktop_cases129.py'),dig(t/'desktop_recovery129.py')},'Профиль')
    need(len(ui['frames'])==38 and all(f['width']==1600 and f['height']==829 and re.fullmatch('[a-f0-9]{64}',f['sha'])for f in ui['frames'].values()),'Кадры')
    need(len(ui['views'])==20 and all(c['dpr']==1.25 and c['overflow']==0 for c in ui['views'].values()),'Геометрия')
    need(len(ui['switches'])==12 and all(c['stable']and c['maxWidgets']==1 and c['reverse']==0 and c['overflow']==0 for c in ui['switches']),'Возврат к чату')
    need(ui['groups']['unnamed']['shown']==['Native']*3 and all(ui['groups'][k]['asked']==ui['groups'][k]['shown']and
        len(set(ui['groups'][k]['shown']))==3 for k in ['named','title']),'Видимые подписи')
    from paired129 import agg,examples
    p=load(e/'paired-129.json')
    clean=load(e/'marketplace-bench129.json')
    need(clean['inventory']==NEW and clean['accepted']and clean['unchanged'] and clean['cli']==m['cli']==p['cli'] and not p['inference']
         and p['test']==dig(t/'paired129.py')and not p['failures']and len(p['pairs'])==10 and p['stats']==agg(p['pairs']),'Парные замеры')
    for i,pair in enumerate(p['pairs'],1):
        need([x['inventory']for x in pair]==([OLD,NEW]if i%2 else[NEW,OLD]),'Порядок')
        for x in pair:
            need(x['ok'] and x['cli']==m['cli'] and [v['mode']for v in x['measures']]==['cold','warm'],'Раздельные замеры')
            for pos,measure in enumerate(x['measures']):
                need(measure['input']==hashlib.sha256(examples(bool(pos)).encode()).hexdigest() and measure['result']==str(11+pos)
                     and measure['ms']>0 and measure['native']==4 and set(measure['duration'])=={'node','bun','python','powershell'},'Входы и результаты')
if __name__=='__main__':verify()

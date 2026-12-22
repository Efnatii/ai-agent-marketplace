"""Offline replay of the installed UI, its control and the version boundary."""
from pathlib import Path
import hashlib,json,re,sys
ROOT=Path(__file__).resolve().parents[1]
OLD='918377d9299439cfc58fb42fa96910258e478557624fa3c545e97302b43ae599'
NEW='97cfe6d1e31c7cd1dfd1310761d829887f5d8ce3eb7d124de134f6bff4c674c9'
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(p):return digest(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def evidence(root,name):return load(root/'evidence'/(name+'.json'))
def components(root):
    """Account for each change. Also restore the old entrypoint in memory to check it."""
    if not __debug__:raise SystemExit('Запустите без -O')
    assert sha(root/'inventory.json')==NEW and sha(root/'evidence/inventory-107.json')==OLD
    prior=evidence(root,'inventory-107');now=load(root/'inventory.json')
    release=evidence(root,'release-107')
    assert release['inventory']==OLD and release['installer']==sha(root/'install.py')
    old=release['engine']
    prefix='plugins/native-code-mode/'
    engine,={path.split('/')[3] for path in now if path.startswith(prefix+'native-releases/')}
    assert old!=engine and re.fullmatch(r'native-[a-f0-9]{16}',engine)
    assert len(now)==len(prior)==78
    assert {k.replace(engine,old)for k in now}==prior.keys()
    changed=[]
    for name,value in now.items():
        data=(root/name).read_bytes()
        assert digest(data)==value,name
        expected=prior[name.replace(engine,old)]
        if expected==value:continue
        rel=name.removeprefix(prefix)
        changed.append(rel)
        if rel in ('server.mjs','agent.mjs','prepare.py'):
            assert data.count(engine.encode())==1 and digest(data.replace(engine.encode(),old.encode()))==expected,name
        elif rel in ('plugin.json','.codex-plugin/plugin.json'):
            assert json.loads(data)['version']=='1.0.8'
            assert digest(data.replace(b'"1.0.8"',b'"1.0.7"'))==expected,name
        else:
            assert rel==f'native-releases/{engine}/native-settings-ui.js',name
    assert len(changed)==6
    return engine
def images(root,engine):
    def read(key):return evidence(root,key)
    widget=f'plugins/native-code-mode/native-releases/{engine}/native-settings-ui.js'
    prior=read('inventory-107')[widget.replace(engine,read('release-107')['engine'])]
    a=read('history-images-107');b=read('history-images-108')
    assert a['script']==b['script']==sha(root/'tests/history_images.mjs') and a['version']==b['version']
    assert not a['errors'] and not b['errors'] and not a['requests'] and not b['requests']
    assert a['engine']==prior and b['engine']==sha(root/widget) and not a['ok'] and b['ok']
    assert len(a['cases'])==len(b['cases'])==4
    assert {(c['kind'],c['host']) for c in b['cases']}=={(k,p)for k in ('settings','code_mode')for p in (True,False)}
    for o,c in zip(a['cases'],b['cases'],strict=True):
        assert c['kind']==o['kind'] and o['host']==c['host'] and not o['changed']
        assert not o['link'] and not o['enabled'] and o['html']!=c['html']
        assert c['enabled']==c['link']==c['archive']==c['host'] and c['ok']
        assert c['reads']==1 and c['idle']==0 and c['invalid']==c['rejected']==11
        assert all(c[k] for k in ['intact','reused','changed','lazy','fallback','once','noClip','full','distinct','oneRail'])
        assert c['files']==([f'C:\\fixtures\\Схема {x}.png' for x in 'ББА']if c['host'] else [])
    q=read('desktop-images-108')
    assert q['before']['inventory']==OLD and q['after']['inventory']==NEW and q['after']['app']==q['before']['app']
    assert q['beforeActions']==2 and q['afterActions']==4 and len(q['opened'])==2
    assert all(v['accepted'] and v['signed'] and v['desktopsMatch'] and v['currentDesktopPreserved'] and
               not v['testFocused'] and v['returned'] and v['loader']for v in [q['before'],q['after']])
    assert len({r['original'] for r in q['opened']})==2
    for row,c in zip(q['opened'],'ба',strict=True):
        assert row['name']=='контроль-'+c+'.png'
        assert row['button']=='Открыть файл-источник в Codex' and row['original'] in row['viewer']
        assert row['visible']['unobstructed'] and 85<row['visible']['y']<row['visible']['max']
        assert row['image']==[144,88] and set(row['png'])=={'thumbnail','source'}
def legacy_observations(root):
    q=evidence(root,'external-module-107')
    assert q['ok'] and q['inventory']==OLD and q['version']=='1.0.7' and q['isolatedInstall']
    assert q['sameProcess'] and q['environmentBeforeAfterEqual'] and q['remaining']==0
    assert q['module']['name']=='Microsoft.PowerShell.ThreadJob' and q['module']['version']=='2.2.0'
    assert q['values']==[42,49] and q['loaded']==q['module']['files']['Microsoft.PowerShell.ThreadJob.dll']
    assert len(q['signed'])==2 and all(s['state']=='Valid' for s in q['signed'])
    assert q['module']['manager'] in load(root/'inventory.json').values()
    z=evidence(root,'cancellation-107')
    assert z['live'] and z['profile']=='working' and z['inventory']==OLD
    steps=z['events']
    assert all(s['related'] for s in steps)
    assert [(s['tool'],s['state'],s['status'])for s in steps]==[
        ('js','running','completed'),('exec_job','cancelled','completed'),('js','cancelled','failed')]
    assert all(s['result']==130 and s['bytes']==20 and s['stream']==digest(b'native-single-v107\r\n')for s in steps[1:])
def visual(root):
    ui,history,pages,stability=[evidence(root,x+'-108')for x in ['ui','history','pages','stability']]
    assert all(x['inventory']==NEW and x['ok']for x in [ui,history,pages])
    assert ui['sourceInventory']==history['sourceInventory']==pages['archive']==OLD
    assert ui['renderer']==sha(root/'tests/renderer.mjs') and history['script']==sha(root/'tests/history_check.py')
    assert ui['archive']==sha(root/'evidence/history-108.json') and ui['pages']==sha(root/'evidence/pages-108.json')
    assert pages['count']==184816 and len(pages['seen'])==6 and pages['source']==pages['agent']==pages['widget']
    assert pages['input']==evidence(root,'pages-107')['input']
    at=0
    for n,page in enumerate(pages['seen'],1):
        assert page['page']==n and page['offset']==at
        at+=page['bytes']
        assert page['end']==at
    assert at==pages['count']
    assert len(ui['windows'])==8 and all(w['inventory']==NEW and w['signed'] and w['desktopsMatch'] and w['accepted']
           and w['currentDesktopPreserved'] and not w['testFocused'] and w['returned']for w in ui['windows'])
    assert {s['name'] for s in ui['cases']}=={s['name']for s in evidence(root,'ui-107')['cases']} and len(ui['cases'])==24
    assert {s['name'] for s in ui['cases'] if s['hostOnly']}=={'absent','timeout'}
    views=[v for s in ui['cases']for v in s['views']]
    assert len(views)==96 and all(v['width']>0 and v['height']>0 and v['png']for v in views)
    assert all(f['controls']<=1 and f['horizontal']<=1 for v in views for f in v['fields'])
    assert any(v['images']for v in views) and any(v['errors']for v in views)
    assert len(ui['dense'])==3 and all(s['peak']==1 and s['tabs']==40 for s in ui['dense'])
    assert sum(len(s['rows'])for s in history['scenes'])==history['verified']==97
    assert all(all(r['checks'].values())for s in history['scenes']for r in s['rows'])
    assert {r['proof']for r in history['scenes']}=={r['proof']for r in evidence(root,'history-107')['scenes']}
    assert len(ui['openings'])==4 and all(o['frames']>=200 and not o['deltaCount']and len(o['heights'])==1 for o in ui['openings'])
    assert len({o['heights'][0] for o in ui['openings']})==1
    for o in ui['openings']:
        # A loading placeholder may grow to the rendered height. A feedback
        # loop additionally reverses direction repeatedly at unchanged width.
        h=o['hostSizes']
        assert h and o['observedFrames']>0
        jumps=[b[2]-a[2] for a,b in zip(h,h[1:]) if a[1]==b[1] and abs(a[2]-b[2])>2]
        assert sum(x*y<0 for x,y in zip(jumps,jumps[1:]))<2
    assert stability['version']=='1.0.8' and stability['sha256']==evidence(root,'stability-107')['sha256']
    assert len(stability['observations'])==17 and all(x['stable']for x in stability['observations'])
    assert not stability['errors'] and stability['idle']['sizeChanges']==0 and stability['idle']['frames']>=60
    assert len({v['width']for v in stability['actions']})==4
    for a in stability['actions']:
        for name in ['Код','Вывод']:
            x,y=a[name]['open'],a[name]['close']
            assert x['textSha']==y['textSha'] and x['to']>x['from']==y['to'] and x['hostChanges']==y['hostChanges']==1
    print('1.0.8 · Окна Codex, 24 сценария, 96 вкладок, 97 старых строк, 6 страниц, кадров при открытии',sum(s['frames']for s in ui['openings']))
def verify(root):
    engine=components(root)
    release=evidence(root,'release-108')
    assert release['engine']==engine and release['version']=='1.0.8' and release['installer']==sha(root/'install.py')
    assert release['inventory']==NEW and release['sourceInventory']==OLD and len(release['receipts'])==14
    for f,v in release['receipts'].items():
        assert re.fullmatch(r'[\w-]+\.(json|tap)',f) and sha(root/'evidence'/f)==v,f
    for tag,num in [('architecture',12),('contract',10)]:
        tap=(root/'evidence'/(tag+'-v108.tap')).read_text('utf8')
        assert len(re.findall('^ok ',tap,re.M))==num
        for k,n in [('tests',num),('pass',num),('fail',0),('skipped',0),('cancelled',0)]:
            assert re.search('^# '+k+' '+str(n)+'$',tap,re.M)
    images(root,engine)
    legacy_observations(root)
    visual(root)
    mp=evidence(root,'marketplace-local108')
    assert mp['accepted'] and mp['unchanged'] and not mp['inference'] and mp['inventory']==NEW
    assert mp['test']==sha(root/'tests/marketplace_install.py') and mp['version']==release['version']
    assert mp['files']==mp['checkedAgain']==77 and mp['calls']==26 and mp['sessions']==2
    assert [s['expected'] for s in mp['steps']]==['A1','A2','B1','A2','B2']
    assert all(s['ok'] and s['values']==[s['expected']]*4 for s in mp['steps'])
    q=evidence(root,'live-views-108')
    assert q['accepted'] and q['upgrade'] and q['restored'] and not q['inference']
    assert q['test']==sha(root/'tests/upgrade_views.py') and q['configBefore']==q['configAfter']
    assert q['target']==NEW and q['previous']==OLD
    calls=q['calls']
    assert [c['phase'] for c in calls]==['before','continuation','new','return','rollback']
    assert len({c['thread'] for c in calls})==3 and calls[0]['thread']==calls[1]['thread']==calls[3]['thread']
    assert [c['values'] for c in calls]==[[v]*4 for v in ('A1','A2','B1','A2','C1')]
    assert [c['installed'] for c in calls]==['1.0.7','1.0.8','1.0.8','1.0.8','1.0.7']
    assert [c['assigned'] for c in calls]==['107','107','108','107','107']
    old=calls[0]['views']
    assert all(calls[i]['views']==old for i in (1,3,4))
    current={s['kind']:s['html'] for s in evidence(root,'history-images-108')['cases']}
    assert all(current[k]!=old[k] for k in ('settings','code_mode'))
    assert calls[2]['views']==dict(current,native=old['native'])
    assert old['native']==evidence(root,'stability-108')['sha256']
    print('1.0.8 · Связь трёх чатов с версиями, четыре сеанса при обновлении и возврат к 1.0.7.')
    print('1.0.8 · Установка из локального каталога, 26 вызовов, четыре среды и два независимых чата.')
    print('1.0.8 · Два PNG открыты клиентом, 22 теста архитектуры и протокола, 17 проверок высоты.')
if __name__=='__main__':verify(ROOT)

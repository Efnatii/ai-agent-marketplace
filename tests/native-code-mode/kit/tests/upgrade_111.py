"""Exercise 1.0.10 → 1.0.11 → 1.0.10 on a dedicated anonymous Windows fixture."""
from pathlib import Path
import sys,json
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import install
from local_host import local_host,sha
from roundtrip import cell,define,reference,result
old='aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5'
new='ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd'
def run(home,tag):
    assert __debug__ and tag.isalnum() and home.parts[-3:]==('work','Обновление','Профиль')
    assert home==home.resolve(strict=True) and home!=Path.home()/'.codex' and not (home/'auth.json').exists()
    source=base/'evidence'/('live-hosts-'+tag+'.json')
    assert not source.exists()
    work=home.parent/'Задания'
    assert work.is_dir() and work.resolve()==work
    marker=install.owner(home)/'current.json'
    prior=install.load(marker)
    config=home/'config.toml'
    before=config.read_bytes();cfg=install.config(before)
    assert set(cfg['plugins'])=={install.FULL} and not cfg.get('mcp_servers')
    assert prior['active'] and prior['version']=='1.0.10' and prior['sourceHash']==old
    assert install.digest(base/'inventory.json')==new and install.digest(base/'evidence/inventory-110.json')==old
    cli=install.prepare.resolve_tools()/'codex.exe'
    oldFiles=install.load(base/'evidence/inventory-110.json')
    newFiles=install.load(base/'inventory.json')
    install.validate_cache(Path(prior['installed']),oldFiles)
    scripts={a:install.load(base/'evidence'/('history-images-'+a+'.json'))['cases']for a in ['110','111']}
    engines={a:{name.split('/')[3] for name in files if name.endswith('native-process-job.exe')}.pop() for a,files in [('110',oldFiles),('111',newFiles)]}
    assert engines['110']!=engines['111']
    views={k:{c['kind']:c['html'] for c in v}for k,v in scripts.items()}
    expected={a:install.load(base/'evidence'/('stability-'+a+'.json'))['sha256'] for a in engines}
    receipt=dict(previous=old,target=new,inference=False,cli=install.digest(cli),test=install.digest(Path(__file__)),
        configBefore=install.digest(config),calls=[],accepted=False)
    def check(app,tid,phase,version,expectedValue):
        operations=reference() if expectedValue=='A2' else define(expectedValue[0])
        reply,events=app.turn(tid,[cell(operations)],name='Проверить языковые сеансы и страницу журнала')
        samples=result(reply)
        assert [s['lang']for s in samples]==['node','python','powershell','bun']
        assert all(not s.get('err') and s.get('value')==expectedValue for s in samples)
        resources={}
        for kind,url in [('native','v5/latest'),('code_mode','code-mode'),('settings','settings')]:
            text=app.rpc('mcpServer/resource/read',dict(threadId=tid,server='native_js',uri='ui://native-execution/'+url+'.html'))['contents'][0]['text']
            resources[kind]=sha(text.encode())
        settings=app.rpc('mcpServer/tool/call',dict(threadId=tid,server='native_js',tool='native_settings',arguments={}))
        def active(data):
            if isinstance(data,list):
                for v in data:yield from active(v)
            if isinstance(data,dict):
                if 'active' in data and 'installed' in data and isinstance(data['active'],str):
                    yield data['active']
                for v in data.values():yield from active(v)
        selected=list(active(settings))
        assert selected==[engines[version]],(phase,selected,version)
        receipt['calls'].append(dict(phase=phase,loaded=selected[0],thread=sha(tid),values=[s['value']for s in samples],views=resources,
          assigned=version,installed=install.load(marker)['version']))
        assert resources['native']==expected[version]
        assert resources['settings']==views[version]['settings'] and resources['code_mode']==views[version]['code_mode'],(phase,resources)
    def start(app):
        r=app.start()
        assert r['sandbox']['type']=='readOnly' and r['approvalPolicy']=='never'
        tid=r['thread']['id'];assert any(m['name']=='native_js' and m['tools']['js']['title']=='Native' for m in app.catalog(tid))
        return tid
    def invariant():
        assert not (home/'auth.json').exists()
        assert install.protected(cfg,home)==install.protected(install.config(config.read_bytes()),home)
    dest=base/'work'/('upgrade-hosts-'+tag)
    dest.mkdir(parents=True,exist_ok=False)
    updated=False
    try:
        with local_host(cli,home,work,dest/'prior.log') as (first,_):
            a=start(first)
            check(first,a,'before','110','A1')
            got=install.install(None,home)
            updated=True
            assert got['sourceHash']==new
            invariant()
            install.validate_cache(Path(got['installed']),newFiles)
            install.validate_cache(Path(prior['installed']),oldFiles)
            check(first,a,'continuation','110','A2')
            with local_host(cli,home,work,dest/'fresh.log') as (second,_):
                b=start(second);assert b!=a
                check(second,b,'new','111','B1')
            check(first,a,'return','110','A2')
        assert install.install(None,home)['alreadyInstalled']
        invariant()
        receipt['upgrade']=True
    finally:
        if updated:
            back=install.rollback(home)
            receipt.update(restored=back['restored'],configAfter=install.digest(config))
            assert back['restored'] and config.read_bytes()==before and install.load(marker)==prior
            install.validate_cache(Path(prior['installed']),oldFiles)
        if not receipt.get('upgrade'):source.write_bytes(install.encode(receipt))
    with local_host(cli,home,work,dest/'restored.log') as (third,_):
        c=start(third);assert c not in [a,b]
        check(third,c,'rollback','110','C1')
    invariant()
    receipt['accepted']=True
    source.write_bytes(install.encode(receipt))
    print('Observed views for',[(x['phase'],x['assigned'],x['installed'],x['values'][0])for x in receipt['calls']])
if __name__=='__main__':run(Path(sys.argv[1]).resolve(),sys.argv[2])

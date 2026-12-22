"""Two independent stock App Servers. The first keeps its variables and lazy UI resources through update."""
from pathlib import Path
import json,sys
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install
from local_host import local_host,sha,pack
from roundtrip import cell,define,reference,result

def run(label):
    base=root/'work/Обновление'
    home=base/'Профиль'
    work=base/'Задания'
    assert __debug__ and label.isalnum() and not (home/'auth.json').exists()
    work.mkdir(exist_ok=True)
    cli=install.prepare.resolve_tools()/'codex.exe'
    out=root/'evidence'/('live-upgrade-'+label+'.json')
    assert not out.exists()
    marker=install.owner(home)/'current.json'
    before=install.load(marker)
    initial=install.read(home/'config.toml')
    target=install.digest(root/'inventory.json')
    assert before['sourceHash']!=target and before['active']
    receipt=dict(prior=before['sourceHash'],target=target,test=sha(Path(__file__).read_bytes()),
      installer=install.digest(root/'install.py'),cli=install.digest(cli),observations=[],accepted=False,inference=False)
    def save():
        out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),'utf8')
    def start(app):
        h=app.start()
        assert h['sandbox']['type']=='readOnly' and h['approvalPolicy']=='never'
        tid=h['thread']['id']
        item,=[r for r in app.catalog(tid) if r['name']=='native_js']
        assert item['tools']['js']['title']=='Native'
        return tid
    def probe(app,tid,phase,expected,tag):
        ops=reference() if tag=='A2' else define(tag[0])
        reply,items=app.turn(tid,[cell(ops)],name='Проверить открытый сеанс при обновлении')
        rows=result(reply)
        assert [r['lang'] for r in rows]==['node','python','powershell','bun']
        msg=app.rpc('mcpServer/resource/read',dict(threadId=tid,server='native_js',uri='ui://native-execution/v5/latest.html'))
        html=msg['contents'][0]['text']
        assert len(html)>25000 and 'native-call-content' in html
        current=install.load(marker)
        installed=Path(expected['installed'])
        manifest=install.load(install.owner(home)/'sources'/expected['sourceHash'][:20]/'inventory.json')
        install.validate_cache(installed,manifest)
        ok=all(not r.get('err') and r.get('value')==tag for r in rows)
        receipt['observations'].append(dict(phase=phase,connection=sha(tid),engine=expected['engine'],installed=current['engine'],
            retainedFiles=sum(k.startswith(install.REL+'/') for k in manifest),values=[r.get('value','')[:8]for r in rows],
            page=sha(html.encode()),length=len(html),newLayout='output-lines' in html,ok=ok))
        save()
        assert ok,[(r.get('lang'),str(r.get('value',''))[:80])for r in rows]
    def ensure_profile():
        assert install.protected(install.config(initial),home)==install.protected(install.config(install.read(home/'config.toml')),home)
    try:
        with local_host(cli,home,work,base/(label+'-before.log')) as (old,_):
            a=start(old)
            probe(old,a,'prior',before,'A1')
            updated=install.install(None,home)
            assert updated['sourceHash']==target
            ensure_profile()
            probe(old,a,'retained',before,'A2')
            with local_host(cli,home,work,base/(label+'-new.log')) as (new,_):
                b=start(new)
                assert b!=a
                probe(new,b,'new',updated,'B1')
            probe(old,a,'return',before,'A2')
        left,retained,right,back=receipt['observations']
        assert left['page']==retained['page']==back['page'] and left['page']!=right['page']
        assert left['engine']==retained['engine']==back['engine']!=right['engine']
        assert right['newLayout'] and right['engine']==right['installed']
        assert install.install(None,home)['alreadyInstalled']
        ensure_profile()
        receipt['accepted']=True
    finally:save()
    print('Сеансы',[(o['phase'],o['engine'],o['values'][0],o['retainedFiles']) for o in receipt['observations']])
if __name__=='__main__':run(sys.argv[1])

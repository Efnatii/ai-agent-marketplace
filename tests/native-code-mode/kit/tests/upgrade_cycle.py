from pathlib import Path
import json,time,sys
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install
def run(label,folder='Чистая установка'):
    assert folder in ('Чистая установка','Обновление')
    profile=root/'work'/folder/'Профиль'
    assert __debug__ and label.isalnum() and not (profile/'auth.json').exists()
    cfg=profile/'config.toml'
    before=cfg.read_bytes()
    protected=install.protected(install.config(before),profile)
    marker=install.owner(profile)/'current.json'
    previous=install.load(marker)
    cli=install.prepare.resolve_tools()/'codex.exe'
    evidence={'version':install.load(root/install.REL/'plugin.json')['version'],'previous':previous['version'],
              'inventory':install.digest(root/'inventory.json'),'cli':install.digest(cli),'stages':[]}
    assert evidence['inventory']!=previous['sourceHash']
    out=root/'evidence'/('upgrade-'+label+'.json')
    assert not out.exists()
    def step(tag,fn):
        then=time.monotonic_ns()
        reply=fn()
        elapsed=(time.monotonic_ns()-then)//1000000
        effective=install.load(marker)
        safe=install.protected(install.config(cfg.read_bytes()),profile)==protected
        evidence['stages'].append(dict(name=tag,ms=elapsed,configuration=install.digest(cfg),protected=safe,
            engine=effective.get('engine'),version=effective.get('version'),registered=reply.get('registered'),
            exact=cfg.read_bytes()==before,restored=reply.get('restored',False),already=reply.get('alreadyInstalled',False)))
        print(tag,elapsed,effective.get('engine'),'protected',safe)
        assert safe
        return reply
    try:
        verify=lambda:install.verify(cli,profile,install.previous_source(install.config(cfg.read_bytes())))
        action=lambda:install.install(None,profile)
        assert step('initial',verify)['sourceHash']==previous['sourceHash']
        assert step('upgrade',action)['sourceHash']==evidence['inventory']
        assert step('repeat',action)['alreadyInstalled']
        assert step('rollback',lambda:install.rollback(profile))['restored']
        assert cfg.read_bytes()==before and install.load(marker)==previous
        assert step('restored',verify)['sourceHash']==previous['sourceHash']
        assert step('reinstall',action)['sourceHash']==evidence['inventory']
        assert step('verify',verify)['engine']==install.prepare.RELEASE
        evidence['ok']=True
    finally:
        install.atomic(out,install.encode(evidence),b'')
if __name__=='__main__':run(*sys.argv[1:])

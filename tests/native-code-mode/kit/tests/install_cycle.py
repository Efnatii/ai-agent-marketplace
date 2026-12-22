from pathlib import Path
import sys, time, subprocess, os, json, hashlib, tomllib
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install
def cycle(profile,bun,output):
    assert __debug__ and profile==root/'work/Чистая установка/Профиль'
    raw=(profile.parent/'legacy-baseline.toml').read_bytes()
    config=profile/'config.toml'
    assert config.read_bytes()==raw and not (profile/'auth.json').exists()
    parse=install.config
    safe=install.protected(parse(raw),profile)
    evidence={'bootstrap':install.digest(root/'install.py'),'inventory':install.digest(root/'inventory.json'),'initial':install.hash_bytes(raw),'steps':[]}
    def action(name,refuse=False):
        start=time.monotonic_ns()
        q=subprocess.run([sys.executable,'-I','-B',root/'install.py',name,'--profile',profile,'--bun',bun],
            encoding='utf-8',env={**os.environ,'PYTHONUTF8':'1'},capture_output=True,errors='replace',timeout=120,cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
        after=config.read_bytes()
        record=dict(name=name,code=q.returncode,ms=(time.monotonic_ns()-start)//1000000,config=install.hash_bytes(after))
        evidence['steps'].append(record)
        print(name,q.returncode,record['ms'],flush=True)
        if refuse:
            if q.returncode==0: raise ValueError('Refusal expected')
            return None
        if q.returncode:raise ValueError(q.stderr[-390:])
        data=json.loads(q.stdout)
        record.update({k:v for k,v in data.items() if k not in ('installed','runtimes')})
        return data
    try:
        v=action('install')
        updated=config.read_bytes()
        assert install.protected(parse(updated),profile)==safe
        assert action('install')['alreadyInstalled'] and config.read_bytes()==updated
        assert action('verify')['registered']==1
        tampered=updated.replace(b'server.mjs',b'unrelated-entry.mjs')
        assert updated!=tampered
        config.write_bytes(tampered)
        action('rollback',True)
        assert config.read_bytes()==tampered
        config.write_bytes(updated)
        assert not action('rollback')['selective'] and config.read_bytes()==raw
        assert action('install')['registered']==1
        with config.open('ab') as stream:stream.write(b'\r\n[profiles.unrelated]\r\nmodel="openrouter/openrouter-free"\r\n')
        assert action('rollback')['selective']
        actual=parse(config.read_bytes())
        assert actual['profiles'].pop('unrelated')==dict(model='openrouter/openrouter-free')
        if not actual['profiles']:del actual['profiles']
        if not actual.get('plugins'):actual.pop('plugins',None)
        if not actual.get('marketplaces'):actual.pop('marketplaces',None)
        assert actual==parse(raw)
        config.write_bytes(raw)
        assert action('install')['registered']==1
        evidence['ok']=True
    finally:
        output.parent.mkdir(exist_ok=True,parents=True)
        with output.open('x',encoding='utf-8') as stream:json.dump(evidence,stream,ensure_ascii=False,indent=2)
if __name__=='__main__':cycle(*(Path(a).resolve() for a in sys.argv[1:]))

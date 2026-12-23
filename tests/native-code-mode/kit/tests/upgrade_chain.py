"""Three actual offline Native releases in one new, anonymous Windows profile."""
from pathlib import Path
import json,os,sys,subprocess,hashlib,time
from argparse import ArgumentParser
from contextlib import ExitStack

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def load(p):
    return json.loads(p.read_bytes())

def verify_files(base,manifest):
    files = {k.removeprefix('plugins/native-code-mode/'):h for k,h in manifest.items() if k.startswith('plugins/native-code-mode/')}
    assert all((base/path).is_file() and (base/path).resolve()==base/path and sha(base/path)==digest for path,digest in files.items())
    return len(files)

def run(a):
    assert __debug__ and os.name=='nt' and sys.version_info>=(3,11)
    versions=['1.0.9','1.0.10','1.0.11']
    paths=[getattr(a,k).resolve()for k in ('v9','v10','current')]
    ids=[sha(q/'inventory.json')for q in paths]
    assert ids==['598e0cbacafdcb8ce1a058e8ea89faf61cd7d7afdb18c449070f1c115e44d32b',
                'aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5','ca09531572f1ae2efe3b77a968ffb832deed0a9d72a337b2f79d2ff814f3cabd']
    inventories=[load(x/'inventory.json') for x in paths]
    assert [verify_files(path/'plugins/native-code-mode',inv) for path,inv in zip(paths,inventories)]==[77,83,85]
    for path in paths:assert (path/'install.py').is_file()
    base=a.workspace.resolve()
    home=base/'codex'
    items=home/'plugins/cache/native-local/native-code-mode'
    cfg=home/'config.toml'
    receipt=base/'history.json'
    marker=home/'code-mode/native-plugin/current.json'
    if a.resume:
        history=load(receipt)
        assert history['inventories']==ids and not (home/'auth.json').exists()
        if history.get('home'):assert history['home']==sha(home/'installation_id')
        assert history['steps'][-1]['cfg']==sha(cfg)
    else:
        base.mkdir()
        home.mkdir()
        cfg.write_bytes(b'# Native cache test only\n[features]\ncode_mode = true\ncode_mode_only = true\n')
        history=dict(inventories=ids,steps=[],registered=[],ok=False)
    seq=[('install',0,0), ('install',1,1), ('install',2,2), ('rollback',2,1), ('install',2,2), ('install',2,2), ('verify',2,2)]
    for i,(op,producer,want) in enumerate(seq):
        if i<len(history['steps']):continue
        if a.until is not None and i>a.until:break
        assert (not (home/'auth.json').exists() and not home.is_symlink() and home.resolve()==home)
        if i:
            assert load(marker)['version']==versions[seq[i-1][2]] and sha(cfg)==history['steps'][-1]['cfg']
        target=paths[producer]/'install.py'
        cmd=[sys.executable,'-I','-B','-X','utf8',str(target),op,'--profile',str(home)]
        if op=='install':cmd+=['--bun',str(a.bun.resolve())]
        if a.node and op=='install':cmd+=['--node',str(a.node.resolve())]
        started=time.monotonic()
        with ExitStack() as keep:
            # Hold exactly one old resource, reproducing a conversation kept open across two upgrades.
            if i>=1:
                keep.enter_context((items/versions[0]/'server.mjs').open('rb'))
            completed=subprocess.run(cmd,cwd=base,stdin=subprocess.DEVNULL,capture_output=True,
               creationflags=subprocess.CREATE_NO_WINDOW,timeout=210)
        log=base/('run-%d-%d.log'%(i,time.time_ns()))
        log.write_bytes(completed.stdout+completed.stderr)
        if completed.returncode:
            raise RuntimeError(str(i)+' '+completed.stderr.decode('utf-8','replace')[-430:])
        mark=load(marker)
        assert mark['active'] and mark['version']==versions[want] and mark['sourceHash']==ids[want]
        assert load(home/'code-mode/native-plugin/transactions'/mark['transaction']/'transaction.json')['stage']=='registered'
        if i==5:
            assert json.loads(completed.stdout)['alreadyInstalled']
        status=dict(stage=op,version=versions[want],installer=sha(target),elapsed=round(time.monotonic()-started,3),cfg=sha(cfg),cache={})
        for k in range(min(i+1,3)):
            if op=='rollback' and k==2:
                assert not (items/versions[k]).exists()
                [retired]=(home/'code-mode/native-plugin/retired').glob('*/'+versions[k])
                status['retired']=verify_files(retired,inventories[k])
            else:
                status['cache'][versions[k]]=verify_files(items/versions[k],inventories[k])
        history['steps'].append(status)
        history['ok']=len(history['steps'])==len(seq)
        history['registered']=sorted(status['cache'])
        if (home/'installation_id').is_file():history['home']=sha(home/'installation_id')
        receipt.write_bytes((json.dumps(history,indent=2)+'\n').encode())
        print(i,op,versions[want],status['cache'],flush=True)

if __name__=='__main__':
    p=ArgumentParser()
    for arg in ('v9','v10','current','workspace','bun'):
        p.add_argument('--'+arg,required=True,type=Path)
    p.add_argument('--node',type=Path)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--until',type=int,choices=range(7))
    run(p.parse_args())

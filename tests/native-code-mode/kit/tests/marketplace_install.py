"""Install from a real marketplace in a new anonymous home. No modifications to existing profiles."""
from pathlib import Path
import hashlib, json, re, sys, subprocess, time, tomllib
sys.dont_write_bytecode = True
from cli_registration import env_for
from roundtrip import exercise
from local_host import sha

ROOT = Path(__file__).resolve().parents[1]
NAME = 'efnatii-ai-agent-marketplace'
PLUGIN = 'native-code-mode'
FULL = PLUGIN + '@' + NAME
REMOTE = 'Efnatii/ai-agent-marketplace'

def run(cli, source, bun, label):
    assert __debug__ and re.fullmatch(r'[a-z0-9-]{1,20}',label)
    remote = source == REMOTE
    if not remote:
        source = str(Path(source).resolve(strict=True))
        data = json.loads((Path(source)/'.agents/plugins/marketplace.json').read_bytes())
        assert data['name'] == NAME and sum(r['name']==PLUGIN for r in data['plugins']) == 1
    files = json.loads((ROOT/'inventory.json').read_bytes())
    version = json.loads((ROOT/'plugins'/PLUGIN/'plugin.json').read_bytes())['version']
    folder = ROOT/'work'/('mp-'+label)
    profile = folder/'codex'
    target = folder/'Задания'
    folder.mkdir(exist_ok=False,parents=True)
    target.mkdir()
    profile.mkdir()
    result=ROOT/'evidence'/('marketplace-'+label+'.json')
    assert not result.exists()
    env=env_for(profile)
    if remote:
        env.update(GIT_ALLOW_PROTOCOL='https:file', GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never')
    report = dict(test=sha(Path(__file__).read_bytes()), source=REMOTE if remote else 'local marketplace',
        catalog=NAME, version=version, inventory=sha((ROOT/'inventory.json').read_bytes()),
        cli=sha(cli.read_bytes()),flight=[],inference=False,accepted=False)
    def save():
        result.write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    def call(key,*cmd,timeout=135):
        before=time.monotonic()
        p=subprocess.run(cmd,shell=False,env=env,cwd=target,timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
        report['flight'].append(dict(step=key,ms=round(1000*(time.monotonic()-before)),exit=p.returncode,stdout=sha(p.stdout),stderr=sha(p.stderr)))
        save()
        if p.returncode:
            (folder/(key+'.txt')).write_bytes(p.stderr+b'\n'+p.stdout)
            raise RuntimeError(key+' failed, see private test folder')
        return p.stdout
    try:
        call('catalog',cli,'plugin','marketplace','add',source,'--json',timeout=360 if remote else 135)
        available=call('preview',cli,'plugin','list','--available','--marketplace',NAME,'--json')
        assert PLUGIN in available.decode('utf8')
        call('add',cli,'plugin','add',FULL,'--json')
        cfg=tomllib.loads((profile/'config.toml').read_text('utf-8-sig'))
        assert cfg['plugins'][FULL]['enabled'] and 'native_js' not in cfg.get('mcp_servers',{})
        dest=profile/'plugins/cache'/NAME/PLUGIN/version
        def check_payload():
            prefix='plugins/'+PLUGIN+'/'
            expected={k.removeprefix(prefix):v for k,v in files.items() if k.startswith(prefix)}
            actual={f.relative_to(dest).as_posix():sha(f.read_bytes()) for f in dest.rglob('*') if f.is_file()}
            if expected!=actual:
                changes=[k for k in sorted(set(actual)|set(expected)) if actual.get(k)!=expected.get(k)]
                raise AssertionError('Cache and manifest differ '+str(changes[:10]))
            return len(expected)
        report['files']=check_payload()
        call('prepare',sys.executable,'-I','-B',dest/'prepare.py','--profile',profile,'--bun',bun)
        assert not (profile/'auth.json').exists()
        before=sha((profile/'config.toml').read_bytes())
        exercise(cli,profile,folder/'sessions',NAME)
        records=json.loads((folder/'sessions/sessions.json').read_bytes())
        report.update(steps=[dict(kind=r['kind'],expected=r['expected'],values=[x['value'] for x in r['rows']],ok=r['ok']) for r in records['steps']],
            skills=[s['skillCount'] for s in records['controls']],calls=sum(len(t['calls']) for t in records['steps']),
            sessions=len({e['thread'] for e in records['steps']}),checkedAgain=check_payload(),
            unchanged=sha((profile/'config.toml').read_bytes())==before)
        assert records['ok'] and report['sessions']==2 and len(report['steps'])==5 and report['unchanged']
        assert not (profile/'auth.json').exists()
        report['accepted']=True
        print(FULL,version,report['files'],'files',report['calls'],'calls',report['sessions'],'sessions')
    finally:
        save()
if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),sys.argv[4])

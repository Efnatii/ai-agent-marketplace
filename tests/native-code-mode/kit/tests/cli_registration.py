"""Inspect a clean local plugin registration without API keys or auth files."""
from pathlib import Path
import subprocess,os,json,sys,hashlib,time,tomllib
def env_for(profile):
    env={k:v for k,v in os.environ.items() if k.upper() in {
        'SYSTEMROOT','WINDIR','PUBLIC','PROGRAMDATA','HOMEDRIVE','HOMEPATH','USERPROFILE','LOCALAPPDATA',
        'APPDATA','TEMP','TMP','PATH','PATHEXT','PROGRAMFILES','PROGRAMFILES(X86)','PROCESSOR_ARCHITECTURE',
        'NUMBER_OF_PROCESSORS','USERNAME','USERDOMAIN','COMSPEC','SYSTEMDRIVE'}}
    # This fixture uses only our local marketplace. A clean App Server can
    # otherwise clone an unrelated remote directory on every short launch.
    # Confined to this test process. No changes to Git config or the plugin.
    env.update(CODEX_HOME=str(profile),NO_COLOR='1',GIT_ALLOW_PROTOCOL='file')
    return env
def check(cli,profile,root):
    work=profile.parent/'Задания'
    work.mkdir(parents=True,exist_ok=True)
    profile.mkdir(exist_ok=True)
    config=profile/'config.toml'
    if (profile/'auth.json').exists(): raise ValueError('Not a clean profile')
    def execute(args):
        res=subprocess.run([cli,*args],cwd=work,env=env_for(profile),capture_output=True,timeout=45)
        def decode(blob): return blob.decode('utf-8','replace')
        output=decode(res.stdout)
        print(' '.join(args[:3]),res.returncode,output[:380],decode(res.stderr)[-300:])
        return res.returncode
    if not config.exists() or 'native-local' not in config.read_text('utf-8'):
        if execute(['plugin','marketplace','add',str(root)]): return 1
    execute(['plugin','list','--available','--marketplace','native-local','--json'])
    if execute(['plugin','add','native-code-mode@native-local','--json']): return 2
    execute(['mcp','list','--json'])
    data=tomllib.loads(config.read_text('utf-8-sig'))
    print('plugins',data.get('plugins'), 'config',list(data.keys()))
    print('detected',[(str(f.relative_to(profile)),f.stat().st_size) for f in (profile/'plugins/cache').glob('**/server.mjs')][:3])
    return 0
if __name__=='__main__':
    sys.exit(check(*(Path(arg).resolve() for arg in sys.argv[1:])))

"""Verify the second interactive desktop, monitor ownership and stop if focus moves to the test."""
from pathlib import Path
import sys,ctypes,os,uuid,winreg,subprocess,re,hashlib,time,json
sys.dont_write_bytecode=True
from cli_registration import env_for
base=Path(__file__).resolve().parents[1]
test=Path(__file__).resolve().parent
desk=base/'work/desktop-plugin'
profile=desk/'codex'
user=ctypes.WinDLL('user32')
user.GetForegroundWindow.restype=ctypes.c_void_p
key=winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops')
def foreground():
    active=str(uuid.UUID(bytes_le=winreg.QueryValueEx(key,'CurrentVirtualDesktop')[0]))
    hwnd=user.GetForegroundWindow()
    pid=ctypes.c_ulong()
    user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd),ctypes.byref(pid))
    return active,hwnd,pid.value
def load(path):return json.loads(path.read_text('utf-8-sig'))
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def mark(f,value):
    with f.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
def run(receipt,iteration,width,mode,*scenes):
    rnd=int(iteration)
    assert __debug__ and 1<=rnd<=999 and 840<=int(width)<=1900 and scenes
    state=load(receipt)
    start=state['CurrentBefore']
    target=state['Created']
    assert state['SameForegroundWindow'] and start==state['CurrentAfter'] and target!=start
    assert not (profile/'auth.json').exists()
    assert not (desk/f'electron-{rnd}').exists()
    assert not list(desk.glob('desktop-launch-'+iteration+'.*'))
    meta=load(desk/'desktop-profile.json')
    bridge=Path(meta['bridge'])
    assert bridge.resolve().is_relative_to(profile/'plugins/cache/native-local/native-code-mode')
    assert sha(bridge)==meta['entrySHA'] and sha(base/'inventory.json')==meta['archiveSHA256']
    payload=load(base/'inventory.json')
    for k,digest in payload.items():
        if k.startswith('plugins/native-code-mode/'):
            assert sha(bridge.parent/k.split('/',2)[2])==digest,k
    selected=load(desk/'targets.json')
    targets={n:Path(selected[n]['rollout']).resolve() for n in scenes}
    assert all(f.is_relative_to(profile/'sessions') for f in targets.values())
    original={n:sha(f) for n,f in targets.items()}
    lengths={n:f.stat().st_size for n,f in targets.items()}
    active=foreground()
    if active[0]!=start or not active[1]:raise ValueError('No verified inactive desktop')
    cfg=profile/'config.toml'
    import tomllib
    before=tomllib.loads(cfg.read_text('utf-8-sig'))
    assert before['model_providers']['fixture']['base_url']=='http://127.0.0.1:9/v1'
    assert before['model']=='openrouter/openrouter-free' and before['model_provider']=='fixture'
    assert before['sandbox_mode']=='read-only' and before['approval_policy']=='never'
    assert before['features']['code_mode'] and before['features']['code_mode_only']
    assert set(before.get('mcp_servers',{})).issubset({'node_repl','cua_repl'})
    context=dict(launch=sha(test/'desktop-entry.ps1'),renderer=sha(test/'renderer.mjs'),base=sha(test/'renderer-base.mjs'),controls=sha(test/'viewer-controls.mjs'),taskView=sha(receipt),
        before=original,profileSha=sha(cfg),inventory=sha(base/'inventory.json'),active=start,target=target,attempt=rnd,
        width=int(width),scenes=list(scenes),motion=mode=='motion',all=mode in ('all','deep'),deep=mode=='deep',
        history=mode in ('history','history-all','history-prefix'),allHistory=mode=='history-all',prefixHistory=mode=='history-prefix')
    mark(desk/f'plan-{rnd}.json',context)
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    args=[str(ps),'-NoProfile','-NonInteractive','-File',str(test/'desktop-entry.ps1'),'-ProfileDirectory',str(desk),'-Attempt',iteration,
          '-TaskViewReceipt',str(receipt),'-WindowWidth',width]
    env=env_for(profile)
    # No interaction with the foreground. This check is repeated inside the signed-app launcher.
    now=time.monotonic();last=active;timer=now
    while time.monotonic()-now<48:
        current=foreground()
        if current[0]!=start: raise ValueError('Active desktop changed before launch')
        if current!=last or not current[1]:last=current;timer=time.monotonic()
        if time.monotonic()-timer>3:break
        time.sleep(.2)
    if time.monotonic()-timer<=3:raise RuntimeError('No stable foreground')
    env['RH_USER_FOREGROUND']=str(last[1])
    begin=time.monotonic()
    evidence=dict(**context,started=time.time(),transitions=[],samples=0)
    with (desk/f'launcher-{rnd}.out').open('xb') as success,(desk/f'launcher-{rnd}.err').open('xb') as error:
        proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=success,stderr=error,env=env,cwd=test,creationflags=subprocess.CREATE_NO_WINDOW)
        previous=None
        while True:
            state=foreground()
            evidence['samples']+=1
            if previous!=state:
                evidence['transitions'].append([round((time.monotonic()-begin)*1000),*state])
                previous=state
            if state[0]!=start and not (desk/f'stop-{rnd}').exists():
                (desk/f'stop-{rnd}').write_text('stop','ascii')
            if proc.poll() is not None:break
            time.sleep(.09)
    launch=desk/f'desktop-launch-{rnd}.json'
    actual=load(launch) if launch.exists() else {}
    obs=desk/f'frames-{rnd}/renderer.json'
    data=load(obs) if obs.exists() else {}
    pid=actual.get('pid')
    code=proc.returncode
    result=[(s['name'],s.get('loaded'),len(s.get('tabs',[])),len(s.get('initial',{}).get('tabs',[]))) for s in data.get('scenes',[])]
    print(iteration,code,'PID',pid,'mounts',str(data.get('mounts',{}))[:115],'results',result)
    evidence.update(code=code,app=pid,returned=actual.get('exited'),duration_ms=round((time.monotonic()-begin)*1000),
         testFocused=any(z[3]==pid for z in evidence['transitions']),currentDesktopPreserved=all(z[1]==start for z in evidence['transitions']),
         desktopsMatch=actual.get('window',{}).get('WindowDesktop')==target and actual.get('beforeDesktop')==start,
         loader=actual.get('bridge',{}).get('sha256')==meta['entrySHA'],historyAfter={n:sha(f)for n,f in targets.items()},signed=bool(actual.get('binaries')) and
         all(z['status']=='Valid' and 'OpenAI' in z['signer'] and sha(Path(z['path']))==z['sha256'] for z in actual.get('binaries',[])))
    if code or 'error' in data:
        print(str(data.get('error'))[:290],str(actual.get('error'))[:250],(desk/f'launcher-{rnd}.err').read_bytes()[-540:].decode('utf-8','replace')[:320])
    evidence['historyCheck']={}
    for name,file in targets.items():
        raw=file.read_bytes()
        prefix=hashlib.sha256(raw[:lengths[name]]).hexdigest()
        appended=[json.loads(line) for line in raw[lengths[name]:].splitlines()]
        settings=all(row.get('type')=='event_msg' and row['payload'].get('type')=='thread_settings_applied'
            and row['payload']['thread_id']==selected[name]['thread'] for row in appended)
        evidence['historyCheck'][name]=dict(intact=prefix==original[name] and settings,sourceHash=prefix,
            appended=[row['payload'].get('type',row['type']) for row in appended])
    evidence['accepted']=bool(code==0 and pid and data.get('pid')==pid==actual['window']['Pid'] and actual.get('passed')
        and evidence['returned'] and not evidence['testFocused'] and evidence['currentDesktopPreserved'] and evidence['desktopsMatch']
        and evidence['loader'] and evidence['signed'] and len(result)==len(scenes) and all(ch['intact'] for ch in evidence['historyCheck'].values()))
    mark(desk/f'guard-{rnd}.json',evidence)
    assert evidence['accepted']
if __name__=='__main__':run(Path(sys.argv[1]),*sys.argv[2:])

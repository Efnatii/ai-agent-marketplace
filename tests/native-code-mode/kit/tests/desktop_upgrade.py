from pathlib import Path
import sys,time,json,tomllib,hashlib
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import install
def confirm_previous_exits(desktop):
    """Recheck only PIDs whose initial observer stopped before the app exited."""
    import ctypes
    from ctypes import wintypes
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.GetProcessTimes.argtypes=(wintypes.HANDLE,)+(ctypes.POINTER(ctypes.c_ulonglong),)*4
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    checked=[]
    for file in sorted(desktop.glob('desktop-launch-*.json')):
        data=install.load(file)
        if not data.get('pid') or data.get('exited'):continue
        pid=int(data['pid']);assert 0<pid<2**32
        handle=kernel.OpenProcess(0x1000,False,pid)
        state=ctypes.get_last_error()
        if not handle:
            if state!=87:raise ctypes.WinError(state)
            why='absent'
        else:
            try:
                clocks=[ctypes.c_ulonglong()for _ in range(4)]
                if not kernel.GetProcessTimes(handle,*(ctypes.byref(t)for t in clocks)):raise ctypes.WinError(ctypes.get_last_error())
                created=clocks[0].value*100-11644473600000000000
                assert created>file.stat().st_mtime_ns and created>file.stat().st_ctime_ns,('test application still owns pid',pid)
                why='pid-reused'
            finally:kernel.CloseHandle(handle)
        checked.append(dict(file=file.name,sha=install.digest(file),why=why))
    return checked
def upgrade(label,cli):
    assert __debug__ and label.isalnum()
    desktop=root/'work/desktop-plugin'
    profile=desktop/'codex'
    cfg=profile/'config.toml'
    meta=desktop/'desktop-profile.json'
    old=install.load(meta)
    assert Path(old['codexHome'])==profile and Path(old['cliExecutable']).resolve()==cli.resolve()
    before=cfg.read_bytes()
    source=tomllib.loads(before.decode('utf-8-sig'))
    assert source['model_provider']=='fixture' and source['windows']['sandbox']=='mxc'
    assert source['sandbox_mode']=='read-only' and source['approval_policy']=='never'
    assert not (profile/'auth.json').exists()
    previous=confirm_previous_exits(desktop)
    rcpt=root/'evidence'/('install-desktop-'+label+'.json')
    assert not rcpt.exists()
    with (desktop/('profile-before-'+label+'.json')).open('xb') as stream:stream.write(meta.read_bytes())
    begin=time.monotonic_ns()
    report=install.install(None,profile)
    after=cfg.read_bytes()
    assert install.protected(source,profile)==install.protected(install.config(after),profile)
    assert report['engine']==install.prepare.RELEASE and report['sourceHash']==install.digest(root/'inventory.json')
    entry=Path(report['installed'])/'server.mjs'
    new={**old,'candidate':report['engine'],'archiveSHA256':report['sourceHash'],'bridge':str(entry),'entrySHA':install.digest(entry)}
    install.atomic(meta,b'\xef\xbb\xbf'+install.encode(new))
    receipt=dict(elapsed=(time.monotonic_ns()-begin)//1000000,version=report['version'],engine=report['engine'],
        inventory=report['sourceHash'],before=install.hash_bytes(before),after=install.hash_bytes(after),previous=old['candidate'],
        protected=True,entry=report['entryHash'],files=report['verified'],registered=report['registered'],delayed=previous)
    install.atomic(rcpt,install.encode(receipt),b'')
    print(report['version'],report['engine'],receipt['elapsed'],report['verified'])
if __name__=='__main__':upgrade(sys.argv[1],Path(sys.argv[2]))

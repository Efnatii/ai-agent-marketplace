"""Only inspect or interrupt a disposable MCP client's verified descendants."""
import os, ctypes as c, ctypes.wintypes as w
k=c.WinDLL('kernel32',use_last_error=True)
class Entry(c.Structure):
    _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),('heap',c.c_size_t),('module',w.DWORD),('threads',w.DWORD),('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('image',w.WCHAR*260)]
def api(name,out,*args):
    fn=getattr(k,name);fn.restype=out;fn.argtypes=args;return fn
snapshot=api('CreateToolhelp32Snapshot',w.HANDLE,w.DWORD,w.DWORD)
first=api('Process32FirstW',w.BOOL,w.HANDLE,c.POINTER(Entry))
nxt=api('Process32NextW',w.BOOL,w.HANDLE,c.POINTER(Entry))
close=api('CloseHandle',w.BOOL,w.HANDLE)
open_process=api('OpenProcess',w.HANDLE,w.DWORD,w.BOOL,w.DWORD)
terminate=api('TerminateProcess',w.BOOL,w.HANDLE,w.UINT)
name=api('QueryFullProcessImageNameW',w.BOOL,w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD))
times=api('GetProcessTimes',w.BOOL,w.HANDLE,*[c.POINTER(c.c_ulonglong)]*4)
def process_table():
    h=snapshot(2,0);assert h and h!=c.c_void_p(-1).value
    try:
        data={};e=Entry();e.size=c.sizeof(e);ok=first(h,c.byref(e))
        while ok:
            data[e.pid]=(e.parent,e.image.lower())
            ok=nxt(h,c.byref(e))
    finally:close(h)
    return data
def family(client):
    proc=client.proc
    assert proc.poll() is None and client.entry.name=='agent.mjs'
    root=proc.pid
    data=process_table()
    assert data[root]==(os.getpid(),'node.exe')
    start={root};out={}
    while start:
        current={i for i,(p,v) in data.items() if p in start and i not in out}
        out.update({i:data[i] for i in current})
        start=current
    return out
def kill_for_test(client,pid,exe):
    assert client.entry.name=='agent.mjs' and client.home.joinpath('native-agent-profile.json').is_file()
    assert exe in ('node_repl.exe','node.exe','python.exe','powershell.exe','bun.exe')
    data=family(client)
    assert data[pid][1]==exe and pid!=client.proc.pid and (exe!='node_repl.exe' or data[pid][0]==client.proc.pid)
    h=open_process(0x1001,False,pid)
    if not h:raise c.WinError(c.get_last_error())
    def start(h):
        a,b,d,e=[c.c_ulonglong()for i in range(4)]
        assert times(h,c.byref(a),c.byref(b),c.byref(d),c.byref(e))
        return a.value
    try:
        path=c.create_unicode_buffer(1024);n=w.DWORD(len(path))
        assert name(h,0,path,c.byref(n)) and os.path.basename(path.value).lower()==exe
        assert start(h)>=start(int(client.proc._handle)) and family(client)[pid]==data[pid]
        assert terminate(h,93)
    finally:close(h)

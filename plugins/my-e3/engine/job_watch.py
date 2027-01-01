"""Live local job ownership, independent of run time and CPU load.

An event exists for the lifetime of the background worker. It is not an
acceptance token. Absence is meaningful only on the same Windows computer
and session as the worker. Status never writes to a project.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import os
import re

_active=ContextVar('my_e3_worker',default=None)


@lru_cache(maxsize=1)
def _api():
    if os.name!='nt':return
    import ctypes as c
    from ctypes import wintypes as w
    dll=c.WinDLL('kernel32',use_last_error=True)
    dll.CreateEventW.argtypes=[w.LPVOID,w.BOOL,w.BOOL,w.LPCWSTR]
    dll.CreateEventW.restype=w.HANDLE
    dll.OpenEventW.argtypes=[w.DWORD,w.BOOL,w.LPCWSTR]
    dll.OpenEventW.restype=w.HANDLE
    dll.CloseHandle.argtypes=[w.HANDLE]
    dll.CloseHandle.restype=w.BOOL
    dll.ProcessIdToSessionId.argtypes=[w.DWORD,c.POINTER(w.DWORD)]
    dll.ProcessIdToSessionId.restype=w.BOOL
    return dll


def local_session():
    lib=_api()
    if not lib:return
    import ctypes as c
    from .common import digest
    sid=c.c_ulong()
    if lib.ProcessIdToSessionId(os.getpid(),c.byref(sid)):
        return digest(['win32-local/1',os.environ.get('COMPUTERNAME',''),sid.value])


def _name(token):
    if isinstance(token,str) and re.fullmatch('[0-9a-f]{32}',token):
        return 'Local\\MyE3.Worker.'+token


@contextmanager
def watch(token):
    name=_name(token)
    local=local_session()
    if not name or not local:
        yield
        return
    lib=_api()
    handle=lib.CreateEventW(None,True,False,name)
    if not handle:
        yield
        return
    key=_active.set((token,local))
    try:
        yield
    finally:
        _active.reset(key)
        lib.CloseHandle(handle)


def stamp(token,progress,state):
    owner=_active.get()
    if state=='running' and owner and owner[0]==token:
        return dict(progress,worker_session=owner[1])
    if 'worker_session' in progress:
        return {k:v for k,v in progress.items() if k!='worker_session'}
    return progress


def live(row):
    token=row.get('token')
    source=row.get('progress',{}).get('worker_session')
    if not source or not _name(token) or local_session()!=source:return None
    import ctypes as c
    lib=_api()
    handle=lib.OpenEventW(0x00100000,False,_name(token))  # SYNCHRONIZE
    if not handle:
        return False if c.get_last_error()==2 else None
    lib.CloseHandle(handle)
    return True


def observed(reader):
    row=reader()
    if row['state']!='running':return row
    identity=live(row)
    if identity is not False:
        return dict(row,worker='active' if identity else 'unconfirmed')
    # The worker may have committed and exited between the read and the probe.
    # Read a fresh transaction before reporting that it went away.
    again=reader()
    if again['state']!='running' or again['token']!=row['token']:return again
    if live(again) is not False:return dict(again,worker='unconfirmed')
    return dict(again,state='interrupted',recorded_state='running',worker='absent',
                manufacturing=False,headline='Процесс расчёта завершился без итоговой записи',
                message='Сверьте последнюю сохранённую сборку перед повторным запуском.')

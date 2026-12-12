"""Windows integration checks for service_pipe. No application profile or desktop required."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

import pywintypes
import win32api
import win32file
import win32pipe
import winerror

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service_pipe import ServiceOutcomeUnknown, ServicePipe, ServiceRefused


def endpoint():
    return r"\\.\pipe\WinTabVisualTests.Test." + uuid4().hex


def listen(address):
    # First instance, reject remote clients, one request on a fresh random endpoint.
    return win32pipe.CreateNamedPipe(
        address, win32pipe.PIPE_ACCESS_DUPLEX | 0x80000,
        win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | 8,
        1, 4096, 4096, 1000, None)


def receive(pipe, slow=False):
    try:
        try:
            win32pipe.ConnectNamedPipe(pipe, None)
        except pywintypes.error as exc:
            if exc.winerror != winerror.ERROR_PIPE_CONNECTED:
                raise
        try:
            _, frame = win32file.ReadFile(pipe, 4096)
        except pywintypes.error as exc:
            if exc.winerror not in (winerror.ERROR_BROKEN_PIPE, winerror.ERROR_NO_DATA):
                raise
            return b""
        if slow:
            time.sleep(.4)
        else:
            win32file.WriteFile(pipe, b"saved")
            win32file.FlushFileBuffers(pipe)
        return frame
    finally:
        pipe.Close()


@contextmanager
def refused(expected=ServiceRefused):
    try:
        yield
    except expected:
        return
    raise AssertionError(f"Expected {expected.__name__}")


def check_other_process(handle):
    address = endpoint()
    with subprocess.Popen([sys.executable, "-I", "-B", __file__, "--receive", address],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          creationflags=subprocess.CREATE_NO_WINDOW) as child:
        owner = int(child.stdout.readline())
        assert owner != os.getpid()
        with ServicePipe(handle, address, lambda: True) as client:
            with refused():
                client.call(b"wrong-service")
            assert child.wait(10) == 0
            assert child.stdout.read().strip() == b"no payload"


def check():
    handle = win32api.GetCurrentProcess()
    with refused(ValueError):
        ServicePipe(handle, r"\\remote\pipe\x", lambda: True)
    check_other_process(handle)
    with ThreadPoolExecutor(max_workers=1) as pool:
        for case in ("ok", "pause", "timeout"):
            address = endpoint()
            checks = iter((True, case != "pause", True))
            with ServicePipe(handle, address, lambda: next(checks)) as client:
                assert client.pid == os.getpid()
                result = pool.submit(receive, listen(address), case == "timeout")
                if case == "pause":
                    with refused():
                        client.call(b"paused")
                    assert not result.result(5)
                elif case == "timeout":
                    with refused(ServiceOutcomeUnknown):
                        client.call(b"once", timeout_ms=100)
                    with refused():
                        client.call(b"again")
                    assert result.result(5) == b"once"
                else:
                    assert client.call(b"hello") == b"saved"
                    assert result.result(5) == b"hello"
    print("Service pipe OK: local endpoint, wrong PID, pause, response, timeout, no replay")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--receive":
        listener = listen(sys.argv[2])
        print(os.getpid(), flush=True)
        assert not receive(listener)
        print("no payload")
    else:
        check()

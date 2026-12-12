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
import win32con
import win32file
import win32pipe
import win32security
import winerror

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from service_channel import TestServiceChannel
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


def owner_only():
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
    finally:
        token.Close()
    acl = win32security.ACL()
    acl.AddAccessAllowedAce(win32security.ACL_REVISION, win32con.GENERIC_ALL, user)
    attributes = pywintypes.SECURITY_ATTRIBUTES()
    attributes.SECURITY_DESCRIPTOR.SetSecurityDescriptorDacl(True, acl, False)
    return attributes


def check_channel(handle):
    with ThreadPoolExecutor(2) as pool:
        for case in ("cancel", "different", "valid"):
            with TestServiceChannel("WinTab.Test.", owner_only()) as channel:
                address = endpoint()
                if case == "valid":
                    received = pool.submit(receive, listen(address))
                job = pool.submit(channel.exchange, handle, handle, address, lambda: True,
                                  [lambda frame: frame == b"approved"])
                if case == "cancel":
                    channel.cancel()
                    with refused(TimeoutError):
                        job.result(timeout=3)
                    assert job.done() and not channel.records
                    continue
                if case == "different":
                    with refused(pywintypes.error):
                        win32pipe.CallNamedPipe(channel.address, b"other", 4096, 2000)
                    with refused():
                        job.result(timeout=3)
                    assert channel.records[0]["reason"] == "Request does not match the authorized step"
                    continue
                assert win32pipe.CallNamedPipe(channel.address, b"approved", 4096, 2000) == b"saved"
                job.result(timeout=3)
                assert received.result(timeout=3) == b"approved"
                assert len(channel.records) == 1 and channel.records[0]["confirmed"]
                with refused():
                    channel.exchange(handle, handle, address, lambda: True, [lambda _: True])


def check():
    handle = win32api.GetCurrentProcess()
    with refused(ValueError):
        ServicePipe(handle, r"\\remote\pipe\x", lambda: True)
    check_other_process(handle)
    check_channel(handle)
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
    print("Service pipe OK: local endpoint, wrong PID, pause, response, timeout, no replay, client channel")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--receive":
        listener = listen(sys.argv[2])
        print(os.getpid(), flush=True)
        assert not receive(listener)
        print("no payload")
    else:
        check()

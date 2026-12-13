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
from service_binding import ServiceBinding, service_identity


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


def check_parallel(spec):
    """Two live disposable processes and fresh directories, without any GUI or peer IPC."""
    import json
    import tempfile
    from prepared_launch import ENV, PreparedLaunch
    from parallel_peer import PeerWatch

    def wait_for_eof():
        return subprocess.Popen([sys.executable, "-I", "-B", "-c", "import sys; sys.stdin.buffer.read()"],
                                stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)

    def identity(pid):
        process = win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_QUERY_LIMITED_INFORMATION,
                                       False, pid)
        try:
            return service_identity(int(process)).model_dump()
        finally:
            process.Close()

    with tempfile.TemporaryDirectory(prefix="wintab-peer-") as tmp, wait_for_eof() as one, wait_for_eof() as two:
        original, test = Path(tmp)/"original", Path(tmp)/"test"
        original.mkdir()
        test.mkdir()
        peer = dict(application=identity(one.pid), service=identity(two.pid),
                    profile_directory=str(original), profile_variable="REVIEW_PROFILE")
        request = dict(spec, verified_parallel_peer=peer, environment={"REVIEW_PROFILE":str(test)})
        for update in (dict(test_exchange=None), dict(test_service=peer["service"]),
                       dict(environment={}), dict(pause_on_external_focus=True),
                       dict(verified_parallel_peer=True), dict(parallel_launch_verified=True)):
            os.environ[ENV] = json.dumps({**request, **update})
            with refused(ValueError):
                PreparedLaunch.from_environment()
        os.environ[ENV] = json.dumps(request)
        launch = PreparedLaunch.from_environment()
        assert "verified_parallel_peer" not in launch.spec.launch_options()
        assert not launch.allowed("launch_prepared_application", {"name":"Review","verified_parallel_peer":peer})
        for path in (original, Path(tmp)):
            with refused(ValueError):
                PeerWatch(launch.spec.model_copy(update={"environment":{"REVIEW_PROFILE":str(path)}}))
        watch = PeerWatch(launch.spec)
        try:
            assert watch.intact()
            test.rename(Path(tmp)/"old")
            test.mkdir()
            assert not watch.intact()
            test.rmdir()
            (Path(tmp)/"old").rename(test)
            assert not watch.intact()
        finally:
            watch.close()
        watch = PeerWatch(launch.spec)
        try:
            assert watch.intact()
            two.stdin.close()
            assert two.wait(timeout=10) == 0 and not watch.intact()
        finally:
            watch.close()
    print("Parallel peer OK: assignment, distinct profiles, replaced directory, service exit")


def check_assignment(handle):
    """Use only the current test process and the local channel it owns."""
    from prepared_launch import ENV, PreparedLaunch
    import json

    ticket = uuid4()
    owner = service_identity(int(handle))
    plan = dict(destination=endpoint(), client_prefix="Review.", client_variable="REVIEW_PIPE",
                text_sha256="b"*64, requests=["a"*64, "c"*64])
    spec = dict(name="Review", ticket=str(ticket), desktop_id=str(uuid4()), expires_at=int(time.time())+60,
                executable=sys.executable, sha256="d"*64, verified_disposable=True,
                verified_isolated_inputs=True, enable_native_edit_actions=True,
                test_service=owner.model_dump(), test_exchange=plan)
    baseline = os.environ.pop(ENV, None)
    try:
        os.environ[ENV] = json.dumps(spec)
        launch = PreparedLaunch.from_environment()
        assert launch.actions == ["list_native_edits", "replace_native_edit_text"]
        assert "test_exchange" not in launch.spec.launch_options()
        assert not launch.allowed("launch_prepared_application", {"name":"Review","test_exchange":None})
        check_parallel(spec)
        for update in (dict(appcontainer=True), dict(less_privileged_appcontainer=True),
                       dict(block_child_processes=True), dict(test_service=None),
                       dict(environment={"review_pipe":"not allowed"}), dict(private_action_queue=True),
                       dict(verified_uia_buttons=["run"]), dict(enable_native_edit_actions=False),
                       dict(test_exchange={**plan,"client_variable":"WINTAB_VISUAL_ACTION_PIPE"}),
                       dict(test_exchange={**plan,"destination":r"\\remote\pipe\Review"}),
                       dict(test_exchange={**plan,"requests":["a"*64]*2}),
                       dict(test_exchange={**plan,"requests":[]})):
            os.environ[ENV] = json.dumps({**spec, **update})
            with refused(ValueError):
                PreparedLaunch.from_environment()
    finally:
        os.environ.pop(ENV, None)
        if baseline is not None:
            os.environ[ENV] = baseline

    with TestServiceChannel(plan["client_prefix"], owner_only(), ticket=ticket) as channel:
        assert channel.address == r"\\.\pipe\Review." + ticket.hex[:20]
        channel.require_idle()
        connection = win32file.CreateFile(channel.address, win32con.GENERIC_READ | win32con.GENERIC_WRITE,
                                          0, None, win32con.OPEN_EXISTING, 0, None)
        try:
            with refused():
                channel.require_idle()
        finally:
            connection.Close()

    with refused(ValueError):
        ServiceBinding(owner, ticket, destination=r"\\remote\pipe\Review")


def check():
    handle = win32api.GetCurrentProcess()
    check_assignment(handle)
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
    print("Service pipe OK: assignment, pending client, wrong PID, pause, response, timeout, no replay, client channel")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--receive":
        listener = listen(sys.argv[2])
        print(os.getpid(), flush=True)
        assert not receive(listener)
        print("no payload")
    else:
        check()

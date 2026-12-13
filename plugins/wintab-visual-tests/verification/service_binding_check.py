"""Black-box prepared MCP test. Only disposable listeners are used, never a working app."""
import argparse
import asyncio
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time
from uuid import UUID, uuid4

import pywintypes
import win32api
import win32file
import win32pipe
import win32security
import winerror

import child_policy_check as cc
from first_use import rows

sys.path.insert(0, str(cc.ROOT))
from service_binding import service_address, service_identity


def listener(ticket):
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), 8)
    try:
        sid = win32security.GetTokenInformation(token, win32security.TokenUser)[0]
    finally:
        token.Close()
    # One fresh, local-only, inert receiver. It logs eight-byte test markers,
    # never dispatches commands, sends a response or touches a working service.
    acl = ("D:P(A;;GA;;;" + win32security.ConvertSidToStringSid(sid)
           + ")(A;;0x00100082;;;S-1-15-2-1)S:(ML;;NW;;;LW)")
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(acl, 1)
    attrs.bInheritHandle = False
    return win32pipe.CreateNamedPipe(service_address(ticket), 1 | 0x80000, 8 | 1, 1, 0, 128, 100, attrs)


def receive(pipe, record, stop, limit):
    end = time.monotonic() + 100
    while not stop() and time.monotonic() < end:
        try:
            win32pipe.ConnectNamedPipe(pipe, None)
        except pywintypes.error as exc:
            if exc.winerror == winerror.ERROR_PIPE_LISTENING:
                time.sleep(.005)
                continue
            if exc.winerror not in (winerror.ERROR_PIPE_CONNECTED, winerror.ERROR_NO_DATA):
                raise
        data = b""
        sender = win32pipe.GetNamedPipeClientProcessId(pipe)
        while time.monotonic() < end:
            try:
                _, part = win32file.ReadFile(pipe, 128)
                data += part
                assert len(data) <= 8
            except pywintypes.error as exc:
                if exc.winerror == winerror.ERROR_NO_DATA:
                    if stop():
                        raise TimeoutError("Client failed to disconnect")
                    time.sleep(.005)
                    continue
                if exc.winerror != winerror.ERROR_BROKEN_PIPE:
                    raise
                break
        if data:
            pid, stage = struct.unpack("<II", data)
            assert pid == sender and stage in (0, 1)
            record["messages"].append([pid, stage])
        else:
            record["empty"].append(sender)
        win32pipe.DisconnectNamedPipe(pipe)
        if len(record["messages"]) + len(record["empty"]) == limit:
            return
    if not stop():
        raise TimeoutError("Listener deadline")


def receiver(ticket, folder):
    until = time.monotonic() + 90
    while not (folder / "arm").exists():
        if (folder / "stop").exists():
            return
        if time.monotonic() >= until:
            raise TimeoutError("Not activated")
        time.sleep(.01)
    record = dict(pid=os.getpid(), messages=[], empty=[])
    pipe = listener(ticket)
    try:
        (folder / "listening").touch()
        receive(pipe, record, lambda: (folder / "stop").exists(), None)
    finally:
        pipe.Close()
        cc.save(folder / "other.json", record)


def wait_for(predicate):
    for _ in range(500):
        if predicate():
            return
        time.sleep(.01)
    raise TimeoutError("Receiver did not reach expected state")


@contextmanager
def endpoints(case, ticket, folder, proof):
    folder.mkdir()
    original = proof["assigned"] = dict(pid=os.getpid(), messages=[], empty=[])
    stop = threading.Event()
    listener_errors = []
    def serve(pipe):
        try:
            receive(pipe, original, stop.is_set, {"race": 1, "changed": 3}.get(case))
        except BaseException as exc:
            listener_errors.append(repr(exc))
        finally:
            pipe.Close()
            if case in ("race", "changed"):
                (folder / "arm").touch()

    with ExitStack() as stack:
        if case in ("race", "changed", "wrong"):
            child = subprocess.Popen(
                [sys.executable, "-B", __file__, "--receiver", str(ticket), str(folder)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            def finish():
                (folder / "stop").touch()
                assert child.wait(10) == 0
                other = proof["other"] = json.loads((folder / "other.json").read_text())
                assert other["pid"] != original["pid"] and not other["messages"], other
            stack.callback(finish)
        if case == "wrong":
            (folder / "arm").touch()
            wait_for(lambda: (folder / "listening").exists())
        elif case != "missing":
            thread = threading.Thread(target=serve, args=(listener(ticket),), daemon=True)
            thread.start()
            def shutdown():
                stop.set()
                thread.join(5)
                assert not thread.is_alive() and not listener_errors, listener_errors
            stack.callback(shutdown)
        yield original


async def one(args, exe, proof):
    case = proof["case"]
    ticket = uuid4()
    owner = service_identity(int(win32api.GetCurrentProcess())).model_dump()
    if case == "stale":
        owner["created"] += 1
    folder = args.evidence / case
    root = args.evidence / "runs"
    config = dict(ticket=str(ticket), name="Review", executable=str(exe), desktop_id=args.desktop,
                  expires_at=int(time.time()) + 90, sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                  verified_disposable=True, verified_isolated_inputs=True, test_service=owner,
                  block_child_processes=True, enable_native_edit_actions=True, cpu_limit_percent=10,
                  window_class="WinTabChildPolicyProbe", hidden_window_min_size=[500, 250])
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(root), WINTAB_VISUAL_PREPARED=json.dumps(config))
    with endpoints(case, ticket, folder, proof) as assigned:
        async with cc.connect(args.package, env) as client:
            assert cc.desktops() == (args.active, args.ids)
            invalid = await client.call_tool("launch_prepared_application", {"name":"Review", "test_service":None})
            assert invalid.isError and not assigned["empty"]
            previous = set(root.glob("*/run.json"))
            response = await client.call_tool("launch_prepared_application", {"name":"Review"})
            proof["report"] = response.content[0].text
            assert service_address(ticket) not in str(response) and str(ticket) not in str(response)
            if case in ("wrong", "missing", "stale"):
                assert response.isError and "EXE не запущен" in proof["report"], proof["report"]
                assert set(root.glob("*/run.json")) == previous
                assert not (await cc.raw(client, "list_desktops")).get("run_id")
                repeat = await client.call_tool("launch_prepared_application", {"name":"Review"})
                assert repeat.isError and "уже запрошен" in repeat.content[0].text
                assert not assigned["messages"] and not assigned["empty"]
                proof.update(no_run=True, replay_refused=True)
                return
            assert not response.isError, proof["report"]
            key = proof["id"] = (await cc.raw(client, "list_desktops"))["run_id"]
            launch, = (r["result"] for r in rows(root / key / "events.jsonl") if r["operation"] == "launch")
            proof["launch"] = launch
            window = launch["Window"]
            pid, hwnd = window["ProcessId"], window["Hwnd"]
            assert window["Desktop"] == args.desktop and launch["ForegroundPreserved"]
            assert launch["PositionedBeforeShow"] and launch["ShellCloakAtPlacement"] & 2
            profile = cc.container_path(launch["AppContainerSid"])
            async def status():
                state = await cc.raw(client, "run_status", run_id=key)
                assert state["process"]["pid"] == pid and state["process"]["hwnd"] == hwnd
                assert state["desktop"] == args.desktop and state["active"] == args.active
                assert state["state"] == "ready" and cc.desktops() == (args.active, args.ids)
                return state
            async def capture():
                frame = await cc.raw(client, "capture", run_id=key, backend="windows_graphics_capture")
                assert (frame["pid"], frame["desktop"], frame["hwnd"]) == (pid, args.desktop, hwnd)
                assert hashlib.sha256((root / key / (frame["frame_id"] + ".png")).read_bytes()).hexdigest() == frame["sha256"]
                return frame
            try:
                if case == "race":
                    assert "Ввод заблокирован" in proof["report"] and "replace_native_edit_text" not in proof["report"]
                else:
                    assert str(os.getpid()) in proof["report"]
                assert cc.read_policy(pid, hwnd) == 1 and launch["ChildProcessesBlocked"]
                state = await status()
                assert state["test_service_pid"] == os.getpid() and state["test_service_alive"]
                assert state["test_service_refused"] == (case == "race")
                if case in ("race", "changed"):
                    wait_for(lambda: (folder / "listening").exists())
                expected = [] if case == "race" else [[pid, 0]]
                assert assigned["messages"] == expected, assigned
                before = await capture()
                edit, = (await cc.raw(client, "list_native_edits", run_id=key))["Controls"]
                edit_args = dict(run_id=key, control_hwnd=edit["Hwnd"], text="Ready")
                if case == "correct":
                    proof["action"] = await cc.raw(client, "replace_native_edit_text", **edit_args)
                    assert proof["action"]["Verified"] and proof["action"]["ForegroundPreserved"]
                    expected.append([pid, 1])
                    wait_for(lambda: assigned["messages"] == expected)
                else:
                    result = await client.call_tool("replace_native_edit_text", edit_args)
                    assert result.isError and "до ввода" in result.content[0].text, str(result)
                    proof["refusal"] = result.content[0].text
                    assert (await status())["test_service_refused"]
                    assert (await client.call_tool("replace_native_edit_text", edit_args)).isError
                after = await capture()
                pair = proof["comparison"] = await cc.raw(client, "compare_frames", run_id=key)
                assert (pair["before"], pair["after"]) == (before["frame_id"], after["frame_id"])
                assert (pair["changed_percent"] > 4 if case == "correct" else pair["changed_percent"] == 0), pair
                assert assigned["messages"] == expected
            finally:
                await status()
                assert (await cc.raw(client, "close_window", run_id=key))["CloseRequested"]
                for _ in range(50):
                    final = proof["final"] = await cc.raw(client, "run_status", run_id=key)
                    if not final["test_tree_processes"]:
                        break
                    await asyncio.sleep(.1)
                assert not final["process_alive"] and not final["test_tree_processes"]
                assert not final["desktop_visit_detected"] and not profile.exists()
                proof["profile_removed"] = True


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=cc.ROOT)
    for name in ("evidence", "msvc", "sdk"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--desktop", required=True)
    parser.add_argument("--name", required=True)
    cases = ["stale", "missing", "wrong", "correct", "changed", "race"]
    parser.add_argument("--cases", nargs="+", choices=cases, default=cases)
    args = parser.parse_args()
    args.active, args.ids = cc.desktops()
    assert args.active != args.desktop and args.desktop in args.ids and cc.desk_name(args.desktop) == args.name
    args.evidence = args.evidence.resolve()
    args.evidence.mkdir(exist_ok=False)
    exe = cc.build(args.msvc, args.sdk, args.evidence, test_service=True)
    result = dict(exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), cases=[], passed=False)
    for case in args.cases:
        proof = dict(case=case, active=args.active, target=args.desktop)
        result["cases"].append(proof)
        counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
        stop = threading.Event()
        sampler = threading.Thread(target=cc.sample, args=(stop, counts), daemon=True)
        sampler.start()
        try:
            await one(args, exe, proof)
        finally:
            stop.set()
            sampler.join()
            proof["observation"] = {k: sorted(v) if isinstance(v, set) else v for k,v in counts.items()}
            cc.save(args.evidence / "receipt.json", result)
        assert counts["samples"] and counts["desks"] == {args.active} and counts["foreground_pids"]
        if "launch" in proof:
            assert proof["launch"]["Window"]["ProcessId"] not in counts["foreground_pids"]
        if "other" in proof:
            assert len(proof["other"]["empty"]) == (2 if case == "race" else 1), proof["other"]
            if case == "race":
                assert proof["other"]["empty"] == [proof["launch"]["Window"]["ProcessId"], proof["assigned"]["empty"][0]]
            if case == "changed":
                assert proof["other"]["empty"] == proof["assigned"]["empty"][:1]
        if case == "correct":
            empty = proof["assigned"]["empty"]
            assert len(empty) == 3 and len(set(empty)) == 1
        print(case, counts["samples"], proof["assigned"]["messages"], proof.get("other"), flush=True)
    result["passed"] = True
    cc.save(args.evidence / "receipt.json", result)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--receiver":
        receiver(UUID(sys.argv[2]), Path(sys.argv[3]))
    else:
        asyncio.run(main())

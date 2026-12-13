"""Verify direct process creation inside a disposable AppContainer, using the package's normal MCP."""
import argparse
import asyncio
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
from uuid import UUID, uuid4

from first_use import ROOT, desk_name, desktops, sample, save
from run_owner_check import connect, raw


def build(msvc, sdk, folder, *, test_service=False):
    fixture = Path(__file__).with_name("ChildPolicyProbe.c")
    exe = folder / "ChildPolicyProbe.exe"
    compiler = msvc / "bin/Hostx64/x64/cl.exe"
    include = sdk.parent.parent / "Include" / sdk.name
    result = subprocess.run(
        [str(compiler), "/nologo", "/W3", "/O1", "/MT", "/Brepro",
         *(["/DWINTAB_TEST_SERVICE"] if test_service else []),
         *["/I" + str(location) for location in (msvc / "include", include / "ucrt", include / "shared", include / "um")],
         f"/Fe{exe}", str(fixture), "/link", "/SUBSYSTEM:WINDOWS",
         *["/LIBPATH:" + str(location) for location in (msvc / "lib/x64", sdk / "um/x64", sdk / "ucrt/x64")],
         "user32.lib", "advapi32.lib", "gdi32.lib", "kernel32.lib"],
        cwd=folder, capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError((result.stdout + result.stderr).decode("oem", errors="replace"))
    # Give the disposable image alone RX access for the control. Without this,
    # ordinary AppContainer file permissions can fail both cases identically.
    subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32/icacls.exe"), str(exe),
                    "/grant", "*S-1-15-2-1:(RX)"], check=True, timeout=10,
                   creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
    return exe


def read_policy(pid, hwnd):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user = ctypes.WinDLL("user32")
    kernel.OpenProcess.argtypes = wintypes.DWORD, wintypes.BOOL, wintypes.DWORD
    kernel.OpenProcess.restype = wintypes.HANDLE
    owner = wintypes.DWORD()
    assert user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner)) and owner.value == pid
    handle = kernel.OpenProcess(0x0400, False, pid)
    assert handle
    try:
        flags = wintypes.DWORD()
        assert kernel.GetProcessMitigationPolicy(wintypes.HANDLE(handle), 13, ctypes.byref(flags), 4)
        return flags.value
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))


def container_path(sid):
    profile = ctypes.c_void_p()
    userenv = ctypes.WinDLL("userenv")
    assert userenv.GetAppContainerFolderPath(ctypes.c_wchar_p(sid), ctypes.byref(profile)) == 0
    try:
        return Path(ctypes.wstring_at(profile))
    finally:
        ctypes.windll.ole32.CoTaskMemFree(profile)


async def run_case(args, env, exe, case, result):
    target = str(args.desktop)
    active, ids = desktops()
    assert active != target and target in ids and desk_name(target) == args.name
    blocked = case not in {"control", "lpac-control"}
    lpac = case in {"lpac-control", "lpac"}
    options = dict(executable=str(exe), window_class="WinTabChildPolicyProbe",
                   hidden_window_min_size=[500, 250], enable_native_edit_actions=True,
                   cpu_limit_percent=10)
    if blocked:
        options["block_child_processes"] = True
    else:
        options["appcontainer"] = True
    if lpac:
        options["less_privileged_appcontainer"] = True
    if case == "prepared":
        env = dict(env, WINTAB_VISUAL_PREPARED=json.dumps(dict(
            **options, name="Review", ticket=str(uuid4()), desktop_id=target,
            expires_at=int(time.time()) + 90, sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
            verified_disposable=True, verified_isolated_inputs=True)))
    async with connect(args.package, env) as client:
        if case == "prepared":
            denied = await client.call_tool("launch_prepared_application", {"name": "Review", "block_child_processes": False})
            assert denied.isError
            result["override_refused"] = True
            response = await client.call_tool("launch_prepared_application", {"name": "Review"})
            result["report"] = response.content[0].text
            assert not response.isError, result["report"]
            key = (await raw(client, "list_desktops"))["run_id"]
            launch = None
        else:
            key = (await raw(client, "begin_run", desktop_id=target, label="Child " + case))["run_id"]
            launch = await raw(client, "launch_application", run_id=key, background_start_confirmed=True,
                               require_offscreen_start=True, **options)
        result["id"] = key
        path = Path(env["WINTAB_VISUAL_ROOT"]) / key
        status = await raw(client, "run_status", run_id=key)
        if launch is None:
            from first_use import rows
            events = rows(path / "events.jsonl")
            launch, = (item["result"] for item in events if item["operation"] == "launch")
        result["launch"] = launch
        win = launch["Window"]
        pid, hwnd = win["ProcessId"], win["Hwnd"]
        assert launch["ForegroundPreserved"] and win["Desktop"] == target
        assert launch["OffscreenStartVerified"] and launch["ShellCloakAtPlacement"] & 2 and launch["PositionedBeforeShow"]
        assert status["active"] == active and status["desktop"] == target and status["state"] == "ready"
        assert status["process"]["pid"] == pid and status["process"]["hwnd"] == hwnd
        assert launch["AppContainerSid"] and launch["LessPrivilegedAppContainer"] == lpac
        assert status["test_resources"]["cpu_limit_percent"] == 10 and status["test_tree_processes"] == 1
        flags = result["policy_readback"] = read_policy(pid, hwnd)
        values = re.fullmatch(r"WinTab \| policy=(\d+) child=(\d+) marker=(\d+) error=(\d+) exit=(\d+)", win["Title"])
        assert values, win
        policy, child, marker, error, code = map(int, values.groups())
        assert flags == policy == int(blocked) and code == 0, win
        text = (await client.call_tool("run_status", {"run_id": key})).content[0].text
        result["status_report"] = text
        profile = container_path(launch["AppContainerSid"])
        marker_file = profile / "Temp" / "WinTab-child.marker"
        assert marker_file.parent.is_dir()
        # LPAC can deny access to the EXE even in its control case. Code 5
        # cannot establish policy enforcement. The normal pair requires 367.
        if lpac and error == 5:
            assert child == marker == 0 and not marker_file.exists(), win
            result["creation"] = "access denied independently of policy"
        elif blocked:
            assert child == marker == 0 and error == 367, win  # ERROR_CHILD_PROCESS_BLOCKED
            assert not marker_file.exists()
            result["creation"] = "blocked by child process policy"
        else:
            assert child == marker > 0 and error == 0, win
            assert marker_file.read_bytes() == child.to_bytes(4, "little")
            result["creation"] = "child wrote marker"
        if blocked:
            assert launch["ChildProcessesBlocked"] and status["process"]["child_processes_blocked"]
            assert "дочерних процессов" in text
            if case == "prepared":
                assert "дочерних процессов" in result["report"]
        result["marker_verified"] = True
        before = await raw(client, "capture", run_id=key, backend="windows_graphics_capture")
        edit, = (await raw(client, "list_native_edits", run_id=key))["Controls"]
        action = result["action"] = await raw(client, "replace_native_edit_text", run_id=key,
                                             control_hwnd=edit["Hwnd"], text="Ready")
        assert action["Verified"] and action["ForegroundPreserved"]
        after = await raw(client, "capture", run_id=key, backend="windows_graphics_capture")
        for frame in [before, after]:
            assert frame["pid"] == pid and frame["desktop"] == target and frame["hwnd"] == hwnd
            assert hashlib.sha256((path / (frame["frame_id"] + ".png")).read_bytes()).hexdigest() == frame["sha256"]
        pair = result["comparison"] = await raw(client, "compare_frames", run_id=key)
        assert pair["before"] == before["frame_id"] and pair["after"] == after["frame_id"]
        assert pair["changed_percent"] > 4
        assert read_policy(pid, hwnd) == flags
        assert desktops() == (active, ids)
        assert (await raw(client, "close_window", run_id=key))["CloseRequested"]
        for _ in range(50):
            final = result["final"] = await raw(client, "run_status", run_id=key)
            if final["test_tree_processes"] == 0:
                break
            await asyncio.sleep(.1)
        assert not final["process_alive"] and final["test_tree_processes"] == 0
        assert not final["desktop_visit_detected"] and final["active"] == active
        assert not profile.exists()
        result["profile_removed"] = True


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=ROOT)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--desktop", type=UUID, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--msvc", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    cases = ["control", "protected", "prepared", "lpac-control", "lpac"]
    parser.add_argument("--cases", nargs="+", choices=cases, default=cases)
    args = parser.parse_args()
    args.evidence = args.evidence.resolve()
    args.evidence.mkdir(exist_ok=False)
    exe = build(args.msvc, args.sdk, args.evidence)
    data = dict(exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), cases=[], passed=False)
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(args.evidence / "runs"))
    env.pop("WINTAB_VISUAL_PREPARED", None)
    active = desktops()[0]
    for case in args.cases:
        proof = dict(case=case, active=active, target=str(args.desktop))
        data["cases"].append(proof)
        assert desktops()[0] == active
        counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
        stop = threading.Event()
        sampler = threading.Thread(target=sample, args=(stop, counts), daemon=True)
        sampler.start()
        try:
            await run_case(args, env, exe, case, proof)
        finally:
            stop.set()
            sampler.join()
            proof["observation"] = {k: sorted(v) if isinstance(v, set) else v for k, v in counts.items()}
            save(args.evidence / "receipt.json", data)
        assert counts["samples"] and counts["desks"] == {active} and counts["foreground_pids"]
        assert proof["launch"]["Window"]["ProcessId"] not in counts["foreground_pids"]
        print(case, proof["launch"]["Window"]["Title"], counts["samples"], flush=True)
    data["passed"] = True
    save(args.evidence / "receipt.json", data)


if __name__ == "__main__":
    asyncio.run(main())

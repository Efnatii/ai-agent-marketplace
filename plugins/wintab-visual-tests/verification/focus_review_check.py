"""Observe a natural foreground change during a disposable launch. Never sends desktop or global input."""
import argparse
import asyncio
import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import threading
import time
from uuid import UUID

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from first_use import ROOT, desk_name, desktops, load, save, sample, wpf_fixture


def observe(stop, changes):
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = wintypes.HWND
    while not stop.is_set():
        hwnd, pid = user.GetForegroundWindow(), wintypes.DWORD()
        if hwnd and user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid)):
            if not changes or changes[-1]["hwnd"] != hwnd or changes[-1]["pid"] != pid.value:
                changes.append(dict(hwnd=hwnd, pid=pid.value, t=time.monotonic()))
        stop.wait(.015)


async def verify(args):
    folder, uid = args.evidence.resolve(), str(args.desktop)
    active, ids = desktops()
    if not args.name or uid not in ids or uid == active or desk_name(uid) != args.name:
        raise ValueError("Check the inactive desktop GUID and name.")
    folder.mkdir(parents=True, exist_ok=False)
    exe = wpf_fixture(ROOT, folder)
    config = load(ROOT / ".mcp.json")["mcpServers"]["wintab"]
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(folder / "runs"))
    env.pop("WINTAB_VISUAL_PREPARED", None)
    uv = shutil.which(config["command"])
    if not uv:
        raise RuntimeError("The server manifest requires uv on PATH.")
    server = StdioServerParameters(command=uv, args=config["args"], cwd=str(ROOT), env=env)
    store = folder / "count.txt"
    stop = threading.Event()
    changes = []
    counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
    threads = [threading.Thread(target=target, args=(stop, output), daemon=True)
               for target, output in [(sample, counts), (observe, changes)]]
    result = dict(active=active, target=uid, changes=changes, passed=False,
                  version=load(ROOT / ".codex-plugin/plugin.json")["version"])
    for thread in threads:
        thread.start()
    try:
        async with stdio_client(server) as (read, write), ClientSession(read, write) as client:
            await client.initialize()

            async def raw(tool, **params):
                reply = await client.call_tool(tool, dict(output_format="raw", **params))
                assert not reply.isError, reply.content[0].text
                return reply.structuredContent or json.loads(reply.content[0].text)

            run = await raw("begin_run", desktop_id=uid, label="Passive foreground review")
            rid = result["run_id"] = run["run_id"]
            launch = dict(run_id=rid, executable=exe, background_start_confirmed=True, wait_seconds=35,
                          arguments=["--slow-review"], isolate_process_tree=True, verified_uia_buttons=["Increment"],
                          environment={"WINTAB_VISUAL_COUNTER_STORE": str(store)}, pause_on_external_focus=True)
            for unsafe in [{}, dict(require_offscreen_start=True, parallel_launch_verified=True)]:
                reply = await client.call_tool("launch_application", dict(launch, **unsafe))
                assert reply.isError and "без параллельного запуска" in reply.content[0].text
            if args.wait_for_activity:
                # Do not keep launching fixtures to try to hit a natural foreground event.
                # Warm up one server, then start once if a different existing window is observed.
                start = time.monotonic()
                previous = len(changes)

                def active_period():
                    recent = [row for row in changes[previous:] if row["t"] >= time.monotonic() - 10]
                    return len(recent) >= args.transitions

                while not active_period() and time.monotonic() - start < args.wait_for_activity:
                    if counts["desks"] != {active}:
                        raise RuntimeError("The active desktop changed before launch.")
                    await asyncio.sleep(.1)
                if not active_period():
                    print("No matching period of activity during standby. No window started.")
                    return 2
                await asyncio.sleep(args.settle)
                assert desktops()[0] == active and desk_name(uid) == args.name
            result["request"] = time.monotonic()
            reply = await client.call_tool("launch_application", dict(launch, require_offscreen_start=True))
            result["return"] = time.monotonic()
            result["report"] = reply.content[0].text
            result["status"] = s = await raw("run_status", run_id=rid)
            result["summary"] = (await client.call_tool("run_status", dict(run_id=rid))).content[0].text
            eventfile = Path(run["artifacts"]) / "events.jsonl"
            launch_records = [j["result"] for j in map(json.loads, eventfile.read_text(encoding="utf-8").splitlines())
                              if j["operation"] == "launch"]
            assert len(launch_records) == 1
            r = result["launch"] = launch_records[0]
            assert not reply.isError, result["report"]
            w = r["Window"]
            assert s["active"] == active and s["desktop"] == w["Desktop"] == uid
            assert s["process_alive"] and s["process"]["pid"] == w["ProcessId"] == r["LaunchProcessId"]
            assert s["review_window"]["hwnd"] == w["Hwnd"] and s["review_window"]["intersects_monitor"]
            assert r["OffscreenStartVerified"] and r["ShellCloakAtPlacement"] & 2
            assert not s["desktop_visit_detected"] and s["desktop_review_watch_alive"]
            detail = r["ExternalReview"]
            if detail:
                assert s["state"] == "paused" and r["paused"] and not r["ForegroundPreserved"]
                assert s["launch_interruption"] == detail and detail["kind"] == "external_review"
                assert not detail["tracked_test_pid"] and detail["observed_pid"] != w["ProcessId"]
                assert any(row["pid"] == detail["observed_pid"] and row["hwnd"] == detail["observed_hwnd"]
                           and result["request"] <= row["t"] <= result["return"] for row in changes)
                assert "Пауза" in result["report"] and "приостановлены" in result["summary"]
                denied = await client.call_tool("invoke_uia_button", dict(run_id=rid, automation_id="Increment"))
                result["refusal"] = denied.content[0].text
                assert denied.isError and "на паузе" in result["refusal"]
            else:
                assert r["ForegroundPreserved"] and s["state"] == "ready"
            shot = await client.call_tool("capture", dict(run_id=rid, backend="windows_graphics_capture"))
            assert not shot.isError, shot.content[0].text
            image, = [piece for piece in shot.content if piece.type == "image"]
            (folder / "review.png").write_bytes(base64.b64decode(image.data))
            assert not store.exists()
            for _ in range(25):
                await asyncio.sleep(.8)
                final = await raw("run_status", run_id=rid)
                if not final["test_tree_processes"]:
                    break
            result["final"] = final
            assert not final["process_alive"] and not final["test_tree_processes"]
            assert not store.exists() and not final["desktop_visit_detected"]
            assert counts["desks"] == {active} and w["ProcessId"] not in counts["foreground_pids"]
            result["passed"] = bool(detail)
    finally:
        stop.set()
        for thread in threads:
            thread.join()
        result["observation"] = {k: sorted(v) if isinstance(v, set) else v for k, v in counts.items()}
        save(folder / "receipt.json", result)
    print("External focus observed and held." if result["passed"] else "No external focus change during launch.")
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", type=UUID, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--wait-for-activity", type=int, default=0,
                        help="Wait up to this many seconds for a natural foreground event before the single launch.")
    parser.add_argument("--settle", type=int, default=0, choices=range(16),
                        help="Seconds after initial activity to allow a working window to settle.")
    parser.add_argument("--transitions", type=int, default=1, choices=range(1, 6),
                        help="Require this many natural changes in ten seconds during standby.")
    raise SystemExit(asyncio.run(verify(parser.parse_args())))

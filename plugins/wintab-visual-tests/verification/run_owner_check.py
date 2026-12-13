"""Exercise run ownership over two independent servers with one disposable root."""
import argparse
import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
from uuid import UUID

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from first_use import ROOT, desk_name, desktops, load, rows, sample, save


@asynccontextmanager
async def connect(pkg, env, *, direct=False):
    config = load(pkg / ".mcp.json")["mcpServers"]["wintab"]
    params = StdioServerParameters(command=sys.executable if direct else shutil.which(config["command"]),
                                   args=["-B", "./server.py"] if direct else config["args"],
                                   cwd=str(pkg / config["cwd"]), env=env)
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        yield client


async def raw(client, name, **fields):
    reply = await client.call_tool(name, dict(output_format="raw", **fields))
    assert not reply.isError, reply.content[0].text
    return reply.structuredContent or json.loads(reply.content[0].text)


def state(folder):
    # Include the lock, holds, frames and events. A refusal must leave no trace in this run.
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


async def separate(pkg, env, target, info):
    async with connect(pkg, env) as a, connect(pkg, env) as b:
        first = await raw(a, "begin_run", desktop_id=target, label="Owner A")
        second = await raw(b, "begin_run", desktop_id=target, label="Owner B")
        one, two = first["run_id"], second["run_id"]
        root = Path(env["WINTAB_VISUAL_ROOT"])
        assert one != two and all((root / key / "run.json").is_file() for key in (one, two))
        info.update(first=one, second=two)
        assert (await raw(a, "run_status", run_id=one))["state"] == "ready"
        before = state(root / one)
        reply = await b.call_tool("pause_for_review", {"run_id": one})
        info.update(rejected=reply.isError, response=reply.content[0].text, untouched=before == state(root / one))
        info["owner_state"] = (await raw(a, "run_status", run_id=one))["state"]
        assert info["rejected"] and info["untouched"] and info["owner_state"] == "ready", info
        assert "исходному серверу" in info["response"] and one not in info["response"]
        blocked = await a.call_tool("run_status", {"run_id": two.upper(), "output_format": "raw"})
        assert blocked.isError and not blocked.structuredContent
        assert (await raw(b, "pause_for_review", run_id=two))["paused"]
        assert (await raw(b, "run_status", run_id=two))["state"] == "paused"
        assert (await raw(a, "run_status", run_id=one.upper()))["state"] == "ready"
    async with connect(pkg, env) as fresh:
        for key in (one, two):
            reply = await fresh.call_tool("resume_run", {"run_id": key})
            assert reply.isError and "исходному серверу" in reply.content[0].text
        info["fresh_refused"] = True


async def coexist(pkg, previous, env, target, info):
    # Exercise the actual default path rules under a fresh LOCALAPPDATA.
    local = Path(env["WINTAB_VISUAL_ROOT"]).parent / "local"
    local.mkdir()
    scoped = dict(env, LOCALAPPDATA=str(local))
    scoped.pop("WINTAB_VISUAL_ROOT")
    root = local / "WinTabVisualTests"
    info["previous_version"] = load(previous / ".codex-plugin/plugin.json")["version"]
    async with connect(previous, scoped, direct=True) as old, connect(pkg, scoped, direct=True) as new:
        first = await raw(old, "begin_run", desktop_id=target, label="Previous server")
        second = await raw(new, "begin_run", desktop_id=target, label="Current server")
        one, two = first["run_id"], second["run_id"]
        info.update(first=one, second=two)
        assert Path(first["artifacts"]) == root / one
        assert Path(second["artifacts"]) == root / "runs" / two
        for client, key, folder in [(old, two, root / "runs" / two), (new, one, root / one)]:
            before = state(folder)
            reply = await client.call_tool("pause_for_review", {"run_id": key})
            assert reply.isError and state(folder) == before
            info.setdefault("refusals", []).append(reply.content[0].text)
        for client, key in [(old, one), (new, two)]:
            assert (await raw(client, "run_status", run_id=key))["state"] == "ready"
            assert (await raw(client, "pause_for_review", run_id=key))["paused"]
            assert (await raw(client, "run_status", run_id=key))["state"] == "paused"


@asynccontextmanager
async def persistent(pkg, env, info):
    token = secrets.token_urlsafe(32)
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-B", "./server.py", "--listen-port", "0", cwd=pkg,
        env=dict(env, WINTAB_VISUAL_OWNER_TOKEN=token), stdout=asyncio.subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    info["server_pid"] = process.pid
    try:
        url = (await asyncio.wait_for(process.stdout.readline(), 25)).decode().strip()
        assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/mcp", url)
        yield url, token
        assert process.returncode is None
    finally:
        if process.returncode is None:
            process.terminate()
        await asyncio.wait_for(process.wait(), 10)


@asynccontextmanager
async def reconnect(url, token, info):
    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + token},
                                 trust_env=False, timeout=60) as http:
        async with streamable_http_client(url, http_client=http) as (read, write, session_id):
            async with ClientSession(read, write) as client:
                await client.initialize()
                sid = session_id()
                assert sid
                info.setdefault("client_sessions", []).append(hashlib.sha256(sid.encode()).hexdigest())
                yield client


async def refuse(other, root, key, info, operations):
    before = state(root / key)
    for name, fields in operations:
        reply = await other.call_tool(name, {"run_id": key, **fields})
        assert reply.isError and not reply.structuredContent, name
        assert len(reply.content) == 1 and "исходному серверу" in reply.content[0].text
        info.setdefault("refused", []).append(name)
    assert before == state(root / key), "Another server changed the run"


async def live(pkg, env, target, active, info):
    root = Path(env["WINTAB_VISUAL_ROOT"])
    async with connect(pkg, env) as other, persistent(pkg, env, info) as endpoint:
        async with reconnect(*endpoint, info) as first:
            assert desktops()[0] == active
            result = await raw(first, "begin_run", desktop_id=target, label="Reconnection check")
            key = info["run_id"] = result["run_id"]
            launch = info["launch"] = await raw(first, "launch_test_counter", run_id=key, cpu_limit_percent=10)
            window = launch["Window"]
            pid = window["ProcessId"]
            assert window["Desktop"] == target and launch["ForegroundPreserved"]
            assert launch["OffscreenStartVerified"] and launch["ShellCloakAtPlacement"] & 2
            assert launch["test_resources"]["cpu_limit_percent"] == 10
            assert (await raw(other, "list_active_runs"))["runs"] == []
            await refuse(other, root, key, info, [
                ("pause_for_review", {}), ("run_status", {}), ("windows", {}),
                ("capture", {"backend": "windows_graphics_capture"}),
                ("act", {"action": "record_action"}), ("close_window", {}),
                ("stop_test_tree", {"saved_or_disposable": True}),
            ])
            assert (await raw(first, "run_status", run_id=key))["state"] == "ready"
            assert (await raw(first, "pause_for_review", run_id=key))["paused"]
            before = await raw(first, "capture", run_id=key, backend="windows_graphics_capture")
        await refuse(other, root, key, info, [("resume_run", {}), ("window_show_events", {"stop": True})])
        async with reconnect(*endpoint, info) as second:
            assert len(set(info["client_sessions"])) == 2
            run, = (await raw(second, "list_active_runs"))["runs"]
            assert run["run_id"] == key and run["state"] == "paused"
            status = info["reconnected"] = await raw(second, "run_status", run_id=key)
            assert status["process_alive"] and status["desktop_review_watch_alive"]
            assert status["process"]["pid"] == pid and status["process"]["hwnd"] == window["Hwnd"]
            assert status["state"] == "paused" and status["desktop"] == target
            # Resume only the explicit pause this harness created, never a desktop visit.
            assert status["active"] == desktops()[0] == active and not status["desktop_visit_detected"]
            assert (await raw(second, "resume_run", run_id=key))["ready"]
            action = info["action"] = await raw(second, "act", run_id=key, action="record_action")
            assert action["ok"] and action["queue_owner_pid"] == pid and action["foreground_preserved"]
            assert action["result"]["recorded_actions"] == 1
            after = await raw(second, "capture", run_id=key, backend="windows_graphics_capture")
            for frame in (before, after):
                assert frame["pid"] == pid and frame["desktop"] == target and frame["hwnd"] == window["Hwnd"]
                data = (root / key / (frame["frame_id"] + ".png")).read_bytes()
                assert hashlib.sha256(data).hexdigest() == frame["sha256"]
            pair = info["comparison"] = await raw(second, "compare_frames", run_id=key)
            assert pair["before"] == before["frame_id"] and pair["after"] == after["frame_id"]
            assert pair["changed_percent"] > 0
            assert (await raw(second, "close_window", run_id=key))["CloseRequested"]
            for _ in range(50):
                final = info["final"] = await raw(second, "run_status", run_id=key)
                if final["test_tree_processes"] == 0:
                    break
                await asyncio.sleep(.1)
            assert not final["process_alive"] and final["test_tree_processes"] == 0
            assert not final["desktop_visit_detected"] and final["active"] == active
            assert (await raw(second, "list_active_runs"))["runs"] == []
        log = rows(root / key / "events.jsonl")
        for op in ("launch", "act", "pause_for_review", "resume", "close"):
            assert sum(e["operation"] == op for e in log) == 1, op


async def observe_live(pkg, env, target, active, proof):
    counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
    stop = threading.Event()
    sampler = threading.Thread(target=sample, args=(stop, counts), daemon=True)
    sampler.start()
    try:
        await live(pkg, env, target, active, proof)
    finally:
        stop.set()
        sampler.join()
        proof["observation"] = {k: sorted(v) if isinstance(v, set) else v for k, v in counts.items()}
    assert counts["samples"] and counts["desks"] == {active}
    assert counts["foreground_pids"] and proof["launch"]["Window"]["ProcessId"] not in counts["foreground_pids"]


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=ROOT)
    parser.add_argument("--desktop", type=UUID, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Exercise a disposable counter across client sessions")
    mode.add_argument("--previous", type=Path, help="Local trusted 0.37.0 package for mixed-version checking")
    args = parser.parse_args()
    pkg, folder = args.package.resolve(strict=True), args.evidence.resolve()
    target = str(args.desktop)
    current, ids = desktops()
    if current == target or target not in ids or not args.name or desk_name(target) != args.name:
        raise ValueError("Check the inactive test desktop and name")
    folder.mkdir(exist_ok=False, parents=True)
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(folder / "runs"))
    for name in ("WINTAB_VISUAL_PREPARED", "WINTAB_VISUAL_OWNER_TOKEN"):
        env.pop(name, None)
    proof = dict(version=load(pkg / ".codex-plugin/plugin.json")["version"],
                 target=target, active=current, passed=False, separate={})
    try:
        if args.previous:
            proof["coexist"] = {}
            await coexist(pkg, args.previous.resolve(strict=True), env, target, proof["coexist"])
        elif args.live:
            proof["live"] = {}
            await observe_live(pkg, env, target, current, proof["live"])
        else:
            await separate(pkg, env, target, proof["separate"])
        assert desktops()[0] == current
        proof["passed"] = True
    finally:
        save(folder / "receipt.json", proof)
    print(proof["version"], "run ownership checks passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run these checks without -O")
    asyncio.run(main())

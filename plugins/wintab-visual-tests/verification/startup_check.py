"""Black-box startup checks. Use an existing named inactive Win+Tab desktop only."""
import argparse
import asyncio
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import threading
import time
from uuid import UUID, uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from first_use import ROOT, desk_name, desktops, load, rows, sample, save, wpf_fixture


async def run(args):
    folder, package = args.evidence.resolve(), args.package.resolve(strict=True)
    target = str(args.desktop)
    active, ids = desktops()
    if target not in ids or target == active or not args.name or desk_name(target) != args.name:
        raise ValueError("Check the inactive desktop GUID and exact name before running.")
    folder.mkdir(parents=True, exist_ok=False)
    exe = wpf_fixture(ROOT, folder)
    config = load(package / ".mcp.json")["mcpServers"]["wintab"]
    launcher = shutil.which(config["command"])
    if not launcher:
        raise RuntimeError(f"Cannot find {config['command']} on PATH.")
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(folder / "runs"))
    env.pop("WINTAB_VISUAL_PREPARED", None)
    prepared = args.case == "prepared"
    marker = folder / "exit.txt"
    spec = dict(executable=exe, environment={"WINTAB_VISUAL_EXIT_RECEIPT": str(marker)})
    if prepared:
        assignment = dict(**spec, name="Review", ticket=str(uuid4()), expires_at=int(time.time()) + 90,
                          desktop_id=target, sha256=hashlib.sha256(Path(exe).read_bytes()).hexdigest(),
                          verified_disposable=True, verified_isolated_inputs=True, arguments=["--exit-before-window"])
        env["WINTAB_VISUAL_PREPARED"] = json.dumps(assignment)
    params = StdioServerParameters(command=launcher, args=config["args"], cwd=str(package), env=env)
    result = dict(version=load(package / ".codex-plugin/plugin.json")["version"],
                  desktop=target, active=active, name=args.name, case=args.case, checks=[], passed=False)
    counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
    owned = set()
    stop = threading.Event()
    sampler = threading.Thread(target=sample, args=(stop, counts), daemon=True)
    sampler.start()
    try:
        async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
            await client.initialize()

            async def raw(tool, **params):
                reply = await client.call_tool(tool, dict(output_format="raw", **params))
                assert not reply.isError, reply.content[0].text
                return reply.structuredContent or json.loads(reply.content[0].text)

            async def start(label):
                assert desktops()[0] == active and desk_name(target) == args.name
                run = await raw("begin_run", desktop_id=target, label=label)
                assert run["active_desktop_preserved"] and run["desktop"] == target
                return run["run_id"]

            async def launch_failure(mode, code):
                if prepared:
                    reply = await client.call_tool("launch_prepared_application", {"name": "Review"})
                    rid = (await raw("list_desktops"))["run_id"]
                else:
                    rid = await start(mode)
                    options = dict(**spec, run_id=rid, background_start_confirmed=True,
                                   require_offscreen_start=True, isolate_process_tree=True)
                    if code is None:
                        # Keep a live offscreen window unmatched until plugin cleanup.
                        options.update(wait_seconds=3, window_class="NoSuchVerifiedClass")
                    else:
                        options["arguments"] = [mode]
                    reply = await client.call_tool("launch_application", options)
                status = await raw("run_status", run_id=rid)
                report = await client.call_tool("run_status", {"run_id": rid})
                failure, summary = reply.content[0].text, report.content[0].text
                outcome = status["launch_interruption"]
                item = dict(run=rid, mode=mode, report=failure, status=summary, interruption=outcome)
                result["checks"].append(item)
                assert reply.isError and not report.isError and status["state"] == "paused"
                assert not status["process"] and status["test_tree_processes"] == 0
                assert not status["desktop_visit_detected"] and status["active"] == active
                events = rows(folder / "runs" / rid / "events.jsonl")
                launches = [e for e in events if e["operation"] == "launch"]
                assert len(launches) == 1 and not launches[0]["result"]["ok"]
                if code is None:
                    assert "Время ожидания" in failure and outcome is None and "Код выхода" not in failure
                    return
                pid, written = map(int, marker.read_text().split())
                item["observed_pid"], item["observed_exit"] = pid, written
                owned.add(pid)
                assert written == code
                if args.baseline:
                    assert not outcome and "Код выхода" not in failure
                    return
                assert outcome["kind"] == "startup_exit" and outcome["launch_pid"] == pid
                assert outcome["launch_exit_code"] == code and outcome == launches[0]["result"]["details"]
                assert outcome["elapsed_ms"] >= 0
                if code:
                    assert outcome["phase"] == "waiting_for_window" and outcome["first_window_ms"] is None
                else:
                    assert outcome["candidate_pid"] == pid
                    assert 0 <= outcome["first_window_ms"] <= outcome["elapsed_ms"]
                for message in (failure, summary):
                    assert f"PID {pid}" in message and f"Код выхода — {code}." in message
                    assert str(marker) not in message and str(exe) not in message
                assert "Процессов теста — 0" in summary and "Окон этого дерева процессов больше нет" in summary
                assert ("не обнаружил видимого окна" if code else "окно процесса теста обнаружено") in summary
                assert rid in failure and "Не повторяйте" in failure

            if prepared:
                await launch_failure("--exit-before-window", 37)
            else:
                await launch_failure("--exit-before-window", 37)
                await launch_failure("--exit-before-display", 0)
                if not args.baseline:
                    await launch_failure("live-timeout", None)
                    rid = await start("launcher exits, child remains")
                    store = folder / "child.txt"
                    launch = await raw("launch_application", run_id=rid, executable=exe,
                                       background_start_confirmed=True, arguments=["--launch-child"],
                                       environment={"WINTAB_VISUAL_COUNTER_STORE": str(store)},
                                       require_offscreen_start=True, isolate_process_tree=True,
                                       verified_uia_buttons=["Increment"])
                    w = launch["Window"]
                    owned.update([launch["LaunchProcessId"], w["ProcessId"]])
                    assert w["ProcessId"] != launch["LaunchProcessId"] and w["Desktop"] == target
                    assert launch["ForegroundPreserved"] and launch["ShellCloakAtPlacement"] & 2
                    assert launch["OffscreenStartVerified"] and 0 <= launch["FirstWindowMs"] <= launch["PlacementMs"]
                    status = await raw("run_status", run_id=rid)
                    assert status["process_alive"] and status["launch_interruption"] is None
                    assert status["desktop"] == target and status["process"]["pid"] == w["ProcessId"]
                    for stage in ("before", "after"):
                        if stage == "after":
                            action = await raw("invoke_uia_button", run_id=rid, automation_id="Increment")
                            assert action["Invoked"] and not action["AutoSetFocus"]
                        shot = await client.call_tool("capture", {"run_id": rid, "backend": "windows_graphics_capture"})
                        assert not shot.isError, shot.content[0].text
                        image, = [piece for piece in shot.content if piece.type == "image"]
                        (folder / (stage + ".png")).write_bytes(base64.b64decode(image.data))
                        if stage == "before":
                            assert (await client.call_tool("compare_frames", {"run_id": rid})).isError
                    assert store.read_text().strip() == "1"
                    shots = [e["result"] for e in rows(folder / "runs" / rid / "events.jsonl")
                             if e["operation"] == "capture"]
                    assert [s["label"] for s in shots] == ["Кадр 1", "Кадр 2"]
                    assert all(s["pid"] == w["ProcessId"] and s["hwnd"] == w["Hwnd"] and
                               s["desktop"] == target for s in shots)
                    assert (folder / "before.png").read_bytes() != (folder / "after.png").read_bytes()
                    ids = [f["frame_id"] for f in shots]
                    pair = await raw("compare_frames", run_id=rid)
                    assert pair["changed_percent"] > 0 and [pair["before"], pair["after"]] == ids
                    for invalid in (dict(before=1), dict(before=1, after=3)):
                        assert (await client.call_tool("compare_frames", dict(run_id=rid, **invalid))).isError
                    third = await raw("capture", run_id=rid, label="explicit", backend="windows_graphics_capture")
                    assert third["frame_number"] == 3 and third["label"] == "explicit"
                    assert (await client.call_tool("compare_frames", {"run_id": rid})).isError
                    for before, after in ((1, "2"), tuple(ids)):
                        chosen = await raw("compare_frames", run_id=rid, before=before, after=after)
                        assert [chosen["before"], chosen["after"]] == ids
                        assert chosen["changed_percent"] == pair["changed_percent"]
                    result["pair"] = pair
                    await raw("close_window", run_id=rid)
                    for _ in range(40):
                        status = await raw("run_status", run_id=rid)
                        if not status["test_tree_processes"]:
                            break
                        await asyncio.sleep(.1)
                    assert not status["process_alive"] and not status["test_tree_processes"]
                    assert status["active"] == active and not status["desktop_visit_detected"]
                    result["child"] = dict(launch=launch, run=rid, status=status, action=action)
        assert counts["samples"] and counts["desks"] == {active} and desktops()[0] == active
        assert not owned.intersection(counts["foreground_pids"])
        result["passed"] = True
    finally:
        stop.set()
        sampler.join()
        result["observation"] = {k: sorted(v) if isinstance(v, set) else v for k, v in counts.items()}
        save(folder / "receipt.json", result)
    print(result["version"], result["case"], "startup checks passed", counts["samples"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=ROOT)
    parser.add_argument("--desktop", type=UUID, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--case", choices=["default", "prepared"], default="default")
    parser.add_argument("--baseline", action="store_true", help="Compare the previous 0.36.0 package")
    asyncio.run(run(parser.parse_args()))

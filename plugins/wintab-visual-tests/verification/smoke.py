"""Verify the installed plugin over stdio on an interactive Win+Tab desktop."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--plugin", type=Path, default=ROOT)
    parser.add_argument("--capture-backend", choices=("auto", "print_window", "windows_graphics_capture"),
                        help="Exercise a specific MCP capture backend.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--keep-window", action="store_true", help="Keep the MCP owner running for manual review.")
    modes.add_argument("--child-process", action="store_true", help="Test a window created after its launcher exits.")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--resume-run", help="Reuse a previous ready or paused run after investigating a failed step.")
    target.add_argument("--desktop-id", help="Reuse a designated inactive Win+Tab desktop instead of creating one.")
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    evidence.mkdir(parents=True, exist_ok=True)
    fixture = evidence / "WinTabCounter.exe"
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    wpf = compiler.parent / "WPF"
    references = [f"/r:{wpf / (name + '.dll')}" for name in
                  ("WindowsBase", "PresentationCore", "PresentationFramework", "UIAutomationTypes")]
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(evidence / "runs"))
    params = StdioServerParameters(command=sys.executable, args=["-B", str(args.plugin.resolve() / "server.py")],
                                   cwd=str(args.plugin.resolve()), env=env)
    from sys import stderr
    async with stdio_client(params, errlog=stderr) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {item.name for item in (await session.list_tools()).tools}
            assert {"begin_run", "launch_application", "launch_test_counter", "inspect_controls", "capture",
                    "compare_frames", "act", "pause_for_review", "resume_run", "close_window", "adapter_actions"
                    }.issubset(tools)

            reports = []

            async def tool(name, *, image=False, error=None, visible=False, **fields):
                if not visible and error is None:
                    fields["output_format"] = "raw"
                result = await session.call_tool(name, fields)
                message, = [item.text for item in result.content if item.type == "text"]
                if visible or error is not None:
                    assert message and not message.startswith(("{", "[")), message
                    assert "Не удалось оформить" not in message and result.structuredContent is None, message
                    reports.append({"tool": name, "text": message, "error": result.isError})
                if error is not None:
                    assert result.isError and error.casefold() in message.casefold(), result
                    return None
                assert not result.isError, result
                if image:
                    assert any(item.type == "image" and item.mimeType == "image/png" for item in result.content)
                if visible:
                    return message
                assert json.loads(message) == result.structuredContent
                return result.structuredContent

            initial = await tool("list_desktops")
            if args.resume_run:
                status = await tool("run_status", run_id=args.resume_run)
                run = dict(run_id=args.resume_run, desktop=status["desktop"], position=status["position"],
                           artifacts=status["artifacts"])
                await tool("resume_run", run_id=args.resume_run)
                status = await tool("run_status", run_id=args.resume_run)
            else:
                run = await tool("begin_run", label="Win+Tab counter acceptance", desktop_id=args.desktop_id)
                status = {"process": None}
            (evidence / "current-run.json").write_text(json.dumps(run, indent=2), encoding="utf-8")
            run_id = run["run_id"]
            assert run["desktop"] != initial["active"]
            if args.child_process and status["process"] is not None:
                raise ValueError("--child-process requires a run without a live test process.")
            if status["process"] is None and not args.child_process:
                launch = await tool("launch_test_counter", run_id=run_id)
                assert launch["OffscreenStartVerified"] and launch["ShellCloakAtPlacement"] & 2, launch
                assert launch["Window"]["Desktop"] == run["desktop"] and launch["ForegroundPreserved"]
            elif status["process"] is None:
                subprocess.run(
                    [str(compiler), "/nologo", "/utf8output", "/target:winexe", "/r:System.Xaml.dll",
                     "/r:System.Web.Extensions.dll", *references, f"/out:{fixture}",
                     str(args.plugin.resolve() / "verification/Counter.cs")],
                    check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
                )
                shutil.copyfile(args.plugin.resolve() / "verification/Counter.config", fixture.with_suffix(".exe.config"))
                launch = await tool("launch_application", run_id=run_id, executable=str(fixture),
                                    background_start_confirmed=True, working_directory=str(evidence),
                                    enable_action_adapter=True, isolate_process_tree=True,
                                    require_offscreen_start=True, arguments=["--launch-child"])
                assert launch["Window"]["Desktop"] == run["desktop"] and launch["ForegroundPreserved"]
                assert launch["LaunchProcessId"] != launch["Window"]["ProcessId"], launch
            else:
                launch = {"Window": (await tool("windows", run_id=run_id))["Windows"][0]}
            controls = (await tool("inspect_controls", run_id=run_id))["Elements"]
            (evidence / "controls.json").write_text(json.dumps(controls, indent=2), encoding="utf-8")
            button, = [item for item in controls if item["Name"] == "Record action" and "InvokePatternIdentifiers.Pattern" in item["Patterns"]]
            assert button["Id"], controls
            start_label, = [item["Name"] for item in controls if item["Name"].startswith("Recorded actions:")]
            initial_value = int(start_label.rsplit(" ", 1)[-1])
            capture_options = {"backend": args.capture_backend} if args.capture_backend else {}
            before = await tool("capture", image=True, run_id=run_id, label="Before button", **capture_options)
            await tool("pause_for_review", run_id=run_id)
            review = await tool("run_status", run_id=run_id)
            assert review["state"] == "paused" and review["desktop_review_watch_alive"], review
            assert review["review_window"]["hwnd"] == launch["Window"]["Hwnd"], review
            assert review["review_window"]["intersects_monitor"] and not review["review_window"]["minimized"]
            assert "на паузе" in await tool("run_status", visible=True, run_id=run_id)
            await tool("launch_test_counter", run_id=run_id, error="готовый тест")
            await tool("act", error="на паузе", run_id=run_id, action="record_action")
            await tool("resume_run", run_id=run_id)
            actions = await tool("adapter_actions", run_id=run_id)
            assert "record_action" in actions["actions"]
            await tool("act", error="не поддерживает", run_id=run_id, action="unknown")
            action = await tool("act", run_id=run_id, action="record_action")
            assert action["ok"] and action["foreground_preserved"]
            if not args.child_process and not args.resume_run:
                assert actions["private_action_queue"] and actions["pending_action_revocation"]
                assert action["queue_owner_pid"] == launch["Window"]["ProcessId"]
            assert action["result"]["recorded_actions"] == initial_value + 1
            after_controls = (await tool("inspect_controls", run_id=run_id))["Elements"]
            assert any(row["Name"] == f"Recorded actions: {initial_value + 1}" for row in after_controls), after_controls
            after = await tool("capture", image=True, run_id=run_id, label="After button", **capture_options)
            if args.capture_backend == "windows_graphics_capture":
                assert before["Method"] == after["Method"] == "WindowsGraphicsCapture"
            difference = await tool("compare_frames", image=True, run_id=run_id, before=before["frame_id"],
                                    after=after["frame_id"], tolerance=3, min_changed_percent=0.1)
            assert difference["passed"], difference
            unchanged = await tool("compare_frames", image=True, run_id=run_id, before=before["frame_id"],
                                   after=before["frame_id"], max_changed_percent=0)
            assert unchanged["passed"] and unchanged["changed_percent"] == 0
            preview = await tool("capture", image=True, visible=True, run_id=run_id,
                                 label="Контрольный кадр", **capture_options)
            assert "Контрольный кадр" in preview and "Прочитать подробнее" in preview
            failed = await tool("compare_frames", image=True, visible=True, run_id=run_id,
                                before=before["frame_id"], after=after["frame_id"], max_changed_percent=0)
            assert "Проверка не пройдена" in failed
            final = await tool("list_desktops")
            assert final["active"] == initial["active"]
            if args.keep_window:
                await tool("pause_for_review", run_id=run_id)
                review = await tool("run_status", run_id=run_id)
                assert review["state"] == "paused" and review["process_alive"]
                assert review["review_window"]["hwnd"] == launch["Window"]["Hwnd"]
            else:
                if args.child_process:
                    await tool("stop_test_tree", run_id=run_id, saved_or_disposable=True)
                else:
                    await tool("close_window", run_id=run_id)
                for _ in range(30):
                    status = await tool("run_status", run_id=run_id)
                    if not status["process_alive"] and not status["test_tree_processes"]:
                        break
                    await asyncio.sleep(.2)
                else:
                    raise TimeoutError("The test window or its process tree did not close.")
            receipt = {"run": run, "window": launch["Window"], "active_desktop_preserved": True,
                       "pause_guard": "passed", "control_change": initial_value + 1, "before": before,
                       "after": after, "difference": difference, "unchanged_control": unchanged["changed_percent"],
                       "kept_for_review": args.keep_window, "launcher_pid": launch.get("LaunchProcessId"),
                       "child_process": args.child_process, "shell_cloak": launch.get("ShellCloakAtPlacement"),
                       "offscreen_start_verified": launch.get("OffscreenStartVerified"),
                       "queue_owner_pid": action.get("queue_owner_pid"),
                       "review_window": review["review_window"], "desktop_review_watch_alive": review["desktop_review_watch_alive"]}
            (evidence / "reports.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
            (evidence / "receipt.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            print(json.dumps(receipt, indent=2), flush=True)
            if args.keep_window:
                # Exiting stdio would tear down the Job Object before the user could visit.
                print(f'Win+Tab #{review["position"]} {review["desktop_name"] or ""} | '
                      f'{review["review_window"]["title"]}. Close the counter to finish.', file=stderr, flush=True)
                while review["process_alive"]:
                    await asyncio.sleep(1)
                    review = await tool("run_status", run_id=run_id)


if __name__ == "__main__":
    asyncio.run(main())

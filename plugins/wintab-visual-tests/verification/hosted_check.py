"""Exercise the hosted launch boundary without starting a GUI or touching a working profile."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop_backend import DesktopError, native
from hosted_actions import HostedActions
from prepared_launch import Assignment, PreparedLaunch
from service_binding import _kernel, service_identity


def refuse(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except (ValueError, DesktopError):
        return
    raise AssertionError("Expected refusal")


def check():
    exe = Path(sys.executable).resolve()
    with exe.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    spec = Assignment.model_validate_json(json.dumps(dict(
        name="Probe", ticket=str(uuid4()), desktop_id=str(uuid4()), expires_at=int(time.time())+60,
        executable=str(exe), working_directory=str(exe.parent), sha256=digest, verified_disposable=True,
        verified_isolated_inputs=True)))
    assignment = PreparedLaunch(spec)
    api = _kernel()
    h = api.OpenProcess(0x101000, False, os.getpid())
    try:
        owner = service_identity(h)
    finally:
        api.CloseHandle(h)
    callbacks = dict(steps={"inspect_result": bool}, ready=bool, can_close=bool)
    refuse(HostedActions, assignment, existing=[owner], **callbacks)
    refuse(HostedActions, assignment, existing=[owner, owner], preflight=lambda: True, **callbacks)
    refuse(HostedActions, assignment, steps={"": bool}, ready=bool, can_close=bool)
    stale = owner.model_copy(update={"created": owner.created + 1})
    for peer, passed in [(stale, True), (owner, False)]:
        host = HostedActions(assignment, existing=[peer], preflight=lambda: passed, **callbacks)
        refuse(host.before_launch)
        assert host.phase == "stopped" and not host.status()["actions"]
    host = HostedActions(assignment, existing=[owner], preflight=lambda: True, **callbacks)
    assignment.hosted = host
    pins = host.before_launch()
    try:
        assert pins == {"existingPids": [os.getpid()], "existingTimes": [owner.created]}
        assert assignment.allowed("launch_prepared_application", {"name":"Probe"})
        assert not assignment.allowed("launch_prepared_application", {"name":"Probe", "arguments":[]})
        assignment.run_id = uuid4().hex
        for tool in ("launch_application", "attach_test_window", "stop_test_tree", "invoke_uia_button"):
            assert not assignment.visible(tool)
        for key in ("hwnd", "parameters", "wait_seconds"):
            assert not assignment.allowed("act", dict(run_id=assignment.run_id, action="inspect_result", **{key:1}))
        assert not assignment.allowed("capture", dict(run_id=assignment.run_id, backend="print_window"))
        assert not assignment.allowed("act", dict(run_id=uuid4().hex, action="inspect_result"))
        for ids, times in [([], []), ([owner.pid], []), ([owner.pid]*2, [owner.created]*2),
                           ([owner.pid], [stale.created])]:
            refuse(native.call, "inspectExecutableLaunch", executable=str(exe), rejectMatches=True,
                   existingPids=ids, existingTimes=times)
    finally:
        host.stack.close()
    print("Hosted process identity, preflight, tool scope and native refusals OK")


async def check_refusal():
    import tempfile
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, WINTAB_VISUAL_ROOT=folder)
        params = StdioServerParameters(command=sys.executable, args=["-B", str(Path(__file__).resolve()), "--refuse"],
                                       cwd=folder, env=env)
        async with stdio_client(params) as (r, w), ClientSession(r, w) as c:
            await c.initialize()
            response = await c.call_tool("launch_prepared_application", {"name": "Probe"})
            assert response.isError and "Состав работающих" in response.content[0].text
            runs = [p for p in Path(folder).glob("*/run.json")]
            assert len(runs) == 1
            query = {"run_id": runs[0].parent.name}
            state = await c.call_tool("run_status", query)
            assert not state.isError and "запуск заблокирован" in state.content[0].text
            assert "готов" not in state.content[0].text and "Состав работающих" in state.content[0].text
            raw = (await c.call_tool("run_status", dict(query, output_format="raw"))).structuredContent
            assert raw["state"] == "launch_blocked" and not raw["process"] and not raw["hosted"]["actions"]
            assert (await c.call_tool("act", dict(query, action="inspect_result"))).isError
    print("Blocked startup reported correctly by a real stdio client")


def refusal_server():
    from hosted_actions import PreflightRefused
    desks = native.call("desktops")
    dest = next(d for d in desks["Desktops"] if d != desks["Active"])
    exe = Path(sys.executable).resolve()
    with exe.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    os.environ["WINTAB_VISUAL_PREPARED"] = json.dumps(dict(
        name="Probe", ticket=str(uuid4()), desktop_id=dest, expires_at=int(time.time())+60,
        executable=str(exe), working_directory=os.environ["WINTAB_VISUAL_ROOT"], sha256=digest,
        arguments=["-I", "-B", "-c", "raise SystemExit(1)"],
        verified_disposable=True, verified_isolated_inputs=True))
    import server

    def refuse_start():
        raise PreflightRefused("peer_changed")

    server.serve_hosted(steps={"inspect_result": bool}, ready=bool, can_close=bool, preflight=refuse_start)


if __name__ == "__main__":
    if "--refuse" in sys.argv:
        refusal_server()
    else:
        import asyncio
        check()
        if len(native.call("desktops")["Desktops"]) > 1:
            asyncio.run(check_refusal())

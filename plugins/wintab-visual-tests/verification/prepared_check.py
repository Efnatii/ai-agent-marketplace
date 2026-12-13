"""Fail-closed tests of the real stdio endpoint. These cases must not start any GUI."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
NAME = "Review"
CANARY = uuid4().hex


@asynccontextmanager
async def connect(folder, assignment):
    env = dict(os.environ, WINTAB_VISUAL_ROOT=folder, WINTAB_VISUAL_PREPARED=json.dumps(assignment))
    params = StdioServerParameters(command=sys.executable, args=["-B", "./server.py"], cwd=str(ROOT), env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            yield session


async def refused(client, name, args):
    response = await client.call_tool(name, args)
    assert response.isError, name
    text = response.content[0].text
    assert CANARY not in text and "{" not in text, text
    return text


async def check(folder):
    exe = Path(sys.executable).resolve()
    with exe.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    new = lambda: dict(name=NAME, ticket=str(uuid4()), desktop_id=str(uuid4()),
        verified_disposable=True, verified_isolated_inputs=True,
        expires_at=int(time.time())+600, executable=str(exe), sha256=digest,
        arguments=["-I", "-B", "-c", "raise SystemExit(0)"], environment={"TEST_ONLY":CANARY})
    open_tool = "launch_prepared_application"
    bad = {**new(), "sha256":"0"*64}
    async with connect(folder, bad) as c:
        tools = (await c.list_tools()).tools
        names = {t.name for t in tools}
        assert open_tool in names and {"capture", "run_status", "read_report"} <= names
        assert not names & {"begin_run","launch_application","launch_test_counter","attach_test_window",
                            "inspect_executable_launch","launch_edge_page","list_active_runs","adapter_actions",
                            "act","list_native_edits","replace_native_edit_text","stop_test_tree",
                            "invoke_uia_button","select_native_combo_item"}
        assert all(CANARY not in str(t) for t in tools)
        assert "назначено" in await refused(c, open_tool, dict(name="Other"))
        for tool, args in [
                (open_tool, dict(name=NAME, arguments=[])), ("begin_run",dict(label="not assigned")),
                ("launch_application",dict(executable=str(exe), run_id=str(uuid4()), background_start_confirmed=True)),
                ("run_status",dict(run_id=str(uuid4()))), ("windows",{}),
                ("close_window",dict(run_id=str(uuid4())))]:
            assert "только назначенное" in await refused(c, tool, args)
        reply = await c.call_tool("list_desktops", {"output_format":"raw"})
        assert not reply.isError and CANARY not in str(reply)
        active = reply.structuredContent["active"]
        inactive = next((desk["id"] for desk in reply.structuredContent["desktops"] if desk["id"] != active), None)
        assert reply.structuredContent["assigned_application"] == NAME
        assert "изменился" in await refused(c, open_tool, dict(name=NAME))
    async with connect(folder,bad) as c:
        assert "уже запрошен" in await refused(c,open_tool,dict(name=NAME))
    for settings, reason in [
            (dict(expires_at=1), "истекло"),
            (dict(desktop_id=active), "неактивный"),
            ({}, "стол")]:
        async with connect(folder, {**new(), **settings}) as c:
            text = await refused(c,open_tool,dict(name=NAME))
            assert reason in text.lower(), text
    assert not list(Path(folder).glob("*/run.json"))
    print("Prepared MCP: scope, launch overrides, name, hash, expiry, replay, active/missing desktop OK")
    if inactive is None:
        print("Skipped live EXE conflict check: no inactive desktop")
        return
    # This interpreter is already running. A separate ticket must be rejected before process creation.
    async with connect(folder, {**new(), "desktop_id":inactive}) as c:
        reason = await refused(c, open_tool, dict(name=NAME))
        assert "уже запущена" in reason and "не повторяйте" in reason, reason
        assert "PID" not in reason and str(exe) not in reason and exe.name not in reason, reason
        rid = (await c.call_tool("list_desktops", {"output_format":"raw"})).structuredContent["run_id"]
        assert rid in reason
        status = await c.call_tool("run_status", dict(run_id=rid, output_format="raw"))
        data = status.structuredContent
        assert data["launch_interruption"] == {"kind":"startup_conflict", "reason":"image_match"}
        assert not data["process"] and not data["test_tree_processes"] and not data["review_window"]
        text = (await c.call_tool("run_status", dict(run_id=rid))).content[0].text
        assert "уже запущена" in text and "не создан" in text and "· готов" not in text, text
        assert CANARY not in text and "PID" not in text and str(exe) not in text
        assert "уже запрошен" in await refused(c, open_tool, dict(name=NAME))
    print("Existing EXE blocked before creation, status confirmed, no path or PID in the report")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="wintab-scope-") as directory:
        asyncio.run(check(directory))

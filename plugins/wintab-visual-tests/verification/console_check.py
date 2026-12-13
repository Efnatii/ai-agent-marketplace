"""Verify console exercise boundaries without creating a desktop or starting a GUI."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check_page(folder):
    from console_test import Terminal
    # Feed the production matcher an intermediate scroll, a torn last row and a complete page.
    case = Terminal.__new__(Terminal)
    case.mode = "more"
    case.lines = [f"Line {i:03d}   {uuid4().hex[:8]}" for i in range(80)]
    case.original = ("\r\n".join(case.lines) + "\r\n").encode("ascii")
    case.file = Path(folder) / "page.txt"
    case.file.write_bytes(case.original)
    page = dict(rows=30, top=case.lines[29], last=case.lines[57])
    assert not case.matches(dict(page, top=case.lines[7]), "next")
    assert not case.matches(dict(page, last=case.lines[56]), "next")
    assert case.matches(page, "next") and case.matches(page, "check_close")
    assert not case.matches(page, "start")
    case.file.write_bytes(case.original[:-1])
    assert not case.matches(page, "check_close")


async def check(folder):
    env = {k: v for k, v in os.environ.items() if not k.startswith("WINTAB_VISUAL_")}
    env["WINTAB_VISUAL_ROOT"] = folder
    params = StdioServerParameters(command=sys.executable, args=["-B", "./server.py"], cwd=str(ROOT), env=env)
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as c:
        await c.initialize()
        name = "launch_console_test"
        replies = await c.call_tool("list_desktops", {"output_format": "raw"})
        assert not replies.isError
        desks = replies.structuredContent or json.loads(replies.content[0].text)
        active = desks["active"]
        code = next(d["code"] for d in desks["desktops"] if d["id"] == active)
        missing = str(uuid4())
        assert all(missing != d["id"] for d in desks["desktops"])
        for args in [
            dict(program="More", desktop_id=active),
            dict(program="Microsoft Edit", desktop_id=code),
            dict(program="More", desktop_id=missing),
            dict(program="cmd.exe", desktop_id=missing),
            dict(program="More", desktop_id=missing, arguments=["other.txt"]),
            dict(program="Microsoft Edit", desktop_id=missing, pid=os.getpid()),
        ]:
            reply = await c.call_tool(name, args)
            assert reply.isError and "{" not in reply.content[0].text, args
        assert not (Path(folder) / "terminals").exists()
    check_page(folder)
    print("Console MCP refusals, partial scroll, second page and changed document OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(check(folder))

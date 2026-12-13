"""Black-box check for a marketplace replacing the files of a connected MCP. No desktop changes."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SOURCE = Path(__file__).resolve().parents[1]


def stage(source, parent):
    package = parent / "package"
    package.mkdir()
    for entry in source.iterdir():
        if entry.is_file() and entry.suffix in (".py", ".mjs", ".json", ".cmd", ".ps1"):
            shutil.copyfile(entry, package / entry.name)
    for subdir in ("native", "verification", ".codex-plugin"):
        shutil.copytree(source / subdir, package / subdir, ignore=shutil.ignore_patterns("__pycache__"))
    return package


def retire(parent):
    """Simulate eviction by moving only the disposable copies, keeping the server CWD intact."""
    package = parent / "package"
    retired = parent / "retired"
    retired.mkdir()
    assert package.resolve().parent == parent.resolve() == retired.resolve().parent
    for entry in package.iterdir():
        entry.rename(retired / entry.name)
    assert not list(package.iterdir())


@asynccontextmanager
async def connect(parent):
    env = {k: v for k, v in os.environ.items() if not k.startswith("WINTAB_VISUAL_")}
    env.update(WINTAB_VISUAL_ROOT=str(parent / "runs"), TEMP=str(parent / "temp"), TMP=str(parent / "temp"))
    params = StdioServerParameters(command=sys.executable, args=["-B", "./server.py"],
                                   cwd=str(parent / "package"), env=env)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as c:
        await c.initialize()
        yield c


async def check(source):
    with tempfile.TemporaryDirectory(prefix="wt-check-") as work:
        parent = Path(work)
        temp = parent / "temp"
        temp.mkdir()
        package = stage(source, parent)
        expected = json.loads((package / ".codex-plugin/plugin.json").read_bytes())["version"]
        async with connect(parent) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            assert {"launch_console_test", "list_desktops", "capture"} <= names
            retire(parent)
            response = await c.call_tool("list_desktops", {"output_format": "raw"})
            if response.isError:
                print(response.content[0].text, flush=True)
                raise AssertionError("The live server lost its worker after the cache update")
            assert response.structuredContent["server_version"] == expected
            report = await c.call_tool("list_desktops", {})
            assert f"Подключён WinTab {expected}" in report.content[0].text
            active = response.structuredContent["active"]
            assert active in [desk["id"] for desk in response.structuredContent["desktops"]]
            # Exercise the late import. The inactive, absent desktop cannot start a real app.
            reply = await c.call_tool("launch_console_test", {"program": "More", "desktop_id": str(uuid4())})
            assert reply.isError and "неактивный стол" in reply.content[0].text, reply.content[0].text
            assert not (parent / "runs" / "terminals").exists()
            assert not list(package.iterdir())
            sessions = list(temp.glob("wintab-session-*"))
            assert len(sessions) == 1
            files = [f for f in sessions[0].rglob("*") if f.is_file()]
            for f in files:
                assert f.read_bytes() == (parent / "retired" / f.relative_to(sessions[0])).read_bytes()
            print("Live MCP OK after eviction:", len(files), "files,", sum(f.stat().st_size for f in files), "bytes")
        assert not list(temp.glob("wintab-session-*")), "session files were not released"
        print("Released after normal server exit")


if __name__ == "__main__":
    asyncio.run(check(SOURCE))

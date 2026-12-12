"""Verify the public MCP response contract without creating a desktop or starting the inspected EXE."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def check(client, exe):
    await client.initialize()
    tools = (await client.list_tools()).tools
    for tool in tools:
        props = tool.inputSchema["properties"]
        assert tool.title and "title" in props and tool.outputSchema is None
        assert props["output_format"]["default"] == "report"
        if tool.name in {"launch_application", "launch_edge_page", "launch_test_counter"}:
            ranges = props["cpu_limit_percent"]["anyOf"]
            assert any(r.get("type") == "integer" and r["minimum"] == 1 and r["maximum"] == 100 for r in ranges)
    for bad in (0, -1, 101, 2.5, True, "10"):
        error = await client.call_tool("launch_test_counter", dict(run_id="invalid", cpu_limit_percent=bad))
        assert error.isError and "cpu_limit_percent" in error.content[0].text, error
    no_job = await client.call_tool("launch_application", dict(run_id="invalid", executable=str(exe),
                                    background_start_confirmed=True, cpu_limit_percent=10))
    assert no_job.isError and "isolate_process_tree" in no_job.content[0].text
    inspect = "inspect_executable_launch"
    report = await client.call_tool(inspect, dict(executable=str(exe), title="Проверяю экземпляры приложения"))
    assert not report.isError and len(report.content) == 1, report
    text = report.content[0].text
    assert text.startswith(exe.name + "\n• "), text
    assert "MatchingProcessIds" not in text and "structuredContent" not in text
    assert report.structuredContent is None
    raw = await client.call_tool(inspect, dict(executable=str(exe), output_format="raw"))
    assert not raw.isError and json.loads(raw.content[0].text) == raw.structuredContent
    assert Path(raw.structuredContent["Executable"]).samefile(exe)
    assert "MatchingProcessIds" in raw.structuredContent
    for invalid in (dict(executable="missing"), {}, dict(executable=str(exe), output_format="invalid"),
                    dict(executable=str(exe), title="line\nbreak")):
        error = await client.call_tool(inspect, invalid)
        assert error.isError and "· ошибка" in error.content[0].text, error
        assert "input_value" not in error.content[0].text and "{" not in error.content[0].text
    desktops = await client.call_tool("list_desktops", {})
    raw_desks = (await client.call_tool("list_desktops", {"output_format": "raw"})).structuredContent
    active, = [d for d in raw_desks["desktops"] if d["id"] == raw_desks["active"]]
    codes = {d["code"] for d in raw_desks["desktops"]}
    assert len(codes) == len(raw_desks["desktops"])
    unused = next(f"{i:08x}" for i in range(len(codes) + 1) if f"{i:08x}" not in codes)
    for selected in (active["code"], active["id"], unused, "bad-code"):
        denied = await client.call_tool("begin_run", dict(label="Invalid target", desktop_id=selected))
        assert denied.isError, denied
    assert (await client.call_tool("list_desktops", {"output_format": "raw"})).structuredContent == raw_desks
    key = re.search(r"read_report · ([0-9a-f]+) · стр. 1", desktops.content[0].text).group(1)
    first = await client.call_tool("read_report", dict(report_id=key))
    assert first.structuredContent is None and not first.isError
    details = await client.call_tool("read_report", dict(report_id=key, output_format="raw"))
    assert details.structuredContent["page"] == 1
    last = details.structuredContent["pages"]
    pages = [first.content[0].text]
    for page in range(2, last + 1):
        pages.append((await client.call_tool("read_report", dict(report_id=key, page=page))).content[0].text)
    assert desktops.structuredContent is None and "Стол № 1 — " in "\n".join(pages)
    for args in (dict(report_id=key, page=last + 1), dict(report_id="unknown")):
        assert (await client.call_tool("read_report", args)).isError
    assert (await client.call_tool("read_report", dict(report_id=key))).content == first.content
    print(f"{len(tools)} tools · report, raw, errors and read_report OK")
    print(text)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, default=Path(sys.executable))
    args = parser.parse_args()
    params = StdioServerParameters(command=sys.executable, args=["-B", str(ROOT / "server.py")],
                                   cwd=str(ROOT), env=dict(os.environ))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await check(client, args.executable.resolve(strict=True))


if __name__ == "__main__":
    asyncio.run(main())

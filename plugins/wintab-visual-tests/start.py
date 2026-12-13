"""Start the Windows MCP using only the embedded interpreter and verified binary distributions."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import msvcrt
import os
from pathlib import Path
import runpy
import site
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import urlopen


HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / "windows.lock.json").read_bytes())
FINGERPRINT = hashlib.sha256(json.dumps(LOCK, sort_keys=True).encode()).hexdigest()
BASE = Path(os.environ["LOCALAPPDATA"]) / "WinTabVisualTests" / "runtime"
PACKAGES = BASE / ("packages-" + FINGERPRINT[:16])


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch(item, folder):
    url = urlsplit(item["url"])
    name = url.path.split("/")[-1]
    if (url.scheme != "https" or url.netloc != "files.pythonhosted.org" or
            not name.endswith(".whl") or Path(name).name != name):
        raise ValueError("Invalid wheel URL in windows.lock.json")
    target = folder / name
    with urlopen(item["url"], timeout=45) as source, target.open("xb") as out:
        while chunk := source.read(256 * 1024):
            out.write(chunk)
    if digest(target) != item["sha256"]:
        raise RuntimeError(f"SHA-256 mismatch: {name}")
    return target


@contextmanager
def installation_lock():
    # Process locks are released by Windows even if a connecting client exits early.
    with (BASE / "packages.lock").open("a+b") as guard:
        deadline = time.monotonic() + 200
        while True:
            try:
                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise RuntimeError("Another WinTab setup is still running")
                time.sleep(.25)
        yield


def prepare(announce):
    with installation_lock():
        if PACKAGES.exists():
            return
        if announce:
            print("WinTab: downloading verified Windows packages from files.pythonhosted.org.", flush=True)
        with tempfile.TemporaryDirectory(dir=BASE, prefix="install-") as work:
            folder = Path(work)
            entries = [LOCK["installer"], *LOCK["packages"]]
            with ThreadPoolExecutor(max_workers=5) as pool:
                bootstrap, *wheels = pool.map(lambda item: fetch(item, folder), entries)
            sys.path.insert(0, str(bootstrap))
            try:
                from installer import install
                from installer.destinations import SchemeDictionaryDestination
                from installer.sources import WheelFile
                stage = folder / "packages"
                stage.mkdir()
                paths = dict(purelib=stage, platlib=stage, scripts=stage / "Scripts",
                             headers=stage / "Include", data=stage)
                destination = SchemeDictionaryDestination(
                    {k: str(v) for k, v in paths.items()}, interpreter=sys.executable, script_kind="win-amd64")
                for wheel in wheels:
                    with WheelFile.open(wheel) as source:
                        install(source, destination, {})
                (stage / "ready").write_text(FINGERPRINT, encoding="ascii")
                stage.rename(PACKAGES)
            finally:
                sys.path.remove(str(bootstrap))


def dependencies(mode):
    if sys.version_info[:3] != (3, 14, 11) or not sys.flags.isolated:
        raise RuntimeError("Start WinTab through wintab.cmd")
    if not PACKAGES.exists():
        if mode == "offline":
            raise RuntimeError("Dependencies are missing. Run wintab.cmd check with internet access.")
        prepare(mode == "check")
    ready = PACKAGES / "ready"
    if not ready.is_file() or ready.read_text(encoding="ascii") != FINGERPRINT:
        raise RuntimeError(f"Incomplete installation at {PACKAGES}")
    site.addsitedir(str(PACKAGES))
    sys.path.insert(0, str(HERE))
    import win32api, win32pipe, psutil
    from PIL import Image
    from mcp.server.fastmcp import FastMCP


async def check():
    from importlib.metadata import version
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from session_files import version as package_version
    for package in LOCK["packages"]:
        if version(package["name"]) != package["version"]:
            raise RuntimeError(f"Unexpected {package['name']} version in {PACKAGES}")
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    if not compiler.is_file():
        raise RuntimeError("The .NET Framework 4.8 compiler is missing")
    entry = json.loads((HERE / ".mcp.json").read_bytes())["mcpServers"]["wintab"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("WINTAB_VISUAL_")}
    server = StdioServerParameters(command=str(Path(os.environ["SystemRoot"]) / "System32" / entry["command"]),
                                   args=entry["args"], env=env, cwd=str(HERE))
    async with stdio_client(server) as (r, w), ClientSession(r, w) as client:
        await client.initialize()
        tools = {t.name for t in (await client.list_tools()).tools}
        needed = {"list_desktops", "begin_run", "launch_test_counter", "capture", "compare_frames", "act",
                  "run_status", "pause_for_review", "resume_run", "close_window"}
        if not needed <= tools:
            raise RuntimeError("Missing MCP tools: " + ", ".join(sorted(needed - tools)))
        reply = await client.call_tool("list_desktops", {"output_format": "raw"})
        if reply.isError:
            raise RuntimeError(reply.content[0].text)
        desks = reply.structuredContent
        if not desks or desks["server_version"] != package_version(HERE):
            raise RuntimeError("The running server and plugin versions do not match")
        if desks["active"] not in {d["id"] for d in desks["desktops"]}:
            raise RuntimeError("Explorer did not confirm an interactive desktop")
    print(f"WinTab {package_version(HERE)} · Python {sys.version.split()[0]} · Windows {desks['build']}")
    print(f"Пакетов {len(LOCK['packages'])}, команд MCP {len(tools)}, рабочих столов {len(desks['desktops'])}.")
    print("Сервер доступен. Тестовые окна не создавались.")


if __name__ == "__main__":
    mode = sys.argv[1]
    try:
        dependencies(mode)
        if mode in ("offline", "check"):
            import asyncio
            asyncio.run(check())
            sys.exit(0)
    except Exception as error:
        print(f"WinTab setup failed: {error}\nRun wintab.cmd check in the installed plugin folder. "
              "Check files.pythonhosted.org, free disk space and Windows permissions.", file=sys.stderr)
        sys.exit(1)
    sys.argv = [str(HERE / ("codex_draft.py" if mode == "draft" else "server.py"))]
    if mode in ("listen", "draft"):
        sys.argv.extend(["--listen-port" if mode == "listen" else "--desktop", os.environ.pop("WT_TARGET", "")])
    runpy.run_path(sys.argv[0], run_name="__main__")

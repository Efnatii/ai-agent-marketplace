"""Optional stdio host for one tested build. No account, external model, workspace or send action."""
import argparse
import ctypes
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time
from uuid import UUID, uuid4

if __name__ == "__main__":
    from session_files import pin_runtime
    pin_runtime()

import psutil

from desktop_backend import HERE, ROOT, native
from hosted_actions import PreflightRefused
from service_binding import _kernel, service_identity

PROGRAMS = Path(os.environ["ProgramFiles"])
APP = PROGRAMS / "WindowsApps/OpenAI.Codex_26.1209.2770.0_x64__2p2nqsd0c76g0/app"
GUI = APP / "ChatGPT.exe"
CLI = APP / "resources/codex.exe"
NODE = PROGRAMS / "nodejs/node.exe"
DRIVER = HERE / "native/CodexDraft.mjs"
DIGESTS = {
    GUI: "8a058c401098c4c0300f2b9b35d43052038c39ede51071517f78b16984f14624",
    CLI: "c30054e1e11e6362f1f4f30ae50b0100cfc37fc5c5ff47a81ba541532fbbd8ef",
    APP / "resources/app.asar": "69c846b9720db5bacfec65e7a2e85171ac2b972bfec9977c1fc5ccf693ec69f6",
}


def require(ok):
    if not ok:
        raise RuntimeError("Cannot confirm the isolated Codex test conditions")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identify(pid):
    api = _kernel()
    handle = api.OpenProcess(0x101000, False, pid)
    require(handle)
    try:
        return service_identity(handle)
    finally:
        api.CloseHandle(handle)


def peers():
    info = native.call("inspectExecutableLaunch", executable=str(GUI))
    require(info["FileIdentityRead"] and info["HardLinksEnumerated"]
            and not info["IdenticalImageCopyProcessIds"] and not info["UnresolvedSameNameProcessIds"])
    ids = sorted(info["MatchingProcessIds"])
    processes = [psutil.Process(pid) for pid in ids]
    root, = [proc for proc in processes if not any(a.startswith("--type=") for a in proc.cmdline())]
    require(not any(a.startswith(("--user-data-dir", "--remote-debugging-")) for a in root.cmdline()))
    require(set(ids) <= {root.pid, *(p.pid for p in root.children(recursive=True))})
    owners = tuple(identify(pid) for pid in ids)
    require(all(p.is_running() and Path(p.exe()) == GUI for p in processes))
    return root, owners


class LocalOnly(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/v1/models":
            self.send_error(404)
            return
        body = json.dumps({"object": "list", "data": [
            {"id": "gpt-6.1-terra", "object": "model", "owned_by": "local"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.server.posted.set()
        self.send_error(403)

    def do_CONNECT(self):
        self.send_error(403)


class Draft:
    def __init__(self, desktop, local):
        self.desktop = desktop
        self.local = local
        self.url = f"http://127.0.0.1:{local.server_port}"
        self.marker = "WT-" + secrets.token_hex(8)
        self.port = None
        try:
            self.original, self.owners = peers()
        except (RuntimeError, ValueError, OSError, psutil.Error):
            # Keep the MCP online to report a refusal. Never retry with weaker checks.
            self.original, self.owners = None, ()
        self.directory = ROOT / "profiles" / uuid4().hex
        self.home = self.directory / "gui"
        self.profile = self.directory / "electron"
        self.files = {
            "config.toml": f"""
model = "gpt-6.1-terra"
model_provider = "isolated_audit"
approval_policy = "never"
sandbox_mode = "read-only"

[windows]
sandbox = "mxc"

[features]
apps = false
plugins = false
memories = false
hooks = false
fast_mode = false
ultrafast_mode = false
code_mode = false

[model_providers.isolated_audit]
name = "WinTab local draft check"
base_url = "{self.url}/v1"
env_key = "WINTAB_GUI_FIXTURE_KEY"
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
""".lstrip(),
            ".codex-global-state.json": json.dumps({
                "electron-persisted-atom-state": {"electron:onboarding-projectless-completed": True,
                                                  "last_completed_onboarding": int(time.time() * 1000)},
                "electron-owner-atoms:signed-out": {"electron:onboarding-welcome-pending": False},
            }),
        }

    def assignment(self):
        self.home.mkdir(parents=True, exist_ok=False)
        for name, value in self.files.items():
            (self.home / name).write_text(value, encoding="utf-8")
        return dict(
            name="Codex", ticket=str(uuid4()), desktop_id=str(self.desktop), expires_at=int(time.time()) + 300,
            executable=str(GUI), sha256=DIGESTS[GUI], verified_disposable=True, verified_isolated_inputs=True,
            working_directory=str(self.directory), window_class="Chrome_WidgetWin_1",
            hidden_window_min_size=[800, 500], cpu_limit_percent=10, wait_seconds=32,
            clear_environment_prefixes=["CODEX_", "NODE_", "ELECTRON_", "OPENAI_", "MCP_", "AZURE_OPENAI_"],
            arguments=["--disable-background-networking", "--disable-component-update",
                       "--disable-backgrounding-occluded-windows", "--remote-debugging-port=0",
                       "--remote-debugging-address=127.0.0.1", "--disk-cache-size=1048576",
                       f"--user-data-dir={self.profile}"],
            environment=dict(CODEX_HOME=str(self.home), CODEX_SQLITE_HOME=str(self.home),
                             WINTAB_GUI_FIXTURE_KEY=secrets.token_hex(24), NO_PROXY="127.0.0.1,localhost",
                             HTTP_PROXY=self.url, HTTPS_PROXY=self.url, ALL_PROXY=self.url,
                             CODEX_CLI_PATH=str(CLI), CODEX_ELECTRON_USER_DATA_PATH=str(self.profile),
                             CODEX_ELECTRON_START_IN_BACKGROUND="1"))

    def preflight(self):
        if not self.original or not self.original.is_running():
            raise PreflightRefused("peer_changed")
        if not NODE.is_file() or not DRIVER.is_file() or any(sha(f) != digest for f, digest in DIGESTS.items()):
            raise PreflightRefused("runtime")
        if psutil.virtual_memory().available < 3584 * 1048576:
            raise PreflightRefused("memory")
        if (self.profile.exists() or self.home.resolve(strict=True) != self.home
                or {f.name for f in self.home.iterdir()} != self.files.keys()
                or any((self.home / k).read_text(encoding="utf-8") != v for k, v in self.files.items())):
            raise PreflightRefused("profile")
        foreground = ctypes.WinDLL("user32").GetForegroundWindow
        foreground.restype = ctypes.c_void_p
        start, since = foreground(), time.monotonic()
        deadline = since + 8
        while time.monotonic() < deadline:
            time.sleep(.075)
            current = foreground()
            if current != start:
                start, since = current, time.monotonic()
            if current and time.monotonic() - since >= 1:
                break
        else:
            raise PreflightRefused("foreground")
        try:
            require(peers() == (self.original, self.owners))
        except (ValueError, OSError, RuntimeError, psutil.Error):
            raise PreflightRefused("peer_changed") from None
        return not self.local.posted.is_set()

    def check_port(self, window):
        window.check()
        require(self.original.is_running() and not self.local.posted.is_set())
        proc = psutil.Process(window.pid)
        require(Path(proc.exe()) == GUI and f"--user-data-dir={self.profile}" in proc.cmdline())
        require(self.profile.resolve(strict=True) == self.profile)
        port = int((self.profile / "DevToolsActivePort").read_text(encoding="ascii").splitlines()[0])
        listeners = [(entry.laddr.ip, entry.pid) for entry in psutil.net_connections(kind="tcp")
                     if entry.status == psutil.CONN_LISTEN and entry.laddr.port == port]
        require(listeners == [("127.0.0.1", window.pid)] and self.port in (None, port))
        self.port = port
        window.check()

    def perform(self, window, mode):
        if mode == "init":
            deadline = time.monotonic() + 10
            while not (self.profile / "DevToolsActivePort").is_file() and time.monotonic() < deadline:
                window.check()
                time.sleep(.1)
        self.check_port(window)
        env = {"SystemRoot": os.environ["SystemRoot"], "WINTAB_REVIEW_STOP": str(window.pause),
               "WINTAB_VISIT_STOP": str(window.visit)}
        run = subprocess.run([str(NODE), str(DRIVER), str(self.port), self.marker, mode], env=env,
                             cwd=self.directory, creationflags=subprocess.CREATE_NO_WINDOW,
                             capture_output=True, timeout=50, check=True, stdin=subprocess.DEVNULL)
        check = json.loads(run.stdout)
        self.check_port(window)
        require(check["mode"] == mode and check["expectedText"] is True and check["editors"] == 1
                and check["busy"] is False and check["focus"] is False)
        with (self.directory / "checks.jsonl").open("a", encoding="utf-8") as audit:
            audit.write(json.dumps(dict(check, run_id=window.run_id, pid=window.pid, time=time.time(),
                                        marker_sha256=hashlib.sha256(self.marker.encode("ascii")).hexdigest(),
                                        model_post_observed=self.local.posted.is_set())) + "\n")
        return True

    def serve(self):
        os.environ["WINTAB_VISUAL_PREPARED"] = json.dumps(self.assignment())
        import server
        server.serve_hosted(
            existing=self.owners, preflight=self.preflight, ready=lambda w: self.perform(w, "init"),
            steps={"write_draft": lambda w: self.perform(w, "write"),
                   "clear_draft": lambda w: self.perform(w, "clear")},
            can_close=lambda w: self.perform(w, "empty"), release_after_close=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", type=UUID, required=True)
    args = parser.parse_args()
    require("WINTAB_VISUAL_PREPARED" not in os.environ and ROOT.is_absolute())
    require(all(f.is_file() and sha(f) == digest for f, digest in DIGESTS.items()))
    with ThreadingHTTPServer(("127.0.0.1", 0), LocalOnly) as local:
        local.posted = threading.Event()
        thread = threading.Thread(target=local.serve_forever, daemon=True)
        thread.start()
        try:
            test = Draft(args.desktop, local)
            test.serve()
        finally:
            local.shutdown()
            thread.join()
        (test.directory / "finished.json").write_text(
            json.dumps({"model_post_observed": local.posted.is_set()}), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Two built-in disposable terminal exercises. No shell, arbitrary arguments, keystrokes or user files."""
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
from uuid import UUID, uuid4

import win32api
import win32pipe

from desktop_backend import DesktopError, HERE, ROOT, native, run_folder
from hosted_actions import HostedActions, PreflightRefused
from prepared_launch import Assignment, PreparedLaunch
from service_binding import service_identity
from service_pipe import ServicePipe


PROGRAMS = {
    "Microsoft Edit": ("edit", "edit.exe", "5f54a0fa8cbf5423aef8be8502173a59183cf3adbc913212b1066ef8fff3d9c0"),
    "More": ("more", "more.com", "dea4ed8963aef4c8ce4aa1491410f614fd6d9b0e07737a9b634612adad731630"),
}


def require(ok):
    if not ok:
        raise RuntimeError("The terminal, its file or its process group changed")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(folder):
    exe = folder / ("WinTabTerminal-" + uuid4().hex + ".exe")
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    refs = ["/r:" + str(csc.parent / "WPF" / (name + ".dll"))
            for name in ("WindowsBase", "PresentationCore", "PresentationFramework")]
    result = subprocess.run([str(csc), "/nologo", "/utf8output", "/platform:x64", "/target:winexe",
                             "/r:System.Xaml.dll", "/r:System.Web.Extensions.dll", *refs,
                             "/out:" + str(exe), str(HERE / "native/ConsoleView.cs")],
                            capture_output=True, timeout=16, cwd=folder, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise DesktopError("Не удалось собрать окно терминала. Проверьте .NET Framework 4.8.")
    shutil.copyfile(HERE / "verification/Counter.config", exe.with_suffix(".exe.config"))
    return exe


def job_images(window):
    """Read the actual job members from Windows, independently of the terminal response."""
    record = json.loads((run_folder(window.run_id) / "run.json").read_text(encoding="utf-8"))
    api = c.WinDLL("kernel32", use_last_error=True)
    api.OpenJobObjectW.argtypes = [w.DWORD, w.BOOL, w.LPCWSTR]
    api.OpenJobObjectW.restype = w.HANDLE
    api.CloseHandle.argtypes = [w.HANDLE]
    api.QueryInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.c_void_p]
    api.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]
    handle = api.OpenJobObjectW(4, False, "Local\\WinTabVisualTests-" + UUID(record["test_job"]).hex)
    require(handle)
    try:
        box = c.create_string_buffer(8 + c.sizeof(c.c_size_t) * 3)
        require(api.QueryInformationJobObject(handle, 3, box, c.sizeof(box), None))
        total, count = (c.c_uint * 2).from_buffer(box)
        require(count == total and count in (2, 3))
        result = {}
        for pid in (c.c_size_t * count).from_buffer(box, 8):
            proc = win32api.OpenProcess(0x101000, False, pid)
            try:
                owner = service_identity(int(proc))
                buf, size = c.create_unicode_buffer(32768), w.DWORD(32768)
                require(api.QueryFullProcessImageNameW(int(proc), 0, buf, c.byref(size)))
                result[pid] = (Path(buf.value), owner.created)
            finally:
                proc.Close()
        return result
    finally:
        api.CloseHandle(handle)


class Terminal:
    def __init__(self, app):
        self.mode, name, self.digest = PROGRAMS[app]
        self.program = Path(os.environ["SystemRoot"]) / "System32" / name
        if not self.program.is_file() or sha(self.program) != self.digest:
            raise DesktopError("Для этой сборки программы фоновый ввод не проверен. Запуск отменён.")
        self.folder = ROOT.resolve() / "terminals" / uuid4().hex
        self.folder.mkdir(parents=True, exist_ok=False)
        require(self.folder.resolve() == self.folder)
        self.viewer = build(self.folder)
        self.file = self.folder / "WinTab.txt"
        self.token = secrets.token_hex(6)
        self.lines = ["WinTab first"] + [f"Line {i:03d}   {secrets.token_hex(4)}" for i in range(1, 501)]
        self.original = (b"  |  WinTab proof\r\n" if self.mode == "edit" else
                         ("\r\n".join(self.lines) + "\r\n").encode("ascii"))
        with self.file.open("xb") as f:
            f.write(self.original)
        self.name = "WinTabConsole." + uuid4().hex
        self.address = "\\\\.\\pipe\\" + self.name
        self.group = self.child = self.service = None
        self.closing_checks = 0

    def audit(self, event, **info):
        with (self.folder / "checks.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(dict(event=event, time=time.time(), **info)) + "\n")

    def read(self):
        stat = self.file.stat()
        require(self.file.resolve(strict=True) == self.file and stat.st_nlink == 1
                and stat.st_size <= len(self.original) + 32)
        return self.file.read_bytes()

    def preflight(self):
        require(self.read() == self.original and sha(self.program) == self.digest)
        check = native.call("inspectExecutableLaunch", executable=str(self.program))
        if (not check["FileIdentityRead"] or not check["HardLinksEnumerated"] or check["MatchingProcessIds"]
                or check["IdenticalImageCopyProcessIds"] or check["UnresolvedSameNameProcessIds"]):
            raise PreflightRefused("peer_changed")
        self.audit("preflight", binary=self.digest, initial=sha(self.file),
                   code_sha256=hashlib.sha256(self.token.encode()).hexdigest() if self.mode == "edit" else None)
        return True

    def check(self, window):
        window.check()
        if self.child is not None:
            current = job_images(window)
            require(current[window.pid][0] == self.viewer and current[self.child][0] == self.program)
            for pid in current.keys() - {window.pid, self.child}:
                require(current[pid][0] == self.program.parent / "conhost.exe")
            if self.group is None:
                self.group = current
                self.audit("members", group={pid: [str(path), stamp] for pid, (path, stamp) in current.items()})
            require(self.group == current)
        return True

    def send(self, window, command):
        self.check(window)
        win32pipe.WaitNamedPipe(self.address, 2000)
        frame = json.dumps(dict(Op=command, Pause=str(window.pause), Visit=str(window.visit),
                                Hwnd=window.hwnd)).encode()
        response = json.loads(self.service.call(frame, timeout_ms=4800))
        require("failure" not in response and response["host"] == window.pid)
        if self.child is None:
            self.child = response["pid"]
        require(response["pid"] == self.child and window.pid != self.child)
        self.check(window)
        return response

    def matches(self, reply, command):
        data = self.read()
        if self.mode == "more":
            # The last row is the pager prompt. Reject partial output while the buffer scrolls.
            height = reply["rows"] - 1
            start = 0 if command == "start" else height
            return (data == self.original and 2 <= height <= len(self.lines) // 2 and
                    reply["top"] == self.lines[start] and reply["last"] == self.lines[start + height - 1])
        if command == "start":
            return reply["first"] and not reply["match"] and data == self.original
        expected = self.original if command == "type" else self.token.encode() + self.original
        return reply["edited"] and data == expected

    def execute(self, window, command):
        try:
            return self._execute(window, command)
        except Exception as error:
            import traceback
            frames = [(Path(item.filename).name, item.lineno) for item in traceback.extract_tb(error.__traceback__)]
            self.audit("stopped", command=command, reason=type(error).__name__, location=frames[-5:])
            raise

    def _execute(self, window, command):
        self.window = window
        self.check(window)
        if command == "start":
            self.audit("window", run=window.run_id, hwnd=window.hwnd, host=window.pid, desktop=window.desktop)
            handle = win32api.OpenProcess(0x101000, False, window.pid)
            try:
                self.service = ServicePipe(int(handle), self.address, lambda: self.check(self.window))
            finally:
                handle.Close()
            # The window is already on the destination desktop. Wait only for its local listener.
            until = time.monotonic() + 2
            while True:
                try:
                    win32pipe.WaitNamedPipe(self.address, 250)
                    break
                except OSError:
                    if time.monotonic() >= until:
                        raise
                    time.sleep(.04)
        if command in ("type", "save", "next"):
            require(self.read() == self.original)
        reply = self.send(window, "read" if command == "check_close" else command)
        deadline = time.monotonic() + 5
        while not self.matches(reply, command):
            require(time.monotonic() < deadline)
            time.sleep(.12)
            reply = self.send(window, "read")
        self.audit(command, child=self.child, host=window.pid, run=window.run_id, file_sha256=sha(self.file),
                   rows=reply["rows"], columns=reply["columns"], step=reply["step"],
                   page_start=reply["top"] if self.mode == "more" else None)
        if command == "check_close":
            self.closing_checks += 1
            if self.closing_checks == 2:
                self.service.close()
        else:
            time.sleep(.38)
        return self.check(window)

    def prepare(self, app, desktop):
        payload = dict(name=app, ticket=str(uuid4()), desktop_id=str(desktop), expires_at=int(time.time()) + 90,
                       executable=str(self.viewer), sha256=sha(self.viewer), verified_disposable=True,
                       verified_isolated_inputs=True, cpu_limit_percent=5, working_directory=str(self.folder),
                       clear_environment_prefixes=["CODEX_", "NODE_", "ELECTRON_", "MCP_", "OPENAI_",
                                                   "AZURE_OPENAI_", "WINTAB_CONSOLE_"],
                       environment=dict(WINTAB_CONSOLE_OWNER=str(os.getpid()), WINTAB_CONSOLE_CASE=self.mode,
                                        WINTAB_CONSOLE_NAME=self.name, WINTAB_CONSOLE_MARKER=self.token,
                                        WINTAB_CONSOLE_SHA256=self.digest))
        assignment = PreparedLaunch(Assignment.model_validate_json(json.dumps(payload)))
        if self.mode == "edit":
            steps = {"type_code": lambda w: self.execute(w, "type"), "save_file": lambda w: self.execute(w, "save")}
        else:
            steps = {"next_page": lambda w: self.execute(w, "next")}
        assignment.hosted = HostedActions(assignment, steps=steps, preflight=self.preflight,
                                          ready=lambda w: self.execute(w, "start"),
                                          can_close=lambda w: self.execute(w, "check_close"),
                                          release_after_close=True)
        return assignment

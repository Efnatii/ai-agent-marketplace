"""Own a disposable Edge process tree and a private Windows desktop for browser tests."""

import argparse
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
from uuid import uuid4
import winreg


def api(lib, name, result, *args):
    function = getattr(lib, name)
    function.restype = result
    function.argtypes = args
    return function


def checked(result):
    if not result:
        raise c.WinError(c.get_last_error())
    return result


class StartupInfo(c.Structure):
    _fields_ = [
        ("size", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
        *[(name, w.DWORD) for name in ("x", "y", "width", "height", "columns", "rows", "fill", "flags")],
        ("show", w.WORD), ("reserved_length", w.WORD), ("reserved_bytes", w.LPVOID),
        ("stdin_handle", w.HANDLE), ("stdout_handle", w.HANDLE), ("stderr_handle", w.HANDLE),
    ]


class ProcessInfo(c.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class JobLimits(c.Structure):
    _fields_ = [
        ("process_time", c.c_longlong), ("job_time", c.c_longlong), ("flags", w.DWORD),
        ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t), ("max_process_count", w.DWORD),
        ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
    ]


class ExtendedJobLimits(c.Structure):
    _fields_ = [
        ("basic", JobLimits), ("io", c.c_ulonglong * 6), ("process_memory", c.c_size_t),
        ("job_memory", c.c_size_t), ("peak_process_memory", c.c_size_t), ("peak_job_memory", c.c_size_t),
    ]


class TcpListener(c.Structure):
    _fields_ = [(name, w.DWORD) for name in ("state", "ip", "port", "remote_ip", "remote_port", "pid")]


user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
iphlp = c.WinDLL("iphlpapi", use_last_error=True)
create_desktop = api(user, "CreateDesktopW", w.HANDLE, w.LPCWSTR, w.LPCWSTR, w.LPVOID, w.DWORD, w.DWORD, w.LPVOID)
close_desktop = api(user, "CloseDesktop", w.BOOL, w.HANDLE)
create_process = api(kernel, "CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID,
                     w.BOOL, w.DWORD, w.LPVOID, w.LPCWSTR, c.POINTER(StartupInfo), c.POINTER(ProcessInfo))
create_job = api(kernel, "CreateJobObjectW", w.HANDLE, w.LPVOID, w.LPCWSTR)
configure_job = api(kernel, "SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, w.LPVOID, w.DWORD)
assign_job = api(kernel, "AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
terminate_process = api(kernel, "TerminateProcess", w.BOOL, w.HANDLE, w.UINT)
close_handle = api(kernel, "CloseHandle", w.BOOL, w.HANDLE)
wait_for_process = api(kernel, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
resume_thread = api(kernel, "ResumeThread", w.DWORD, w.HANDLE)
query_tcp = api(iphlp, "GetExtendedTcpTable", w.DWORD,
                w.LPVOID, c.POINTER(w.DWORD), w.BOOL, w.ULONG, w.ULONG, w.ULONG)
window_pid = api(user, "GetWindowThreadProcessId", w.DWORD, w.HWND, c.POINTER(w.DWORD))
window_visible = api(user, "IsWindowVisible", w.BOOL, w.HWND)
window_class = api(user, "GetClassNameW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
callback_type = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
enumerate_desktop = api(user, "EnumDesktopWindows", w.BOOL, w.HANDLE, callback_type, w.LPARAM)


def program_files_directories():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion", 0,
                       winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        for location in ("ProgramFilesDir (x86)", "ProgramFilesDir"):
            try:
                root, _ = winreg.QueryValueEx(key, location)
            except FileNotFoundError:
                continue
            yield Path(root)


def edge_executable():
    for root in program_files_directories():
        path = root / "Microsoft/Edge/Application/msedge.exe"
        if path.is_file():
            return path.resolve()
    raise RuntimeError("The installed Microsoft Edge stable executable was not found.")


def node_executable():
    candidate = shutil.which("node.exe")
    if candidate:
        return Path(candidate).resolve()
    for root in program_files_directories():
        path = root / "nodejs/node.exe"
        if path.is_file():
            return path.resolve()
    raise RuntimeError("Node.js with WebSocket support is required for Edge browser tests.")


def test_url(value):
    parsed = urlsplit(value)
    if parsed.scheme in {"http", "https"}:
        if (parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username is not None
                or parsed.password is not None or any(ord(char) <= 32 or char == "\\" for char in value)):
            raise ValueError("Use a loopback test URL without credentials.")
        return value
    path = Path(value)
    if not path.is_absolute() or path.drive.startswith("\\"):
        raise ValueError("Use an existing local HTML file or a loopback test URL.")
    path = path.resolve(strict=True)
    if path.drive.startswith("\\") or path.suffix.casefold() not in {".htm", ".html"} or not path.is_file():
        raise ValueError("Use an existing local HTML file.")
    return path.as_uri()


def verify_policy():
    for base in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                policy = winreg.OpenKey(base, r"SOFTWARE\Policies\Microsoft\Edge", 0, winreg.KEY_READ | view)
            except FileNotFoundError:
                continue
            with policy:
                for setting, allowed in (("UserDataDir", ()), ("RemoteDebuggingAllowed", (1,)),
                                         ("DeveloperToolsAvailability", (0, 1))):
                    try:
                        value, _ = winreg.QueryValueEx(policy, setting)
                    except FileNotFoundError:
                        continue
                    if value not in allowed:
                        raise RuntimeError(f"Edge policy prevents the fresh-profile test: {setting}")


def start_edge(job, desktop_name, executable, profile, url):
    command = [str(executable), f"--user-data-dir={profile}", "--remote-debugging-port=0",
               "--remote-debugging-address=127.0.0.1", "--no-first-run", "--no-default-browser-check",
               "--disable-background-networking", "--disable-sync", "--disable-extensions",
               "--no-proxy-server",
               "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1, EXCLUDE [::1]",
               "--start-minimized", "--window-size=980,720", f"--app={url}"]
    info = ProcessInfo()
    startup = StartupInfo(size=c.sizeof(StartupInfo), desktop="WinSta0\\" + desktop_name, flags=1, show=0)
    checked(create_process(str(executable), c.create_unicode_buffer(subprocess.list2cmdline(command)),
                           None, None, False, 4, None, str(executable.parent), c.byref(startup), c.byref(info)))
    try:
        checked(assign_job(job, info.process))
        if resume_thread(info.thread) == 0xFFFFFFFF:
            raise c.WinError(c.get_last_error())
    except BaseException:
        terminate_process(info.process, 1)
        close_handle(info.process)
        raise
    finally:
        close_handle(info.thread)
    return info


def listeners_at(port):
    size = w.DWORD()
    status = query_tcp(None, c.byref(size), False, socket.AF_INET, 3, 0)
    if status != 122:
        raise c.WinError(status)
    buffer = c.create_string_buffer(size.value)
    status = query_tcp(buffer, c.byref(size), False, socket.AF_INET, 3, 0)
    if status:
        raise c.WinError(status)
    count = w.DWORD.from_buffer(buffer).value
    records = (TcpListener * count).from_buffer(buffer, c.sizeof(w.DWORD))
    return [(socket.inet_ntoa(row.ip.to_bytes(4, "little")), row.pid) for row in records
            if socket.ntohs(row.port & 0xFFFF) == port]


def hidden_edge_window(desktop, pid):
    found = False

    @callback_type
    def visit(hwnd, _):
        nonlocal found
        owner = w.DWORD()
        window_pid(hwnd, c.byref(owner))
        if owner.value == pid:
            name = c.create_unicode_buffer(256)
            window_class(hwnd, name, len(name))
            found = found or (name.value == "Chrome_WidgetWin_1" and not window_visible(hwnd))
        return True

    checked(enumerate_desktop(desktop, visit, 0))
    return found


def endpoint(desktop, info, profile):
    until = time.monotonic() + 16
    while time.monotonic() < until:
        if wait_for_process(info.process, 0) != 258:
            raise RuntimeError("The new Edge process exited before presenting its own CDP listener.")
        try:
            port = int((profile / "DevToolsActivePort").read_text(encoding="ascii").splitlines()[0])
        except (FileNotFoundError, IndexError, ValueError):
            time.sleep(.05)
            continue
        listeners = listeners_at(port)
        if listeners:
            if listeners != [("127.0.0.1", info.pid)]:
                raise RuntimeError("The CDP listener is not owned by the new Edge process on loopback.")
            if hidden_edge_window(desktop, info.pid):
                return port
        time.sleep(.05)
    raise TimeoutError("The new Edge process did not present a private window with its own CDP listener.")


@contextmanager
def edge_session(profile, url):
    verify_policy()
    executable = edge_executable()
    profile.mkdir()
    name = "WinTabEdge-" + uuid4().hex
    desktop = checked(create_desktop(name, None, None, 0, 0x000F01FF, None))
    try:
        job = checked(create_job(None, None))
        info = None
        try:
            limits = ExtendedJobLimits()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            checked(configure_job(job, 9, c.byref(limits), c.sizeof(limits)))
            info = start_edge(job, name, executable, profile, url)
            yield info.pid, endpoint(desktop, info, profile)
        finally:
            checked(close_handle(job))
            if info is not None:
                wait_for_process(info.process, 5000)
                close_handle(info.process)
    finally:
        close_desktop(desktop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", help="Local HTML file or loopback URL")
    parser.add_argument("--output", type=Path, help="New folder for the private profile and viewport")
    parser.add_argument("--from-viewer", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.from_viewer:
        args.page = os.environ["WINTAB_VISUAL_EDGE_PAGE"]
        args.output = Path(os.environ["WINTAB_VISUAL_EDGE_OUTPUT"])
    elif args.page is None or args.output is None:
        parser.error("--page and --output are required")
    url = test_url(args.page)
    node = os.environ["WINTAB_VISUAL_EDGE_NODE"] if args.from_viewer else str(node_executable())
    worker = Path(__file__).with_name("edge_viewport.mjs")
    root = args.output.resolve()
    root.mkdir()
    with edge_session(root / "profile", url) as (pid, port):
        env = {key: value for key, value in os.environ.items()
               if key.upper() not in {"NODE_OPTIONS", "NODE_USE_ENV_PROXY"}}
        arguments = [node, str(worker), str(root), url, str(pid), str(port)]
        if args.from_viewer:
            arguments.append(os.environ["WINTAB_VISUAL_ACTION_DIR"])
        subprocess.run(arguments,
                       env=env, check=True, stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr,
                       creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    main()

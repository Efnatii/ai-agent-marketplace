"""Read the current directory of verified, living PowerShell descendants only."""
import base64
import os
import subprocess
import sys

def main():
    if not (os.name == "nt" and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
        return
    supervisor, root = map(int, sys.argv[1:3])
    if not sys.stdin.buffer or sys.stdin.isatty():
        return
    # The Windows dependency tries to enable the debug privilege at import.
    # A token containing it (even disabled) is not eligible. Fail closed.
    report = subprocess.run([sys.argv[3], "/priv", "/fo", "csv", "/nh"],
                            stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=1, creationflags=subprocess.CREATE_NO_WINDOW)
    if report.returncode or report.stderr or b"SeChangeNotifyPrivilege" not in report.stdout or b"SeDebugPrivilege" in report.stdout:
        return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import psutil
    if psutil.__version__ != "7.2.2":
        return
    shell = psutil.Process(root)
    if shell.ppid() != supervisor or shell.name().casefold() not in ("pwsh.exe","powershell.exe"):
        return
    def sample(pid, birth):
        child = psutil.Process(pid)
        if abs(child.create_time() - (birth / 10000000 - 11644473600)) >= 0.002:
            return
        current = child
        for _ in range(32):
            if current.ppid() == root:
                break
            current = current.parent()
            if current is None or current.create_time() < shell.create_time():
                return
        else:
            return
        if not shell.is_running() or not child.is_running():
            return
        folder = child.cwd()
        if folder and len(folder) <= 1024 and child.is_running() and shell.is_running():
            return base64.b64encode(folder.encode("utf8"))
    for _ in range(512):
        request = sys.stdin.buffer.readline(64)
        if not request or not request.endswith(b"\n"):
            return
        try:
            value = sample(*map(int, request.split()))
        except (psutil.Error, OSError, ValueError, UnicodeError, OverflowError):
            value = None
        sys.stdout.buffer.write((value or b"-") + b"\n")
        sys.stdout.buffer.flush()

if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Optional observations must not change user streams or exit status.
        sys.exit(1)

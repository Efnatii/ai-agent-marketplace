"""Windows-only acceptance. Run manually with Python 3.12+ from any working directory.
Uses a disposable LocalAppData, no model, no GUI and no system Python in the plugin's PATH.
The first two concurrent connections require internet. Later checks disallow downloads.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


SOURCE = Path(__file__).resolve().parents[1]


def verify(folder):
    pkg = folder / "test plugin"
    shutil.copytree(SOURCE, pkg, ignore=shutil.ignore_patterns("__pycache__"))
    app = folder / "Local"
    root = Path(os.environ["SystemRoot"])
    cmd = root / "System32" / "cmd.exe"
    env = {k: os.environ[k] for k in ("TEMP", "TMP", "USERPROFILE", "SystemDrive") if k in os.environ}
    env.update(SystemRoot=str(root), WINDIR=str(root), ComSpec=str(cmd), LOCALAPPDATA=str(app),
               PATH=str(root / "System32") + ";" + str(root))
    lock = pkg / "windows.lock.json"
    initial = lock.read_bytes()
    version = json.loads((pkg / ".codex-plugin/plugin.json").read_bytes())["version"]
    runtime = app / "WinTabVisualTests/runtime"

    def run(mode, offline=False):
        child = env.copy()
        if offline:
            child.update(HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1", NO_PROXY="")
        return subprocess.run([cmd, "/d", "/q", "/c", r".\wintab.cmd", mode], env=child, cwd=pkg,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=250,
                              creationflags=subprocess.CREATE_NO_WINDOW)

    assert run("offline", True).returncode and not runtime.exists()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, ["check", "check"]))
    for proc in results:
        assert not proc.returncode and f"WinTab {version}".encode() in proc.stdout, proc.stderr[-800:]
        assert not proc.stderr, proc.stderr[-800:]
    assert sum(b"downloading Python" in proc.stdout for proc in results) == 1
    assert sum(b"downloading verified" in proc.stdout for proc in results) == 1
    ready, = runtime.glob("packages-*/ready")
    before = hashlib.sha256(ready.read_bytes()).digest()
    assert run("offline", True).returncode == 0
    # Change a digest only in this test's own package copy. No failed install may be published.
    altered = json.loads(initial)
    altered["installer"]["sha256"] = "0" * 64
    lock.write_text(json.dumps(altered), encoding="utf-8")
    assert run("offline", True).returncode != 0
    bad = run("check")
    assert bad.returncode and b"SHA-256 mismatch" in bad.stderr, bad.stderr[-800:]
    assert list(runtime.glob("packages-*/ready")) == [ready]
    assert not list(runtime.glob("install-*"))
    assert hashlib.sha256(ready.read_bytes()).digest() == before
    lock.write_bytes(initial)
    assert run("offline", True).returncode == 0
    print("WinTab", version, "concurrent setup, offline reconnect, rejected digest, original runtime OK")


if __name__ == "__main__":
    if not __debug__ or os.name != "nt":
        raise RuntimeError("Run on Windows without -O")
    with tempfile.TemporaryDirectory(prefix="WinTab Проверка ") as work:
        verify(Path(work))

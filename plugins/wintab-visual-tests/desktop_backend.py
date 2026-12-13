import atexit
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
from datetime import datetime, timezone
from uuid import UUID, uuid4

from review_hold import review_held, review_hold_path, visit_hold_path

_configured_root = os.environ.get("WINTAB_VISUAL_ROOT")
ROOT = Path(_configured_root or Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "WinTabVisualTests")
# Older default servers resolve IDs directly below ROOT. Keep their live
# records in place, and the prepared-launch ticket directory unchanged.
RUN_ROOT = ROOT if _configured_root else ROOT / "runs"
ZERO = str(UUID(int=0))
HERE = Path(__file__).resolve().parent


class DesktopError(RuntimeError):
    def __init__(self, message, *, details=None):
        super().__init__(message)
        self.details = details


class RunBusy(DesktopError):
    pass


class WindowsDesktop:
    def __init__(self):
        self.lock = threading.RLock()
        self.process = None
        self.lines = None

    def _open(self):
        if os.name != "nt":
            raise DesktopError("Win+Tab visual tests require the local interactive Windows desktop.")
        if self.process is not None and self.process.poll() is None:
            return
        self.stop()
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.process = subprocess.Popen(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-ExecutionPolicy", "RemoteSigned",
             "-File", str(HERE / "native/worker.ps1")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.lines = queue.Queue()
        threading.Thread(target=self._read, args=(self.process.stdout, self.lines), daemon=True).start()

    @staticmethod
    def _read(stdout, lines):
        for line in stdout:
            lines.put(line)
        lines.put(None)

    def stop(self):
        with self.lock:
            process = self.process
            self.process = None
            if process is not None:
                try:
                    if process.poll() is None:
                        with suppress(OSError):
                            process.stdin.close()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=3)
                finally:
                    process.stdin.close()
                    process.stdout.close()

    def call(self, operation, *, timeout=24, **fields):
        with self.lock:
            try:
                self._open()
                self.process.stdin.write(json.dumps(
                    dict(dict(operation=operation, active=ZERO, desktop=ZERO), **fields),
                    ensure_ascii=False,
                ) + "\n")
                self.process.stdin.flush()
                line = self.lines.get(timeout=timeout)
                if line is None:
                    raise EOFError("native worker stopped")
                response = json.loads(line)
            except (OSError, EOFError, queue.Empty, ValueError) as error:
                self.stop()
                raise DesktopError(
                    f"Native {operation} did not return a result. Verify the operation before retrying."
                ) from error
            if not response["ok"]:
                raise DesktopError(response["error"], details=response.get("details"))
            return response["value"]


native = WindowsDesktop()
atexit.register(native.stop)

# One MCP server owns its runs. Clients of a persistent server intentionally
# share this registry. A second process reading the same root does not.
_owned_runs: dict[str, None] = {}
_owner_lock = threading.Lock()


def register_run(run_id):
    with _owner_lock:
        _owned_runs[run_id] = None


def owned_run_ids():
    with _owner_lock:
        return tuple(_owned_runs)


def save(folder, record):
    transient = folder / f"{uuid4().hex}.tmp"
    transient.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        for attempt in range(5):
            try:
                os.replace(transient, folder / "run.json")
                return
            except PermissionError as error:
                # The review request or adapter may be reading the last complete record.
                if attempt == 4 or error.winerror not in (5, 32, 33):
                    raise
                time.sleep(0.025)
    finally:
        transient.unlink(missing_ok=True)


def note(folder, operation, result=None):
    with (folder / "events.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps({
            "utc": datetime.now(timezone.utc).isoformat(), "operation": operation, "result": result,
        }, ensure_ascii=False) + "\n")


def new_run(label, desktop, active):
    run_id = str(uuid4())
    base = RUN_ROOT.resolve()
    folder = base / run_id
    folder.mkdir(parents=True, exist_ok=False)
    record = {"run_id": run_id, "label": label, "desktop": desktop, "active": active,
              "state": "ready", "review_epoch": uuid4().hex, "process": None, "frames": {}}
    save(folder, record)
    note(folder, "begin", {"desktop": desktop, "active": active})
    return folder, record


def run_folder(run_id):
    if os.name != "nt":
        raise DesktopError("Win+Tab visual tests require Windows.")
    try:
        name = str(UUID(run_id))
    except ValueError as error:
        raise DesktopError("Invalid run ID.") from error
    # Check before looking up files, taking the run lock or writing a hold.
    with _owner_lock:
        if name not in _owned_runs:
            raise DesktopError("This server does not own the run.")
    base = RUN_ROOT.resolve()
    folder = (base / name).resolve()
    if folder.parent != base or folder.name != name or not (folder / "run.json").is_file():
        raise DesktopError("Unknown run ID.")
    return folder


def read_run(folder):
    return json.loads((folder / "run.json").read_text(encoding="utf-8"))


@contextmanager
def load_run(run_id):
    folder = run_folder(run_id)
    import msvcrt
    with (folder / "run.lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"\0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RunBusy("Another request is using this test run.") from error
        try:
            yield folder, read_run(folder)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def snapshot(record):
    return {"active": record["active"], "desktop": record["desktop"]}


def identity(record, hwnd=None):
    proc = record["process"]
    if proc is None:
        raise DesktopError("Start a test instance first.")
    return dict(snapshot(record), processId=proc["pid"], started=proc["started"],
                hwnd=proc["hwnd"] if hwnd is None else hwnd)


def arm_review_watch(folder, record, adapter=None):
    hold = adapter / f'review-{record["review_epoch"]}.hold' if adapter else review_hold_path(folder, record)
    record["review_watch"] = native.call(
        "armReviewWatch", **snapshot(record), runId=record["run_id"],
        visitHold=str(visit_hold_path(folder, record)), actionHold=str(hold) if hold else None,
    )


def run_native(folder, record, operation, fields, **arguments):
    if record["state"] != "ready" or review_held(folder, record):
        raise DesktopError("The test run is paused. Return to your working desktop and resume it.")
    # An external window handler or UI Automation provider can hang. Its deadline must not kill the process
    # that owns the test Job Objects and Explorer review subscriptions.
    worker = WindowsDesktop() if operation in ("inspect", "invokeUiaButton", "selectNativeComboItem") else native
    try:
        watch = record.get("review_watch")
        if watch:
            arguments.update(reviewWatch=watch, visitHold=str(visit_hold_path(folder, record)))
        return worker.call(operation, **fields, **arguments)
    except DesktopError as error:
        record["state"] = "paused"
        result = {"ok": False, "error": str(error)}
        if error.details is not None:
            result["details"] = error.details
            if operation == "launch":
                record["launch_interruption"] = error.details
        save(folder, record)
        note(folder, operation, result)
        raise
    finally:
        if worker is not native:
            worker.stop()

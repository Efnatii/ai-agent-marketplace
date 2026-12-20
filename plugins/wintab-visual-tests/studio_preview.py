"""Read-only Win+Tab viewer for multi-window desktop applications.

The process, the Win32 desktop and the viewer are distinct. A ready viewer
does not prove the child launched, any pixels were captured or an edit ran.
"""
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from uuid import uuid4

from desktop_backend import DesktopError, identity, load_run, native, note, run_native, save
from review_hold import review_held, visit_hold_path


APPS = {"fl_studio": ("FL Studio", "FL64.exe", ".flp"), "blender": ("Blender", "blender.exe", ".blend")}
SIGNATURE = r"""
$ErrorActionPreference = 'Stop'
$exe = $env:STUDIO_VERIFY_PATH
$files = @($exe)
if ($env:STUDIO_VERIFY_APP -eq 'fl_studio') {
    $files += Join-Path (Split-Path -LiteralPath $exe) 'FLEngine_x64.dll'
    $publisher = '^CN=Image Line( NV)?(,|$)'
} else {
    $publisher = '^CN=Blender Foundation(,|$)'
}
foreach ($file in $files) {
    $sig = Get-AuthenticodeSignature -LiteralPath $file
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch $publisher) {
        throw 'Check the publisher and Windows signature of the application.'
    }
}
"""


def validate(application, executable, project, mode):
    name, filename, suffix = APPS[application]
    if mode != "preview" and (mode != "render" or application != "fl_studio"):
        raise DesktopError("WAV export is available for FL Studio projects only.")
    paths = []
    for value in executable, project:
        p = Path(value)
        if (not p.is_absolute() or p.drive.startswith("\\") or ":" in value[2:] or not p.is_file()
                or p.resolve(strict=True) != p):
            raise DesktopError("Use ordinary absolute local paths without links.")
        paths.append(p)
    binary, src = paths
    if binary.name.casefold() != filename.casefold() or src.suffix.casefold() != suffix:
        raise DesktopError(f"For {name} specify {filename} and a trusted {suffix} copy.")
    if not 0 < src.stat().st_size <= 2 * 1024**3:
        raise DesktopError("Provide a non-empty test project no larger than 2 GiB.")
    with src.open("rb") as stream:
        header = stream.read(16)
    if application == "fl_studio" and not (header.startswith(b"FLhd\x06\0\0\0") and header[14:16] == b"FL"):
        raise DesktopError("Not an FL Studio project.")
    if application == "blender" and not header.startswith((b"BLENDER", b"\x28\xb5\x2f\xfd", b"\x1f\x8b")):
        raise DesktopError("Not a Blender project.")
    return binary, src


def check_signature(executable, application):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(powershell), "-NoLogo", "-NonInteractive", "-Command", SIGNATURE],
        env=dict(os.environ, STUDIO_VERIFY_PATH=str(executable), STUDIO_VERIFY_APP=application),
        creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True, timeout=20,
    )
    if result.returncode:
        raise DesktopError("Не подтверждена подпись издателя студии или движка. Запуск отменён.")


def read_state(folder, record, pids, viewer_alive):
    proc = record["process"]
    meta = proc["studio"]
    root = folder / meta["folder"]
    base = dict(application=meta["application"], mode=meta["mode"], viewer_pid=proc["pid"],
                project_copy=str(root / meta["copy"]), source_sha256=meta["source_sha256"],
                read_only=True, private_desktop=True, child_verified=False, fresh_frame=False)
    if meta["mode"] == "render":
        output = root / "Preview.wav"
        base["output"] = str(output)
        base["output_size"] = output.stat().st_size if output.is_file() else 0
    if not viewer_alive:
        return dict(base, state="viewer_closed")
    if root.resolve() != root:
        return dict(base, state="unverified")
    path = root / "state.json"
    try:
        if not path.is_file():
            return dict(base, state="pending")
        if path.resolve() != path or path.stat().st_size > 65536:
            return dict(base, state="unverified")
        item = json.loads(path.read_bytes())
        if (item["viewer_pid"] != proc["pid"] or item["application"] != meta["application"] or
                item["mode"] != meta["mode"] or item["desktop"] != meta["surface"]):
            return dict(base, state="unverified")
        data = {k: item[k] for k in ("state", "pid", "started", "desktop", "hwnd", "window_class", "title",
                                    "visible_classes", "frames", "empty_frames", "utc", "exit_code", "message")}
        pid = int(data["pid"])
        verified = (pid != proc["pid"] and pid in pids and
                    native.call("processMatches", processId=pid, started=int(data["started"])))
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["utc"])).total_seconds()
        base["child_verified"] = bool(verified)
        base["fresh_frame"] = bool(verified and data["state"] == "live" and data["hwnd"] and
                                   data["frames"] > 0 and -1 <= age <= 4)
        if data["state"] in {"live", "no_frame", "waiting", "starting"}:
            if not verified:
                data["state"] = "unverified"
            elif age > 4 or age < -1:
                data["state"] = "stale"
        return dict(base, **data)
    except (ValueError, KeyError, TypeError, OSError, OverflowError):
        return dict(base, state="unverified")


def launch(run_id, application, executable, project, mode, *, build, start, status):
    binary, src = validate(application, executable, project, mode)
    name = APPS[application][0]
    with load_run(run_id) as (folder, record):
        if record["state"] != "ready" or record["process"] or record.get("test_job") or review_held(folder, record):
            raise DesktopError("Use an empty ready run on an inactive desktop.")
        visit = visit_hold_path(folder, record)
    native.call("inspectExecutableLaunch", executable=str(binary), rejectMatches=True)
    session = "studio-" + uuid4().hex[:12]
    surface = "WinTabStudio-" + uuid4().hex
    home = folder / session
    home.mkdir()
    copy = home / ("Preview" + APPS[application][2])
    with src.open("rb") as source, copy.open("xb") as dest:
        shutil.copyfileobj(source, dest)
    with copy.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    with src.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != digest:
            raise DesktopError("The project changed during copying. The studio was not started.")
    with ExitStack() as stack:
        # Keep signed binaries open without write/delete sharing through startup.
        import _winapi
        for item in [binary] + ([binary.with_name("FLEngine_x64.dll")] if application == "fl_studio" else []):
            handle = _winapi.CreateFile(str(item), 0x80000000, 1, 0, 3, 128, 0)
            stack.callback(_winapi.CloseHandle, handle)
        check_signature(binary, application)
        viewer = build(run_id, session, "native/StudioPreview.cs")
        result = start(
            run_id, str(viewer), background_start_confirmed=True, working_directory=str(folder),
            require_offscreen_start=True, isolate_process_tree=True,
            environment={"WINTAB_STUDIO_APP": name, "WINTAB_STUDIO_EXE": str(binary),
                         "WINTAB_STUDIO_MODE": mode, "WINTAB_STUDIO_HOME": str(home),
                         "WINTAB_STUDIO_VISIT": str(visit), "WINTAB_STUDIO_SURFACE": surface},
        )
        with load_run(run_id) as (folder, record):
            if not (result.get("ForegroundPreserved") and result.get("OffscreenStartVerified") and
                    (result.get("ShellCloakAtPlacement") or 0) & 2 and record["process"] and
                    record["process"]["pid"] == result["Window"]["ProcessId"] and
                    visit == visit_hold_path(folder, record)):
                raise DesktopError("Viewer placement not confirmed. The studio was not started.")
            native.call("inspectExecutableLaunch", executable=str(binary), rejectMatches=True)
            record["process"]["studio"] = dict(folder=session, application=name, mode=mode, surface=surface,
                                               copy=copy.name, source_sha256=digest)
            save(folder, record)
            run_native(folder, record, "verify", identity(record))
            (home / "start").touch(exist_ok=False)
            note(folder, "studio_gate", {"application": name, "mode": mode, "sha256": digest})
        deadline = time.monotonic() + 16
        while True:
            state = status(run_id)
            studio = state["studio"]
            if (state["state"] != "ready" or studio["state"] not in ("pending", "starting", "waiting") or
                    time.monotonic() >= deadline):
                break
            time.sleep(.22)
        result.update(run_id=run_id, studio=studio, state=state["state"])
        return result

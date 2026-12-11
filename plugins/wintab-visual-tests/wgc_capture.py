import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from desktop_backend import DesktopError, HERE, run_native


def capture_graphics(folder, record, window, path):
    run_native(folder, record, "verify", window)
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = HERE / "native/CaptureGraphicsWindow.ps1"
    with TemporaryDirectory(prefix=".wgc-", dir=folder) as scratch:
        image = Path(scratch) / "capture.png"
        try:
            completed = subprocess.run(
                [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Mta", "-File", str(script),
                 "-WindowHandle", str(window["hwnd"]), "-ExpectedPid", str(window["processId"]),
                 "-ExpectedStarted", str(window["started"]), "-ExpectedDesktop", window["desktop"],
                 "-PngPath", str(image), "-EncoderDirectory", scratch],
                cwd=folder, capture_output=True, timeout=33, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise DesktopError("Windows Graphics Capture did not complete.") from error
        finally:
            run_native(folder, record, "verify", window)

        if completed.returncode:
            raise DesktopError("Windows Graphics Capture could not start its native helper.")
        try:
            result = json.loads(completed.stdout.decode("utf-8-sig"))
            stage = result["stage"]
            if stage != "complete":
                raise DesktopError(f"Windows Graphics Capture failed at {stage} ({result.get('hresult', 'unknown')}).")
            width, height = result["frameSize"]
            if not (2 <= width <= 4096 and 2 <= height <= 4096):
                raise DesktopError("Windows Graphics Capture returned unsupported frame dimensions.")
            if not image.is_file() or result["hwnd"] != window["hwnd"] or result["pid"] != window["processId"]:
                raise DesktopError("Windows Graphics Capture did not return the frame of the requested window.")
        except (ValueError, KeyError, TypeError) as error:
            raise DesktopError("Windows Graphics Capture did not return a usable frame.") from error
        image.replace(path)
        return {"Width": width, "Height": height, "Method": "WindowsGraphicsCapture"}

"""Keep a connected server independent of its marketplace cache until normal exit."""
import atexit
import json
from pathlib import Path
import sys
import tempfile


PACKAGE = Path(__file__).resolve().parent
RUNTIME = """
.codex-plugin/plugin.json
action_adapter.py codex_draft.py console_test.py desktop_backend.py edge_host.py edge_viewport.mjs
hosted_actions.py local_owner.py parallel_peer.py prepared_exchange.py prepared_launch.py reports.py
review_hold.py server.py service_binding.py service_channel.py service_pipe.py session_files.py wgc_capture.py
native/CaptureGraphicsWindow.ps1 native/CodexDraft.mjs native/ConsoleView.cs native/DesktopReviewWatch.cs
native/EdgeReviewWindow.cs native/LaunchForegroundMonitor.cs native/NativeComboBox.cs native/NativeEditControls.cs
native/SaveCaptureFrame.cs native/TestAppContainer.cs native/TestProcessJob.cs native/UiaButton.cs
native/StudioPreview.cs studio_preview.py
native/WindowDesktopBinding.cs native/WindowShowWatch.cs native/WindowsDesktop.cs native/worker.ps1
verification/Counter.config verification/Counter.cs
""".split()


def version(root):
    return json.loads((root / ".codex-plugin/plugin.json").read_bytes())["version"]


def pin_runtime():
    """Run before the first local import. A cache eviction can otherwise break even list_desktops."""
    session = tempfile.TemporaryDirectory(prefix="wintab-session-")
    target = Path(session.name).resolve()
    try:
        # Use independent files. Renaming or rewriting the installation must not change a running test.
        for name in RUNTIME:
            source = PACKAGE / name
            if source.resolve(strict=True) != source:
                raise RuntimeError(f"Unexpected link in WinTab package: {name}")
            dest = target / name
            dest.parent.mkdir(exist_ok=True)
            with dest.open("xb") as stream:
                stream.write(source.read_bytes())
        # Reject a replacement during startup before publishing any tools.
        if any((target / name).read_bytes() != (PACKAGE / name).read_bytes() for name in RUNTIME):
            raise RuntimeError("The WinTab installation changed during startup")
        if not version(target):
            raise RuntimeError("The WinTab installation has no version")
    except BaseException:
        session.cleanup()
        raise
    # Native workers register their shutdown handlers later, so they stop before this cleanup.
    atexit.register(session.cleanup)
    sys.dont_write_bytecode = True
    sys.path[:] = [str(target), *(entry for entry in sys.path if Path(entry).resolve() != PACKAGE)]

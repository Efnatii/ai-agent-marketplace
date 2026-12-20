import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Lock
import time
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from session_files import pin_runtime, version

if __name__ == "__main__":
    pin_runtime()

from anyio import CancelScope
from mcp.server.fastmcp import Image
from mcp.types import CallToolResult
from PIL import Image as Pillow, ImageChops
from pydantic import Field

from action_adapter import adapter_directory, dispatch, read_message, ready, supports_review_hold
from desktop_backend import (
    HERE, ZERO, DesktopError, RunBusy, arm_review_watch, identity, load_run, native, new_run, note, read_run, run_folder,
    owned_run_ids, register_run, run_native, save, snapshot,
)
from review_hold import review_held, review_hold_path, visit_hold_path
from reports import ReportingMCP, read_report
from prepared_launch import ENV as PREPARED_ENV, PreparedLaunch
from service_binding import PID_ENV, PIPE_ENV
from wgc_capture import capture_graphics


for service_key in (PIPE_ENV, PID_ENV):
    os.environ.pop(service_key, None)
SERVER_VERSION = version(HERE)
prepared = PreparedLaunch.from_environment()
start_hint = (
    f'Use launch_prepared_application with name "{prepared.spec.name}" to open the assigned test once. '
    'It selects an existing desktop and returns run_id. Do not start a separate run. '
    if prepared else
    "Start with list_desktops. For Microsoft Edit or More use launch_console_test(program, desktop_id) "
    "with the inactive desk code. Its MCP server owns the disposable file and the save_file action. "
    "No project file is required. For other tests copy the short code into begin_run(desktop_id). "
    "For trusted disposable FL Studio or Blender projects use launch_studio_preview. "
    "Read studio.child_verified and studio.fresh_frame separately from viewer placement. "
    "Do not launch an unverified EXE. Check automatic updates and shared services even with a fresh profile. "
    "For verified single-process apps compatible with AppContainer, use block_child_processes=true. "
)
mcp = ReportingMCP(
    "WinTab Visual Tests",
    log_level="WARNING",
    instructions="Test explicitly launched Windows GUI instances on a visible Task View desktop. "
                 "Use pause_for_review before asking the user to switch. A visit to the test desktop holds the run "
                 "until resume_run. Only the user switches desktops. "
                 + start_hint +
                 "Use run_id only on the server that created the test. Reconnect to that server after a disconnect. "
                 "Verify the effect in the same window before closing it. "
                 "In chat omit output_format, including for read_report. Raw mode exposes JSON to the user.",
)
mcp.prepared = prepared
mcp.tool()(read_report)
desktop_codes: dict[str, str] = {}
desktop_codes_lock = Lock()
terminal_runs: dict[str, PreparedLaunch] = {}


def terminal_for(run_id):
    if not isinstance(run_id, str):
        return None
    try:
        return terminal_runs.get(str(UUID(run_id)))
    except ValueError:
        return None


def host_for(record):
    assignment = prepared or terminal_for(record["run_id"])
    if assignment and assignment.run_id == record["run_id"]:
        return assignment.hosted
    return None


mcp.terminal_for = terminal_for

CpuLimit = Annotated[int, Field(
    strict=True, ge=1, le=100,
    description="Optional CPU hard cap for this test process tree, as a whole percent of the available CPU budget. "
                "For a standalone EXE use isolate_process_tree=true for a saved or disposable test. "
                "No automatic retry without the requested limit. Read run_status for peak job memory."
)]


def executable_path(executable: str) -> Path:
    path = Path(executable)
    if not path.is_absolute() or path.suffix.casefold() != ".exe" or not path.is_file():
        raise DesktopError("An existing absolute path to the test EXE is required.")
    return path.resolve()


@mcp.tool()
def inspect_executable_launch(executable: str) -> dict[str, Any]:
    """Find running instances of the requested EXE without starting it.

    Compare paths, file identities and identical copies using the executable name
    and known hard-link names. Report unreadable candidates and alias coverage. Other startup routes
    require separate application-specific verification.
    """
    return native.call("inspectExecutableLaunch", executable=str(executable_path(executable)))


@mcp.tool()
def list_desktops() -> dict[str, Any]:
    """Find the active desktop and a code for each Win+Tab desktop. Pass the code to begin_run as desktop_id."""
    state = native.call("desktops")
    desks = [{"position": i, "id": item, "name": desktop_name(item)}
             for i, item in enumerate(state["Desktops"], 1)]
    with desktop_codes_lock:
        for item in desks:
            uid = item["id"]
            code = uid[:8].lower()
            # Never redirect a previous code after removal, reordering or a prefix collision.
            item["code"] = code if desktop_codes.setdefault(code, uid) == uid else uid
    result = {"active": state["Active"], "build": f'{state["Build"]}.{state["UpdateBuild"]}', "desktops": desks,
              "server_version": SERVER_VERSION}
    if prepared:
        result["assigned_application"] = prepared.spec.name
        result["assigned_desktop"] = str(prepared.spec.desktop_id)
        if prepared.run_id:
            result["run_id"] = prepared.run_id
    return result


def desktop_name(desktop: str) -> str | None:
    # Explorer stores user-assigned names by GUID. Untitled desktops use
    # localized labels supplied by Task View.
    import winreg

    parent = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops\Desktops"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, parent + "\\{" + desktop + "}") as key:
            name, kind = winreg.QueryValueEx(key, "Name")
    except OSError:
        return None
    return name if kind == winreg.REG_SZ and name.strip() else None


@mcp.tool()
def begin_run(
    label: Annotated[str, Field(min_length=1, max_length=120)],
    desktop_id: Annotated[UUID | Annotated[str, Field(pattern="^[a-fA-F0-9]{8}$")], Field(
        description="Short code or UUID from list_desktops, never the position. Omit only to create a new desktop."
    )] | None = None,
) -> dict[str, Any]:
    """Open a test run on a new named or explicitly selected inactive Task View desktop."""
    name = None
    name_warning = None
    if desktop_id is None:
        state = native.call("create")
        target = state["Created"]
        name = state.get("CreatedName")
        name_warning = state.get("CreatedNameWarning")
    else:
        state = native.call("desktops")
        if isinstance(desktop_id, UUID):
            target = str(desktop_id)
        else:
            with desktop_codes_lock:
                target = desktop_codes.get(desktop_id.lower())
            if not target:
                raise DesktopError("Неизвестный код стола. Получите актуальный код через list_desktops.")
        if target == state["Active"]:
            raise DesktopError("Select an inactive test desktop.")
        if target not in state["Desktops"]:
            raise DesktopError("The selected desktop no longer exists. Read list_desktops again.")
    folder, record = new_run(label, target, state["Active"])
    arm_review_watch(folder, record)
    save(folder, record)
    register_run(record["run_id"])
    response = {"run_id": record["run_id"], "desktop": record["desktop"],
                "position": state["Desktops"].index(record["desktop"]) + 1,
                "desktop_name": name or desktop_name(record["desktop"]),
                "active_desktop_preserved": True, "artifacts": str(folder)}
    if name_warning:
        response["desktop_name_warning"] = name_warning
    return response


@mcp.tool()
def launch_application(
    run_id: str,
    executable: str,
    background_start_confirmed: Annotated[bool, Field(
        description="Confirm that this launch configuration has been verified to preserve foreground and "
                    "keep startup commands, updates, installation files, data, and IPC separate from the working "
                    "instance. A fresh profile alone is insufficient. Leave false when uncertain."
    )],
    arguments: Annotated[list[str], Field(max_length=60)] | None = None,
    working_directory: str | None = None,
    window_class: str | None = None,
    wait_seconds: Annotated[int, Field(ge=2, le=35)] = 15,
    enable_action_adapter: bool = False,
    enable_native_edit_actions: Annotated[bool, Field(
        description="Allow targeted text replacement in standard Win32 Edit controls of this test instance. "
                    "Verify that editing its input does not affect the working instance."
    )] = False,
    environment: Annotated[dict[str, str], Field(max_length=32)] | None = None,
    clear_environment_prefixes: Annotated[list[str], Field(max_length=16)] | None = None,
    isolate_process_tree: bool = False,
    appcontainer: Annotated[bool, Field(
        description="Use a disposable Windows AppContainer without added capabilities for a compatible EXE."
    )] = False,
    parallel_launch_verified: Annotated[bool, Field(
        description="Use only when the exact startup route was verified to stay separate while this EXE is already running."
    )] = False,
    verified_uia_buttons: Annotated[list[Annotated[str, Field(min_length=1, max_length=160)]], Field(
        max_length=32,
        description="AutomationIds of standard WPF buttons whose actions were verified to stay in this isolated test instance without activating it."
    )] | None = None,
    require_offscreen_start: Annotated[bool, Field(
        description="Use a tested startup that keeps all test windows outside the monitors until assignment to WINTAB_VISUAL_TARGET_DESKTOP."
    )] = False,
    hidden_window_min_size: Annotated[tuple[int, int], Field(
        description="Physical width and height identifying a verified hidden startup window. Requires an exact window_class "
                    "and require_offscreen_start. Use only with a tested executable version, arguments and test profile."
    )] | None = None,
    less_privileged_appcontainer: Annotated[bool, Field(
        description="Use a disposable LPAC for a compatible executable. Requires no added capabilities "
                    "and opts out of access granted to All Application Packages."
    )] = False,
    verified_native_combos: Annotated[list[Annotated[int, Field(ge=1, le=65535)]], Field(
        max_length=32,
        description="Win32 control IDs whose selection notifications were verified in the isolated test instance."
    )] | None = None,
    private_action_queue: Annotated[bool, Field(
        description="Use a compatible in-process adapter with a private named pipe. Verify its Windows server PID "
                    "before publishing each request. Requires review_hold and does not fall back to window messages."
    )] = False,
    cpu_limit_percent: CpuLimit | None = None,
    pause_on_external_focus: Annotated[bool, Field(
        description="Only for verified managed offscreen launches without parallel startup. If focus moves to an "
                    "existing working window on the same desktop, finish placement and pause for review. "
                    "Do not act, retry, close or resume automatically when ExternalReview is present."
    )] = False,
    block_child_processes: Annotated[bool, Field(
        description="For a verified single-process EXE, require Windows to block direct child creation before "
                    "execution. Implies disposable AppContainer and offscreen startup. Does not stop writes "
                    "by the app itself or requests to existing services. Never retry with weaker settings."
    )] = False,
) -> dict[str, Any]:
    """Start a verified separate test EXE and move its window to Win+Tab.

    Startup is blocked if the same EXE is running or a candidate process could
    not be identified. Parallel launches require an independently tested route.
    For a compatible single-process app, block_child_processes=true starts it
    in a disposable AppContainer with direct child creation blocked by Windows.
    Check writes to the installation and calls to existing services separately.
    """
    if not background_start_confirmed:
        raise DesktopError("Use an application or test build with a verified background startup and isolated inputs.")
    appcontainer = appcontainer or less_privileged_appcontainer or block_child_processes
    require_offscreen_start = require_offscreen_start or block_child_processes
    if pause_on_external_focus and (not require_offscreen_start or parallel_launch_verified):
        raise DesktopError("Для паузы при смене рабочего окна нужен запуск вне экрана без параллельного запуска.")
    if hidden_window_min_size is not None and (
        not require_offscreen_start or not window_class or min(hidden_window_min_size) <= 0
    ):
        raise DesktopError("Hidden staging requires require_offscreen_start, window_class, and two positive dimensions.")
    uia_buttons = verified_uia_buttons or []
    if len(set(uia_buttons)) != len(uia_buttons) or any(not item.strip() or "\0" in item for item in uia_buttons):
        raise DesktopError("Verified button AutomationIds must be distinct, nonblank and contain no NUL.")
    native_combos = verified_native_combos or []
    if len(set(native_combos)) != len(native_combos):
        raise DesktopError("Verified native combo box IDs must be distinct.")
    managed = (isolate_process_tree or appcontainer or private_action_queue or enable_native_edit_actions
               or uia_buttons or native_combos or require_offscreen_start)
    if cpu_limit_percent is not None and not managed:
        raise DesktopError("CPU limits require a managed test job.")
    path = executable_path(executable)
    if path.name.casefold() in {"fl.exe", "fl64.exe", "fl64 (scaled).exe", "blender.exe", "blender-launcher.exe"}:
        raise DesktopError("Для FL Studio и Blender используйте launch_studio_preview или уже открытое тестовое окно.")
    directory = Path(working_directory) if working_directory else Path(executable).parent
    if not directory.is_absolute() or not directory.is_dir():
        raise DesktopError("working_directory must be an existing absolute folder.")
    overrides = dict(environment or {})
    seen = {"wintab_visual_action_dir", "wintab_visual_action_pipe", "wintab_visual_target_desktop",
            PREPARED_ENV.casefold(), PIPE_ENV.casefold(), PID_ENV.casefold()}
    for name, value in overrides.items():
        key = name.casefold()
        if not name or "=" in name or "\0" in name or "\0" in value or key in seen:
            raise DesktopError("Environment overrides must have valid, distinct Windows names. "
                               "The action directory, private pipe and target desktop are managed by the server.")
        seen.add(key)
        if appcontainer and key in {"appdata", "localappdata", "temp", "tmp"}:
            raise DesktopError("AppContainer uses its own profile directories for APPDATA, LOCALAPPDATA, TEMP and TMP.")
    prefixes = clear_environment_prefixes or []
    if any(not prefix or "=" in prefix or "\0" in prefix for prefix in prefixes):
        raise DesktopError("Environment prefixes must be nonempty and contain no equals or null characters.")
    with load_run(run_id) as (folder, record):
        if record["state"] != "ready" or review_held(folder, record):
            raise DesktopError("The test run is paused. Return to your working desktop and resume it.")
        if record["process"] is not None:
            raise DesktopError("This run already owns a process. Start a separate run for another application.")
        if record.get("test_job"):
            raise DesktopError("The previous test tree has not been cleared. Check its status and resume the run.")
        peer = prepared.peer if prepared else None
        pinned = {}
        host = host_for(record)
        if host:
            if parallel_launch_verified or not require_offscreen_start or not managed:
                raise DesktopError("Нужен назначенный запуск.")
        if peer:
            if parallel_launch_verified or not peer.intact():
                raise DesktopError("Не подтверждён исходный экземпляр. Запуск отменён.")
            identity_peer = peer.application.owner
            pinned = dict(peerPid=identity_peer.pid, peerCreated=identity_peer.created)
        if not parallel_launch_verified:
            try:
                if host:
                    pinned = host.before_launch()
                native.call("inspectExecutableLaunch", executable=str(path), rejectMatches=True, **pinned)
            except DesktopError as error:
                if isinstance(error.details, dict) and error.details.get("kind") == "startup_conflict":
                    record["launch_interruption"] = error.details
                    save(folder, record)
                    note(folder, "launch_blocked", error.details)
                raise
        if prepared and prepared.binding:
            if run_id != prepared.run_id or not prepared.binding.alive():
                raise DesktopError("Тестовая служба недоступна. Запуск отменён.")
            if prepared.exchange:
                overrides[prepared.spec.test_exchange.client_variable] = prepared.exchange.channel.address
            else:
                overrides[PIPE_ENV] = prepared.binding.address
                overrides[PID_ENV] = str(prepared.binding.owner.pid)
        adapter = folder / "io" / uuid4().hex[:16] if enable_action_adapter or private_action_queue else None
        if adapter:
            adapter.mkdir(parents=True)
        if private_action_queue:
            overrides["WINTAB_VISUAL_ACTION_PIPE"] = "WinTabVisualTests.Actions." + uuid4().hex
        if "review_epoch" not in record:
            record["review_epoch"] = uuid4().hex
        arm_review_watch(folder, record, adapter)
        record.pop("launch_interruption", None)
        if managed:
            record["test_job"] = str(uuid4())
            if appcontainer:
                record["appcontainer"] = True
        save(folder, record)
        result = run_native(folder, record, "launch", snapshot(record), timeout=wait_seconds + 10,
                            executable=str(path), arguments=arguments or [],
                            directory=str(directory.resolve()), windowClass=window_class,
                            timeoutMs=wait_seconds * 1000, actionDirectory=str(adapter) if adapter else None,
                            environment=overrides, clearEnvironmentPrefixes=prefixes,
                            testJob=record.get("test_job", ZERO), appContainer=appcontainer,
                            blockChildProcesses=block_child_processes,
                            cpuLimitPercent=cpu_limit_percent,
                            parallelLaunchVerified=parallel_launch_verified, requireOffscreenStart=require_offscreen_start,
                            hiddenMinSize=hidden_window_min_size, lessPrivilegedAppContainer=less_privileged_appcontainer,
                            pauseOnExternalFocus=pause_on_external_focus, **pinned)
        window = result["Window"]
        record["process"] = {"pid": window["ProcessId"], "hwnd": window["Hwnd"],
                             "started": result["Started"], "launched": True,
                             "adapter": adapter.name if adapter else None}
        if host:
            record["process"]["hosted_actions"] = True
        if private_action_queue:
            record["process"]["action_pipe"] = overrides["WINTAB_VISUAL_ACTION_PIPE"]
        if enable_native_edit_actions:
            record["process"]["native_edit_actions"] = True
        if uia_buttons:
            record["process"]["uia_buttons"] = uia_buttons
        if native_combos:
            record["process"]["native_combos"] = native_combos
        if appcontainer:
            record["process"]["appcontainer_sid"] = result["AppContainerSid"]
        if block_child_processes:
            record["process"]["child_processes_blocked"] = result["ChildProcessesBlocked"]
        if less_privileged_appcontainer:
            record["process"]["less_privileged_appcontainer"] = True
        if result.get("ExternalReview"):
            record["state"] = "paused"
            record["launch_interruption"] = result["ExternalReview"]
            result.update(paused=True, run_id=run_id)
        save(folder, record)
        note(folder, "launch", result)
        return result


if prepared:
    @mcp.tool(description=start_hint)
    def launch_prepared_application(name: str) -> dict[str, Any]:
        """Open the assigned app once. If the test service check fails, do not edit or retry.

        For an open window use capture and run_status to report the outcome.
        A matching service process alone does not establish delivery.
        """
        launch = prepared.open(name, begin_run, launch_application)
        if prepared.hosted:
            with load_run(launch["run_id"]) as (folder, record):
                launch["hosted"] = prepared.hosted.bind(folder, record, launch)
                launch["prepared_actions"] = ["adapter_actions", "act"]
        return launch


else:
    @mcp.tool()
    def launch_console_test(
        program: Literal["Microsoft Edit", "More"],
        desktop_id: Annotated[UUID | Annotated[str, Field(pattern="^[a-fA-F0-9]{8}$")], Field(
            description="Inactive desk code or UUID from list_desktops, never its position.")],
    ) -> dict[str, Any]:
        """Open a disposable Windows terminal exercise on an existing inactive desktop. No begin_run needed.

        The server creates its own disposable document. No workspace file is needed.
        In Microsoft Edit use act(type_code) then act(save_file). In More use act(next_page).
        Use capture before and after the allowed act steps, compare_frames and close_window.
        Never pass paths, commands or keys. Pause for a user visit and stop if the user takes over.
        """
        from console_test import Terminal
        if not isinstance(desktop_id, UUID):
            with desktop_codes_lock:
                full_id = desktop_codes.get(desktop_id.lower())
            if not full_id:
                raise DesktopError("Неизвестный код стола. Получите актуальный код через list_desktops.")
            desktop_id = UUID(full_id)
        state = native.call("desktops")
        if str(desktop_id) == state["Active"] or str(desktop_id) not in state["Desktops"]:
            raise DesktopError("Выберите существующий неактивный стол из list_desktops.")
        session = Terminal(program)
        assignment = session.prepare(program, desktop_id)

        def register(**options):
            run = begin_run(**options)
            terminal_runs[run["run_id"]] = assignment
            return run

        launch = assignment.open(program, register, launch_application)
        with load_run(launch["run_id"]) as (folder, record):
            try:
                launch["hosted"] = assignment.hosted.bind(folder, record, launch)
            except DesktopError:
                raise DesktopError(f'Терминал не готов. Проверьте run_status для теста {launch["run_id"]}. '
                                   'Не повторяйте запуск.') from None
            launch["prepared_actions"] = ["adapter_actions", "act"]
            launch["console_pid"] = session.child
        return launch


def build_test_window(run_id: str, name: str, source: str) -> Path:
    """Compile a bundled WPF window inside a fresh run, without showing a console."""
    with load_run(run_id) as (folder, record):
        if record["process"] is not None or record.get("test_job") or review_held(folder, record) or record["state"] != "ready":
            raise DesktopError("Use a ready test run without a launched process.")
    plugin = HERE
    executable = folder / f"{name}.exe"
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    assemblies = csc.parent / "WPF"
    references = [f"/r:{assemblies / name}" for name in
                  ("WindowsBase.dll", "PresentationCore.dll", "PresentationFramework.dll", "UIAutomationTypes.dll")]
    compiled = subprocess.run(
        [str(csc), "/nologo", "/utf8output", "/target:winexe", "/r:System.Xaml.dll", "/r:System.Web.Extensions.dll",
         "/r:System.Drawing.dll", *references, f"/out:{executable}", str(plugin / source)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if compiled.returncode:
        raise DesktopError(f"Could not build {name}: {compiled.stdout or compiled.stderr}")
    shutil.copyfile(plugin / "verification/Counter.config", executable.with_suffix(".exe.config"))
    return executable


@mcp.tool()
def launch_studio_preview(
    run_id: str,
    application: Literal["fl_studio", "blender"],
    executable: str,
    project: str,
    disposable_copy_confirmed: Annotated[bool, Field(strict=True, description=(
        "Only for a trusted, self-contained, disposable test. Confirm the user authorized this test, no app is open, "
        "and shared profile, update, media, device and IPC behavior have been checked. No profile sandbox."
    ))],
    mode: Literal["preview", "render"] = "preview",
) -> dict[str, Any]:
    """Show a read-only studio viewer on Win+Tab, with FL64 or Blender on a private Win32 desktop.

    Use absolute paths to signed binaries and a trusted FLP or BLEND. No mouse, keyboard, switching or
    duplicate instances. A copy is opened. The job ends on stop_test_tree or server exit. The returned
    Window and focus checks belong to the viewer only. Verify studio.pid, child_verified and fresh_frame
    in run_status. FL render exports Preview.wav to the run folder. Check exit and audio independently.
    """
    if not disposable_copy_confirmed or prepared or terminal_for(run_id):
        raise DesktopError("Требуется отдельный прогон и подтверждённая расходуемая копия проекта.")
    from studio_preview import launch
    return launch(run_id, application, executable, project, mode, build=build_test_window,
                  start=launch_application, status=run_status)


@mcp.tool()
def launch_test_counter(run_id: str, cpu_limit_percent: CpuLimit | None = None) -> dict[str, Any]:
    """Open the bundled disposable WPF counter on a ready inactive Win+Tab desktop.

    Call act(action="record_action") once and compare captures. For a manual
    handoff call pause_for_review, then run_status and show the desktop name,
    position, window title and a fresh capture. Keep the MCP server running.
    """
    executable = build_test_window(run_id, f"wintab-counter-{uuid4().hex[:8]}", "verification/Counter.cs")
    return launch_application(
        run_id, str(executable), background_start_confirmed=True, working_directory=str(executable.parent),
        require_offscreen_start=True, private_action_queue=True, cpu_limit_percent=cpu_limit_percent,
        clear_environment_prefixes=["WINTAB_VISUAL_COUNTER_"],
    )


@mcp.tool()
def launch_edge_page(
    run_id: str, page: Annotated[str, Field(min_length=1, max_length=4000)],
    cpu_limit_percent: CpuLimit | None = None,
) -> dict[str, Any]:
    """Open a local HTML file or loopback test URL in a fresh Edge profile.

    The live viewport appears in an Edge review window on the run's Win+Tab desktop.
    Use capture_edge_page for page coordinates and act(click, {x, y}) with coordinates
    normalized to the page, from 0 inclusive to 1 exclusive. Use pause_for_review
    before the user switches and clicks inside the same window.
    """
    from edge_host import node_executable, test_url

    test_url(page)
    node = node_executable()
    plugin = HERE
    viewer_id = uuid4().hex[:8]
    executable = build_test_window(run_id, f"edge-review-{viewer_id}", "native/EdgeReviewWindow.cs")
    folder = executable.parent
    output = folder / f"edge-{viewer_id}"
    launched = launch_application(
        run_id, str(executable), background_start_confirmed=True, working_directory=str(folder),
        require_offscreen_start=True, enable_action_adapter=True, cpu_limit_percent=cpu_limit_percent,
        environment={
            "WINTAB_VISUAL_EDGE_PAGE": page, "WINTAB_VISUAL_EDGE_OUTPUT": str(output),
            "WINTAB_VISUAL_EDGE_PYTHON": sys.executable, "WINTAB_VISUAL_EDGE_HOST": str(plugin / "edge_host.py"),
            "WINTAB_VISUAL_EDGE_NODE": str(node),
        },
    )
    with load_run(run_id) as (folder, record):
        directory = adapter_directory(folder, record)
        record["process"]["edge_view"] = output.name
        save(folder, record)
        deadline = time.monotonic() + 34
        while time.monotonic() < deadline:
            failure = directory / "edge-error.txt"
            if failure.is_file():
                raise DesktopError(f"The Edge test could not start: {failure.read_text(encoding='utf-8')[:300]}")
            if (directory / "ready.json").is_file():
                break
            time.sleep(.10)
        else:
            raise DesktopError("The Edge viewport did not become ready. Check run_status before retrying.")
        ready(folder, record)
        manifest = read_message(directory / "ready.json")
        result = dict(launched, edge_pid=manifest["browser_pid"],
                      viewport={"width": manifest["width"], "height": manifest["height"]})
        note(folder, "launch_edge_page", result)
        return result


@mcp.tool()
def attach_test_window(run_id: str, process_id: int, hwnd: int) -> dict[str, Any]:
    """Bind a user-designated test window by PID and HWND from windows."""
    with load_run(run_id) as (folder, record):
        if record["process"] is not None:
            raise DesktopError("This run already has a managed instance.")
        if record.get("test_job"):
            raise DesktopError("The previous test tree has not been cleared. Check its status and resume the run.")
        result = run_native(folder, record, "bind", snapshot(record), processId=process_id, hwnd=hwnd)
        record["process"] = {"pid": process_id, "hwnd": hwnd, "started": result["Started"], "launched": False}
        if "review_epoch" not in record:
            record["review_epoch"] = uuid4().hex
        arm_review_watch(folder, record)
        save(folder, record)
        note(folder, "attach_test_window", result)
        return result


@mcp.tool()
def run_status(run_id: str) -> dict[str, Any]:
    """Check window, desktop, review state, process count, CPU cap, CPU time and peak memory, also while paused.
    After a startup failure use this alone to check the window, remaining processes and any recorded exit code.
    """
    try:
        with load_run(run_id) as (folder, record):
            return status_for_run(run_id, folder, record, busy=False)
    except RunBusy:
        folder = run_folder(run_id)
        record = read_run(folder)
        status = status_for_run(run_id, folder, record, busy=True)
        if read_run(folder) != record:
            raise DesktopError("The test run changed while checking status. Read the current status again.")
        return status


def status_for_run(run_id, folder, record, *, busy):
    process = record["process"]
    location = native.call("observeRunLocation", **(identity(record) if process else snapshot(record)))
    observed = location["DesktopState"]
    # Persist a directly observed visit even if Explorer delivers its callback late.
    # Use this read's epoch only, so a concurrent resume keeps its own permission.
    visit = visit_hold_path(folder, record)
    if observed["Active"] == record["desktop"] and not visit.is_file():
        visit.touch(exist_ok=True)
        hold = review_hold_path(folder, record)
        if hold is not None:
            hold.touch(exist_ok=True)
    test_job = record.get("test_job")
    watch = record.get("review_watch")
    watching = native.call("reviewWatchAlive", **watch) if watch else None
    tree_processes = resources = None
    if test_job:
        tree = native.call("testTreeStatus", testJob=test_job, appContainer=record.get("appcontainer", False),
                           release=not busy)
        tree_processes, resources = tree["count"], tree["resources"]
        # An orderly exit may fall between the window snapshot and the job query.
        if not tree_processes and process and location["ProcessAlive"] and not native.call(
            "processMatches", processId=process["pid"], started=process["started"],
        ):
            location.update(ProcessAlive=False, ReviewWindow=None)
        if not busy and tree_processes == 0:
            if resources is not None:
                record["final_test_resources"] = resources
                save(folder, record)
            else:
                resources = record.get("final_test_resources")
    status = {"run_id": run_id, "label": record.get("label"), "state": record["state"], "position": None,
              "desktop_name": None,
              "active": observed["Active"], "desktop": record["desktop"],
              "process": process, "process_alive": location["ProcessAlive"], "operation_in_progress": busy,
              "review_window": location["ReviewWindow"],
              "test_tree_processes": tree_processes,
              "test_resources": resources,
              "frames": list(record["frames"]), "artifacts": str(folder),
              "launch_interruption": record.get("launch_interruption"),
              "desktop_visit_detected": visit.is_file(),
              "desktop_review_watch_alive": watching}
    if process and process.get("studio"):
        from studio_preview import read_state
        status["studio"] = read_state(folder, record, tree.get("pids") or [] if test_job else [],
                                      location["ProcessAlive"])
    if prepared and prepared.binding and run_id == prepared.run_id:
        if prepared.peer:
            status["parallel_peer_intact"] = prepared.peer.intact()
        status.update(test_service_pid=prepared.binding.owner.pid,
                      test_service_alive=prepared.binding.alive(),
                      test_service_refused=prepared.binding.refused)
        if prepared.exchange:
            status["test_exchange"] = prepared.exchange.status()
    if record["desktop"] not in observed["Desktops"]:
        status["state"] = "desktop_removed"
    else:
        status["position"] = observed["Desktops"].index(record["desktop"]) + 1
        status["desktop_name"] = desktop_name(record["desktop"])
        if observed["Active"] != record["active"] or review_held(folder, record) or watching is False:
            status["state"] = "paused"
    host = host_for(record)
    if host:
        if (record.get("launch_interruption") or {}).get("kind") == "startup_conflict":
            status["state"] = "launch_blocked"
        elif host.phase in ("stopped", "uncertain") and status["state"] == "ready":
            status["state"] = "host_stopped"
        elif host.phase == "closed" and not tree_processes and not status["process_alive"]:
            status["state"] = "closed"
        status["hosted"] = host.status(held=status["state"] != "ready" or not status["process_alive"])
    return status


@mcp.tool()
def list_active_runs() -> dict[str, Any]:
    """Find live test runs started by this server, including paused windows after a client disconnects.
    Use the label, desktop and review window to find the intended run before using its ID.
    A run may appear with no review window while a process in its test tree is still alive.
    """
    runs = []
    unavailable = []
    keys = ("run_id", "label", "state", "position", "desktop_name", "desktop", "review_window",
            "process_alive", "test_tree_processes", "operation_in_progress")
    for run_id in owned_run_ids():
        try:
            status = run_status(run_id)
        except (DesktopError, OSError, ValueError):
            unavailable.append(run_id)
            continue
        if status["process_alive"] or status["test_tree_processes"]:
            runs.append({key: status[key] for key in keys})
    return {"runs": runs, "unavailable": unavailable}


@mcp.tool()
def pause_for_review(run_id: str) -> dict[str, Any]:
    """Block new actions for review. Check the effect of any action already in progress."""
    folder = run_folder(run_id)
    record = read_run(folder)
    hold = review_hold_path(folder, record)
    revocation_supported = False
    if hold is not None:
        # A waiting action owns the run lock and checks this marker independently.
        hold.touch(exist_ok=True)
        if review_hold_path(folder, read_run(folder)) != hold:
            raise DesktopError("The test run changed while pausing. Request review again for the current run state.")
        process = record["process"]
        revocation_supported = not process.get("adapter") or supports_review_hold(hold.parent, process["pid"])
    else:
        with load_run(run_id) as (folder, record):
            record["state"] = "paused"
            save(folder, record)
    result = {"paused": True, "desktop": record["desktop"], "use": "Win+Tab",
              "pending_action_revocation": revocation_supported}
    note(folder, "pause_for_review", result)
    return result


@mcp.tool()
def resume_run(
    run_id: str,
    hwnd: Annotated[int, Field(gt=0, description="An explicitly selected replacement window from windows. "
                                                "It must belong to the same test process and desktop.")] | None = None,
) -> dict[str, Any]:
    """Resume after the user leaves the test desktop and test-window identity has been confirmed again."""
    with load_run(run_id) as (folder, record):
        state = native.call("desktops")
        if state["Active"] == record["desktop"] or record["desktop"] not in state["Desktops"]:
            raise DesktopError("Leave the test desktop manually before resuming. It must still exist.")
        active = state["Active"]
        process = record["process"]
        if hwnd is not None and process is None:
            raise DesktopError("There is no bound test process. Attach a test window or launch an instance first.")
        if process is not None:
            window = identity(record, hwnd)
            if native.call("processMatches", processId=window["processId"], started=window["started"]):
                native.call("verify", **dict(window, active=active))
                if hwnd is not None:
                    process["hwnd"] = hwnd
            elif hwnd is not None:
                raise DesktopError("The original test process exited. A replacement must belong to the same process.")
            else:
                record["process"] = None
                note(folder, "process_exited", {"pid": window["processId"]})
        test_job = record.get("test_job")
        if record["process"] is None and test_job and native.call(
            "testTreeProcesses", testJob=test_job, appContainer=record.get("appcontainer", False),
        ) == 0:
            record.pop("test_job")
            record.pop("final_test_resources", None)
            record.pop("appcontainer", None)
        if (record.get("launch_interruption") or {}).get("kind") == "external_review":
            record.pop("launch_interruption")
        record.update(active=active, state="ready", review_epoch=uuid4().hex)
        arm_review_watch(folder, record)
        save(folder, record)
        result = {"ready": True, "desktop": record["desktop"], "active": active}
        if hwnd is not None:
            result["hwnd"] = hwnd
        note(folder, "resume", result)
        return result


@mcp.tool()
def windows(run_id: str) -> dict[str, Any]:
    """Find test windows and report windows of this run's process tree on other desktops."""
    with load_run(run_id) as (folder, record):
        test_job = record.get("test_job")
        if record["process"] is None and not test_job:
            return run_native(folder, record, "testWindows", snapshot(record))
        process = record["process"] or {}
        scope = dict(snapshot(record), processId=process.get("pid", 0), started=process.get("started", 0),
                     testJob=test_job or ZERO)
        if record["state"] != "ready" or review_held(folder, record):
            return native.call("ownedWindows", **dict(scope, active=native.call("desktops")["Active"]))
        return run_native(folder, record, "ownedWindows", scope)


def readable_window(folder, record, hwnd):
    test_job = record.get("test_job")
    if hwnd is None or not test_job:
        return identity(record, hwnd)
    window = run_native(folder, record, "resolveJobWindow", snapshot(record), hwnd=hwnd, testJob=test_job)
    return dict(snapshot(record), processId=window["Window"]["ProcessId"], started=window["Started"], hwnd=hwnd)


@mcp.tool()
def inspect_controls(
    run_id: str, hwnd: int | None = None,
    limit: Annotated[int, Field(ge=1, le=700)] = 150,
) -> dict[str, Any]:
    """Read UI Automation IDs and patterns from the chosen managed window. Password controls are skipped."""
    with load_run(run_id) as (folder, record):
        return run_native(folder, record, "inspect", readable_window(folder, record, hwnd), limit=limit)


@mcp.tool()
def start_window_show_watch(run_id: str, hwnd: int | None = None) -> dict[str, Any]:
    """Start a fresh show-event observer for one verified test-window process in the native owner."""
    with load_run(run_id) as (folder, record):
        source = readable_window(folder, record, hwnd)
        return run_native(folder, record, "startWindowShowWatch", source, runId=run_id)


@mcp.tool()
def window_show_events(run_id: str, stop: bool = False) -> dict[str, Any]:
    """Read recent show events for the watched PID, with an optional stop after this snapshot."""
    run_folder(run_id)
    return native.call("readWindowShowWatch", runId=run_id, stop=stop)


@mcp.tool()
async def invoke_uia_button(
    run_id: str, automation_id: Annotated[str, Field(min_length=1, max_length=160)],
) -> dict[str, Any]:
    """Request Invoke on a verified standard WPF button with UI Automation automatic focus disabled.

    The action must have been declared during launch. Verify its effect in the application before retrying.
    """
    with load_run(run_id) as (folder, record):
        window = identity(record)
        if automation_id not in record["process"].get("uia_buttons", []):
            raise DesktopError("Only a button declared in verified_uia_buttons at test launch can be invoked.")
        return await reviewable_action(folder, record, "invokeUiaButton", "invoke_uia_button",
                                       window, {"automation_id": automation_id}, automationId=automation_id)


def check_test_service(folder, record):
    if prepared and prepared.spec.test_service:
        if (record["state"] != "ready" or review_held(folder, record)
                or record["run_id"] != prepared.run_id):
            raise DesktopError("Тест приостановлен. Действие не выполнялось.")
        prepared.check_action()


async def reviewable_action(folder, record, operation, event, window, cancellation_context, **arguments):
    hold = review_hold_path(folder, record)
    if hold is None or not record.get("test_job") or not record.get("review_watch"):
        raise DesktopError("This action requires its original test process tree and desktop review watch.")
    check_test_service(folder, record)
    request = asyncio.create_task(asyncio.to_thread(
        run_native, folder, record, operation, window,
        testJob=record["test_job"], actionHold=str(hold), **arguments,
    ))
    try:
        result = await asyncio.shield(request)
    except asyncio.CancelledError:
        try:
            hold.touch(exist_ok=True)
        finally:
            # The worker may still be resolving the control. Keep the lock until it has stopped.
            with CancelScope(shield=True):
                try:
                    await asyncio.shield(request)
                except DesktopError:
                    pass
            note(folder, event, {**cancellation_context, "cancelled": True})
        raise
    note(folder, event, result)
    return result


@mcp.tool()
async def select_native_combo_item(
    run_id: str, control_id: Annotated[int, Field(ge=1, le=65535)],
    item: Annotated[str, Field(min_length=1, max_length=512)],
) -> dict[str, Any]:
    """Select a unique label in a verified Win32 combo box and notify its parent without global input."""
    try:
        units = len(item.encode("utf-16-le")) // 2
    except UnicodeEncodeError as error:
        raise DesktopError("The combo box label must contain valid Unicode.") from error
    if "\0" in item or units > 512:
        raise DesktopError("The combo box label must contain at most 512 UTF-16 code units and no NUL.")
    with load_run(run_id) as (folder, record):
        window = identity(record)
        if control_id not in record["process"].get("native_combos", []):
            raise DesktopError("Declare the control ID in verified_native_combos at test launch.")
        return await reviewable_action(folder, record, "selectNativeComboItem", "select_native_combo_item",
                                       window, {"control_id": control_id}, controlId=control_id, item=item)


@mcp.tool()
def list_native_edits(
    run_id: str, hwnd: int | None = None,
    limit: Annotated[int, Field(ge=1, le=150)] = 50,
) -> dict[str, Any]:
    """List writable standard Unicode Win32 Edit HWNDs and their screen rectangles."""
    with load_run(run_id) as (folder, record):
        return run_native(folder, record, "listNativeEdits", identity(record, hwnd), limit=limit)


@mcp.tool()
def replace_native_edit_text(
    run_id: str, control_hwnd: int,
    text: Annotated[str, Field(max_length=4096)], hwnd: int | None = None,
) -> dict[str, Any]:
    """Replace and read back a Win32 Edit without keyboard input. This verifies the field.

    An assigned exchange also counts service replies. Check the actual effect separately.
    Never repeat a one-shot operation, including after a partial or uncertain result.
    """
    try:
        units = len(text.encode("utf-16-le")) // 2
    except UnicodeEncodeError as error:
        raise DesktopError("Native edit text must contain valid Unicode.") from error
    if "\0" in text or units > 4096:
        raise DesktopError("Native edit text must contain at most 4096 UTF-16 code units and no NUL.")
    with load_run(run_id) as (folder, record):
        window = identity(record, hwnd)
        if not record["process"].get("native_edit_actions") or not record.get("test_job"):
            raise DesktopError("Launch a separate test instance with enable_native_edit_actions=true.")

        def apply_edit():
            return run_native(folder, record, "replaceNativeEditText", window, control=control_hwnd, text=text)

        if prepared and prepared.exchange:
            if window["hwnd"] != record["process"]["hwnd"]:
                raise DesktopError("Доступно только основное тестовое окно.")
            prepared.exchange.require_unused()
            fields = run_native(folder, record, "listNativeEdits", window, limit=2)
            if (fields["Truncated"] or len(fields["Controls"]) != 1
                    or fields["Controls"][0]["Hwnd"] != control_hwnd):
                raise DesktopError("Для этой операции нужно однозначно определить единственное поле ввода.")
            outcome = prepared.exchange.edit(folder, record, text, apply_edit)
        else:
            check_test_service(folder, record)
            outcome = apply_edit()
        note(folder, "replace_native_edit_text", outcome)
        return outcome


@mcp.tool()
def adapter_actions(run_id: str) -> dict[str, Any]:
    """Read the action IDs advertised by the running test instance."""
    with load_run(run_id) as (folder, record):
        if host_for(record):
            hosted = status_for_run(run_id, folder, record, busy=False)["hosted"]
            return {"actions": hosted["actions"], "hosted": hosted}
        _, actions, supports_review = ready(folder, record)
        return {"actions": actions, "pending_action_revocation": supports_review,
                "private_action_queue": bool(record["process"].get("action_pipe"))}


@mcp.tool()
async def act(
    run_id: str,
    action: Annotated[str, Field(min_length=1, max_length=80)],
    parameters: Annotated[dict[str, str | int | float | bool | None], Field(max_length=20)] | None = None,
    wait_seconds: Annotated[int, Field(ge=1, le=35)] = 10,
) -> dict[str, Any]:
    """Ask the application's adapter to perform a declared non-activating action.

    A queue owner PID identifies the adapter. Verify downstream service isolation
    before acting and the actual effect afterwards. Do not retry an uncertain action.
    """
    with load_run(run_id) as (folder, record):
        host = host_for(record)
        if host:
            if parameters:
                raise DesktopError("Назначенное действие не принимает параметров.")
            return await host.perform(folder, record, action)
        check_test_service(folder, record)
        return await dispatch(folder, record, action, parameters or {}, wait_seconds)


def image_response(data, image):
    preview = image.copy()
    preview.thumbnail((1600, 1600))
    with io.BytesIO() as stream:
        preview.save(stream, format="PNG")
        rendered = Image(data=stream.getvalue(), format="png").to_image_content()
    return CallToolResult(content=[rendered], structuredContent=data)


@mcp.tool(structured_output=False)
def capture_edge_page(run_id: str) -> CallToolResult:
    """Read the latest Edge page frame for this run, without the window border."""
    with load_run(run_id) as (folder, record):
        viewport = (record["process"] or {}).get("edge_view")
        if viewport is None:
            raise DesktopError("Use launch_edge_page on this run first.")
        window = identity(record)
        location = native.call("observeRunLocation", **window)
        if not location["ProcessAlive"] or (location["ReviewWindow"] or {}).get("hwnd") != window["hwnd"]:
            raise DesktopError("The live Edge review window could not be verified.")
        if (adapter_directory(folder, record) / "edge-error.txt").is_file():
            raise DesktopError("The live Edge viewport stopped. Check the test window.")
        try:
            frame = (folder / viewport / "viewport.png").read_bytes()
        except FileNotFoundError as error:
            raise DesktopError("The live Edge viewport has yet to publish its first frame.") from error
        with Pillow.open(io.BytesIO(frame)) as source:
            image = source.convert("RGB")
        return image_response({"width": image.width, "height": image.height,
                               "coordinates": "normalized", "run_id": run_id}, image)


@mcp.tool(structured_output=False)
def capture(
    run_id: str, label: Annotated[str, Field(min_length=1, max_length=120)] | None = None, hwnd: int | None = None,
    backend: Literal["auto", "print_window", "windows_graphics_capture"] = "auto",
) -> CallToolResult:
    """Capture a verified test window. Labels default to a frame number within the run.
    For comparisons across a pause use windows_graphics_capture
    from the first frame. While paused only the bound window can be captured with this backend.
    """
    with load_run(run_id) as (folder, record):
        frame_id = uuid4().hex
        path = folder / f"{frame_id}.png"
        if host_for(record):
            backend = "windows_graphics_capture"
        during_review = record["state"] == "paused" or review_held(folder, record)
        if during_review:
            window = identity(record)
            if hwnd is not None and hwnd != window["hwnd"]:
                raise DesktopError("Review capture requires the bound review window.")
            if backend == "print_window":
                raise DesktopError("Review capture requires Windows Graphics Capture.")
            backend = "windows_graphics_capture"
        else:
            window = readable_window(folder, record, hwnd)
        try:
            if backend == "windows_graphics_capture":
                result = capture_graphics(folder, record, window, path, during_review=during_review)
            else:
                result = run_native(folder, record, "capture", window, path=str(path))
            image = read_rgb(path)
            if backend == "auto" and uniform(image):
                path.unlink()
                note(folder, "capture_fallback", {"from": "PrintWindow", "reason": "uniform frame"})
                result = capture_graphics(folder, record, window, path)
                image = read_rgb(path)
            if uniform(image):
                raise DesktopError("The application returned a uniform frame. Use its own visual API for this window.")
        except (DesktopError, OSError) as error:
            path.unlink(missing_ok=True)
            if record["state"] == "ready":
                note(folder, "capture", {"ok": False, "error": str(error)})
            raise
        number = len(record["frames"]) + 1
        if label is None:
            label = f"Кадр {number}"
        result = dict(result, frame_id=frame_id, frame_number=number, label=label, path=str(path),
                      process_started=window["started"],
                      pid=window["processId"], hwnd=window["hwnd"], desktop=record["desktop"],
                      sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                      utc=datetime.now(timezone.utc).isoformat())
        record["frames"][frame_id] = result
        save(folder, record)
        note(folder, "capture", result)
        return image_response(result, image)


def uniform(image):
    return all(low == high for low, high in image.getextrema())


def read_rgb(path):
    with Pillow.open(path) as image:
        return image.convert("RGB")


def read_frame(folder, record, frame_id):
    if frame_id not in record["frames"]:
        raise DesktopError("The frame ID is not in this run.")
    frame = record["frames"][frame_id]
    path = (folder / f"{frame_id}.png").resolve()
    if path.parent != folder or hashlib.sha256(path.read_bytes()).hexdigest() != frame["sha256"]:
        raise DesktopError("The saved frame no longer matches its receipt.")
    return read_rgb(path)


FrameRef = Annotated[int, Field(strict=True, ge=1)] | str


def frame_pair(frames, before, after):
    if before is None and after is None:
        if len(frames) != 2:
            raise DesktopError("Для автоматического сравнения нужны ровно два кадра. Укажите номера before и after.")
        ordered = sorted(frames, key=lambda uid: frames[uid].get("frame_number", 0))
        first, second = (frames[uid] for uid in ordered)
        keys = ("desktop", "pid", "process_started", "hwnd", "Method")
        if (first.get("frame_number") != 1 or second.get("frame_number") != 2
                or not all(first.get(key) is not None and first[key] == second.get(key) for key in keys)):
            raise DesktopError("Не подтверждены общее окно и способ съёмки. Явно укажите before и after.")
        return ordered
    if before is None or after is None:
        raise DesktopError("Укажите оба кадра before и after либо опустите оба параметра.")

    def resolve(value):
        if value in frames:
            return value
        number = str(value)
        matches = [uid for uid, frame in frames.items() if str(frame.get("frame_number", "")) == number]
        if not number.isdecimal() or len(matches) != 1:
            raise DesktopError("The frame ID is not in this run.")
        return matches[0]

    return resolve(before), resolve(after)


@mcp.tool(structured_output=False)
def compare_frames(
    run_id: str, before: FrameRef | None = None, after: FrameRef | None = None,
    tolerance: Annotated[int, Field(ge=0, le=255)] = 0,
    min_changed_percent: Annotated[float, Field(ge=0, le=100)] = 0,
    max_changed_percent: Annotated[float, Field(ge=0, le=100)] = 100,
) -> CallToolResult:
    """Compare two saved frames. For exactly two captures of one window with the same method, pass run_id only.
    Otherwise specify both frame numbers (1, 2, ...) or full frame IDs. Returns a ratio, assertion and marked PNG.
    """
    if min_changed_percent > max_changed_percent:
        raise DesktopError("Minimum changed percent must not exceed the maximum.")
    with load_run(run_id) as (folder, record):
        before, after = frame_pair(record["frames"], before, after)
        first = read_frame(folder, record, before)
        second = read_frame(folder, record, after)
        if first.size != second.size:
            raise DesktopError(f"Window sizes differ: {first.size} and {second.size}.")
        red, green, blue = ImageChops.difference(first, second).split()
        magnitude = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        mask = magnitude.point([255 if i > tolerance else 0 for i in range(256)])
        percent = 100 * mask.histogram()[255] / (first.width * first.height)
        marked = ImageChops.multiply(second, Pillow.new("RGB", second.size, (112, 112, 112)))
        marked.paste((255, 0, 190), (0, 0, *second.size), mask)
        path = folder / f"diff-{uuid4().hex}.png"
        marked.save(path)
        result = {"before": before, "after": after, "changed_percent": percent, "tolerance": tolerance,
                  "changed_box": mask.getbbox(), "passed": min_changed_percent <= percent <= max_changed_percent,
                  "path": str(path)}
        note(folder, "compare_frames", result)
        return image_response(result, marked)


@mcp.tool()
def close_window(run_id: str, hwnd: int | None = None) -> dict[str, Any]:
    """Request a graceful close only for the managed test window. It may show an application save dialog."""
    with load_run(run_id) as (folder, record):
        if not record["process"] or not record["process"]["launched"]:
            raise DesktopError("Only a window launched by this run can be closed through MCP.")
        host = host_for(record)
        if host:
            host.before_close(folder, record)
        result = run_native(folder, record, "close", identity(record, hwnd))
        note(folder, "close", result)
        if host:
            host.after_close(folder, record, result)
        return result


@mcp.tool()
def stop_test_tree(run_id: str, saved_or_disposable: bool) -> dict[str, Any]:
    """Force-stop the isolated process tree for a saved or disposable test. Does not close attached windows."""
    if not saved_or_disposable:
        raise DesktopError("Save the test data or confirm the test instance is disposable before stopping its tree.")
    with load_run(run_id) as (folder, record):
        test_job = record.get("test_job")
        if not test_job:
            raise DesktopError("This run does not own an isolated test process tree.")
        process = record["process"] or {}
        result = run_native(folder, record, "stopTestTree", snapshot(record), testJob=test_job,
                            processId=process.get("pid", 0), started=process.get("started", 0))
        note(folder, "stop_test_tree", result)
        return result


def serve_hosted(*, steps, ready, can_close, existing=(), preflight=None, release_after_close=False):
    """Run a dedicated stdio MCP. Only a trusted local host can register Python callbacks."""
    from hosted_actions import HostedActions

    if not prepared or prepared.hosted or prepared.run_id:
        raise ValueError("Set one trusted assignment before importing server")
    prepared.hosted = HostedActions(prepared, steps=steps, ready=ready, can_close=can_close,
                                    existing=existing, preflight=preflight, release_after_close=release_after_close)
    try:
        mcp.run(transport="stdio")
    finally:
        prepared.hosted.stack.close()
        native.stop()


def main():
    parser = argparse.ArgumentParser(description="WinTab Visual Tests MCP server")
    parser.add_argument("--listen-port", type=int, help="Run independently on IPv4 loopback.")
    args = parser.parse_args()
    if args.listen_port is None:
        mcp.run(transport="stdio")
        return
    if os.name != "nt" or not 0 <= args.listen_port <= 65535:
        parser.error("--listen-port requires Windows and a port from 0 to 65535.")

    from local_owner import TOKEN_ENV, serve

    # Keep the token out of the environment inherited by the worker and test apps.
    token = os.environ.pop(TOKEN_ENV, "")
    try:
        serve(mcp, args.listen_port, token)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    finally:
        native.stop()


if __name__ == "__main__":
    main()

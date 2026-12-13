"""A single application assigned by the trusted parent of a dedicated MCP process.

No discovery in project files, no persistent registry, no tool for creating or editing
launch permissions. The parent supplies an independently verified disposable configuration.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from desktop_backend import DesktopError, ROOT
from parallel_peer import ParallelPeer, PeerWatch
from reports import startup_conflict
from service_binding import PID_ENV, PIPE_ENV, ExchangePlan, ServiceBinding, ServiceOwner

ENV = "WINTAB_VISUAL_PREPARED"
OPEN = "launch_prepared_application"
PUBLIC = {"list_desktops", "read_report", OPEN}
RUN_TOOLS = {
    "run_status", "pause_for_review", "resume_run", "windows", "inspect_controls",
    "start_window_show_watch", "window_show_events", "capture", "compare_frames", "close_window",
}


class Assignment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    name: str = Field(pattern=r"^[\p{L}\p{N}][\p{L}\p{N} _.-]{0,62}$")
    ticket: UUID
    desktop_id: UUID
    expires_at: int = Field(gt=0)
    executable: str
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    verified_disposable: bool
    verified_isolated_inputs: bool
    test_service: ServiceOwner | None = None
    test_exchange: ExchangePlan | None = None
    verified_parallel_peer: ParallelPeer | None = None
    arguments: list[str] | None = Field(default=None, max_length=60)
    working_directory: str | None = None
    window_class: str | None = None
    hidden_window_min_size: tuple[int, int] | None = None
    environment: dict[str, str] | None = Field(default=None, max_length=32)
    clear_environment_prefixes: list[str] | None = Field(default=None, max_length=16)
    cpu_limit_percent: int | None = Field(default=None, ge=1, le=100)
    wait_seconds: int = Field(default=15, ge=2, le=35)
    appcontainer: bool = False
    block_child_processes: bool = False
    less_privileged_appcontainer: bool = False
    enable_native_edit_actions: bool = False
    verified_native_combos: list[int] | None = Field(default=None, max_length=32)
    verified_uia_buttons: list[str] | None = Field(default=None, max_length=32)
    private_action_queue: bool = False
    pause_on_external_focus: bool = False

    def launch_options(self):
        return self.model_dump(exclude={"name", "ticket", "desktop_id", "expires_at", "sha256",
                                        "verified_disposable", "verified_isolated_inputs", "test_service", "test_exchange",
                                        "verified_parallel_peer"})


@contextmanager
def _checked_image(executable, digest):
    """Hold a shared-read-only file handle from the hash check through launch."""
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt

    path = Path(executable)
    if not path.is_absolute() or path.suffix.casefold() != ".exe" or path.resolve(strict=True) != path:
        raise DesktopError("Проверьте полный путь к тестовому EXE.")
    kernel = c.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)
    if handle == w.HANDLE(-1).value:
        raise DesktopError("Не удалось открыть тестовый EXE для проверки.")
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        kernel.CloseHandle(w.HANDLE(handle))
        raise
    with os.fdopen(fd, "rb") as image:
        if hashlib.file_digest(image, "sha256").hexdigest() != digest:
            raise DesktopError("Файл приложения изменился. Запуск отменён.")
        yield


class PreparedLaunch:
    def __init__(self, spec):
        self.spec = spec
        self.run_id = None
        self.binding = None
        self.peer = None
        self.hosted = None
        self.exchange = None
        self.claim = ROOT / ".prepared" / (spec.ticket.hex + ".used")
        self.actions = []
        if spec.enable_native_edit_actions:
            self.actions.extend(["list_native_edits", "replace_native_edit_text"])
        if spec.verified_native_combos:
            self.actions.append("select_native_combo_item")
        if spec.verified_uia_buttons:
            self.actions.append("invoke_uia_button")
        if spec.private_action_queue:
            self.actions.extend(["adapter_actions", "act"])

    @classmethod
    def from_environment(cls):
        source = os.environ.pop(ENV, None)
        if source is None:
            return None
        try:
            spec = Assignment.model_validate_json(source)
        except ValidationError:
            raise ValueError("Invalid WinTab assignment. Check the trusted launcher.") from None
        if not spec.verified_disposable or not spec.verified_isolated_inputs or spec.name.strip() != spec.name:
            raise ValueError("A disposable test with verified background startup and isolated inputs is required.")
        if spec.test_service and any(k.upper() in (PIPE_ENV, PID_ENV) for k in spec.environment or {}):
            raise ValueError("The test service address and owner are managed by the server.")
        if spec.test_exchange:
            plan = spec.test_exchange
            if (not spec.test_service or spec.ticket.version != 4 or not spec.enable_native_edit_actions
                    or spec.private_action_queue or spec.verified_native_combos or spec.verified_uia_buttons
                    or spec.appcontainer or spec.block_child_processes or spec.less_privileged_appcontainer
                    or plan.client_variable.upper().startswith("WINTAB_")
                    or any(k.upper() == plan.client_variable.upper() for k in spec.environment or {})
                    or len(set(plan.requests)) != len(plan.requests)):
                raise ValueError("Expected a single disposable edit test with an independent service and private channel.")
        if spec.verified_parallel_peer:
            peer = spec.verified_parallel_peer
            if (not spec.test_exchange or not spec.test_service or spec.pause_on_external_focus
                    or len({peer.application.pid, peer.service.pid, spec.test_service.pid}) != 3
                    or peer.profile_variable not in (spec.environment or {})
                    or peer.profile_variable.upper().startswith("WINTAB_")):
                raise ValueError("Expected one verified application, separate profiles and independent services.")
        return cls(spec)

    def bind_service(self):
        if self.spec.test_service is None:
            return
        if self.spec.verified_parallel_peer:
            try:
                self.peer = PeerWatch(self.spec)
            except Exception:
                raise DesktopError("Не подтверждены исходный экземпляр, его служба или отдельный профиль. "
                                   "Тестовый процесс не создан. Не повторяйте запуск.") from None
        try:
            plan = self.spec.test_exchange
            service = ServiceBinding(self.spec.test_service, self.spec.ticket,
                                     destination=plan.destination if plan else None)
            try:
                service.check()
                if plan:
                    from prepared_exchange import PreparedExchange
                    self.exchange = PreparedExchange(plan, self.spec.ticket, service, peer=self.peer)
            except BaseException:
                service.close()
                raise
        except Exception:
            if self.peer:
                self.peer.close()
            raise DesktopError("Не удалось подтвердить владельца тестовой очереди. EXE не запущен. "
                               "Не повторяйте запуск и не меняйте адрес.") from None
        self.binding = service

    def check_action(self):
        if self.spec.test_service is None:
            return
        try:
            if self.binding is None:
                raise OSError("Unbound")
            self.binding.check()
        except OSError:
            raise DesktopError("Владелец тестовой очереди не подтверждён. Действие отменено до ввода. "
                               "Дальнейшие команды изменения заблокированы. Проверьте run_status.") from None

    def visible(self, tool):
        if self.hosted:
            return tool in PUBLIC or tool in {"act", "adapter_actions", "capture", "compare_frames",
                "pause_for_review", "resume_run", "run_status", "close_window"}
        return tool in PUBLIC or tool in RUN_TOOLS or tool in self.actions

    def allowed(self, tool, args):
        if tool == OPEN:
            return set(args) == {"name"}
        if self.hosted and ({"hwnd", "parameters", "wait_seconds"} & args.keys()
                            or args.get("backend") == "print_window"):
            return False
        return tool in PUBLIC or (self.visible(tool) and self.run_id is not None
                                  and args.get("run_id") == self.run_id)

    def open(self, name, begin, launch):
        spec = self.spec
        if name != spec.name:
            raise DesktopError("Приложение не назначено этому тестовому сеансу.")
        if time.time() >= spec.expires_at:
            raise DesktopError("Разрешение на запуск истекло.")
        self.claim.parent.mkdir(parents=True, exist_ok=True)
        try:
            # One attempt across all MCP sessions using the same test root.
            with self.claim.open("x", encoding="ascii") as marker:
                marker.write(str(int(time.time())))
        except FileExistsError:
            raise DesktopError("Запуск уже запрошен. Проверьте состояние исходного теста.") from None
        with _checked_image(spec.executable, spec.sha256):
            self.bind_service()
            if time.time() >= spec.expires_at:
                raise DesktopError("Разрешение на запуск истекло.")
            run = begin(label=spec.name, desktop_id=spec.desktop_id)
            self.run_id = run["run_id"]
            try:
                result = launch(run_id=self.run_id, background_start_confirmed=True,
                                require_offscreen_start=True, isolate_process_tree=True,
                                **spec.launch_options())
            except Exception as error:
                # Do not expose launch arguments, environment or nested tool errors.
                details = error.details if isinstance(error, DesktopError) else None
                conflict = startup_conflict(details)
                if conflict:
                    raise DesktopError(f"{conflict} Тест {self.run_id}.") from None
                if not isinstance(details, dict) or details.get("kind") != "startup_exit":
                    details = None
                raise DesktopError(f"Запуск не подтверждён. Проверьте run_status для теста {self.run_id}.",
                                   details=details) from None
        if self.binding:
            result["test_service_pid"] = self.binding.owner.pid
            if self.exchange:
                result["test_exchange"] = self.exchange.status()
            # The first request may happen before the window exists. Detect a
            # replacement during startup without losing access to the live run.
            if not result.get("ExternalReview"):
                try:
                    self.binding.check()
                    if self.peer and not self.peer.intact():
                        self.binding.refused = True
                        raise OSError("Peer changed during launch")
                except OSError:
                    result["test_service_refused"] = True
        if self.peer and not result.get("test_service_refused"):
            result["parallel_peer_verified"] = True
        return {**result, "run_id": self.run_id, "position": run["position"],
                "desktop_name": run["desktop_name"], "application": spec.name,
                "test_owner_verified_isolation": spec.verified_isolated_inputs,
                "prepared_actions": [] if result.get("test_service_refused") else self.actions}

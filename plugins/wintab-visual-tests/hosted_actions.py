"""Finite actions registered in memory by the trusted Python host of a dedicated stdio server."""
import asyncio
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
import re
import time
from typing import Callable

from anyio import CancelScope

from desktop_backend import DesktopError, identity, native, note, read_run, run_native, save, snapshot
from review_hold import review_held, review_hold_path, visit_hold_path
from service_binding import ProcessPin, ServiceOwner


class PreflightRefused(Exception):
    """Only public reason codes can appear in the report. Never forward a callback exception."""


@dataclass(frozen=True)
class TestWindow:
    run_id: str
    pid: int
    started: int
    hwnd: int
    desktop: str
    pause: Path
    visit: Path
    check: Callable[[], None]


class HostedActions:
    """Callbacks are installed by a trusted local process, never by MCP or an environment string."""

    def __init__(self, assignment, *, steps, ready, can_close, existing=(), preflight=None,
                 release_after_close=False):
        spec = assignment.spec
        if (assignment.run_id or assignment.actions or spec.test_service or spec.verified_parallel_peer
                or spec.pause_on_external_focus or not spec.working_directory):
            raise ValueError("Expected a fresh dedicated assignment with no other action interface")
        self.steps = tuple(steps.items())
        if (not 1 <= len(self.steps) <= 16 or not callable(ready) or not callable(can_close)
                or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key) or not callable(fn)
                       for key, fn in self.steps)):
            raise ValueError("Supply named actions and two window checks")
        self.existing = tuple(existing)
        if (len(self.existing) > 128 or any(not isinstance(s, ServiceOwner) for s in self.existing)
                or len({s.pid for s in self.existing}) != len(self.existing)
                or (self.existing and not callable(preflight))):
            raise ValueError("Parallel startup requires a verified set of existing processes and a preflight")
        self.preflight = preflight
        self.ready = ready
        self.can_close = can_close
        if release_after_close and spec.appcontainer:
            raise ValueError("Use the default AppContainer lifetime")
        self.release_after_close = release_after_close is True and spec.verified_disposable
        self.index = 0
        self.phase = "waiting"
        self.bound = None
        self.stack = ExitStack()

    def before_launch(self):
        try:
            if self.phase != "waiting":
                raise ValueError
            self.phase = "starting"
            if self.preflight is not None and self.preflight() is not True:
                raise ValueError
            try:
                for owner in self.existing:
                    self.stack.callback(ProcessPin(owner).close)
            except OSError:
                raise PreflightRefused("peer_changed") from None
        except Exception as error:
            self.phase = "stopped"
            self.stack.close()
            reason = error.args[0] if isinstance(error, PreflightRefused) and error.args else None
            if reason not in ("peer_changed", "foreground", "memory", "profile", "runtime"):
                reason = "host_preflight"
            raise DesktopError("Проверка условий запуска не пройдена. Тестовый процесс не создан.",
                               details={"kind": "startup_conflict", "reason": reason}) from None
        if not self.existing:
            return {}
        return {"existingPids": [s.pid for s in self.existing], "existingTimes": [s.created for s in self.existing]}

    def status(self, *, held=False):
        pending = []
        if not held and self.phase == "ready" and self.index < len(self.steps):
            pending = [self.steps[self.index][0]]
        phase = "paused" if held and self.phase in ("ready", "finished", "running") else self.phase
        return {"phase": phase, "actions": pending, "completed": self.index,
                "total": len(self.steps)}

    @staticmethod
    def _identity(record):
        proc = record["process"]
        return (record["run_id"], proc["pid"], proc["started"], proc["hwnd"], record["desktop"], record["test_job"])

    def _window(self, folder, record):
        proc = record.get("process")
        watch = record.get("review_watch")
        hold = review_hold_path(folder, record)
        if (not proc or not proc.get("launched") or not proc.get("hosted_actions") or not watch
                or not record.get("test_job") or not hold or self._identity(record) != self.bound):
            raise DesktopError("Не подтверждено исходное окно теста.")
        visit = visit_hold_path(folder, record)

        def check():
            if (record["state"] != "ready" or review_held(folder, record)
                    or not native.call("reviewWatchAlive", **watch)):
                raise DesktopError("Действие остановлено. Проверьте run_status.")
            current = read_run(folder)
            if (current.get("review_epoch") != record.get("review_epoch")
                    or current.get("process") != proc or current.get("test_job") != record.get("test_job")
                    or current["state"] != "ready" or current["desktop"] != record["desktop"]
                    or current["active"] != record["active"]):
                raise DesktopError("Условия запуска изменились. Действие остановлено.")
            run_native(folder, record, "verify", identity(record))
            if hold.exists() or visit.exists():
                raise DesktopError("Тест на паузе.")

        check()
        return TestWindow(*self.bound[:5], hold, visit, check)

    def bind(self, folder, record, launch):
        try:
            win = launch["Window"]
            if (self.phase != "starting" or not launch["OffscreenStartVerified"]
                    or not launch["ForegroundPreserved"] or launch.get("ExternalReview")
                    or win["ProcessId"] != launch["LaunchProcessId"] or win["Desktop"] != record["desktop"]):
                raise ValueError
            self.bound = self._identity(record)
            self.stack.close()
            window = self._window(folder, record)
            if self.ready(window) is not True:
                raise ValueError
            window.check()
        except Exception:
            self.phase = "stopped"
            raise DesktopError("Готовность нового окна не подтверждена. Проверьте run_status. Не повторяйте запуск.") from None
        self.phase = "ready"
        return self.status()

    def _apply(self, folder, record, name):
        if name not in self.status()["actions"]:
            raise DesktopError("Действие недоступно. Проверьте adapter_actions. Не повторяйте выполненный шаг.")
        window = self._window(folder, record)
        # Consume the permission before passing control to the adapter, even on a lost response.
        self.phase = "running"
        try:
            note(folder, "hosted_request", {"action":name})
            window.check()
            if self.steps[self.index][1](window) is not True:
                raise ValueError
            window.check()
        except Exception:
            self.phase = "uncertain"
            note(folder, "hosted_uncertain", {"action":name})
            raise DesktopError("Результат действия не подтверждён. Не повторяйте его. Проверьте снимок и run_status.") from None
        self.index += 1
        self.phase = "ready" if self.index < len(self.steps) else "finished"
        result = {"action":name,"ok":True,"hosted":self.status()}
        note(folder, "act", result)
        return result

    async def perform(self, folder, record, name):
        task = asyncio.create_task(asyncio.to_thread(self._apply, folder, record, name))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            try:
                hold = review_hold_path(folder, record)
                if hold:
                    hold.touch(exist_ok=True)
            finally:
                with CancelScope(shield=True):
                    try:
                        await asyncio.shield(task)
                    except DesktopError:
                        pass
            raise

    def before_close(self, folder, record):
        if self.phase != "finished":
            raise DesktopError("Окно оставлено открытым. Проверьте run_status и доступные действия.")
        try:
            window = self._window(folder, record)
            for _ in range(2):
                window.check()
                if self.can_close(window) is not True:
                    raise ValueError
            window.check()
        except Exception:
            raise DesktopError("Закрытие не разрешено. Проверьте черновик, активные операции и состояние окна.") from None
        self.phase = "closing"

    def after_close(self, folder, record, result):
        """Only for an explicitly disposable host whose GUI leaves a tray process behind."""
        if not self.release_after_close:
            return
        if (self.phase != "closing" or not result.get("CloseRequested") or self.bound != self._identity(record)
                or (result["ProcessId"], result["Hwnd"]) != (self.bound[1], self.bound[3])):
            raise DesktopError("Не подтверждено окно после закрытия. Проверьте run_status.")
        pid, started = self.bound[1:3]
        scope = dict(testJob=self.bound[-1], processId=pid, started=started)
        # Allow graceful exit. Two consecutive window enumerations must find no remaining UI.
        empty = 0
        for _ in range(12):
            time.sleep(.2)
            current = read_run(folder)
            if (self._identity(current) != self.bound or current["review_epoch"] != record["review_epoch"]
                    or current["state"] != "ready" or review_held(folder, current)):
                return
            windows = run_native(folder, record, "ownedWindows", snapshot(record), **scope)
            if windows["Windows"] or windows["UnplacedWindows"]:
                empty = 0
            else:
                empty += 1
        if empty < 2:
            return
        release = run_native(folder, record, "stopTestTree", snapshot(record), **scope)
        note(folder, "release_disposable", release)
        for _ in range(30):
            tree = native.call("testTreeStatus", testJob=self.bound[-1], appContainer=False, release=True)
            if tree["count"] == 0:
                self.phase = "closed"
                result.update(test_tree_processes=0, stopped_disposable=release["StopRequested"])
                if tree["resources"] is not None:
                    record["final_test_resources"] = tree["resources"]
                    save(folder, record)
                    result["test_resources"] = tree["resources"]
                note(folder, "hosted_closed", result)
                return
            time.sleep(.1)

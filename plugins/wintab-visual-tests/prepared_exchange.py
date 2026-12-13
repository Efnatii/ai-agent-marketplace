"""One synchronous GUI edit and one strictly ordered exchange with an independent test service."""
from concurrent.futures import ThreadPoolExecutor, wait
import ctypes
from ctypes import wintypes
from hashlib import sha256
from uuid import UUID
import winreg

import pywintypes
import win32api
import win32con
import win32security

from desktop_backend import DesktopError, read_run
from review_hold import review_held
from service_binding import service_identity
from service_channel import TestServiceChannel
from service_pipe import ServiceRefused


def _owner_security():
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        user, _ = win32security.GetTokenInformation(token, win32security.TokenUser)
    finally:
        token.Close()
    acl = win32security.ACL()
    acl.AddAccessAllowedAce(win32security.ACL_REVISION, win32con.GENERIC_ALL, user)
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR.SetSecurityDescriptorDacl(True, acl, False)
    attrs.bInheritHandle = False
    return attrs


def _allowed(folder, record):
    # Called from the receiver while the edit may be waiting in the GUI thread.
    # Do not call back into the worker that is delivering the edit.
    current = read_run(folder)
    if (current["state"] != "ready" or review_held(folder, current)
            or any(current.get(key) != record.get(key) for key in
                   ("run_id", "review_epoch", "process", "desktop", "active", "test_job"))):
        return False
    key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
        active = winreg.QueryValueEx(handle, "CurrentVirtualDesktop")[0]
        desktops = winreg.QueryValueEx(handle, "VirtualDesktopIDs")[0]
    target = UUID(record["desktop"]).bytes_le
    if (active != UUID(record["active"]).bytes_le or target == active or len(desktops) % 16
            or target not in (desktops[i:i+16] for i in range(0, len(desktops), 16))):
        return False
    pid = wintypes.DWORD()
    proc = record["process"]
    thread = ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(proc["hwnd"]), ctypes.byref(pid))
    return bool(thread and pid.value == proc["pid"] and not review_held(folder, current))


class PreparedExchange:
    def __init__(self, plan, ticket, owner, *, peer=None):
        self.plan = plan
        self.owner = owner
        self.peer = peer
        self.state = "waiting"
        # Keep the first, exclusive server instance reserved even after a failure.
        # The client must never have a reason to look up a replacement endpoint.
        self.channel = TestServiceChannel(plan.client_prefix, _owner_security(), ticket=ticket)
        if self.channel.address.casefold() == owner.address.casefold():
            raise ValueError("A separate client channel is required")

    def status(self):
        return dict(state=self.state, service_pid=self.owner.owner.pid,
                    expected=len(self.plan.requests),
                    replies=sum(int(r["confirmed"]) for r in self.channel.records))

    def require_unused(self):
        if self.state != "waiting":
            raise DesktopError("Попытка уже использована. Проверьте снимок и run_status. Не повторяйте ввод.")

    def edit(self, folder, record, text, action):
        # The caller holds this run's exclusive lock. Mark the attempt before
        # creating a receiver or touching the control, including on failure.
        self.require_unused()
        if sha256(text.encode("utf-8")).hexdigest() != self.plan.text_sha256:
            raise DesktopError("Текст не совпадает с заданием организатора. Ввод не выполнен.")
        self.state = "refused"

        def allowed():
            return (self.peer is None or self.peer.intact()) and _allowed(folder, record)

        proc = record["process"]
        client = None
        try:
            client = win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_QUERY_LIMITED_INFORMATION,
                                          False, proc["pid"])
            identity = service_identity(int(client))
            if (identity.pid != proc["pid"] or identity.created + 504911232000000000 != proc["started"]
                    or not allowed()):
                raise ServiceRefused("Client identity changed or permission withdrawn")
            self.channel.require_idle()
            self.owner.check()
            endpoint = self.owner.process_handle()
        except Exception:
            if client is not None:
                client.Close()
            raise DesktopError("Окно или канал не прошли проверку. Ввод отменён. Не повторяйте попытку.") from None
        checks = [lambda frame, expected=h: sha256(frame).hexdigest() == expected for h in self.plan.requests]
        try:
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.state = "running"
                work = pool.submit(self.channel.exchange, client, endpoint, self.owner.address,
                                   allowed, checks, 5000)
                try:
                    if not allowed():
                        raise DesktopError("Изменились условия теста. Ввод отменён. Не повторяйте попытку.")
                    result = action()
                    # The field can change even if the request is refused or a
                    # reply is lost. Classify the final worker outcome below.
                    wait((work,), timeout=3)
                finally:
                    self.channel.cancel()
                    error = work.exception()
                    if error is None:
                        self.state = "exchanged"
                    elif isinstance(error, ServiceRefused):
                        self.state = "partial" if self.status()["replies"] else "refused"
                    else:
                        self.state = "unknown"
        finally:
            client.Close()
        return {**result, "test_exchange": self.status()}

"""A disposable local service named by the assignment, never by tool arguments.

The organizer obtains the service identity from its own process handle. The MCP
keeps that process object referenced for the lifetime of the dedicated server.
Connections for verification are closed without sending any application data.
"""
import ctypes as c
from ctypes import wintypes as w
import re
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

PIPE_ENV = "WINTAB_VISUAL_SERVICE_PIPE"
PID_ENV = "WINTAB_VISUAL_SERVICE_PID"


class ServiceOwner(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    pid: int = Field(gt=0, le=0xFFFFFFFF)
    created: int = Field(gt=0, le=0x7FFFFFFFFFFFFFFF)


Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class ExchangePlan(BaseModel):
    """Private organizer input. No payload, reply or destination in the MCP tool schema."""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)
    destination: str = Field(pattern=r"^\\\\\.\\pipe\\[a-zA-Z0-9._-]{1,240}$")
    client_prefix: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,100}$")
    client_variable: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,80}_PIPE$")
    text_sha256: Digest
    requests: tuple[Digest, ...] = Field(min_length=1, max_length=64)


def service_address(ticket: UUID) -> str:
    """Reserve this exact address in the test service before starting MCP."""
    return r"\\.\pipe\WinTabVisualTests.Service." + ticket.hex


def _kernel():
    k = c.WinDLL("kernel32", use_last_error=True)
    k.GetProcessId.argtypes = [w.HANDLE]
    k.GetProcessId.restype = w.DWORD
    k.GetProcessTimes.argtypes = [w.HANDLE] + [c.POINTER(w.FILETIME)] * 4
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k.WaitForSingleObject.restype = w.DWORD
    k.CloseHandle.argtypes = [w.HANDLE]
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.GetNamedPipeServerProcessId.argtypes = [w.HANDLE, c.POINTER(w.DWORD)]
    return k


def service_identity(handle: int) -> ServiceOwner:
    """Use a live process handle held by the organizer, never a PID learned from a pipe."""
    k = _kernel()
    pid = k.GetProcessId(handle)
    times = [w.FILETIME() for _ in range(4)]
    if not pid or not k.GetProcessTimes(handle, *(c.byref(t) for t in times)):
        raise OSError("Cannot identify the test service process")
    if k.WaitForSingleObject(handle, 0) != 258:  # WAIT_TIMEOUT
        raise OSError("The test service is not running")
    return ServiceOwner(pid=pid, created=(times[0].dwHighDateTime << 32) | times[0].dwLowDateTime)


class ProcessPin:
    """Keep the original process object referenced without reading its memory or sending it commands."""

    def __init__(self, owner: ServiceOwner):
        self.owner = owner
        self._api = _kernel()
        self._process = self._api.OpenProcess(0x101000, False, owner.pid)
        if not self._process:
            raise OSError("Cannot open the assigned test service")
        try:
            if service_identity(self._process) != owner:
                raise OSError("Stale test service identity")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self._process:
            self._api.CloseHandle(self._process)
            self._process = None

    def alive(self):
        return bool(self._process and self._api.WaitForSingleObject(self._process, 0) == 258)


class ServiceBinding(ProcessPin):
    """One ticket and one live owner. A failed check is permanent for this session."""

    def __init__(self, owner: ServiceOwner, ticket: UUID, *, destination=None):
        if destination is not None and not re.fullmatch(r"\\\\\.\\pipe\\[a-zA-Z0-9._-]{1,240}", destination):
            raise ValueError("Expected a local test endpoint")
        self.address = destination or service_address(ticket)
        self.refused = False
        super().__init__(owner)

    def process_handle(self):
        if self.refused or not self.alive():
            raise OSError("No verified service process")
        return self._process

    def check(self):
        if self.refused or not self.alive():
            self.refused = True
            raise OSError("Test service unavailable")
        # FILE_WRITE_DATA | SYNCHRONIZE, OPEN_EXISTING, SECURITY_IDENTIFICATION.
        # Never pass an inherited handle, never submit a message or retry a busy pipe.
        pipe = self._api.CreateFileW(self.address, 0x100002, 0, None, 3, 0x110000, None)
        if pipe == w.HANDLE(-1).value:
            self.refused = True
            raise OSError("Test queue unavailable")
        try:
            pid = w.DWORD()
            if (not self._api.GetNamedPipeServerProcessId(pipe, c.byref(pid))
                    or pid.value != self.owner.pid or not self.alive()):
                self.refused = True
                raise OSError("Unexpected test queue owner")
        finally:
            self._api.CloseHandle(pipe)

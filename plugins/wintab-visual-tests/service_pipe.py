"""Opt-in Windows message-pipe client for a test adapter's downstream service.

Pass the handle of the independently verified service process, never an identity
learned from the pipe. Requires pywin32 in the adapter, not in the MCP server.
"""
import re
from threading import Lock

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32process
import winerror


class ServiceRefused(RuntimeError):
    """No request was submitted."""


class ServiceOutcomeUnknown(RuntimeError):
    """The service may have applied the command. Do not retry."""


class ServicePipe:
    """One local endpoint, one pinned process and at most one outstanding call."""

    def __init__(self, process_handle, address, permitted):
        if not re.fullmatch(r"\\\\\.\\pipe\\[a-zA-Z0-9._-]{1,240}", address):
            raise ValueError("Expected one local test pipe name")
        if not callable(permitted):
            raise TypeError("Provide the run's current permission check")
        self._lock = Lock()
        self._address = address
        self._permitted = permitted
        here = win32api.GetCurrentProcess()
        self._owner = win32api.DuplicateHandle(
            here, process_handle, here,
            win32con.SYNCHRONIZE | win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, 0)
        try:
            self._pid = win32process.GetProcessId(self._owner)
            self._alive()
        except BaseException:
            self._retire()
            raise

    @property
    def pid(self):
        return self._pid

    def _retire(self):
        handle, self._owner = self._owner, None
        if handle is not None:
            handle.Close()

    def close(self):
        with self._lock:
            self._retire()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _alive(self):
        if (self._owner is None or
                win32event.WaitForSingleObject(self._owner, 0) != win32event.WAIT_TIMEOUT):
            self._retire()
            raise ServiceRefused("Test service exited or binding closed. Verify a new launch.")

    def _authorize(self):
        if self._permitted() is not True:
            raise ServiceRefused("The test did not authorize this request")
        self._alive()

    def call(self, frame: bytes, *, timeout_ms=3000, max_reply=65536) -> bytes:
        """Submit once. Treat transport failure after submission as indeterminate."""
        if not isinstance(frame, bytes) or not 1 <= len(frame) <= 1048576:
            raise ValueError("Expected a nonempty bytes message up to 1 MiB")
        if type(timeout_ms) is not int or not 1 <= timeout_ms <= 30000:
            raise ValueError("Expected a timeout of 1–30000 ms")
        if type(max_reply) is not int or not 1 <= max_reply <= 1048576:
            raise ValueError("Expected a reply limit of 1–1048576 bytes")
        if not self._lock.acquire(blocking=False):
            raise ServiceRefused("A request is in progress. Nothing queued.")
        try:
            self._authorize()
            try:
                pipe = win32file.CreateFile(
                    self._address, win32con.GENERIC_READ | win32con.GENERIC_WRITE, 0, None,
                    win32con.OPEN_EXISTING, win32con.FILE_FLAG_OVERLAPPED |
                    win32con.SECURITY_SQOS_PRESENT | win32file.SECURITY_IDENTIFICATION, None)
            except pywintypes.error as exc:
                raise ServiceRefused(f"Cannot connect to test service (Windows {exc.winerror})") from exc
            try:
                win32pipe.SetNamedPipeHandleState(pipe, win32pipe.PIPE_READMODE_MESSAGE, None, None)
                buffer = win32file.AllocateReadBuffer(max_reply)
                operation = pywintypes.OVERLAPPED()
                operation.hEvent = win32event.CreateEvent(None, True, False, None)
                self._authorize()
                actual = win32pipe.GetNamedPipeServerProcessId(pipe)
                if actual != self._pid:
                    self._retire()
                    raise ServiceRefused(f"Unexpected service PID {actual}, expected {self._pid}. Binding closed.")
                self._alive()
                try:
                    return _transact(pipe, frame, buffer, operation, timeout_ms)
                except BaseException as exc:
                    self._retire()
                    if not isinstance(exc, Exception):
                        raise
                    raise ServiceOutcomeUnknown(
                        "Response not confirmed. Binding closed. Check the effect before any further action."
                    ) from exc
            except pywintypes.error as exc:
                self._retire()
                raise ServiceRefused(f"Cannot verify service (Windows {exc.winerror})") from exc
            finally:
                pipe.Close()
        finally:
            self._lock.release()


def _transact(pipe, frame, buffer, operation, timeout_ms):
    status, data = win32pipe.TransactNamedPipe(pipe, frame, buffer, operation)
    if status == 0:
        return bytes(data)
    if status != winerror.ERROR_IO_PENDING:
        raise OSError(status, "Incomplete service reply")
    try:
        if win32event.WaitForSingleObject(operation.hEvent, timeout_ms) != win32event.WAIT_OBJECT_0:
            raise TimeoutError("Test service reply timed out")
    except BaseException:
        # Only this thread submitted I/O on this handle. Retain the OVERLAPPED
        # and both buffers until Windows has completed or cancelled the I/O.
        try:
            win32file.CancelIo(pipe)
        finally:
            try:
                win32file.GetOverlappedResult(pipe, operation, True)
            except pywintypes.error:
                pass
        raise
    size = win32file.GetOverlappedResult(pipe, operation, False)
    return bytes(buffer[:size])

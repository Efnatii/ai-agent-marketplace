"""Local test fixture for clients that take an explicit test pipe at startup.
Opt in on a new endpoint only. Both endpoints need independently held process handles.
"""
from hashlib import sha256
import re
from threading import Lock
from uuid import UUID, uuid4

import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32pipe
import win32process
import winerror

from service_pipe import ServiceOutcomeUnknown, ServicePipe, ServiceRefused

LIMIT = 1024 * 1024


def _operation():
    operation = pywintypes.OVERLAPPED()
    operation.hEvent = win32event.CreateEvent(None, True, False, None)
    return operation


def _finish(handle, status, operation, milliseconds, cancelled):
    if status not in (0, winerror.ERROR_IO_PENDING):
        raise OSError(status, "Incomplete local message")
    if status:
        try:
            wake = win32event.WaitForMultipleObjects((cancelled, operation.hEvent), False, milliseconds)
            if wake != win32event.WAIT_OBJECT_0 + 1:
                raise TimeoutError("Test channel cancelled or expired")
        except BaseException:
            try:
                win32file.CancelIo(handle)
            finally:
                try:
                    win32file.GetOverlappedResult(handle, operation, True)
                except pywintypes.error:
                    pass
            raise
    return win32file.GetOverlappedResult(handle, operation, False)


class TestServiceChannel:
    """Reserve one fresh local name. Serve only the explicit, finite sequence of approved frames."""

    def __init__(self, prefix, security, *, ticket=None):
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}", prefix) or security is None:
            raise ValueError("A local prefix and a test-user ACL are required")
        if ticket is not None and (not isinstance(ticket, UUID) or ticket.version != 4):
            raise ValueError("A fresh random ticket is required")
        self.token = (ticket or uuid4()).hex
        self.address = r"\\.\pipe" + "\\" + prefix + self.token[:20]
        self._stop = win32event.CreateEvent(None, True, False, None)
        self._lock = Lock()
        self._used = False
        self.records = []
        self._listener = win32pipe.CreateNamedPipe(
            self.address, win32pipe.PIPE_ACCESS_DUPLEX | win32con.FILE_FLAG_OVERLAPPED | 0x80000,
            win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_REJECT_REMOTE_CLIENTS,
            1, LIMIT, LIMIT, 1000, security)

    def __enter__(self):
        return self

    def cancel(self):
        win32event.SetEvent(self._stop)

    def require_idle(self):
        """A pre-existing client cannot supply the authorized action's first frame."""
        try:
            win32pipe.GetNamedPipeClientProcessId(self._listener)
        except pywintypes.error as exc:
            if exc.winerror == winerror.ERROR_NOT_FOUND:
                return
        raise ServiceRefused("The test pipe is already connected or its idle state is unknown")

    def __exit__(self, *_):
        self.cancel()
        with self._lock:
            self._listener.Close()

    def _connect(self, milliseconds):
        op = _operation()
        try:
            status = win32pipe.ConnectNamedPipe(self._listener, op)
        except pywintypes.error as e:
            if e.winerror != winerror.ERROR_PIPE_CONNECTED:
                raise
            return
        if status != winerror.ERROR_PIPE_CONNECTED:
            _finish(self._listener, status, op, milliseconds, self._stop)

    def _read(self, capacity):
        op = _operation()
        status, data = win32file.ReadFile(self._listener, capacity, op)
        n = _finish(self._listener, status, op, 2500, self._stop)
        return bytes(data[:n])

    def _reply(self, data):
        op = _operation()
        status, _ = win32file.WriteFile(self._listener, data, op)
        if _finish(self._listener, status, op, 2500, self._stop) != len(data):
            raise ServiceOutcomeUnknown("Incomplete reply to the test process")
        # A fresh connection per transaction. Wait for the peer to close; never
        # disconnect immediately after WriteFile or perform a blocking flush.
        try:
            self._read(1)
        except pywintypes.error as e:
            if e.winerror in (winerror.ERROR_NO_DATA, winerror.ERROR_BROKEN_PIPE):
                return
            raise
        raise ServiceOutcomeUnknown("Expected this test connection to close")

    def exchange(self, client_handle, service_handle, destination, permitted, checks, first_timeout_ms=15000):
        checks = tuple(checks)
        if type(first_timeout_ms) is not int or first_timeout_ms <= 0 or first_timeout_ms > 300000:
            raise ValueError("Provide a bounded first connection wait")
        if not 1 <= len(checks) <= 64 or not all(callable(c) for c in checks):
            raise ValueError("Supply the expected sequence of request checks")
        if not callable(permitted) or destination.casefold() == self.address.casefold():
            raise ValueError("Invalid run check or service endpoint")
        if not self._lock.acquire(blocking=False):
            raise ServiceRefused("The test channel is already in use")
        try:
            if self._used:
                raise ServiceRefused("One test sequence per endpoint")
            self._used = True
            here = win32api.GetCurrentProcess()
            peer_handle = win32api.DuplicateHandle(here, client_handle, here,
                win32con.SYNCHRONIZE | win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, 0)
            try:
                expected_pid = win32process.GetProcessId(peer_handle)

                def allowed():
                    return (win32event.WaitForSingleObject(self._stop, 0) == win32event.WAIT_TIMEOUT
                            and win32event.WaitForSingleObject(peer_handle, 0) == win32event.WAIT_TIMEOUT
                            and permitted() is True)

                with ServicePipe(service_handle, destination, allowed) as service:
                    for index, check in enumerate(checks):
                        self._connect(first_timeout_ms if index==0 else 15000)
                        record = {"expected_client":expected_pid, "expected_service":service.pid,
                                  "confirmed":False}
                        self.records.append(record)
                        try:
                            actual_pid = win32pipe.GetNamedPipeClientProcessId(self._listener)
                            record["client"] = actual_pid
                            if actual_pid != expected_pid:
                                raise ServiceRefused("Wrong test client process")
                            if not allowed():
                                raise ServiceRefused("Test was paused before reading")
                            frame = self._read(LIMIT)
                            if not frame or check(frame) is not True:
                                raise ServiceRefused("Request does not match the authorized step")
                            record["request_sha256"] = sha256(frame).hexdigest()
                            answer = service.call(frame, max_reply=LIMIT)
                            record["response_sha256"] = sha256(answer).hexdigest()
                            try:
                                self._reply(answer)
                            except Exception as e:
                                raise ServiceOutcomeUnknown("Service replied. Check the effect before retry.") from e
                            record["confirmed"] = True
                        except Exception as e:
                            record.update(error=type(e).__name__,reason=str(e))
                            raise
                        finally:
                            try:
                                win32pipe.DisconnectNamedPipe(self._listener)
                            except pywintypes.error as e:
                                if e.winerror != winerror.ERROR_PIPE_NOT_CONNECTED:
                                    raise
            finally:
                peer_handle.Close()
        finally:
            self._lock.release()

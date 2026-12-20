"""Addressed SysEx transport for one running Windows FL Studio and one dedicated port."""
from __future__ import annotations

import ctypes
import json
import os
import re
import secrets
import threading
import time
from ctypes import wintypes

import rtmidi

HEADER = b"\xf0\x7dEFN\x02"
CHUNK = 448
LIMIT = 96
VERSION = "1.2.0"
PORT = "FL Studio MCP"


class BridgeError(RuntimeError):
    """The receiver is absent or its response cannot be trusted."""


def hosts() -> list[int]:
    """Use a process snapshot, without reading any other application's command line."""
    if os.name != "nt":
        raise BridgeError("Live control requires Windows. Offline project tools are still available.")
    from ctypes import POINTER, Structure, WinDLL, byref, c_size_t, sizeof

    class Process(Structure):
        _fields_ = [
            ("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
            ("heap", c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
            ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
            ("name", wintypes.WCHAR * 260),
        ]

    kernel = WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    for func in (kernel.Process32FirstW, kernel.Process32NextW):
        func.argtypes = [wintypes.HANDLE, POINTER(Process)]
        func.restype = wintypes.BOOL
    snap = kernel.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = Process()
        entry.size = sizeof(entry)
        present = kernel.Process32FirstW(snap, byref(entry))
        result = []
        while present:
            if entry.name.casefold() in {"fl64.exe", "fl.exe", "fl64 (scaled).exe"}:
                result.append(entry.pid)
            present = kernel.Process32NextW(snap, byref(entry))
        if ctypes.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise ctypes.WinError(ctypes.get_last_error())
        return sorted(result)
    finally:
        kernel.CloseHandle(snap)


def single_host():
    pids = hosts()
    if len(pids) != 1:
        raise BridgeError("FL Studio is not running." if not pids else
                          "Multiple FL Studio processes. Live commands require one instance.")
    return pids[0]


def choose(ports):
    matches = [n for n, p in enumerate(ports) if re.fullmatch(re.escape(PORT) + r"(?: [0-9]+)?", p)]
    if len(matches) != 1:
        raise BridgeError(f"Expected one {PORT!r} port in each direction, found {len(matches)}.")
    return matches[0]


def frames(action, params, context, nonce):
    body = json.dumps({"action": action, "params": params, "context": context}, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")
    count = (len(body) + CHUNK - 1) // CHUNK
    if not 1 <= count <= LIMIT:
        raise ValueError("Too many parameters for a single MIDI request.")
    return [HEADER + b"Q" + nonce + bytes((i, count)) + body[i*CHUNK:(i+1)*CHUNK] + b"\xf7"
            for i in range(count)]


class Response:
    def __init__(self, nonce):
        self.prefix = HEADER + b"R" + nonce
        self.parts = []
        self.count = None

    def push(self, msg):
        if not msg.startswith(self.prefix):
            return None
        if not 22 <= len(msg) <= CHUNK + 22 or msg[-1] != 247:
            raise BridgeError("Invalid response envelope.")
        index, count = msg[19:21]
        if not 0 <= index < count <= LIMIT or self.count not in (None, count) or index != len(self.parts):
            raise BridgeError("Missing, duplicate or reordered response fragment.")
        self.count = count
        self.parts.append(msg[21:-1])
        if len(self.parts) < count:
            return None
        data = json.loads(b"".join(self.parts).decode("ascii"))
        if not isinstance(data, dict) or data.get("success") is not True or "error" in data:
            raise BridgeError(str(data.get("error", "Host rejected the command.")) if isinstance(data, dict)
                              else "Invalid controller response.")
        return data


class Connection:
    def __init__(self):
        self.lock = threading.Lock()

    def _exchange(self, rx, tx, action, params, timeout, context=None):
        nonce = secrets.token_hex(6).encode("ascii")
        answer = Response(nonce)
        for msg in frames(action, params, context, nonce):
            tx.send_message(list(msg))
        limit = time.monotonic() + timeout
        while time.monotonic() < limit:
            packet = rx.get_message()
            if packet is None:
                time.sleep(.002)
                continue
            data = answer.push(bytes(packet[0]))
            if data is not None:
                return data
        raise BridgeError("No matching controller response. Check the enabled FL Studio MCP input, "
                          "controller type and matching output port number. Do not replay edits.")

    def send_command(self, action, params=None, timeout=2.0):
        with self.lock:
            pid = single_host()
            rx, tx = rtmidi.MidiIn(queue_size_limit=512), rtmidi.MidiOut()
            try:
                incoming, outgoing = rx.get_ports(), tx.get_ports()
                a, b = choose(incoming), choose(outgoing)
                rx.ignore_types(sysex=False, timing=True, active_sense=True)
                rx.open_port(a)
                tx.open_port(b)
                if rx.get_ports() != incoming or tx.get_ports() != outgoing or single_host() != pid:
                    raise BridgeError("MIDI ports or FL Studio changed during connection.")
                began = time.monotonic()
                status = self._exchange(rx, tx, "status", {}, min(timeout, 1.1))
                if (status.get("version") != VERSION or status.get("protocol") != 2 or not status.get("assigned")
                        or not status.get("context")):
                    raise BridgeError("The current FL Studio controller is missing or incompatible. Check installation.")
                if single_host() != pid:
                    raise BridgeError("FL Studio changed during handshake.")
                if action == "status":
                    return dict(status, connected=True, pid=pid, input=incoming[a], output=outgoing[b],
                                roundtrip_ms=round((time.monotonic()-began)*1000, 1))
                answer = self._exchange(rx, tx, action, params or {}, timeout, status["context"])
                if single_host() != pid:
                    raise BridgeError("The host changed after dispatch. Check the effect before any new command.")
                return answer
            finally:
                try:
                    rx.close_port()
                finally:
                    tx.close_port()

    def ensure_connected(self):
        value = self.send_command("status")
        if not value.get("connected", True): raise RuntimeError(value.get("error", "not connected"))
        return value

    def get_status(self):
        return self.status()

    @property
    def is_connected(self):
        try: self.send_command("status"); return True
        except (BridgeError, OSError, RuntimeError, ValueError): return False

    def status(self):
        try:
            return self.send_command("status")
        except (BridgeError, OSError, ValueError, RuntimeError) as exc:
            return {"connected": False, "error": str(exc), "required_controller": VERSION, "port": PORT}


_connection = Connection()


def get_connection() -> Connection:
    return _connection


def reset_connection():
    return None

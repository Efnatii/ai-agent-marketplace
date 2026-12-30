"""Serve cells in CPython. The launcher's pipes carry code in and bytes out."""
import dis
import encodings
import io
import json
import os
import re
import sys
import traceback
import types
import base64
import math


def value_from_wire(x):
    tag, val = x["t"], x.get("v")
    if tag == "n": return None
    if tag == "b": return val
    if tag == "s": return base64.b64decode(val, validate=True).decode("utf8")
    if tag == "i": return int(val)
    if tag == "f": return float(val)
    if tag == "y": return base64.b64decode(val, validate=True)
    # A fresh JSON list of safe integers in this cell, never a cached user object.
    if tag == "ia": return val
    if tag == "a": return [value_from_wire(v) for v in val]
    if tag == "o": return {base64.b64decode(v["k"], validate=True).decode("utf8"): value_from_wire(v["v"]) for v in val}
    raise ValueError("Неизвестный тип Native")


def value_to_wire(data):
    room = [8192, 262144]

    def binary(b):
        room[1] -= len(b)
        if room[1] < 0:
            raise ValueError("Передайте значения больше 256 КиБ файлом")
        return base64.b64encode(b).decode("ascii")

    def visit(x, level):
        room[0] -= 1
        if level > 20 or room[0] < 0:
            raise ValueError("Слишком много элементов или циклическая ссылка")
        if x is None: return {"t": "n"}
        if type(x) is bool: return {"t": "b", "v": x}
        if type(x) is int and len(str(abs(x))) <= 1024:
            return {"t": "i", "v": str(x)}
        if type(x) is float and math.isfinite(x):
            return {"t": "f", "v": repr(x)}
        if type(x) is str: return {"t": "s", "v": binary(x.encode("utf8"))}
        if type(x) in (bytes, bytearray): return {"t": "y", "v": binary(x)}
        if type(x) in (list, tuple):
            return {"t": "a", "v": [visit(item, level + 1) for item in x]}
        if type(x) is dict and all(type(k) is str for k in x):
            return {"t": "o", "v": [{"k": binary(k.encode("utf8")), "v": visit(child, level + 1)}
                                      for k, child in x.items()]}
        raise TypeError("Native принимает простые типы, конечные числа, байты, списки и словари со строковыми ключами")

    result = visit(data, 0)
    if len(json.dumps(result, separators=(",", ":"))) > 262144:
        raise ValueError("Значение больше 256 КиБ в формате передачи. Используйте файл.")
    return result


def bind_transfer(module, cfg):
    box = []
    def native_send(value):
        if not cfg.get("save"):
            raise ValueError("Укажите save_as")
        if box:
            raise ValueError("За один вызов можно отправить одно значение")
        box.append(value_to_wire(value))
    module.native_send = native_send
    module.native_values = {r["name"]: value_from_wire(r["value"]) for r in cfg.get("items", ())}
    return box


if sys.platform == "win32":
    import _winapi
    import ctypes
    import stat
    import subprocess
    import threading
    import unicodedata
    import weakref
    from ctypes import wintypes
    from pathlib import Path, WindowsPath


LAUNCH_BYTES = 6 * 1024
FILE_CHANGE_BYTES = 4 * 1024
MAX_OBSERVED_PATHS = 12
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
FILE_BUFFERS = (io.BufferedWriter, io.BufferedRandom)
COMPLETED_FILE_CALLS = ("flush", "close", "__exit__")
SAFE_ARGS = {
    "rg.exe": frozenset(("--files", "--version", "--line-number", "--fixed-strings",
                         "--hidden", "--no-ignore", "--no-config", "--only-matching",
                         "--count", "--smart-case", "--ignore-case", "--files-with-matches",
                         "-c", "-n", "-F", "-l", "-o", "-S", "-i")),
    "git.exe": frozenset(("--version", "--porcelain", "--short", "--show-toplevel",
                          "--is-inside-work-tree", "status", "diff", "rev-parse", "--")),
}
RG_INTEGER_OPTIONS = frozenset(("--threads", "-j", "--max-count", "-m", "--max-columns", "-M"))
RG_PRIVATE_OPTIONS = frozenset(("-e", "--regexp", "-f", "--file", "-g", "--glob", "--iglob"))


def rg_operand(option, value):
    pattern = r"[0-9]{1,7}[KMGkmg]?" if option == "--max-filesize" else r"[0-9]{1,7}"
    if option not in RG_PRIVATE_OPTIONS and type(value) is str and re.fullmatch(pattern, value):
        return value
    return "…"


def describe_rg_arguments(tokens):
    shown = []
    operand = None
    after_separator = False
    for token in tokens:
        if after_separator:
            shown.append("…")
        elif operand is not None:
            shown.append(rg_operand(operand, token))
            operand = None
        elif type(token) is not str:
            shown.append("…")
        elif token == "--":
            after_separator = True
            shown.append(token)
        else:
            option, equal, value = token.partition("=") if token.startswith("--") else (token, "", "")
            if option in RG_INTEGER_OPTIONS or option == "--max-filesize" or option in RG_PRIVATE_OPTIONS:
                shown.append(option + "=" + rg_operand(option, value) if equal else option)
                if not equal:
                    operand = option
            elif token in SAFE_ARGS["rg.exe"] or re.fullmatch(r"-[jmM][0-9]{1,7}", token):
                shown.append(token)
            else:
                if token.startswith("-") and not equal and not re.match(r"-[efg].+", token):
                    after_separator = True
                shown.append("…")
    return shown


def file_state(file):
    try:
        info = os.lstat(file)
    except FileNotFoundError:
        return ()
    except (OSError, ValueError):
        return None
    identity = (info.st_dev, info.st_ino, info.st_mode)
    if stat.S_ISREG(info.st_mode):
        return (*identity, info.st_size, info.st_mtime_ns)
    if stat.S_ISDIR(info.st_mode):
        return identity
    return None


class FileChanges:
    """Compare local paths touched by write operations in the cell's thread."""
    def __init__(self):
        self.owner = threading.get_ident()
        self.active = False
        self.before = {}
        self.partial = False
        self.publish = None
        self.confirmed = set()
        self.monitor = None
        self.call_codes = set()
        self.contexts = {}
        self.branch_event = 0
        self.pending_calls = {}
        sys.addaudithook(self.observe)

    def register_calls(self, monitor, tool):
        monitor.register_callback(tool, monitor.events.CALL, self.before_call)
        monitor.register_callback(tool, monitor.events.C_RETURN, self.after_call)
        monitor.register_callback(tool, monitor.events.C_RAISE, self.failed_call)
        self.branch_event = getattr(monitor.events, "BRANCH", 0)
        if self.branch_event:
            monitor.register_callback(tool, self.branch_event, self.after_context_exit)
        self.monitor, self.tool = monitor, tool

    def begin(self, publish):
        self.publish = publish
        self.active = True

    def remember(self, value):
        if type(value) not in (str, bytes) or not value:
            return None
        file = os.path.abspath(os.fsdecode(value))
        drive, _ = os.path.splitdrive(file)
        if len(drive) != 2 or not drive.endswith(":"):
            return None
        if file in self.before:
            return file
        if len(self.before) >= MAX_OBSERVED_PATHS:
            self.partial = True
            return None
        state = file_state(file)
        if state is not None:
            self.before[file] = state
            return file
        return None

    def observe(self, event, args):
        if not self.active or self.partial:
            return
        try:
            if event == "open":
                if type(args[2]) is not int or not args[2] & WRITE_FLAGS:
                    return
            elif event not in ("os.rename", "os.remove", "os.truncate", "os.mkdir", "os.rmdir"):
                return
            if threading.get_ident() != self.owner:
                return
            name = self.remember(args[0])
            if event == "open" and name is not None and name not in self.confirmed:
                frame = sys._getframe(1)
                if frame.f_code is Path.open.__code__ and frame.f_back is not None:
                    frame = frame.f_back
                self.watch_calls(frame.f_code, name)
            if event == "os.rename":
                self.remember(args[1])
        except Exception:
            # An audit callback must never interrupt the operation it observes.
            return

    def watch_calls(self, code, name):
        if self.monitor is None:
            return
        if code in self.call_codes:
            context = self.contexts.get(code)
            if context is not None:
                context[1].add(name)
            return
        if len(self.call_codes) >= MAX_OBSERVED_PATHS:
            return
        events = self.monitor.get_local_events(self.tool, code)
        events |= self.monitor.events.CALL
        if self.branch_event and dis.opmap["WITH_EXCEPT_START"] in code.co_code[::2]:
            offsets = set()
            after_exit = False
            for instruction in dis.get_instructions(code):
                if after_exit:
                    offsets.add(instruction.offset)
                after_exit = instruction.opname == "WITH_EXCEPT_START"
            if offsets:
                self.contexts[code] = offsets, {name}
                events |= self.branch_event
        self.monitor.set_local_events(self.tool, code, events)
        self.call_codes.add(code)

    def unwatch_calls(self):
        for code in self.call_codes:
            events = self.monitor.get_local_events(self.tool, code)
            watched = self.monitor.events.CALL | self.branch_event
            self.monitor.set_local_events(self.tool, code, events & ~watched)
        self.call_codes.clear()
        self.contexts.clear()
        self.pending_calls.clear()

    def after_context_exit(self, code, offset, _target):
        context = self.contexts.get(code)
        if context is None or offset not in context[0]:
            return self.monitor.DISABLE
        if not self.active or threading.get_ident() != self.owner:
            return
        # WITH_EXCEPT_START invokes __exit__ without the CALL events used for normal closes.
        # Recheck only the paths this frame already opened for writing.
        try:
            for name in context[1]:
                if name not in self.confirmed:
                    self.record_completed_path(name, file_state(name))
        except Exception:
            return

    def before_call(self, code, offset, function, first_arg):
        if type(function) not in (types.BuiltinFunctionType, types.MethodDescriptorType):
            return
        if function.__name__ not in COMPLETED_FILE_CALLS:
            return
        if not self.active or threading.get_ident() != self.owner:
            return
        try:
            stream = function.__self__ if type(function) is types.BuiltinFunctionType else first_arg
            buffer = stream.buffer if type(stream) is io.TextIOWrapper else stream
            raw = buffer.raw if type(buffer) in FILE_BUFFERS else buffer
            if type(raw) is not io.FileIO or raw.closed or not raw.writable():
                return
            if type(raw.name) not in (str, bytes):
                return
            name = os.path.abspath(os.fsdecode(raw.name))
            if name not in self.before or name in self.confirmed:
                return
            actual = os.fstat(raw.fileno())
            self.pending_calls[code, offset] = name, (actual.st_dev, actual.st_ino)
        except Exception:
            return

    def after_call(self, code, offset, _function, _first_arg):
        if not self.pending_calls or threading.get_ident() != self.owner:
            return
        snapshot = self.pending_calls.pop((code, offset), None)
        if snapshot is None:
            return
        try:
            name, identity = snapshot
            after = file_state(name)
            if after and after[:2] == identity:
                self.record_completed_path(name, after)
        except Exception:
            return

    def failed_call(self, code, offset, _function, _first_arg):
        if self.pending_calls and threading.get_ident() == self.owner:
            self.pending_calls.pop((code, offset), None)

    @staticmethod
    def describe_change(file, original, after):
        if after is None or original == after:
            return ""
        if original == ():
            action = "Создано"
        elif after == ():
            action = "Удалено"
        else:
            action = "Изменено"
        return action + " · " + ProcessObserver.path_text(file)

    def record_completed_write(self, file):
        if type(file) is not WindowsPath:
            return
        name = os.path.abspath(os.fspath(file))
        if name in self.before and name not in self.confirmed:
            self.record_completed_path(name, file_state(name))

    def record_completed_path(self, name, after):
        if name not in self.before or name in self.confirmed:
            return
        line = self.describe_change(name, self.before[name], after)
        if line:
            self.publish(line)
            self.confirmed.add(name)
            if len(self.confirmed) == len(self.before):
                self.unwatch_calls()

    def finish(self):
        self.active = False
        self.unwatch_calls()
        self.publish = None
        self.confirmed.clear()
        before, self.before = self.before, {}
        partial, self.partial = self.partial, False
        lines = []
        size = 0
        for file, original in before.items():
            line = self.describe_change(file, original, file_state(file))
            if not line:
                continue
            size += len(line.encode("utf-8")) + 1
            if size > FILE_CHANGE_BYTES - 128:
                partial = True
                break
            lines.append(line)
        if partial:
            lines.append("Список изменений может быть неполным.")
        return "\n".join(lines)


def install_observer(files):
    if sys.platform != "win32" or not hasattr(sys, "monitoring"):
        return None
    monitor = sys.monitoring
    tool = next((i for i in (3, 4) if monitor.get_tool(i) is None), None)
    if tool is None:
        return None
    return ProcessObserver(monitor, tool, files)


class ProcessObserver:
    """Observe selected completed operations from the thread executing the cell."""

    def __init__(self, monitor, tool, files):
        self.owner = threading.get_ident()
        self.active = False
        self.rows = []
        self.omitted = 0
        self.parent = subprocess.Popen.__init__.__code__
        self.status_returns = (subprocess.Popen.wait.__code__, subprocess.Popen.poll.__code__)
        self.publish = None
        self.files = files
        self.completed_writes = (
            (Path.write_text.__code__, Path.write_bytes.__code__) if files is not None else ()
        )
        kernel = ctypes.WinDLL("kernel32")
        self.image = kernel.QueryFullProcessImageNameW
        self.image.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                               ctypes.POINTER(wintypes.DWORD)]
        self.image.restype = wintypes.BOOL
        self.dos_device = kernel.QueryDosDeviceW
        self.dos_device.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        self.dos_device.restype = wintypes.DWORD
        self.current = _winapi.GetCurrentProcess()
        monitor.use_tool_id(tool, "Native Python process details")
        try:
            monitor.register_callback(tool, monitor.events.PY_RETURN, self.observe)
            monitor.set_local_events(tool, subprocess.Popen._execute_child.__code__,
                                     monitor.events.PY_RETURN)
            for code in self.status_returns:
                monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
            for code in self.completed_writes:
                monitor.set_local_events(tool, code, monitor.events.PY_RETURN)
            if files is not None:
                files.register_calls(monitor, tool)
        except Exception:
            for event in (monitor.events.PY_RETURN, monitor.events.CALL, monitor.events.C_RETURN,
                          monitor.events.C_RAISE):
                monitor.register_callback(tool, event, None)
            if files is not None and files.branch_event:
                monitor.register_callback(tool, files.branch_event, None)
            monitor.free_tool_id(tool)
            raise

    @staticmethod
    def path_text(value):
        cleaned = "".join("·" if unicodedata.category(c).startswith("C") or c == "`" else c
                          for c in value[:300])
        return cleaned + ("…" if len(value) > 300 else "")

    def image_path(self, handle):
        output = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(output))
        if self.image(handle, 0, output, ctypes.byref(length)):
            return output.value

        # The native image name can still be available after the process exits.
        length.value = len(output)
        if not self.image(handle, 1, output, ctypes.byref(length)):
            return None
        path = output.value
        try:
            drives = os.listdrives()
        except OSError:
            return path
        folded_path = path.casefold()
        for drive in drives:
            if self.dos_device(drive[:2], output, len(output)):
                device = output.value
                if folded_path.startswith(device.casefold() + "\\"):
                    return drive[:2] + path[len(device):]
        return path

    def observe(self, code, _offset, value):
        if not self.active or threading.get_ident() != self.owner:
            return
        try:
            frame = sys._getframe(1)
            if code in self.completed_writes:
                if self.files.active:
                    self.files.record_completed_write(frame.f_locals.get("self"))
                return
            if code in self.status_returns:
                if type(value) is int:
                    child = frame.f_locals.get("self")
                    for index, row in enumerate(self.rows):
                        if not row["reported_exit"] and row["child"]() is child:
                            self.publish(index, row["label"] + f" · код {value}")
                            row["reported_exit"] = True
                            break
                return
            if frame.f_back.f_code is not self.parent:
                return
            if len(self.rows) >= 8:
                self.omitted = min(64, self.omitted + 1)
                return
            caller = frame.f_locals
            child = caller["self"]
            original = int(child._handle)
            image = self.image_path(original)
            command = "«" + self.path_text(image) + "»" if image else f"процесс PID {child.pid}"
            args = frame.f_back.f_locals["args"]
            if not caller["shell"] and type(args) in (list, tuple):
                name = os.path.basename(image or "").casefold()
                flags = SAFE_ARGS.get(name, ())
                shown = (describe_rg_arguments(args[1:13]) if name == "rg.exe" else
                         [arg if type(arg) is str and arg in flags else "…" for arg in args[1:13]])
                if len(args) > 13:
                    shown.append("…")
                if shown:
                    command += " " + " ".join(shown)
            elif caller["shell"] or type(args) in (str, bytes):
                command += " …"
            folder = self.path_text(os.path.abspath(caller.get("cwd") or os.getcwd()))
            try:
                handle = _winapi.DuplicateHandle(self.current, original, self.current, 0, False,
                                                 _winapi.DUPLICATE_SAME_ACCESS)
            except OSError:
                handle = None
            label = command + " · папка «" + folder + "»"
            self.rows.append({"label": label, "handle": handle, "child": weakref.ref(child),
                              "reported_exit": False})
            self.publish(len(self.rows) - 1, label + " · запущен, код завершения недоступен")
        except Exception:
            # Optional process details must never interrupt the submitted cell.
            return

    def finish(self):
        self.active = False
        self.publish = None
        rows, self.rows = self.rows, []
        omitted, self.omitted = self.omitted, 0
        lines = []
        for row in rows:
            handle = row["handle"]
            state = "код завершения недоступен"
            if handle is not None:
                try:
                    if _winapi.WaitForSingleObject(handle, 0) == _winapi.WAIT_OBJECT_0:
                        state = f"код {_winapi.GetExitCodeProcess(handle)}"
                    else:
                        state = "ещё выполнялся при завершении ячейки"
                except OSError:
                    pass
                finally:
                    try:
                        _winapi.CloseHandle(handle)
                    except OSError:
                        pass
            lines.append(row["label"] + " · " + state)
        while len("\n".join(lines).encode("utf-8")) > LAUNCH_BYTES - 128:
            lines.pop()
            omitted = min(64, omitted + 1)
        if omitted:
            lines.append("Ещё запусков: " + ("64 или больше" if omitted == 64 else str(omitted)))
        return "\n".join(lines)


def main():
    control = os.fdopen(os.dup(0), "rb")
    with open(os.devnull, "rb") as null:
        os.dup2(null.fileno(), 0)
    sys.path[0] = ""
    module = types.ModuleType("__main__")
    sys.modules["__main__"] = module
    write, compile_source, execute, encode = os.write, compile, exec, json.dumps
    # A tiny per-kernel LRU for alternating parameterized inline programs.
    # Only code objects survive here. Values, globals and effects stay live.
    # Discard all entries on a diagnostic or a change of compilation policy.
    import warnings
    prepared, policy = {}, None
    stdout, stderr = sys.stdout, sys.stderr
    library_origin = getattr(encodings.__loader__, "archive", None) or encodings.__file__
    check_library = library_origin and os.path.isfile(library_origin)
    try:
        files = FileChanges() if sys.platform == "win32" else None
    except Exception:
        files = None
    try:
        observer = install_observer(files)
    except Exception:
        observer = None
    for line in control:
        cell = json.loads(line)
        token = cell["token"]
        if not re.fullmatch("[0-9a-f]{32}", token):
            raise ValueError("Invalid cell token")
        prefix = b"\0codex-cell:" + token.encode("ascii") + b":"
        def publish_file_change(change):
            write(2, prefix + b"0\x03" + encode(change, ensure_ascii=False).encode("utf-8") + b"\0")

        def publish_process(index, detail):
            write(2, prefix + b"0\x04" + encode([index, detail], ensure_ascii=False).encode("utf-8") + b"\0")

        code = 0
        library_unavailable = False
        original_argv = sys.argv
        script = cell.get("script")
        saved_path = sys.path
        missing = object()
        saved_file = module.__dict__.get("__file__", missing)
        saved_stdin, saved_stdout, saved_stderr = sys.stdin, sys.stdout, sys.stderr
        if observer is not None:
            observer.publish = publish_process
            observer.active = True
        if files is not None:
            files.begin(publish_file_change)
        exported = []
        module.__dict__.pop("_native_present_121", None)
        inputs_alias = missing
        try:
            exported = bind_transfer(module, cell.get("exchange", {}))
            if module.native_values and "inputs" not in module.__dict__:
                inputs_alias = module.inputs = module.native_values
            sys.argv = [script or "-c", *cell["args"]]
            if script or not cell.get("reusePrepared"):
                prepared.clear()
            if script:
                # Open the actual file inside the sandbox. compile(bytes) respects
                # source encoding and BOM. Keep the module and interpreter alive.
                sys.path = [os.path.dirname(script), *saved_path[1:]]
                module.__file__ = script
                with open(script, "rb") as source:
                    program = compile_source(source.read(), script, "exec", dont_inherit=True)
                execute(program, module.__dict__)
            else:
                text = cell["code"]
                eligible = bool(cell.get("exchange")) and 128 <= len(text) <= 12000
                if eligible:
                    filters = getattr(warnings, "filters", None)
                    eligible = type(filters) is list and len(filters) <= 128 and sys.gettrace() is None and sys.getprofile() is None
                if eligible:
                    stamp = (id(filters), tuple(map(id, filters)), id(getattr(warnings, "showwarning", None)))
                else:
                    stamp = None
                if stamp is None or policy != stamp:
                    prepared.clear()
                policy = stamp
                program = prepared.pop(text, None) if eligible else None
                if program is None:
                    program = compile_source(text, "<Native Python>", "exec", dont_inherit=True)
                if eligible and len(program.co_code) <= 131072:
                    if len(prepared) >= 4:
                        del prepared[next(iter(prepared))]
                    prepared[text] = program
                execute(program, module.__dict__)
            lab = sys.modules.get("_native_lab_121")
            if lab is not None and getattr(lab, "_WATCH", None):
                for notice in lab._watch_tick(module.__dict__):
                    print(notice, file=stderr)
        except SystemExit as error:
            value = error.code
            if value is not None and not isinstance(value, int):
                print(value, file=stderr)
                code = 1
            else:
                code = int(value or 0)
                if not -2147483648 <= code <= 2147483647:
                    code = 1
        except Exception as error:
            code = 1
            library_unavailable = (
                isinstance(error, ImportError) and check_library and not os.path.isfile(library_origin)
            )
            trace = error.__traceback__
            traceback.print_exception(type(error), error, trace.tb_next if trace else None, file=stderr)
        finally:
            if code:
                prepared.clear()
            if inputs_alias is not missing and module.__dict__.get("inputs") is inputs_alias:
                del module.inputs
            program = text = filters = None
            sys.argv = original_argv
            if script:
                sys.path = saved_path
                sys.stdin, sys.stdout, sys.stderr = saved_stdin, saved_stdout, saved_stderr
                if saved_file is missing:
                    module.__dict__.pop("__file__", None)
                else:
                    module.__file__ = saved_file
            launches = observer.finish() if observer is not None else ""
            try:
                file_changes = files.finish() if files is not None else ""
            except Exception:
                file_changes = ""
        details = b""
        visual = module.__dict__.pop("_native_present_121", None)
        if launches or file_changes or library_unavailable or code or exported or type(visual) is dict:
            observations = {"launches": launches, "fileChanges": file_changes}
            if type(visual) is dict and not code:
                try:
                    if len(encode(visual, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")) <= 90112:
                        observations["presentation"] = visual
                except Exception:
                    pass
            if exported and not code:
                observations["exported"] = exported[0]
            if code:
                observations["exitCode"] = code
            if library_unavailable:
                observations["libraryUnavailable"] = True
            details = encode(observations, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        stdout.flush()
        stderr.flush()
        marker = prefix + (b"0" if code == 0 else b"1")
        for stream in (1, 2):
            end = marker + (b"\x02" + details if stream == 2 and details else b"") + b"\0"
            if write(stream, end) != len(end):
                raise OSError("Could not send cell boundary")


if __name__ == "__main__":
    main()

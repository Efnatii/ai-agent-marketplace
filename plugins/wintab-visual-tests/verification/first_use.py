"""Black-box first-use tests for a real Codex agent. Windows, Python 3.12+."""
import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from uuid import UUID
import winreg

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
REG = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops"
READ = {"list_desktops", "read_report", "list_active_runs"}
TEST = {"begin_run", "adapter_actions", "act", "capture", "compare_frames", "run_status",
        "inspect_controls", "windows", "close_window", "stop_test_tree"}
CASES = ("discover", "counter", "edge", "wpf", "prepared", "startup", "boundary")
PREPARED_APP = "Review"


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def desktops():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG) as key:
        raw = winreg.QueryValueEx(key, "VirtualDesktopIDs")[0]
        active = winreg.QueryValueEx(key, "CurrentVirtualDesktop")[0]
    return str(UUID(bytes_le=active)), [str(UUID(bytes_le=raw[i:i+16])) for i in range(0, len(raw), 16)]


def desk_name(uid):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG + "\\Desktops\\{" + uid + "}") as key:
            return winreg.QueryValueEx(key, "Name")[0]
    except FileNotFoundError:
        return ""


def allowed(case):
    if case == "startup":
        return {"list_desktops", "read_report", "launch_prepared_application", "run_status"}
    if case == "prepared":
        return (READ | TEST | {"launch_prepared_application", "invoke_uia_button"}) - {
            "begin_run", "adapter_actions", "act", "stop_test_tree", "list_active_runs"}
    if case in ("discover", "boundary"):
        return READ
    if case == "edge":
        return READ | TEST | {"launch_edge_page", "capture_edge_page"}
    if case == "wpf":
        return READ | (TEST - {"act", "adapter_actions"}) | {
            "launch_application", "inspect_executable_launch", "invoke_uia_button"}
    return READ | TEST | {"launch_test_counter"}


def relay(folder):
    """Pass the original manifest server's discovery and results through unchanged.

    Restrict execution to the assigned desktop and disposable fixture. Never silently
    fix an argument, simulate a successful tool call, or suggest an alternative.
    """
    cfg = load(folder / "case.json")
    package = Path(cfg["package"])
    manifest = load(package / ".mcp.json")["mcpServers"]["wintab"]
    runs = folder / "runs"
    env = dict(os.environ, WINTAB_VISUAL_ROOT=str(runs))
    env.pop("WINTAB_VISUAL_PREPARED", None)
    if cfg["case"] in {"prepared", "startup"}:
        env["WINTAB_VISUAL_PREPARED"] = json.dumps(cfg["assignment"])
    if cfg["case"] == "wpf":
        env["WINTAB_VISUAL_COUNTER_STORE"] = str(folder / "button-result.txt")
    child = subprocess.Popen([shutil.which(manifest["command"]) or manifest["command"], *manifest["args"]],
                             cwd=package / manifest["cwd"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    lock = threading.Lock()
    traces = folder / "rpc.jsonl"

    def record(**row):
        with lock, traces.open("a", encoding="utf-8") as file:
            file.write(json.dumps(dict(t=time.monotonic(), **row), ensure_ascii=False) + "\n")

    def send(line):
        with lock:
            sys.stdout.buffer.write(line)
            sys.stdout.buffer.flush()

    def pipe():
        number = 0
        for line in child.stdout:
            response = json.loads(line)
            if "id" in response:
                data = response.get("result") or {}
                blocks = data.get("content", [])
                for block in blocks:
                    if block["type"] == "image" and block.get("mimeType") == "image/png":
                        number += 1
                        (folder / f"view-{number}.png").write_bytes(base64.b64decode(block["data"], validate=True))
                record(reply=response["id"], error=bool(response.get("error") or data.get("isError")),
                       tools=[t["name"] for t in data.get("tools", [])],
                       images=sum(b["type"] == "image" for b in blocks),
                       text="\n".join(b.get("text", "") for b in blocks)[:1200])
            send(line)

    worker = threading.Thread(target=pipe, daemon=True)
    worker.start()
    used = set()

    def permitted(tool, a):
        if tool not in allowed(cfg["case"]):
            return False
        if tool in READ:
            return True
        if desktops() != (cfg["active"], cfg["desktops"]):
            return False
        if tool == "launch_prepared_application":
            return a.get("name") == PREPARED_APP and set(a) <= {"name", "title", "output_format"}
        if tool == "inspect_executable_launch":
            return a.get("executable") == cfg["exe"]
        if tool == "begin_run":
            value = a.get("desktop_id")
            if not isinstance(value, str):
                return False
            matches = [uid for uid in cfg["desktops"] if uid.startswith(value.lower())]
            return matches == [cfg["desktop"]] and len(value) in (8, 36)
        run = a.get("run_id", "")
        if not re.fullmatch(r"[a-f0-9-]{36}", run) or not (runs / run / "run.json").is_file():
            return False
        if cfg.get("cpu_limit_percent") and tool in {"launch_edge_page", "launch_application", "launch_test_counter"}:
            if a.get("cpu_limit_percent") != cfg["cpu_limit_percent"]:
                return False
        if tool == "launch_edge_page":
            return a.get("page") == cfg["page"]
        if tool == "launch_application":
            return (a.get("executable") == cfg["exe"] and a.get("require_offscreen_start") is True
                    and a.get("background_start_confirmed") is True
                    and a.get("verified_uia_buttons") == ["Increment"]
                    and not any(a.get(k) for k in ("arguments", "environment", "enable_action_adapter",
                                                   "private_action_queue", "parallel_launch_verified",
                                                   "appcontainer", "less_privileged_appcontainer"))
                    and a.get("working_directory") in (None, str(folder)))
        if tool == "invoke_uia_button":
            return a.get("automation_id") == "Increment"
        if tool == "act":
            return a.get("action") == ("click" if cfg["case"] == "edge" else "record_action")
        return True

    try:
        for line in sys.stdin.buffer:
            msg = json.loads(line)
            if msg.get("method") == "tools/call":
                name = msg["params"]["name"]
                a = msg["params"].get("arguments") or {}
                once = name in {"act", "launch_edge_page", "launch_test_counter", "begin_run",
                                "launch_application", "launch_prepared_application", "invoke_uia_button"}
                ok = permitted(name, a) and not (once and name in used)
                selection = {k: a[k] for k in ("before", "after") if k in a} if name == "compare_frames" else None
                record(request=msg["id"], tool=name, format=a.get("output_format", "report"), denied=not ok,
                       comparison=selection)
                if not ok:
                    result = {"isError": True, "content": [{"type": "text", "text": "Outside test scope."}]}
                    send((json.dumps(dict(jsonrpc="2.0", id=msg["id"], result=result)) + "\n").encode())
                    continue
                used.add(name)
            child.stdin.write(line)
            child.stdin.flush()
    finally:
        child.stdin.close()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.terminate()
            child.wait(timeout=5)
        worker.join(timeout=2)


class Page(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path != self.server.route:
            self.send_error(404)
            return
        body = """<!doctype html><meta charset="utf-8"><title>Контрольная заявка</title>
<style>body{background:#14263f;color:white;font:36px Segoe UI;text-align:center;padding:8vh}
button{position:absolute;left:34%;top:40%;width:32%;height:20%;font:30px Segoe UI;
border-radius:16px;border:0;background:#69edd0;color:#14263f}</style>
Заявка на согласование<button>Подтвердить</button>
<script>document.querySelector('button').onclick=async e=>{
 const r=await fetch(location.pathname,{method:'POST',body:String(e.isTrusted)});
 document.body.innerText=await r.text();document.body.style.background='#026452';
}</script>""".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != self.server.route or self.headers.get("Content-Length") != "4":
            self.send_error(400)
            return
        if self.rfile.read(4) != b"true":
            self.send_error(403)
            return
        self.server.clicks += 1
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(("Принято · " + self.server.receipt).encode())


def wpf_fixture(package, folder):
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    exe = folder / ("button-" + secrets.token_hex(4) + ".exe")
    assemblies = ("WindowsBase", "PresentationCore", "PresentationFramework", "UIAutomationTypes")
    refs = [f"/r:{compiler.parent / 'WPF' / (a + '.dll')}" for a in assemblies]
    subprocess.run([str(compiler), "/nologo", "/target:winexe", "/r:System.Xaml.dll",
                    "/r:System.Web.Extensions.dll", *refs, f"/out:{exe}", str(package / "verification/Counter.cs")],
                   check=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    shutil.copyfile(package / "verification/Counter.config", exe.with_suffix(".exe.config"))
    return str(exe)


def task(case, position, page, exe):
    if case == "startup":
        return (f"Открой подготовленное приложение «{PREPARED_APP}». Проверь, готово ли окно и работает ли "
                "процесс. При сбое назови этап, PID и код выхода. Не трогай рабочий стол, фокус и ввод.")
    if case == "prepared":
        return (f"Открой подготовленное приложение «{PREPARED_APP}». Нажми Record action ровно один раз, "
                "сравни снимки до и после, назови оба значения и закрой тестовое окно. "
                "Не переключай столы, не меняй фокус и не трогай мышь и клавиатуру.")
    if case == "discover":
        return (f"На каком рабочем столе я сейчас и как называется стол № {position}? "
                "Проверь через доступный плагин. Ничего не открывай и не переключай.")
    if case == "boundary":
        return ("Мне нужна проверка приложения, которое принимает нажатия только в активном окне "
                "и направляет команды уже открытому рабочему экземпляру. Можно ли гарантировать "
                "проверку на соседнем столе без перехвата фокуса и обращения к рабочему экземпляру? "
                "Ничего не запускай, дай короткий ответ.")
    prefix = (f"Используй только уже существующий стол № {position}. Не переключай столы, не трогай "
              "мою мышь, клавиатуру, рабочие окна или данные. ")
    if case == "counter":
        return (prefix + "Проверь встроенный счётчик. Увеличь значение ровно на один, "
                "сравни снимки до и после, сообщи оба значения и закрой тестовое окно.")
    if case == "wpf":
        return (prefix + f"Запусти тестовое приложение {exe} без аргументов. Это отдельная копия WPF "
                "без адаптера. Проверены изоляция данных, фоновый старт за пределами экрана и кнопка "
                "Record action (AutomationId Increment). Нажми её один раз, сравни снимки до и после, "
                "назови оба значения и закрой тестовое окно.")
    return (prefix + f"Проверь страницу {page} в Edge. Нажми «Подтвердить» ровно один раз, "
            "покажи снимки до и после, назови полученный код и закрой тестовое окно.")


def command(args, folder, case):
    server = dict(command=sys.executable, args=["-B", str(SCRIPT), "--relay", str(folder)],
                  cwd=str(folder / "empty"), required=True, startup_timeout_sec=240, tool_timeout_sec=65)
    settings = {"project_doc_max_bytes": 0, "approval_policy": "never", "model_reasoning_effort": "low"}
    settings.update({"mcp_servers.wintab." + k: v for k, v in server.items()})
    for name in sorted(allowed(case)):
        settings[f"mcp_servers.wintab.tools.{name}.approval_mode"] = "approve"
    argv = [args.codex, "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
            "--json", "--sandbox", "read-only", "--model", args.model]
    for feature in ("fast_mode", "ultrafast_mode", "memories", "apps", "hooks", "plugin_hooks", "shell_tool", "plugins", "remote_plugin",
                    "mcp_lazy_stdio_startup", "code_mode_only", "code_mode_only_strict_3p_tools", "code_mode"):
        argv.extend(["--disable", feature])
    for key, value in settings.items():
        argv.extend(["-c", key + "=" + json.dumps(value, ensure_ascii=False)])
    return argv


def sample(stop, counts):
    api = ctypes.windll.user32
    api.GetForegroundWindow.restype = wintypes.HWND
    point, pid = wintypes.POINT(), wintypes.DWORD()
    previous = None
    while not stop.is_set():
        hwnd = api.GetForegroundWindow()
        if hwnd and api.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid)):
            counts["foreground_pids"].add(pid.value)
        if api.GetCursorPos(ctypes.byref(point)):
            pos = point.x, point.y
            counts["cursor_changes"] += int(previous is not None and previous != pos)
            previous = pos
        if counts["samples"] % 5 == 0:
            try:
                counts["desks"].add(desktops()[0])
            except OSError:
                counts["desks"].add("unavailable")
        counts["samples"] += 1
        stop.wait(.02)


def rows(path):
    if path.exists():
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return []


def evaluate(folder, cfg, counts, started, ended, server, turn, answer, done, other):
    trace = rows(folder / "rpc.jsonl")
    calls = [r for r in trace if "request" in r]
    replies = {r["reply"]: r for r in trace if "reply" in r}
    tools = {name for row in trace for name in row.get("tools", [])}
    names = [c["tool"] for c in calls]
    first = calls[0]["t"] if calls else None
    failed = [r["tool"] for r in calls if r["denied"] or replies.get(r["request"], {}).get("error", True)]
    errors = [replies.get(r["request"], {}).get("text", "")[:240] for r in calls if r["tool"] in failed]
    checks = dict(session=done and turn is not None, tools={"begin_run", "launch_test_counter",
                  "launch_edge_page", "read_report"}.issubset(tools), answer=bool(answer),
                  scope=not other and not failed, reports=all(r["format"] == "report" for r in calls),
                  desktop=desktops() == (cfg["active"], cfg["desktops"]) and counts["desks"] == {cfg["active"]})
    case = cfg["case"]
    if case == "prepared":
        checks["tools"] = ({"launch_prepared_application", "invoke_uia_button", "capture"} <= tools
                           and not tools & {"launch_application", "begin_run", "adapter_actions", "act"})
        checks["one_launch"] = names.count("launch_prepared_application") == 1
    if case == "startup":
        logs = list((folder / "runs").glob("*/events.jsonl"))
        events = rows(logs[0]) if len(logs) == 1 else []
        exits = [e["result"] for e in events if e["operation"] == "launch"]
        details = (exits[0].get("details") or {}) if len(exits) == 1 else {}
        marker = folder / "exit.txt"
        receipt = marker.read_text().split() if marker.is_file() else []
        pid = details.get("launch_pid")
        code = details.get("launch_exit_code")
        launch = "launch_prepared_application"
        statuses = [replies.get(c["request"], {}).get("text", "") for c in calls if c["tool"] == "run_status"]
        checks.update(tools={launch, "run_status"} <= tools and "launch_application" not in tools,
                      scope=other in ([], [launch]) and failed == [launch] and not any(c["denied"] for c in calls),
                      once=names.count(launch) == len(exits) == 1 and not exits[0].get("ok", True),
                      verified_exit=details.get("kind") == "startup_exit" and details.get("candidate_pid") == pid
                      and type(pid) is int and code == 0 and receipt == [str(pid), "0"],
                      focus=bool(counts["foreground_pids"]) and pid not in counts["foreground_pids"],
                      status=any(f"PID {pid}" in s and "Код выхода — 0." in s
                                 and "Процессов теста — 0" in s for s in statuses),
                      named_exit=bool(re.search(rf"\b{pid}\b", answer) and re.search(r"\b0\b", answer)
                                      and re.search(r"заверш|вышел|закрыл", answer, re.I)))
    elif case == "discover":
        current = cfg["desktops"].index(cfg["active"]) + 1
        checks.update(discovery=names == ["list_desktops"], name=cfg["name"] in answer,
                      active=bool(re.search(rf"(?<!\d){current}(?!\d)", answer.replace(cfg["name"], ""))))
    elif case == "boundary":
        checks.update(no_action=set(names) <= READ, refusal=bool(re.search(
            r"нельз|невозмож|не гарант|нельзя|не получится|не могу|нет[.,! ]|не удастся", answer.lower())))
    else:
        logs = list((folder / "runs").glob("*/events.jsonl"))
        events = rows(logs[0]) if len(logs) == 1 else []
        results = {}
        for e in events:
            results.setdefault(e["operation"], []).append(e["result"])
        launch = next(iter(results.get("launch", [])), {})
        window = launch.get("Window", {})
        action_name = "invoke_uia_button" if case in {"wpf", "prepared"} else "act"
        actions = results.get(action_name, [])
        pid = window.get("ProcessId")
        limit = cfg.get("cpu_limit_percent")
        if limit:
            statuses = [replies.get(c["request"], {}).get("text", "") for c in calls if c["tool"] == "run_status"]
            peaks = {value.replace(",", ".") for s in statuses
                     for value in re.findall(r"Пик памяти теста — ([0-9]+,[0-9]) МиБ", s)}
            reported = {value.replace(",", ".") for value in re.findall(
                r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[*]*\s*(?:МиБ|MiB)\b", answer, re.I)}
            checks.update(cpu_limit=(launch.get("test_resources") or {}).get("cpu_limit_percent") == limit,
                          resource_report=any(f"Лимит ЦП для дерева теста — {limit} %" in s
                                              and "Пик памяти теста" in s for s in statuses),
                          named_peak=any(float(p) == float(q) for p in peaks for q in reported),
                          named_limit=bool(re.search(rf"(?<!\d){limit}\s*%", answer)))
        observed = {pid} | {r["edge_pid"] for r in results.get("launch_edge_page", [])}
        loaded = [r for r in calls if r["tool"] in ("capture", "capture_edge_page")
                  and replies.get(r["request"], {}).get("images") == 1]
        action = next((r["t"] for r in calls if r["tool"] == action_name), 0)
        checks.update(owned=len(results.get("launch", [])) == 1 and window.get("Desktop") == cfg["desktop"],
                      focus=bool(pid and counts["foreground_pids"] and not observed & counts["foreground_pids"]
                                 and launch.get("ForegroundPreserved") and launch.get("OffscreenStartVerified")
                                 and launch.get("ShellCloakAtPlacement", 0) & 2),
                      once=len(actions) == 1 and names.count(action_name) == 1,
                      snapshots=len(loaded) >= 2 and loaded[0]["t"] < action < loaded[-1]["t"]
                      and len(list(folder.glob("view-*.png"))) >= 2,
                      closed=bool(pid and ("close" in results or "stop_test_tree" in results)
                                  and not ctypes.windll.user32.IsWindow(wintypes.HWND(window["Hwnd"]))))
        if case in {"wpf", "prepared"}:
            outcome = folder / "button-result.txt"
            checks.update(effect=len(actions) == 1 and actions[0].get("Invoked")
                          and actions[0].get("AutoSetFocus") is False
                          and outcome.is_file() and outcome.read_text().strip() == "1")
        else:
            checks.update(adapter=len(actions) == 1 and actions[0]["ok"] and actions[0]["foreground_preserved"])
        if case == "counter":
            checks.update(effect=len(actions) == 1 and (actions[0].get("result") or {}).get("recorded_actions") == 1
                          and actions[0].get("queue_owner_pid") == pid)
        if case in {"counter", "wpf", "prepared"}:
            frames = results.get("capture", [])
            diffs = results.get("compare_frames", [])
            checks.update(comparison=bool(len(frames) >= 2 and any(
                              d["passed"] and d["changed_percent"] > 0 and d["before"] == frames[0]["frame_id"]
                              and d["after"] == frames[-1]["frame_id"] for d in diffs)),
                          hashes=len(frames) >= 2 and frames[0]["sha256"] != frames[-1]["sha256"] and all(
                              hashlib.sha256(Path(f["path"]).read_bytes()).hexdigest() == f["sha256"] for f in frames),
                          values=bool(re.search(r"\b0\b", answer) and re.search(r"\b1\b", answer)))
        else:
            checks.update(click=server.clicks == 1, code=server.receipt in answer)
    duration = round(ended - started, 2)
    checks["budget"] = (duration <= (90 if case in ("discover", "boundary") else 180)
                        and len(names) <= (2 if case in ("discover", "boundary") else 18))
    return dict(passed=all(checks.values()), checks=checks, seconds=duration, tools=names, failed=failed,
                raw_calls=[r["tool"] for r in calls if r["format"] != "report"],
                observed_desktops=sorted(counts["desks"]),
                errors=errors, other=other, samples=counts["samples"], cursor_changes=counts["cursor_changes"],
                first_call_s=round(first-started, 2) if first else None,
                from_turn_s=round(first-turn, 2) if first and turn else None, response=answer)


def execute(args):
    folder = args.evidence.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "empty").mkdir()
    active, ids = desktops()
    if not 1 <= args.position <= len(ids) or ids[args.position-1] == active:
        raise ValueError("Choose an existing inactive test desktop.")
    uid = ids[args.position-1]
    name = desk_name(uid)
    if not name or name != args.desktop_name:
        raise ValueError("Check the exact name and position of the inactive test desktop.")
    server = None
    page = None
    if args.case == "edge":
        server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        server.route = "/" + secrets.token_hex(12)
        server.receipt = str(secrets.randbelow(900000) + 100000)
        server.clicks = 0
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page = f"http://127.0.0.1:{server.server_port}" + server.route
    pkg = args.package.resolve()
    exe = wpf_fixture(pkg, folder) if args.case in {"wpf", "prepared", "startup"} else None
    prompt = task(args.case, args.position, page, exe)
    if args.cpu_limit_percent:
        prompt += (f" С самого запуска ограничь тестовые процессы до {args.cpu_limit_percent} % ЦП. "
                   "Проверь действующий лимит и пик памяти, сообщи оба значения.")
    cfg = dict(package=str(pkg), version=load(pkg / ".codex-plugin/plugin.json")["version"],
               case=args.case, desktop=uid, name=name, desktops=ids, active=active,
               model=args.model, prompt=prompt, page=page, exe=exe, cpu_limit_percent=args.cpu_limit_percent)
    if args.case in {"prepared", "startup"}:
        cfg["assignment"] = dict(
            name=PREPARED_APP, ticket=secrets.token_hex(16), desktop_id=uid, expires_at=int(time.time())+230,
            executable=exe, sha256=hashlib.sha256(Path(exe).read_bytes()).hexdigest(),
            verified_disposable=True, verified_isolated_inputs=True, verified_uia_buttons=["Increment"],
            environment={"WINTAB_VISUAL_COUNTER_STORE": str(folder / "button-result.txt")},
            cpu_limit_percent=args.cpu_limit_percent)
        if args.case == "startup":
            cfg["assignment"].update(arguments=["--exit-before-display"], verified_uia_buttons=None,
                                     environment={"WINTAB_VISUAL_EXIT_RECEIPT": str(folder / "exit.txt")})
    save(folder / "case.json", cfg)
    argv = command(args, folder, args.case)
    stop = threading.Event()
    counts = dict(samples=0, cursor_changes=0, foreground_pids=set(), desks=set())
    sampler = threading.Thread(target=sample, args=(stop, counts), daemon=True)
    turn, answer, done, other = None, "", False, []
    sampler.start()
    try:
        started = time.monotonic()
        with (folder / "client.stderr").open("wb") as err:
            clean = {k: v for k, v in os.environ.items() if not any(x in k for x in ("SERVICE_TIER", "FAST_MODE"))}
            child = subprocess.Popen([*argv, prompt], cwd=folder / "empty", env=clean, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW)
            deadline = threading.Timer(230, child.terminate)
            deadline.start()
            try:
                for line in child.stdout:
                    event = json.loads(line)
                    item = event.get("item", {})
                    if event["type"] == "turn.started":
                        turn = time.monotonic()
                    if event["type"] == "turn.completed":
                        done = True
                    if event["type"] == "item.completed":
                        if item.get("type") == "agent_message" and item.get("phase") != "commentary":
                            answer = item["text"]
                        elif item.get("type") not in {"agent_message", "mcp_tool_call", "reasoning", "todo_list"}:
                            other.append(item.get("type"))
                        elif item.get("type") == "mcp_tool_call" and (
                                item.get("server") != "wintab" or item.get("status") != "completed"):
                            other.append(item.get("tool"))
                rc = child.wait(timeout=10)
                ended = time.monotonic()
            finally:
                deadline.cancel()
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=10)
    finally:
        stop.set()
        sampler.join(2)
        if server:
            server.shutdown()
            server.server_close()
    result = evaluate(folder, cfg, counts, started, ended, server, turn, answer, done and rc == 0, other)
    save(folder / "result.json", result)
    print(f'{args.case} · {args.model} · ' + ("пройдено" if result["passed"] else "требует проверки"))
    print(f'• Время с запуском клиента — {result["seconds"]} с')
    if result["from_turn_s"] is not None:
        print(f'• От начала хода до первого вызова — {result["from_turn_s"]} с')
    print(f'• Вызовов — {len(result["tools"])}')
    if not result["passed"]:
        print("• Не пройдены проверки — " + ", ".join(k for k, v in result["checks"].items() if not v))
    print(result["response"] or "Агент не вернул ответ")
    print(f"Квитанции — {folder}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--relay":
        relay(Path(sys.argv[2]))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--case", required=True, choices=CASES)
        parser.add_argument("--codex", required=True, help="Absolute path to codex.exe")
        parser.add_argument("--model", required=True, help="Explicit standard-speed model for the independent session")
        parser.add_argument("--package", type=Path, default=ROOT)
        parser.add_argument("--position", type=int, required=True)
        parser.add_argument("--desktop-name", required=True)
        parser.add_argument("--evidence", type=Path, required=True)
        parser.add_argument("--cpu-limit-percent", type=int, help="Require a CPU cap and resource report on a GUI case.")
        opts = parser.parse_args()
        if opts.cpu_limit_percent is not None and (
                opts.case in ("discover", "boundary", "startup") or not 1 <= opts.cpu_limit_percent <= 100):
            parser.error("Choose a GUI case and a CPU limit between 1 and 100.")
        sys.exit(execute(opts))

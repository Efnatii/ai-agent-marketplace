"""Human-readable Win+Tab results. Keep machine data and native media independent."""
from collections import OrderedDict
import json
from pathlib import PureWindowsPath
from threading import Lock
from time import monotonic
from typing import Annotated, Any
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import CallToolResult, TextContent
from pydantic import Field, ValidationError


TITLES = {
    "inspect_executable_launch": "Проверка запущенных экземпляров",
    "list_desktops": "Рабочие столы Win+Tab",
    "begin_run": "Новый тест",
    "launch_application": "Запуск приложения",
    "launch_prepared_application": "Запуск подготовленного приложения",
    "launch_console_test": "Тест программы в отдельном терминале",
    "launch_test_counter": "Запуск тестового счётчика",
    "launch_edge_page": "Открытие страницы в Edge",
    "launch_studio_preview": "Просмотр студии на отдельном столе",
    "attach_test_window": "Подключение тестового окна",
    "run_status": "Состояние теста",
    "list_active_runs": "Открытые тесты",
    "pause_for_review": "Пауза для ручной проверки",
    "resume_run": "Продолжение теста",
    "windows": "Окна теста",
    "inspect_controls": "Элементы окна",
    "start_window_show_watch": "Начало наблюдения за окнами",
    "window_show_events": "Появление окон",
    "invoke_uia_button": "Нажатие кнопки",
    "select_native_combo_item": "Выбор в списке",
    "list_native_edits": "Поля ввода",
    "replace_native_edit_text": "Проверка замены текста",
    "adapter_actions": "Действия приложения",
    "act": "Действие в приложении",
    "capture_edge_page": "Снимок страницы Edge",
    "capture": "Снимок окна",
    "compare_frames": "Сравнение кадров",
    "close_window": "Закрытие окна",
    "stop_test_tree": "Остановка тестовых процессов",
    "read_report": "Подробности проверки",
}


def clean(value):
    return " ".join(str(value).split())


def yes(value):
    return "да" if value else "нет"


def desktop(d):
    if not d.get("position"):
        return "стол недоступен"
    name = d.get("desktop_name") or d.get("name")
    return f'Стол № {d["position"]}' + (f" «{clean(name)}»" if name else "")


def window(w):
    title = w.get("Title") or w.get("ClassName") or "Без заголовка"
    return f'{clean(title)} · PID {w["ProcessId"]} · HWND {w["Hwnd"]}'


def run(d):
    state = {"ready": "готов", "paused": "на паузе", "desktop_removed": "стол удалён",
             "launch_blocked": "запуск заблокирован", "closed": "завершён",
             "host_stopped": "управление остановлено"}
    if startup_conflict(d.get("launch_interruption")):
        state["ready"] = "запуск заблокирован"
    elif d.get("parallel_peer_intact") is False:
        state["ready"] = "ввод заблокирован"
    return f'{desktop(d)} · {clean(d.get("label") or "тест")} · {state.get(d["state"], d["state"])}'


def executable(d):
    matches = d["MatchingProcessIds"]
    copies = d["IdenticalImageCopyProcessIds"]
    unknown = d["UnresolvedSameNameProcessIds"]
    if unknown:
        yield "Не удалось проверить процессы с PID " + ", ".join(map(str, unknown))
    if not d["FileIdentityRead"]:
        yield "Не удалось прочитать идентификатор файла"
    if not d["HardLinksEnumerated"]:
        yield "Список жёстких ссылок может быть неполным"
    if matches:
        originals = [pid for pid in matches if pid not in copies]
        if originals:
            yield "Запущен этот файл · PID " + ", ".join(map(str, originals))
        if copies:
            label = "Запущена точная копия" if len(copies) == 1 else "Запущены точные копии"
            yield label + " · PID " + ", ".join(map(str, copies))
    elif not unknown and d["FileIdentityRead"] and d["HardLinksEnumerated"]:
        yield "Запущенных экземпляров и точных копий не найдено"
    else:
        yield "Совпадений среди проверенных процессов нет"
    if d["FileIdentityRead"] and d["HardLinksEnumerated"]:
        yield "Проверены идентификатор файла и жёсткие ссылки"
    if len(d["KnownImageNames"]) > 1:
        yield "Имена файлов — " + ", ".join(d["KnownImageNames"])


def fields(value, prefix=""):
    """Show adapter-specific values as individual lines, never a dict repr."""
    if isinstance(value, dict):
        for key, child in value.items():
            label = "Действий записано" if key == "recorded_actions" else clean(key)
            yield from fields(child, f"{prefix} · {label}" if prefix else label)
    elif isinstance(value, list):
        for number, child in enumerate(value, 1):
            yield from fields(child, f"{prefix} [{number}]")
    elif value is not None:
        yield f'{prefix or "Результат"} — {yes(value) if isinstance(value, bool) else clean(value)}'


def resource_rows(data, *, usage=False):
    resources = data.get("test_resources")
    if not resources:
        return
    limit = resources.get("cpu_limit_percent")
    if limit is not None:
        yield f"Лимит ЦП для дерева теста — {limit:g} %"
    if usage:
        peak = resources["peak_job_memory_bytes"] / 2**20
        seconds = resources["cpu_time_ms"] / 1000
        yield f"Пик памяти теста — {peak:.1f} МиБ · время ЦП — {seconds:.2f} с".replace(".", ",")


def hosted_rows(state):
    if state["phase"] == "paused":
        yield "Тест на паузе. Действия недоступны."
    elif state["actions"]:
        yield f'Следующий шаг — act с action="{state["actions"][0]}" и текущим run_id. Параметры не нужны.'
    elif state["phase"] == "finished":
        yield "Все действия выполнены. Проверьте результат в окне. Для завершения вызовите close_window."
    elif state["phase"] == "closing":
        yield "Закрытие запрошено. Проверьте состояние процесса."
    elif state["phase"] == "running":
        yield "Действие выполняется. Дождитесь результата."
    else:
        yield "Готовность или результат не подтверждены. Не повторяйте действие или запуск."


def startup_conflict(details):
    if not isinstance(details, dict) or details.get("kind") != "startup_conflict":
        return None
    if details.get("reason") == "image_match":
        cause = "Программа уже запущена из этого EXE или его точной копии."
    elif details.get("reason") == "unresolved":
        cause = "Не удалось проверить одноимённый процесс."
    elif details.get("reason") == "peer_changed":
        cause = "Состав работающих экземпляров не совпал с проверенным."
    elif details.get("reason") == "foreground":
        cause = "Не удалось дождаться устойчивого активного окна."
    elif details.get("reason") == "memory":
        cause = "Недостаточно свободной памяти для теста."
    elif details.get("reason") == "profile":
        cause = "Не удалось подтвердить отдельный тестовый профиль."
    elif details.get("reason") == "runtime":
        cause = "Не подтверждены файлы приложения или адаптера."
    elif details.get("reason") == "host_preflight":
        cause = "Организатор не подтвердил условия запуска."
    else:
        return None
    return f"{cause} Тестовый процесс не создан. Не закрывайте работающие окна и не повторяйте запуск."


def startup_exit(details):
    if not isinstance(details, dict) or details.get("kind") != "startup_exit":
        return None
    phase = {
        "starting": "при создании процесса",
        "waiting_for_window": "в ожидании видимого окна",
        "checking_window": "при поиске подходящего окна",
        "checking_owner": "при проверке владельца окна",
        "assigning_desktop": "при назначении стола",
        "checking_desktop": "при проверке назначения стола",
        "checking_display": "при проверке показа на тестовом столе",
        "final_checks": "при итоговой проверке окна",
    }.get(details.get("phase"), "до подтверждения готовности окна")
    return (f'Запуск остановлен {phase}. Исходный процесс PID {details["launch_pid"]} завершился. '
            f'Код выхода — {details["launch_exit_code"]}. Прошло {details["elapsed_ms"]} мс.')


def exchange_rows(data):
    exchange = data.get("test_exchange")
    if not exchange:
        return
    state = exchange["state"]
    if state == "waiting":
        yield "Подготовлен один ввод. Повторная отправка запрещена."
        return
    if state == "running":
        yield "Идёт обмен со службой. Дождитесь результата."
        return
    yield f'Подтверждённые ответы службы PID {exchange["service_pid"]} — {exchange["replies"]} из {exchange["expected"]}.'
    if state == "exchanged":
        yield "Проверьте результат в приложении. Ответ службы сам по себе не подтверждает сохранение."
    elif state == "refused":
        yield "Запрос отклонён до передачи данных службе. Не повторяйте ввод."
    else:
        yield "Часть данных могла сохраниться. Проверьте результат у получателя. Не повторяйте ввод."


def studio_rows(item):
    yield f'{item["application"]} · копия на отдельном рабочем столе Windows · только просмотр'
    if item.get("child_verified"):
        yield f'Проверен PID студии {item["pid"]} · свежий кадр — {yes(item["fresh_frame"])}'
    else:
        yield "Активный процесс студии не подтверждён. Проверьте run_status перед следующим действием."
    yield f'{item["state"]} · {item.get("message", "Нет актуальной квитанции")}'
    if item.get("output"):
        yield f'Файл вывода — {item["output"]} · {item["output_size"]} Б'


def rows(name, d, args):
    if name == "inspect_executable_launch":
        yield from executable(d)
    elif name == "list_desktops":
        if d.get("server_version"):
            yield f'Подключён WinTab {d["server_version"]}'
        if d.get("assigned_application"):
            target = next((desktop(i) for i in d["desktops"] if i["id"] == d["assigned_desktop"]), "стол недоступен")
            yield f'Подготовлено «{d["assigned_application"]}» · {target}'
            if d.get("run_id"):
                yield f'Тест — {d["run_id"]}'
        for item in d["desktops"]:
            yield (desktop(item) + (" · активен" if item["id"] == d["active"] else "")
                   + f' · код {item["code"]}')
        if not d.get("assigned_application"):
            yield "Microsoft Edit и More — launch_console_test(program, desktop_id). Тестовый файл создаёт и сохраняет сам плагин."
    elif name == "begin_run":
        yield desktop(d)
        yield f'Активный стол сохранён — {yes(d["active_desktop_preserved"])}'
        if d.get("desktop_name_warning"):
            yield d["desktop_name_warning"]
        yield f'Тест — {d["run_id"]}'
    elif name in {"launch_application", "launch_prepared_application", "launch_test_counter", "launch_console_test",
                  "launch_edge_page", "launch_studio_preview", "attach_test_window"}:
        if d.get("studio"):
            yield f'Тест — {d["run_id"]}'
            yield from studio_rows(d["studio"])
            yield "Далее указаны проверки окна просмотра Win+Tab."
        if d.get("ExternalReview"):
            yield "Пауза. Фокус перешёл на ранее открытое рабочее окно. Тестовое окно размещено отдельно."
            yield f'Проверьте run_status для теста {d["run_id"]}. Не повторяйте запуск и не закрывайте окно.'
        if name in {"launch_prepared_application", "launch_console_test"}:
            yield f'{d["application"]} · {desktop(d)}'
            yield f'Тест — {d["run_id"]}'
            if name == "launch_console_test":
                yield f'Программа работает в отдельной консоли Windows · PID {d["console_pid"]}'
                yield "Снимите окно до действия. Тест использует отдельный файл WinTab.txt."
            if d.get("hosted"):
                yield from hosted_rows(d["hosted"])
            if d.get("test_service_refused"):
                yield "Окно открыто, но после запуска проверка очереди не прошла. Ввод заблокирован."
                yield "Проверьте снимок и run_status. Не повторяйте запуск."
            elif d.get("test_service_pid"):
                if d.get("parallel_peer_verified"):
                    yield "Подтверждён один ранее открытый экземпляр. Работайте только с новым окном."
                yield f'До запуска подтверждён PID тестовой службы — {d["test_service_pid"]}. Доставку проверьте отдельно.'
                yield from exchange_rows(d)
            elif d["test_owner_verified_isolation"]:
                yield "Организатор проверил отдельные данные и маршрут команд для теста."
            if not d.get("ExternalReview"):
                yield "Действия — " + (", ".join(d["prepared_actions"]) or "только наблюдение")
        if d.get("ChildProcessesBlocked"):
            yield "AppContainer · Windows подтвердила запрет создания дочерних процессов."
            yield "Общие службы и запись самим приложением проверяются отдельно."
        yield window(d["Window"])
        if "ForegroundPreserved" in d:
            yield f'Фокус сохранён — {yes(d["ForegroundPreserved"])}'
            if d.get("OffscreenStartVerified"):
                yield "Запуск за пределами экрана подтверждён"
            if (d.get("ShellCloakAtPlacement") or 0) & 2:
                yield "При размещении Windows скрывала окно с рабочего стола"
        if d.get("edge_pid"):
            yield f'Edge · PID {d["edge_pid"]}'
        yield from resource_rows(d)
    elif name == "run_status":
        yield run(d)
        if d.get("studio"):
            yield from studio_rows(d["studio"])
        conflict = startup_conflict(d.get("launch_interruption"))
        if conflict:
            yield conflict
        elif d.get("state") == "host_stopped":
            yield "Проверьте окно. Не повторяйте запуск и ввод."
        elif d.get("hosted") and d.get("state") == "ready" and d.get("process_alive"):
            yield from hosted_rows(d["hosted"])
        if d.get("test_service_pid"):
            yield f'Назначенная служба · PID {d["test_service_pid"]} · процесс работает — {yes(d["test_service_alive"])}'
            if d.get("parallel_peer_intact") is False:
                yield "Изменился исходный процесс, служба или профиль. Не вводите текст и не повторяйте запуск."
            elif d["test_service_refused"]:
                yield "Проверка очереди не пройдена. Изменения заблокированы до конца сеанса."
            elif not conflict:
                yield from exchange_rows(d)
        if (d.get("process") or {}).get("child_processes_blocked"):
            yield "При запуске Windows подтвердила запрет создания дочерних процессов в AppContainer."
        w = d["review_window"]
        if w:
            location = "свёрнуто" if w["minimized"] else (
                "в пределах экрана" if w["intersects_monitor"] else "вне экрана")
            yield f'{w["title"] or "Окно"} · {location} · HWND {w["hwnd"]}'
        else:
            yield "Видимое окно для проверки не подтверждено"
        if d["desktop_visit_detected"]:
            yield "Зафиксирован переход на тестовый стол"
        if d["desktop_review_watch_alive"] is False:
            yield "Наблюдение за переключением столов остановлено"
        if (d.get("launch_interruption") or {}).get("kind") == "external_review":
            yield "Сменилось рабочее окно. Тестовое окно было размещено, команды приостановлены."
            yield "Проверьте кадр через capture. Возобновляйте тест только после согласования."
        elif d.get("launch_interruption") and not conflict:
            yield (startup_exit(d["launch_interruption"])
                   or "Запуск был прерван. Проверьте оставшиеся процессы")
            if d["launch_interruption"].get("kind") == "startup_exit":
                first = d["launch_interruption"].get("first_window_ms")
                if first is None:
                    yield "До завершения процесса плагин не обнаружил видимого окна теста"
                else:
                    yield f"Первое видимое окно процесса теста обнаружено через {first} мс"
                if d.get("test_tree_processes") == 0:
                    yield "Окон этого дерева процессов больше нет"
        if d.get("operation_in_progress"):
            yield "Операция ещё выполняется"
        if d.get("process"):
            alive = "неизвестно" if d["process_alive"] is None else yes(d["process_alive"])
            yield f'PID {d["process"]["pid"]} · процесс работает — {alive}'
        if d.get("test_tree_processes") is not None:
            yield f'Процессов теста — {d["test_tree_processes"]}'
        yield from resource_rows(d, usage=True)
        yield f'Сохранено кадров — {len(d["frames"])}'
    elif name == "list_active_runs":
        yield f'Доступно тестов — {len(d["runs"])}'
        if d["unavailable"]:
            yield f'Не удалось проверить — {len(d["unavailable"])}'
        for item in d["runs"]:
            yield f'{run(item)} · {item["run_id"]}'
    elif name == "pause_for_review":
        yield "Новые действия приостановлены"
        yield "Перед переходом через Win+Tab проверьте состояние окна"
        if not d["pending_action_revocation"]:
            yield "Отмена уже отправленных действий не подтверждена"
    elif name == "resume_run":
        yield "Тест готов к работе"
        if d.get("hwnd"):
            yield f'Окно — HWND {d["hwnd"]}'
    elif name == "windows":
        yield f'На тестовом столе — {len(d["Windows"])}'
        for w in d.get("UnplacedWindows", ()):
            yield "Вне тестового стола · " + window(w)
        for w in d["Windows"]:
            yield window(w)
    elif name in {"inspect_controls", "list_native_edits"}:
        controls = d["Elements" if name == "inspect_controls" else "Controls"]
        yield f'Получено элементов — {len(controls)}' + (" · достигнут лимит запроса" if d["Truncated"] else "")
        for c in controls:
            if "Hwnd" in c:
                yield f'HWND {c["Hwnd"]} · ({c["Left"]}, {c["Top"]}) — ({c["Right"]}, {c["Bottom"]})'
            else:
                yield " · ".join(filter(None, (c["Type"].removeprefix("ControlType."), c["Name"],
                                               c["Id"], c["Value"], "" if c["Enabled"] else "недоступен")))
    elif name in {"start_window_show_watch", "window_show_events"}:
        yield f'PID {d["pid"]} · наблюдение ' + ("идёт" if d["watching"] else "остановлено")
        yield f'Событий показа — {d["observed"]}'
        if d["dropped"]:
            yield f'За пределами журнала — {d["dropped"]}'
        for e in d["events"]:
            yield (f'№ {e["sequence"]} · HWND {e["hwnd"]} · пересекает экран — '
                   f'{yes(e["intersects_monitor_at_delivery"])} · DWM {e["dwm_cloaked_at_delivery"]}')
    elif name == "invoke_uia_button":
        yield f'Кнопка «{d["AutomationId"]}» · вызов выполнен — {yes(d["Invoked"])}'
    elif name == "select_native_combo_item":
        yield f'Список № {d["ControlId"]} · индекс выбранного пункта — {d["SelectedIndex"]}'
        yield f'Приложение уведомлено — {yes(d["Notified"])}'
    elif name == "replace_native_edit_text":
        yield f'Поле HWND {d["Hwnd"]} · замена подтверждена — {yes(d["Verified"])}'
        yield f'Длина текста в единицах UTF-16 — {d["Length"]}'
        if d.get("test_exchange"):
            yield from exchange_rows(d)
        else:
            yield "Проверьте результат в приложении. Здесь проверен только текст поля."
    elif name == "adapter_actions":
        if d.get("hosted"):
            yield from hosted_rows(d["hosted"])
            return
        yield f'Отдельная очередь — {yes(d["private_action_queue"])}'
        yield f'Отмена ожидающих действий — {yes(d["pending_action_revocation"])}'
        yield from d["actions"]
    elif name == "act":
        if d.get("hosted"):
            yield f'Адаптер подтвердил действие {d["action"]}. Проверьте результат на снимке.'
            yield from hosted_rows(d["hosted"])
            return
        yield f'{d["action"]} · ' + ("адаптер сообщил об успехе" if d["ok"] else "приложение сообщило об ошибке")
        yield f'Фокус сохранён — {yes(d["foreground_preserved"])}'
        if "queue_owner_pid" in d:
            yield f'Очередь адаптера — PID {d["queue_owner_pid"]}'
            yield "Если команда уходит дальше, отдельно проверьте получателя и результат."
        yield from fields(d["result"])
    elif name == "capture":
        yield f'{d["label"]} · {d["Width"]} × {d["Height"]} пикс. · {d["Method"]}'
        yield f'Номер для сравнения — {d["frame_number"]}'
        if d["frame_number"] == 2:
            yield "Если окно и способ съёмки совпадают, вызовите compare_frames только с run_id"
    elif name == "capture_edge_page":
        yield f'{d["width"]} × {d["height"]} пикс. · координаты от 0 до 1'
    elif name == "compare_frames":
        yield "Проверка пройдена" if d["passed"] else "Проверка не пройдена"
        percent = format(d["changed_percent"], ".8g").replace(".", ",")
        yield f'Изменилось пикселей — {percent} %'
        yield f'Ожидалось от {args.get("min_changed_percent", 0)} до {args.get("max_changed_percent", 100)} %'
        yield f'Допуск на канал — {d["tolerance"]}'
    elif name == "close_window":
        yield f'Запрошено закрытие окна HWND {d["Hwnd"]} · PID {d["ProcessId"]}'
        if d.get("test_tree_processes") == 0:
            if d.get("stopped_disposable"):
                yield "Оставшиеся процессы одноразового теста остановлены."
            yield "В тестовой группе Windows не осталось процессов."
            yield from resource_rows(d, usage=True)
        else:
            yield "Завершение процесса проверяется отдельно"
    elif name == "stop_test_tree":
        yield "Запрошена остановка" if d["StopRequested"] else "Работающих процессов не было"
        yield f'Процессов до запроса — {d["PreviousProcessCount"]}'
        if "StopConfirmed" in d:
            yield "Остановка подтверждена" if d["StopConfirmed"] else "Процессы ещё завершаются. Проверьте run_status."
            yield f'Процессов в дереве после запроса — {d["RemainingProcesses"]}'
    else:
        raise ValueError(name)


# Only text continuations are retained. Never persist window text, image bytes or
# action parameters to a new file, and never re-run a command to show its result.
_pages = OrderedDict()
_lock = Lock()


def expire():
    while _pages and next(iter(_pages.values()))[0] <= monotonic():
        _pages.popitem(last=False)


def more(key, page):
    return f"\n\nПрочитать подробнее — read_report · {key} · стр. {page}"


def read_report(report_id: str, page: Annotated[int, Field(ge=1)] = 1) -> dict[str, Any]:
    """Прочитать продолжение отчёта по коду report_id и номеру страницы page без повторения действия."""
    with _lock:
        expire()
        if report_id not in _pages:
            raise ValueError("Отчёт недоступен. Проверьте код и подключение к исходному серверу.")
        _, header, pages = _pages[report_id]
        if page > len(pages):
            raise ValueError(f"В продолжении отчёта страниц — {len(pages)}.")
        return dict(report_id=report_id, page=page, pages=len(pages), heading=header, text=pages[page - 1])


def report(name, d, args):
    if name == "read_report":
        tail = more(d["report_id"], d["page"] + 1) if d["page"] < d["pages"] else ""
        return f'{d["heading"]} · {d["page"]} из {d["pages"]}\n{d["text"]}{tail}'
    header = PureWindowsPath(d["Executable"]).name if name == "inspect_executable_launch" else TITLES[name]
    result = [header]
    details = []
    size = 0
    for row in rows(name, d, args):
        line = "• " + clean(row)
        size += len(line) + 1
        if not details and size <= 850 and len(result) <= 8:
            result.append(line)
        elif size <= 128_000:
            details.append(line)
        else:
            details.append("• Достигнут предел текста отчёта. Не повторяйте действие для получения подробностей.")
            break
    if name == "list_desktops":
        details.extend(f'• Стол № {item["position"]} — {item["id"]}' for item in d["desktops"])
    if name in {"launch_application", "launch_prepared_application", "launch_test_counter", "launch_console_test",
                "launch_edge_page", "launch_studio_preview", "attach_test_window"}:
        details.append(f'• Стол — {d["Window"]["Desktop"]}')
        if "ShellCloakAtPlacement" in d:
            details.append(f'• Маска скрытия при размещении — {d["ShellCloakAtPlacement"]}')
            details.append(f'• Запуск вне экрана подтверждён — {yes(d["OffscreenStartVerified"])}')
        if d.get("FirstWindowMs") is not None:
            details.append(f'• Первое видимое окно теста обнаружено через {d["FirstWindowMs"]} мс')
            details.append(f'• Размещение подтверждено через {d["PlacementMs"]} мс')
    if (name == "run_status" and d.get("launch_interruption")
            and d["launch_interruption"].get("kind") not in ("startup_exit", "startup_conflict")):
        details.extend("• " + line for line in fields(d["launch_interruption"]))
    if name == "capture":
        details.append(f'• Полный идентификатор кадра — {d["frame_id"]}')
    if name in {"capture", "compare_frames"}:
        details.append(f'• Файл — {d["path"]}')
    if details:
        pages = [""]
        for line in details:
            while line:
                if len(pages[-1]) + len(line) > 3200 and pages[-1]:
                    pages.append("")
                pages[-1] += ("\n" if pages[-1] else "") + line[:3200]
                line = line[3200:]
        key = uuid4().hex[:16]
        with _lock:
            expire()
            if len(_pages) >= 24:
                _pages.popitem(last=False)
            _pages[key] = (monotonic() + 900, header, pages)
        result[-1] += more(key, 1)
    return "\n".join(result)


MESSAGES = {
    "Timed out waiting for a visible window from the tracked test processes.": (
        "Время ожидания подходящего окна истекло. Проверьте run_status и результат в приложении перед повтором."),
    "Foreground changed during the adapter action. Check the actual effect before retrying.": (
        "Фокус изменился во время команды. Она могла выполниться. Тест на паузе. "
        "Не повторяйте команду, не закрывайте окно и не снимайте паузу. Проверьте run_status и кадр "
        "через capture с backend=windows_graphics_capture."),
    "Review capture requires Windows Graphics Capture.": (
        "На паузе доступен снимок с backend=windows_graphics_capture. Снимать паузу для этого не нужно."),
    "Foreground changed during test startup. See launch_interruption in run_status.": (
        "При запуске сменилось активное окно. Тест приостановлен. Проверьте состояние через run_status."),
    "Start a test instance first.": "Сначала запустите тестовый экземпляр приложения.",
    "CPU limits require a managed test job.": (
        "Лимит ЦП требует отдельного дерева процессов. Для сохранённого или расходуемого теста задайте "
        "isolate_process_tree=true. Выход сервера завершит дерево."),
    "Could not set the test job CPU limit.": "Windows отказала в установке лимита ЦП. Приложение не запускалось.",
    "Could not read the test job CPU limit.": "Windows не вернула лимит ЦП. Проверьте состояние теста.",
    "Windows did not confirm the requested test job CPU limit.": "Windows не подтвердила лимит ЦП. Запуск остановлен.",
    "Could not restrict direct child process creation.": (
        "Windows отклонила запрет создания дочерних процессов. Не ослабляйте настройки при повторе."),
    "Could not read the child process policy.": (
        "Windows не вернула политику дочерних процессов. Проверьте run_status. Не повторяйте запуск без защиты."),
    "Windows did not confirm the requested child process restriction.": (
        "Windows не подтвердила запрет создания дочерних процессов. Проверьте run_status. Не ослабляйте настройки."),
    "Expected the original single-process test window.": (
        "Окно принадлежит другому процессу. Проверьте run_status до новых действий."),
    "An existing absolute path to the test EXE is required.": "Укажите полный путь к существующему файлу .exe.",
    "Invalid run ID.": "Проверьте идентификатор теста.",
    "This server does not own the run.": (
        "Тест недоступен на этом сервере. Подключитесь к исходному серверу и проверьте list_active_runs. "
        "Не повторяйте запуск."),
    "Unknown run ID.": "Тест не найден. Проверьте список открытых тестов.",
    "Select an inactive test desktop.": "Выберите неактивный тестовый стол.",
    "The selected desktop no longer exists. Read list_desktops again.": "Стол удалён. Обновите список столов.",
    "The test run is paused. Return to your working desktop and resume it.": (
        "Тест на паузе. Продолжайте только после возврата пользователя и согласования с ним."),
    "Use a ready test run without a launched process.": "Нужен готовый тест без запущенного процесса.",
    "Only a window launched by this run can be closed through MCP.": "Закрыть можно только окно, запущенное этим тестом.",
    "The test application did not advertise that action.": "Приложение не поддерживает это действие.",
    "The frame ID is not in this run.": (
        "Кадр не найден в этом тесте. Укажите номера кадров. Если снято ровно два кадра одного окна "
        "одним способом, передайте только run_id."),
    "Minimum changed percent must not exceed the maximum.": "Минимум изменений не может превышать максимум.",
}


def failure(name, reason):
    return CallToolResult(isError=True, content=[
        TextContent(type="text", text=f'{TITLES.get(name, "Win+Tab")} · ошибка\n• {clean(reason)}')
    ])


class ReportingMCP(FastMCP):
    """Adapt only the external MCP boundary. Internal Python calls keep their data."""

    prepared = None

    async def list_tools(self):
        tools = await super().list_tools()
        if self.prepared:
            tools = [t for t in tools if self.prepared.visible(t.name)]
        for tool in tools:
            tool.title = TITLES[tool.name]
            if self.prepared and self.prepared.hosted:
                tool.inputSchema = {**tool.inputSchema, "properties": {
                    k: v for k, v in tool.inputSchema["properties"].items()
                    if k not in {"hwnd", "parameters", "wait_seconds", "backend"}}}
                if tool.name == "act":
                    tool.description = "Run the next named action once with run_id and action. Check its effect with capture."
                elif tool.name == "capture":
                    tool.description = "Capture only the assigned window with Windows Graphics Capture."
                elif tool.name == "launch_prepared_application":
                    tool.description = (f'Open "{self.prepared.spec.name}" once on its assigned inactive desktop. '
                                        'Use the returned run_id and adapter_actions to see the next action.')
            # Only raw mode has structuredContent. A published outputSchema
            # would require it on every successful response, even screenshots.
            tool.outputSchema = None
            tool.inputSchema["properties"] = {
                **tool.inputSchema["properties"],
                "title": {"type": "string", "maxLength": 120, "description": "Короткая подпись действия в чате."},
                "output_format": {"type": "string", "enum": ["report", "raw"], "default": "report",
                                  "description": "Omit in chat, including when reading details. Only external JSON clients use raw."},
            }
        return tools

    async def call_tool(self, name, arguments):
        args = dict(arguments)
        mode = args.pop("output_format", "report")
        title = args.pop("title", "")
        terminal = getattr(self, "terminal_for", lambda _: None)(args.get("run_id"))
        if terminal and not terminal.allowed(name, args):
            return failure(name, "Для этого запуска доступны только назначенные действия терминала и проверка результата.")
        if name == "launch_console_test" and set(args) != {"program", "desktop_id"}:
            return failure(name, "Укажите только program и desktop_id из list_desktops.")
        if self.prepared and not self.prepared.allowed(name, args):
            return failure(name, "Этот сеанс разрешает только назначенное приложение и его тест.")
        if mode not in ("report", "raw"):
            return failure(name, "Выберите формат report или raw.")
        if not isinstance(title, str) or len(title) > 120 or len(title.splitlines()) > 1:
            return failure(name, "Подпись должна занимать одну строку до 120 символов.")
        try:
            response = await super().call_tool(name, args)
        except ToolError as error:
            if mode == "raw":
                raise
            cause = error.__cause__
            if isinstance(cause, ValidationError):
                reason = "Проверьте параметры — " + ", ".join(
                    ".".join(map(str, item["loc"])) for item in cause.errors(include_input=False))
            else:
                message = str(cause or error)
                stopped = startup_exit(getattr(cause, "details", None))
                if stopped:
                    run_id = self.prepared.run_id if self.prepared else args.get("run_id")
                    reason = (f"{stopped} Готовность окна не подтверждена. Не повторяйте запуск. "
                              f"Для проверки окна и оставшихся процессов достаточно run_status для теста {run_id}.")
                else:
                    reason = MESSAGES.get(message, message)
            return failure(name, reason)

        if isinstance(response, CallToolResult):
            data, media = response.structuredContent, response.content
        else:
            _, data = response
            media = []
        if mode == "raw":
            return [TextContent(type="text", text=json.dumps(data, ensure_ascii=False)), *media], data
        try:
            text = report(name, data, args)
        except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
            # The command already ran. A presentation error must not invite a second action.
            text = f"{TITLES[name]}\n• Не удалось оформить результат. Проверьте состояние перед повтором."
        # Codex renders structuredContent as a second, visible JSON card.
        return [TextContent(type="text", text=text), *media]

import json
import re
import time
from uuid import uuid4

from desktop_backend import DesktopError, identity, note, run_native, save


ACTION_ID = re.compile(r"[a-z][a-z0-9_.-]{0,79}")


def adapter_directory(folder, record):
    process = record["process"]
    if not process or not process.get("adapter"):
        raise DesktopError("Launch a test application that supports the Win+Tab action adapter.")
    root = folder / "io"
    directory = root / process["adapter"]
    if directory.resolve() != directory or not directory.is_dir():
        raise DesktopError("The action adapter folder no longer matches this test instance.")
    return directory


def read_message(path):
    with path.open(encoding="utf-8-sig") as file:
        message = file.read(32769)
    if len(message) > 32768:
        raise DesktopError("The action adapter message is too large.")
    data = json.loads(message)
    if not isinstance(data, dict):
        raise DesktopError("The action adapter message must be a JSON object.")
    return data


def ready(folder, record):
    window = identity(record)
    directory = adapter_directory(folder, record)
    run_native(folder, record, "observe", window)
    try:
        manifest = read_message(directory / "ready.json")
    except (OSError, ValueError) as error:
        raise DesktopError("The test process has yet to publish a valid action adapter manifest.") from error
    actions = manifest.get("actions")
    if (manifest.get("protocol") != 1 or manifest.get("pid") != window["processId"]
            or not isinstance(actions, list) or not actions or len(actions) > 100
            or not all(isinstance(item, str) and ACTION_ID.fullmatch(item) for item in actions)
            or len(actions) != len(set(actions))):
        raise DesktopError("The action adapter manifest does not match this test process or protocol.")
    return directory, actions


def dispatch(folder, record, action, parameters, wait_seconds):
    if record["state"] != "ready":
        raise DesktopError("The test run is paused. Return to your working desktop and resume it.")
    directory, actions = ready(folder, record)
    if action not in actions:
        raise DesktopError("The test application did not advertise that action.")
    window = identity(record)
    baseline = run_native(folder, record, "observe", window)["Foreground"]
    token = uuid4().hex
    request = directory / f"{token}.request.json"
    pending = directory / f"{token}.tmp"
    response = directory / f"{token}.response.json"
    message = json.dumps({"id": token, "action": action, "parameters": parameters}, ensure_ascii=False)
    if len(message) > 16000:
        raise DesktopError("The requested action parameters are too large.")
    deadline = time.monotonic() + wait_seconds
    pending.write_text(message, encoding="utf-8")
    pending.replace(request)
    try:
        run_native(folder, record, "signalAdapter", window, timeout=4)
        while True:
            observed = run_native(folder, record, "observe", window, timeout=4)
            if observed["Foreground"] != baseline:
                raise DesktopError("Foreground changed during the adapter action.")
            if response.is_file():
                data = read_message(response)
                if (data.get("id") != token or data.get("pid") != window["processId"]
                        or type(data.get("ok")) is not bool):
                    raise DesktopError("The adapter returned a response for a different request or process.")
                break
            if time.monotonic() >= deadline:
                raise DesktopError("The adapter did not acknowledge the action before its deadline.")
            time.sleep(0.20)
    except (DesktopError, OSError, ValueError) as error:
        record["state"] = "paused"
        save(folder, record)
        note(folder, "act", {"action": action, "id": token, "ok": False, "error": str(error)})
        raise DesktopError(f"{error} Check the actual effect before retrying.") from error
    finally:
        request.unlink(missing_ok=True)
    result = {"action": action, "id": token, "ok": data["ok"],
              "result": data.get("result"), "foreground_preserved": True}
    note(folder, "act", result)
    return result

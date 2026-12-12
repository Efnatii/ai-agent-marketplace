import asyncio
import json
import re
import time
from uuid import uuid4

from desktop_backend import DesktopError, identity, note, run_native, save
from review_hold import review_hold_path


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
    pipe = record["process"].get("action_pipe")
    if pipe is not None and (not re.fullmatch(r"WinTabVisualTests\.Actions\.[0-9a-f]{32}", pipe)
                             or manifest.get("review_hold") is not True):
        raise DesktopError("The private adapter requires a valid queue and pending action revocation.")
    if manifest.get("action_pipe") != pipe:
        raise DesktopError("The adapter did not confirm the private queue assigned to this test instance.")
    return directory, actions, manifest.get("review_hold") is True


def supports_review_hold(directory, process_id):
    try:
        manifest = read_message(directory / "ready.json")
    except (OSError, ValueError, DesktopError):
        return False
    return (manifest.get("pid") == process_id and manifest.get("protocol") == 1
            and manifest.get("review_hold") is True)


async def dispatch(folder, record, action, parameters, wait_seconds):
    directory, actions, supports_review = ready(folder, record)
    if action not in actions:
        raise DesktopError("The test application did not advertise that action.")
    if "review_epoch" not in record:
        record["review_epoch"] = uuid4().hex
        save(folder, record)
    hold = review_hold_path(folder, record)
    if hold is None:
        raise DesktopError("The test run's review permission does not match the adapter.")
    window = identity(record)
    baseline = run_native(folder, record, "observe", window)["Foreground"]
    token = uuid4().hex
    request = directory / f"{token}.request.json"
    pending = directory / f"{token}.tmp"
    response = directory / f"{token}.response.json"
    payload = {"id": token, "action": action, "parameters": parameters}
    if supports_review:
        payload["review_epoch"] = record["review_epoch"]
    message = json.dumps(payload, ensure_ascii=False)
    if len(message) > 16000:
        raise DesktopError("The requested action parameters are too large.")
    deadline = time.monotonic() + wait_seconds
    try:
        pending.write_text(message, encoding="utf-8")
        sent = run_native(folder, record, "dispatchAdapter", window, timeout=4,
                          expectedForeground=baseline, pending=str(pending), requestPath=str(request),
                          reviewPath=str(hold), actionPipe=record["process"].get("action_pipe"))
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
            await asyncio.sleep(0.20)
    except (asyncio.CancelledError, DesktopError, OSError, ValueError) as error:
        record["state"] = "paused"
        # A claimed request may outlive this MCP call. Revoke its permission
        # before releasing the run lock or handing control back to the client.
        try:
            hold.touch(exist_ok=True)
        finally:
            save(folder, record)
        cancelled = isinstance(error, asyncio.CancelledError)
        detail = "MCP client cancelled the action." if cancelled else str(error)
        note(folder, "act", {"action": action, "id": token, "ok": False, "error": detail})
        if cancelled:
            raise
        raise DesktopError(f"{error} Check the actual effect before retrying.") from error
    finally:
        pending.unlink(missing_ok=True)
        request.unlink(missing_ok=True)
    result = {"action": action, "id": token, "ok": data["ok"],
              "result": data.get("result"), "foreground_preserved": True}
    if "QueueOwnerPid" in sent:
        result["queue_owner_pid"] = sent["QueueOwnerPid"]
    note(folder, "act", result)
    return result

"""JSON field selection, request assembly and bounded HTTP status polling."""

import json
import math
import re
import subprocess
import time

ARRAY_INDEX = re.compile(r"0|[1-9][0-9]*")


def pointer(value):
    if not value.startswith("/") or re.search(r"~(?![01])", value):
        raise ValueError(f"Use a nonempty JSON Pointer such as /data/id. Received {value!r}.")
    return [step.replace("~1", "/").replace("~0", "~") for step in value[1:].split("/")]


def select(value, path):
    for key in pointer(path):
        if isinstance(value, dict):
            value = value[key]
        elif isinstance(value, list) and ARRAY_INDEX.fullmatch(key):
            value = value[int(key)]
        else:
            raise KeyError(key)
    return value


def scalar(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)) and (not isinstance(value, float) or math.isfinite(value)):
        return json.dumps(value, allow_nan=False)
    raise ValueError("A JSON placeholder must select a non-null scalar.")


def attach_fields(payload, text, typed, encoded=()):
    if not isinstance(payload, dict):
        raise ValueError("JSON fields require an object body.")
    seen = set()
    for flag, pairs in (("--json-text", text), ("--json-field", typed), ("--json-base64", encoded)):
        for path, value in pairs:
            keys = pointer(path)
            if path in seen:
                raise ValueError(f"Repeated JSON field: {path}.")
            seen.add(path)
            container = payload
            for key in keys[:-1]:
                if isinstance(container, dict):
                    container = container.setdefault(key, {})
                elif isinstance(container, list):
                    container = container[existing_index(container, key, path)]
                else:
                    raise ValueError(f"{flag} must traverse an object or array at {path}.")
            value = json.loads(value) if flag == "--json-field" else value
            if isinstance(container, dict):
                container[keys[-1]] = value
            elif isinstance(container, list):
                container[existing_index(container, keys[-1], path)] = value
            else:
                raise ValueError(f"{flag} must write into an object or array at {path}.")
    return payload


def existing_index(items, key, path):
    if not ARRAY_INDEX.fullmatch(key) or int(key) >= len(items):
        raise ValueError(f"Expected an existing array index at {path}.")
    return int(key)


def poll_rules(args):
    has_rules = args.until or args.fail_if or args.poll_interval is not None or args.poll_timeout is not None
    if not has_rules:
        return None
    if args.method != "GET" or not args.until or not args.response or args.out:
        raise ValueError("Polling requires GET, --until PATH=JSON and --response without --out.")
    interval = 1.0 if args.poll_interval is None else args.poll_interval
    timeout = 120.0 if args.poll_timeout is None else args.poll_timeout
    if not 0.01 <= interval <= 300 or not 0.05 <= timeout <= 3600:
        raise ValueError("Use poll interval 0.01–300 s and timeout 0.05–3600 s.")
    ready, failed = [], []
    for target, pairs in ((ready, args.until), (failed, args.fail_if)):
        for path, value in pairs:
            pointer(path)
            target.append((path, json.loads(value)))
    return ready, failed, interval, timeout


def matching_condition(payload, conditions):
    for path, expected in conditions:
        try:
            actual = select(payload, path)
        except (KeyError, IndexError):
            continue
        if type(actual) is type(expected) and actual == expected:
            return path, actual
    return None


def poll(command, headers, rules, request_timeout, secrets):
    ready, failed, interval, timeout = rules
    deadline = time.monotonic() + timeout
    curl_args = [*command, "--write-out", "\n%{http_code}"]
    max_time = curl_args.index("--max-time") + 1
    while (remaining := deadline - time.monotonic()) > 0.001:
        curl_args[max_time] = f"{min(request_timeout, remaining):.3f}"
        result = subprocess.run(curl_args, input=headers, stdout=subprocess.PIPE)
        body, _, code = result.stdout.rpartition(b"\n")
        http_status = f"HTTP {code.decode('ascii')}, " if code.isdigit() and code != b"000" else ""
        if result.returncode:
            raise ValueError(f"Status request failed ({http_status}curl code {result.returncode}).")
        payload = json.loads(body)
        match = matching_condition(payload, failed)
        if match:
            path, value = match
            detail = f"{path}={json.dumps(value, ensure_ascii=False)}"
            for secret in secrets:
                detail = detail.replace(secret, "[redacted]")
                detail = detail.replace(json.dumps(secret, ensure_ascii=False)[1:-1], "[redacted]")
            raise ValueError(f"The provider status matched a failure condition: {detail[:240]}.")
        if matching_condition(payload, ready):
            result.stdout = body
            return result
        time.sleep(max(0, min(interval, deadline - time.monotonic())))
    raise ValueError(f"The provider did not return a ready status within {timeout:g} seconds.")

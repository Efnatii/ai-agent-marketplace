"""Verify observable results of normal ImageGen calls and write a receipt."""

from datetime import datetime, timezone
from hashlib import file_digest
import json
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

from image_json import pointer, select
from image_profiles import read_object


OPERATIONS = {"generate", "edit", "request", "models", "pipeline", "raster", "adapter"}
IMAGE_FIELDS = {"format", "width", "height", "frames", "durations_ms", "transparent", "sha256"}
CHECK_FIELDS = {
    "image": {"path", "equals"},
    "json": {"path", "pointer", "equals"},
    "text": {"path", "contains"},
    "files": {"pattern", "count"},
    "pixel": {"path", "at", "equals"},
}


def relative_path(value):
    if not isinstance(value, str) or not value.strip() or "\\" in value or ":" in value:
        raise ValueError("Check paths must be relative to the case directory. Use forward slashes.")
    path = Path(value)
    if path.is_absolute() or path == Path(".") or ".." in path.parts:
        raise ValueError("Check paths must stay inside the case directory.")
    return path


def validate_check(check):
    kind = check.get("type") if isinstance(check, dict) else None
    if not isinstance(kind, str) or kind not in CHECK_FIELDS or check.keys() != CHECK_FIELDS[kind] | {"type"}:
        raise ValueError(f"Invalid fields for verification check {kind!r}.")
    relative_path(check["pattern"] if kind == "files" else check["path"])
    if kind == "files" and (type(check["count"]) is not int or check["count"] < 0):
        raise ValueError("A files check requires a nonnegative count.")
    if kind == "json":
        if not isinstance(check["pointer"], str):
            raise ValueError("A json check requires a JSON Pointer.")
        pointer(check["pointer"])
    if kind == "text" and (not isinstance(check["contains"], str) or not check["contains"]):
        raise ValueError("A text check requires a nonempty contains value.")
    if kind == "image" and (not isinstance(check["equals"], dict) or not check["equals"]
                            or check["equals"].keys() - IMAGE_FIELDS):
        raise ValueError("An image check requires one or more recognized image properties.")
    if kind == "pixel":
        at, rgba = check["at"], check["equals"]
        if (not isinstance(at, list) or len(at) != 2 or any(type(v) is not int or v < 0 for v in at)
                or not isinstance(rgba, list) or len(rgba) != 4
                or any(type(v) is not int or not 0 <= v <= 255 for v in rgba)):
            raise ValueError("A pixel check requires an [x, y] position and four RGBA bytes.")


def validate_suite(suite):
    if suite.keys() - {"target", "cases"}:
        raise ValueError("A verification suite accepts target and cases.")
    target, cases = suite.get("target"), suite.get("cases")
    if (not isinstance(target, dict) or target.keys() != {"provider", "model"}
            or any(not isinstance(value, str) or not value.strip() for value in target.values())):
        raise ValueError("Give a target with provider and model labels.")
    if not isinstance(cases, list) or not cases:
        raise ValueError("A verification suite needs at least one case.")
    names = set()
    for case in cases:
        if not isinstance(case, dict) or case.keys() - {"id", "argv", "checks", "expect_error", "timeout"}:
            raise ValueError("A case accepts id, argv, checks, expect_error and timeout.")
        name, argv = case.get("id"), case.get("argv")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,62}", name)
                or name in names or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", name)):
            raise ValueError(f"Use a unique case ID with lowercase letters, digits and hyphens: {name!r}.")
        names.add(name)
        if (not isinstance(argv, list) or not argv or not all(isinstance(value, str) for value in argv)
                or argv[0] not in OPERATIONS):
            raise ValueError(f"Case {name} must invoke an ImageGen operation with a string argument array.")
        checks, error = case.get("checks", []), case.get("expect_error")
        if not isinstance(checks, list) or (not checks and error is None):
            raise ValueError(f"Case {name} needs result checks or an expected error.")
        if error is not None and (not isinstance(error, str) or not error.strip()):
            raise ValueError(f"Case {name} requires a nonempty expect_error string.")
        timeout = case.get("timeout", 180)
        if type(timeout) is not int or not 1 <= timeout <= 3600:
            raise ValueError(f"Case {name} needs a positive timeout of at most 3600 seconds.")
        for check in checks:
            validate_check(check)


def inside(root, path):
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("Result escaped the case directory.")
    return resolved


def image_facts(path, fields):
    if fields == {"sha256"}:
        return {}
    if path.suffix.lower() == ".svg":
        from proxy_image import image_extension
        if image_extension(path.read_bytes()) != ".svg":
            raise ValueError("The SVG result has a different file format.")
        return {"format": "SVG"}
    from PIL import Image, ImageSequence

    with Image.open(path) as image:
        result = {"format": image.format, "width": image.width, "height": image.height,
                  "frames": getattr(image, "n_frames", 1)}
        durations = []
        transparent = False
        for frame in ImageSequence.Iterator(image):
            frame.load()
            durations.append(frame.info.get("duration", 0))
            if "transparent" in fields and not transparent:
                transparent = frame.convert("RGBA").getchannel("A").getextrema()[0] < 255
        return {**result, "durations_ms": durations, "transparent": transparent}


def equal(actual, expected):
    return type(actual) is type(expected) and actual == expected


def sha256(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def check_result(root, check):
    kind = check["type"]
    label = check.get("path", check.get("pattern"))
    expected = check.get("equals", check.get("count", True))
    result = {"type": kind, "path": label, "expected": expected}
    if kind == "json":
        result["pointer"] = check["pointer"]
    if kind == "pixel":
        result["at"] = check["at"]
    try:
        if kind == "files":
            matches = sorted(path for path in root.glob(label) if path.is_file())
            actual = len(matches)
            result["files"] = [inside(root, path).relative_to(root).as_posix() for path in matches]
        else:
            path = inside(root, relative_path(label))
            result["sha256"] = sha256(path)
            if kind == "image":
                facts = image_facts(path, set(expected))
                facts["sha256"] = result["sha256"]
                actual = {field: facts.get(field) for field in expected}
            elif kind == "json":
                actual = select(json.loads(path.read_text(encoding="utf-8-sig")), check["pointer"])
            elif kind == "text":
                actual = check["contains"] in path.read_text(encoding="utf-8-sig")
            else:
                from PIL import Image
                with Image.open(path) as image:
                    actual = list(image.convert("RGBA").getpixel(tuple(check["at"])))
        result["observed"] = actual
        result["passed"] = (all(equal(actual[key], value) for key, value in expected.items())
                            if kind == "image" else equal(actual, expected))
    except (OSError, ValueError, SyntaxError, KeyError, IndexError) as exc:
        result.update(passed=False, error=str(exc))
    return result


def verify(args, runner):
    suite_path = args.suite.resolve(strict=True)
    suite = read_object(suite_path)
    validate_suite(suite)
    workdir = args.workdir.resolve()
    report = args.report.resolve()
    if report.exists() or workdir.exists() or report == workdir or report.is_relative_to(workdir):
        raise ValueError("Choose a new workdir and a separate, new report path.")
    workdir.mkdir(parents=True, exist_ok=False)
    report.parent.mkdir(parents=True, exist_ok=True)
    results = []
    for case in suite["cases"]:
        directory = workdir / case["id"]
        directory.mkdir()
        argv = [value.replace("{{suite}}", str(suite_path.parent)) for value in case["argv"]]
        start = perf_counter()
        expected = case.get("expect_error")
        result = {"id": case["id"], "operation": argv[0],
                  "expectation": "rejection" if expected is not None else "result"}
        try:
            process = subprocess.run([sys.executable, "-B", "-X", "utf8", str(runner), *argv],
                                     cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     encoding="utf-8", errors="replace", timeout=case.get("timeout", 180))
            result["exit_code"] = process.returncode
            diagnostic = " ".join(process.stderr.strip().split())[-600:]
            if diagnostic:
                result["diagnostic"] = diagnostic
            accepted = (process.returncode != 0 and expected in process.stderr
                        if expected is not None else process.returncode == 0)
        except subprocess.TimeoutExpired:
            accepted = False
            result.update(exit_code=None, diagnostic="Verification command timed out.")
        checks = [check_result(directory, check) for check in case.get("checks", [])]
        result.update(passed=accepted and all(check["passed"] for check in checks), checks=checks,
                      elapsed_ms=round((perf_counter() - start) * 1000))
        results.append(result)
    card = {"schema": 1, "recorded_at": datetime.now(timezone.utc).isoformat(),
            "evidence": args.evidence, "target_requested": suite["target"],
            "suite_sha256": sha256(suite_path), "results": results,
            "passed": all(result["passed"] for result in results)}
    with report.open("x", encoding="utf-8") as stream:
        json.dump(card, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    return card["passed"]

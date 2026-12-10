"""Use the ImageGen toolkit from the local MCP server's structured worker."""

import base64
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import subprocess
import sys

from image_pipeline import (
    NAME, installed_templates, print_catalog, run_pipeline,
)
from image_report import observe
from image_template_pipeline import directory_for, save as save_template, template_files
from proxy_image import arguments, is_image_url, output_paths, run, validate_request


def bindings(values, flag):
    seen = set()
    result = []
    for value in values:
        key, separator, _ = value.partition("=")
        if not separator or not NAME.fullmatch(key):
            raise ValueError(f"{flag} expects NAME=VALUE.")
        if key in seen:
            raise ValueError(f"Duplicate {flag} binding: {key}.")
        seen.add(key)
        result.append(f"--{flag}={value}")
    return result


def image_preview(path):
    from PIL import Image, ImageOps
    try:
        with Image.open(path) as image:
            source = ImageOps.exif_transpose(image)
            for edge in (320, 224, 160, 112):
                source.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                thumbnail = BytesIO()
                source.save(thumbnail, format="WEBP", quality=72)
                if thumbnail.tell() <= 8 * 1024:
                    return {"data": base64.b64encode(thumbnail.getvalue()).decode("ascii"),
                            "mimeType": "image/webp"}
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    return None


def image_previews(result):
    candidates = [result["result"]]
    for step in result["steps"].values():
        candidates.extend(step.get("paths", [step["path"]]))
    previews = {}
    for file in dict.fromkeys(candidates):
        path = Path(file)
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".bmp"}:
            continue
        if (thumbnail := image_preview(path)) is not None:
            previews[file] = thumbnail
            if len(previews) == 4:
                break
    return previews


def pipeline(call):
    document = call.get("pipeline")
    if "script" in call:
        script = call["script"].copy()
        description = script.pop("description", None)
        document = {"steps": [{"id": "process", "op": "script", "script": script,
                                **({"description": description} if description else {}),
                               "args": call.get("args", [])}]}
    source = call.get("file")
    reference = None
    if template := call.get("template"):
        source, reference = template_files(directory_for(call), template)
        if not source.is_file():
            raise ValueError(f"{template} has a PNG reference. Save its recipe with js and save_as_template.")
    argv = ["pipeline"]
    if tool := call.get("tool"):
        argv.append(f"--tool={tool}")
    else:
        argv.append(f"--file={source or 'inline'}")
    for key in ("workdir", "config", "tools_dir", "templates_dir", "profile", "model",
                "jobs", "state", "report"):
        if key in call:
            argv.append(f"--{key.replace('_', '-')}={call[key]}")
    if "script" not in call:
        argv.extend(bindings(call.get("args", []), "var"))
    argv.extend(bindings(call.get("template_args", []), "template"))
    argv.extend(f"--{key.replace('_', '-')}" for key in ("dry_run", "resume") if call.get(key))
    steps = {}

    def observe_step(step, parsed, planning):
        entry = observe(step, parsed, planning)
        steps[step.name] = entry
        if not planning and parsed.command in {"generate", "edit"}:
            parsed.report_provider_model = lambda model: entry.update(provider_model=model)

    result = run_pipeline(
        arguments(argv), arguments, run, is_image_url, output_paths, validate_request,
        document=document, emit_plan=False, adapters_supported=False,
        template_reference=str(reference) if reference else None,
        observe_step=observe_step,
    )
    thumbnails = image_previews(result) if call.get("preview", True) and "result" in result else {}
    return {"data": result, "preview": thumbnails, "report_steps": list(steps.values())}


def library():
    directory = directory_for({})
    with redirect_stdout(StringIO()) as capture:
        print_catalog(None)
    result = {"recipes": json.loads(capture.getvalue())["tools"], "templates": {}}
    for name in installed_templates(directory):
        try:
            file, reference = template_files(directory, name)
        except (OSError, ValueError):
            continue
        result["templates"][name] = {
            "reference": str(reference), "pipeline": str(file) if file.is_file() else None,
        }
    return result


def model_catalog(call):
    argv = ["models", "--images"]
    for key in ("profile", "config"):
        if key in call:
            argv.append(f"--{key}={call[key]}")
    with redirect_stdout(StringIO()) as output:
        run(arguments(argv))
    return {"catalog": json.loads(output.getvalue())}


def main():
    with redirect_stderr(StringIO()) as diagnostics:
        try:
            if sys.platform == "win32":
                from windows_job import OwnedJob
                # The worker owns the handle until exit, including if MCP cancels it.
                job = OwnedJob()
                job.attach_current()
            request = json.load(sys.stdin)
            with redirect_stdout(StringIO()):
                call = request["call"]
                match request["operation"]:
                    case "pipeline":
                        response = pipeline(call)
                    case "save_template":
                        response = {"data": save_template(call)}
                    case "library":
                        response = {"data": library()}
                    case "models":
                        response = {"data": model_catalog(call)}
                    case _:
                        raise ValueError("Unknown ImageGen worker operation.")
        except (OSError, ValueError, SystemExit, subprocess.CalledProcessError) as exc:
            detail = next((line for line in reversed(diagnostics.getvalue().splitlines())
                           if re.search(r": error: ", line)), None)
            error = "Invalid ImageGen arguments." if isinstance(exc, SystemExit) else str(exc)
            response = {"error": f"{error}\n{detail}" if detail else error}
    json.dump(response, sys.stdout, ensure_ascii=True)


if __name__ == "__main__":
    main()

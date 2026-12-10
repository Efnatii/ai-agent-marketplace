"""Run an explicitly selected, trusted local image tool."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from image_profiles import read_object


TOKEN = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_-]*)\}\}")


def descriptor(args):
    config = args.config.resolve(strict=True)
    profile = read_object(config)
    if profile.keys() - {"command", "model", "dependencies", "timeout"}:
        raise ValueError("Adapter config accepts command, model, dependencies and timeout.")
    command = profile.get("command")
    if not isinstance(command, list) or not command or any(not isinstance(part, str) for part in command):
        raise ValueError("Adapter command must be a nonempty array of strings.")
    name = command[0]
    if not name or "{" in name or "}" in name:
        raise ValueError("Choose a fixed executable for the adapter.")
    executable = (config.parent / name).resolve() if Path(name).parent != Path(".") or name.startswith(".") else shutil.which(name)
    if not executable or not Path(executable).is_file() or Path(executable).suffix.lower() in {".bat", ".cmd"}:
        raise ValueError("Adapter executable was not found. Select a binary or an explicit script interpreter.")
    dependencies = profile.get("dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(path, str) or not path for path in dependencies):
        raise ValueError("Adapter dependencies must be an array of file paths.")
    timeout = args.timeout if args.timeout is not None else profile.get("timeout", 600)
    if type(timeout) is not int or timeout < 1:
        raise ValueError("Set a positive adapter timeout in seconds.")
    model = profile.get("model")
    if model is not None and (not isinstance(model, str) or not model.strip()):
        raise ValueError("Adapter model must be a nonempty string.")
    paths = {Path(executable)} | {(config.parent / path).resolve() for path in dependencies}
    for path in paths:
        if not path.is_file():
            raise ValueError(f"Adapter dependency does not exist: {path}.")
    return str(executable), command[1:], sorted(paths), timeout, model


def adapter_command(args, out, deferred=frozenset()):
    executable, template, dependencies, timeout, model = descriptor(args)
    values = {"adapter_dir": str(args.config.resolve().parent)}
    if model:
        values["model"] = model
    if out:
        values["out"] = str(out)
    for name, value in args.var + args.input:
        if name in values or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", name) or name in {"out", "model"}:
            raise ValueError(f"Invalid or repeated adapter argument {name!r}.")
        values[name] = value
    for name, value in args.input:
        path = Path(value).resolve()
        if path not in deferred and not path.is_file():
            raise ValueError(f"Adapter input does not exist: {path}.")
        values[name] = str(path)
    tokens = {token for part in template for token in TOKEN.findall(part)}
    if out and "out" not in tokens:
        raise ValueError("An adapter saving an image must use {{out}} in its command.")
    if missing := tokens - values.keys():
        raise ValueError("Missing adapter arguments: " + ", ".join(sorted(missing)) + ".")
    if unused := {name for name, _ in args.var + args.input} - tokens:
        raise ValueError("Unused adapter arguments: " + ", ".join(sorted(unused)) + ".")
    command = [executable, *(TOKEN.sub(lambda m: values[m[1]], part) for part in template)]
    return command, dependencies, timeout, model


def execute_adapter(args, out, response, save_bytes, image_extension, announce):
    with tempfile.TemporaryDirectory(prefix="imagegen-adapter-") as path:
        directory = Path(path)
        image = directory / out.name if out else None
        command, _, timeout, _ = adapter_command(args, image)
        log = directory / "response"
        with log.open("wb") as target:
            try:
                result = subprocess.run(command, cwd=args.adapter_cwd, stdin=subprocess.DEVNULL,
                                        stdout=target if response else subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, timeout=timeout, check=False,
                                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            except subprocess.TimeoutExpired:
                raise ValueError(f"The adapter exceeded {timeout} seconds.") from None
        if result.returncode:
            raise ValueError(f"The adapter exited with status {result.returncode}.")
        paths = []
        if out:
            if not image.is_file():
                raise ValueError("The adapter did not create the requested image.")
            data = image.read_bytes()
            extension = image_extension(data)
            if {extension, out.suffix.lower()} != {".jpeg", ".jpg"} and extension != out.suffix.lower():
                out = out.with_suffix(extension)
            if out.exists() or (response and out.resolve() == response.resolve()):
                raise ValueError("Use distinct new image and response filenames.")
            save_bytes(out, data, announce)
            paths.append(out.resolve())
        if response:
            save_bytes(response, log.read_bytes(), announce)
            if not paths:
                paths.append(response.resolve())
    return paths

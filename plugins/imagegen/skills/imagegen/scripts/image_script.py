"""Run a trusted processing script as a pipeline step."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile

from image_run_state import file_hash, publish_file


LANGUAGES = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript"}


def check_definition(spec):
    if not isinstance(spec, dict) or spec.keys() - {"code", "file", "language", "out", "inputs", "timeout"}:
        raise ValueError("script accepts code or file, language, out, inputs and timeout.")
    if ("code" in spec) == ("file" in spec):
        raise ValueError("Pass exactly one of script.code and script.file.")
    for key in ("code", "file", "out"):
        if (key == "out" or key in spec) and (
                not isinstance(spec.get(key), str) or not spec[key].strip() or "\0" in spec[key]):
            raise ValueError(f"script.{key} must be a nonempty string without NUL.")
    if spec.get("language", "python") not in ("python", "javascript"):
        raise ValueError("Choose python or javascript for script.language.")
    inputs = spec.get("inputs", [])
    if not isinstance(inputs, list) or not all(isinstance(value, str) and value for value in inputs):
        raise ValueError("script.inputs must be an array of file paths.")
    timeout = spec.get("timeout", 120)
    if type(timeout) is not int or timeout < 1:
        raise ValueError("script.timeout must be a positive number of seconds.")


def language_for(spec, file):
    inferred = LANGUAGES.get(file.suffix.lower()) if file else None
    language = spec.get("language", inferred or "python")
    if file and inferred != language:
        raise ValueError("Select a .py, .js, .mjs or .cjs script matching script.language.")
    return language


def interpreter(language):
    if language == "python":
        return [sys.executable, "-B", "-X", "utf8"]
    node = os.environ.get("IMAGEGEN_MCP_NODE")
    if not node or not Path(node).is_absolute() or not Path(node).is_file():
        raise ValueError("JavaScript processing requires the ImageGen MCP Node.js runtime.")
    return [node]


def validate(args):
    interpreter(args.language)
    if args.language == "python":
        source = args.code if args.code is not None else Path(args.script_file).read_bytes()
        try:
            compile(source, args.script_file or "<inline>", "exec")
        except SyntaxError as exc:
            raise ValueError(f"Python syntax error on line {exc.lineno}: {exc.msg}.") from None
    return {"language": args.language, "dependencies": [args.script_file] if args.script_file else []}


def execute(args):
    with tempfile.TemporaryDirectory(prefix="imagegen-script-") as directory:
        directory = Path(directory)
        output = directory / "output" / args.out.name
        output.parent.mkdir()
        if args.script_file:
            source = Path(args.script_file)
        else:
            source = directory / ("inline.py" if args.language == "python" else "inline.mjs")
            source.write_text(args.code, encoding="utf-8")
        command = [*interpreter(args.language), str(source), *args.script_args]
        try:
            result = subprocess.run(
                command, cwd=args.script_cwd, env={**os.environ, "IMAGEGEN_OUT": str(output)},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=args.timeout, check=False,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except subprocess.TimeoutExpired:
            raise ValueError(f"The script exceeded {args.timeout} seconds.") from None
        if result.returncode:
            raise ValueError(f"The script exited with status {result.returncode}.")
        if not output.is_file() or output.is_symlink() or output.stat().st_size == 0:
            raise ValueError("The script must write a nonempty file to IMAGEGEN_OUT.")
        publish_file(output, args.out, file_hash(output))
        return [args.out]

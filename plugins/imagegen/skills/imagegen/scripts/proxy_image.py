#!/usr/bin/env python3
"""Generate images via curl or a configured local tool."""

import argparse
import base64
from contextlib import nullcontext
from copy import copy
from fnmatch import fnmatchcase
from functools import cache
from io import BytesIO
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlencode, urlsplit
from xml.etree.ElementTree import ParseError, fromstring
from image_profiles import METHODS, PROFILE_NAMES, approved_request_url, configure, route_address


REFERENCE_MIME = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg", "webp": "image/webp"}
FORMAT_MIME = {**REFERENCE_MIME, "gif": "image/gif", "svg": "image/svg+xml"}


def assignment(value):
    field, separator, text = value.partition("=")
    if not separator or not field:
        raise argparse.ArgumentTypeError("Use FIELD=VALUE.")
    return field, text


def arguments(argv=None):
    if argv is None and sys.argv[1:2] == ["--argv-file"]:
        if len(sys.argv) != 3:
            raise ValueError("Pass one argument file.")
        argv = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8-sig"))
        if not isinstance(argv, list) or not all(isinstance(value, str) for value in argv):
            raise ValueError("Expected an array of strings in the argument file.")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pipeline = commands.add_parser("pipeline", help="Run a reusable JSON pipeline")
    tool = pipeline.add_mutually_exclusive_group(required=True)
    tool.add_argument("--file", type=Path)
    tool.add_argument("--tool", help="Run a named tool from the library")
    tool.add_argument("--list", action="store_true", help="List available named tools")
    tool.add_argument("--describe", metavar="NAME", help="Show a named tool's inputs and outputs")
    tool.add_argument("--list-templates", action="store_true", help="List Template Creator ImageGen templates")
    pipeline.add_argument("--tools-dir", type=Path, help="Override the personal tool library")
    pipeline.add_argument("--inputs", type=Path, help="UTF-8 JSON with vars and templates for this run")
    pipeline.add_argument("--var", action="append", default=[], metavar="NAME=VALUE")
    pipeline.add_argument("--template", action="append", default=[], metavar="ALIAS=SKILL", help="Bind a Template Creator image template")
    pipeline.add_argument("--templates-dir", type=Path, help="Override the personal template library")
    pipeline.add_argument("--profile", choices=PROFILE_NAMES)
    pipeline.add_argument("--config", type=Path)
    pipeline.add_argument("--model", help="Default model for steps using the main connection")
    pipeline.add_argument("--workdir", type=Path, help="Resolve relative paths from this directory")
    pipeline.add_argument("--jobs", type=int, default=1, help="Concurrent independent steps")
    pipeline.add_argument("--dry-run", action="store_true", help="Validate and print the plan without API calls")
    pipeline.add_argument("--report", type=Path, help="Write the actual result paths as JSON on success")
    pipeline.add_argument("--state", type=Path, help="Checkpoint completed steps for an interrupted run")
    pipeline.add_argument("--resume", action="store_true", help="Continue a run from its --state file")
    pipeline.add_argument("--allow-adapters", action="store_true", help="Permit local executables in this trusted pipeline")
    catalog = commands.add_parser("catalog", help="Print reusable tools and operation families as JSON")
    catalog.add_argument("--tools-dir", type=Path, help="Override the personal tool library")
    catalog.add_argument("--features", action="store_true", help="Print image API modes and options without a network request")
    verify = commands.add_parser("verify", help="Run a capability suite and check actual results")
    verify.add_argument("--suite", required=True, type=Path)
    verify.add_argument("--workdir", required=True, type=Path, help="New directory for individual cases")
    verify.add_argument("--report", required=True, type=Path, help="New JSON report outside the work directory")
    verify.add_argument("--evidence", required=True, choices=("fixture", "live"))
    from image_raster import add_arguments as add_raster_arguments
    add_raster_arguments(commands)
    from image_media import add_arguments as add_media_arguments
    add_media_arguments(commands)
    adapter = commands.add_parser("adapter", help="Run a local tool using a trusted JSON config")
    adapter.add_argument("--config", required=True, type=Path)
    adapter.add_argument("--var", action="append", default=[], type=assignment, metavar="NAME=VALUE")
    adapter.add_argument("--input", action="append", default=[], type=assignment, metavar="NAME=PATH")
    adapter.add_argument("--out", type=Path, help="Save the generated or processed image")
    adapter.add_argument("--response", type=Path, help="Save the program's standard output")
    adapter.add_argument("--timeout", type=int)
    adapter.set_defaults(previews=None, adapter_cwd=None)
    for name in ("generate", "edit", "request", "models"):
        command = commands.add_parser(name)
        command.add_argument("--profile", choices=PROFILE_NAMES)
        command.add_argument("--config", type=Path, help="JSON profile and request defaults")
        command.add_argument("--base-url", help="Override the profile's API base URL")
        command.add_argument("--route", help="Override the URL path for this operation")
        command.add_argument("--query", dest="query_items", action="append", default=[],
                             type=assignment, metavar="NAME=VALUE", help="Override a query parameter; repeatable")
        command.add_argument("--timeout", type=int, help="curl transfer deadline in seconds")
        command.set_defaults(download_urls=False)
        if name == "models":
            command.add_argument("--images", action="store_true", help="List image model candidates as normalized JSON")
            command.add_argument("--response", type=Path, help="Save the model catalog as JSON")
            continue
        command.add_argument("--out", type=Path, required=name != "request", help="First output filename; uses the actual image format if different")
        command.add_argument("--response", type=Path, help="Also save the raw JSON or SSE response")
        command.add_argument("--previews", type=Path, help="Directory for any partial SSE images")
        command.add_argument("--download-urls", action="store_true", help="Fetch HTTPS image result URLs without the proxy key")
        if name == "request":
            command.add_argument("--operation", help="Use a named HTTP operation from the connection config")
            command.add_argument("--endpoint", choices=("generations", "edits"))
            command.add_argument("--request-url", help="Use an absolute URL on the configured origin")
            command.add_argument("--method", type=str.upper, choices=METHODS)
            body_file = command.add_mutually_exclusive_group()
            body_file.add_argument("--body", type=Path, help="UTF-8 JSON request file")
            body_file.add_argument("--data-file", type=Path, help="Send a file as the request body")
            command.add_argument("--content-type", help="Override the request body media type")
            command.add_argument("--form", action="append", default=[], type=assignment,
                                 metavar="FIELD=VALUE", help="Add a multipart text field; repeatable")
            command.add_argument("--file", dest="uploads", action="append", default=[], type=assignment,
                                 metavar="FIELD=PATH", help="Add a multipart upload; repeatable")
            command.add_argument("--binary", action="store_true", help="Decode the response as a raw image")
            command.add_argument("--response-binary", action="store_true",
                                 help="Stream the response bytes to --response for audio, video or other binary files")
            command.add_argument("--json-text", action="append", type=assignment, default=[], metavar="POINTER=TEXT")
            command.add_argument("--json-field", action="append", type=assignment, default=[], metavar="POINTER=JSON")
            command.add_argument("--json-base64", action="append", type=assignment, default=[],
                                 metavar="POINTER=PATH", help="Insert a local file as base64 in a JSON body")
            command.add_argument("--until", action="append", type=assignment, default=[], metavar="POINTER=JSON")
            command.add_argument("--fail-if", action="append", type=assignment, default=[], metavar="POINTER=JSON")
            command.add_argument("--poll-interval", type=float, metavar="SECONDS")
            command.add_argument("--poll-timeout", type=float, metavar="SECONDS")
            continue
        command.add_argument("--model")
        command.add_argument("--preset", help="Use model and parameters from a named config preset")
        prompt = command.add_mutually_exclusive_group(required=True)
        prompt.add_argument("--prompt")
        prompt.add_argument("--prompt-file", type=Path)
        command.add_argument("--size")
        command.add_argument("--quality", help="Render quality supported by the model")
        command.add_argument("--complexity", help="Planning effort supported by the model")
        command.add_argument("--background", help="Background mode, for example transparent")
        command.add_argument("--input-fidelity", help="Reference fidelity on models that offer this control")
        output_format = command.add_mutually_exclusive_group()
        output_format.add_argument("--format", dest="output_format", choices=("png", "jpeg", "webp", "gif", "svg"))
        output_format.add_argument("--gif", dest="output_format", action="store_const", const="gif",
                                   help="Request a native animated GIF")
        output_format.add_argument("--svg", dest="output_format", action="store_const", const="svg",
                                   help="Request a native SVG")
        command.add_argument("--output-compression", type=int, choices=range(101), metavar="0-100")
        command.add_argument("--frame-count", type=int, help="Number of frames for GIF output")
        command.add_argument("--frame-duration-ms", type=int, help="Delay per GIF frame in milliseconds")
        command.add_argument("--n", type=int)
        command.add_argument("--stream", action="store_true", default=None)
        command.add_argument("--partial-images", type=int)
        command.add_argument("--moderation", choices=("auto", "low"))
        command.add_argument("--safety-identifier", help="Stable non-identifying user ID for API safety monitoring")
        command.add_argument("--set", action="append", default=[], metavar="FIELD=JSON", help="Additional API field, repeatable")
        command.add_argument("--image", "--reference", action="append", required=name == "edit", default=[],
                             help="Local path, HTTPS/data URL, or file-id:ID; repeat in order")
        command.add_argument("--mask", help="Local path, HTTPS/data URL, or file-id:ID")
        command.add_argument("--markup", help="Transparent PNG overlay for guided editing. Accepts a file, URL, or file ID")
        command.add_argument("--mask-output", choices=("provider", "preserve"),
                             help="Preserve the pixels protected by a local mask in a lossless PNG")
        command.add_argument("--json", action="store_true", help="Send local images as JSON data URLs")
    return parser.parse_args(argv)


def is_image_url(value):
    return value.startswith(("https://", "data:image/", "file-id:"))


def file_input(value):
    path = Path(value).resolve(strict=True)
    mime = REFERENCE_MIME.get(path.suffix.lower().lstrip(".")) or mimetypes.guess_type(path.name)[0]
    if not path.is_file() or mime not in REFERENCE_MIME.values():
        raise ValueError(f"Provide a PNG, JPEG, or WebP reference. Received {path}.")
    return path, mime


def image_url(value):
    if value.startswith("file-id:"):
        identifier = value.removeprefix("file-id:")
        if not identifier.strip():
            raise ValueError("Pass an uploaded file ID after file-id:.")
        return {"file_id": identifier}
    if is_image_url(value):
        return {"image_url": value}
    path, mime = file_input(value)
    return {"image_url": f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")}


def raw_request_spec(args, deferred, validate_only):
    endpoint = args.endpoint or "generations"
    multipart = bool(args.form or args.uploads)
    fields = bool(args.json_text or args.json_field or args.json_base64)
    if multipart and (args.body or args.data_file or args.content_type or fields):
        raise ValueError("Multipart fields use their own body and Content-Type.")
    if args.data_file and fields:
        raise ValueError("JSON fields cannot extend a raw file upload.")
    if args.method in {"GET", "HEAD"} and (multipart or args.body or args.data_file or fields):
        raise ValueError(f"{args.method} does not accept a request body.")
    if multipart:
        for field, _ in args.form + args.uploads:
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:\[\])?", field):
                raise ValueError(f"Invalid multipart field name {field!r}.")
        for _, value in args.uploads:
            if Path(value) not in deferred and not Path(value).is_file():
                raise ValueError(f"Multipart input file does not exist: {value}.")
        return endpoint, "form", None
    if args.data_file:
        if args.data_file not in deferred and not args.data_file.is_file():
            raise ValueError(f"Request input file does not exist: {args.data_file}.")
        return endpoint, "data-file", args.data_file
    if args.body or fields:
        original = (args.body.read_bytes().removeprefix(b"\xef\xbb\xbf")
                    if args.body and args.body not in deferred else b"{}")
        payload = json.loads(original.decode("utf-8"))
        if not isinstance(payload, (dict, list)):
            raise ValueError("The raw request body must be a UTF-8 JSON object or array.")
        if fields:
            from image_json import attach_fields
            encoded = [(pointer, "" if validate_only else
                        base64.b64encode(Path(value).read_bytes()).decode("ascii"))
                       for pointer, value in args.json_base64]
            return endpoint, "json", attach_fields(payload, args.json_text, args.json_field, encoded)
        return endpoint, "raw", original
    return endpoint, None, None


def request_spec(args, *, validate_only=False, deferred=frozenset()):
    if args.command == "models":
        return "models", None, None
    if args.command == "request":
        endpoint, mode, body = raw_request_spec(args, deferred, validate_only)
        if report := getattr(args, "report_image_request", None):
            payload = (json.loads(body) if mode == "raw" else dict(args.form) if mode == "form" else body)
            report(args, None, payload if isinstance(payload, dict) else {})
        return endpoint, mode, body
    endpoint = "edits" if args.image else "generations"
    if args.mask and not args.image:
        raise ValueError("A mask requires at least one input image.")
    if args.markup and not args.image:
        raise ValueError("A markup overlay requires at least one input image.")
    if args.markup and args.mask:
        raise ValueError("Use either markup or a mask for a guided edit.")
    prompt = args.prompt
    if args.prompt_file:
        prompt = "deferred" if args.prompt_file in deferred else args.prompt_file.read_text(encoding="utf-8-sig")
    if not prompt.strip():
        raise ValueError("The prompt is empty.")
    if not isinstance(args.model, str) or not args.model.strip():
        raise ValueError("Set the model in the profile or with --model.")
    reserved = {"model", "prompt", "image", "image[]", "images", "mask"}
    if reserved.intersection(args.parameters):
        raise ValueError("Set model, prompt, images and mask through their dedicated profile or CLI options.")
    options = args.parameters.copy()
    for field in ("size", "quality", "complexity", "background", "input_fidelity", "output_format",
                  "output_compression", "frame_count", "frame_duration_ms", "n", "stream",
                  "partial_images", "moderation", "safety_identifier"):
        value = getattr(args, field)
        if value is not None:
            options[field] = value
    for assignment in args.set:
        field, separator, value = assignment.partition("=")
        if not separator or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", field) or field in reserved:
            raise ValueError(f"Invalid API field {field!r}. Use --set FIELD=JSON with a separate model, prompt and references.")
        options[field] = json.loads(value)

    if args.out.suffix.lower() in {".gif", ".svg"}:
        options.setdefault("output_format", args.out.suffix.lower()[1:])
    output_format = options.get("output_format")
    args.expected_format = output_format if output_format in ("gif", "svg") else None
    model_name = args.model.strip().lower().rsplit("/", 1)[-1]
    if re.fullmatch(r"gpt-image-2\.[56](?:-(?:flare|sunburst)(?:-\d{4}-\d{2}-\d{2})?)?", model_name) and endpoint not in args.request_mapping:
        validate_gpt_image_options(options, args, endpoint)

    @cache
    def reference(value):
        if not validate_only or is_image_url(value):
            return image_url(value)
        if Path(value) not in deferred:
            file_input(value)
        return {"image_url": "data:image/png;base64,placeholder"}

    for value in [*args.image, args.mask, args.markup]:
        if value and validate_only:
            reference(value)
    if args.markup and not is_image_url(args.markup) and Path(args.markup) not in deferred:
        if file_input(args.markup)[1] != "image/png":
            raise ValueError("Use a transparent PNG as the markup overlay.")
    if args.markup and "markup" in options:
        raise ValueError("Specify markup as either an API field or --markup.")
    if report := getattr(args, "report_image_request", None):
        report(args, None if args.prompt_file in deferred else prompt, options)
    if endpoint in args.request_mapping:
        body = mapped_request(args.request_mapping[endpoint], args, prompt, options, reference)
        return endpoint, "json", body
    body = {**options, "model": args.model, "prompt": prompt}
    if endpoint == "edits":
        inputs = [*args.image, *(v for v in (args.mask, args.markup) if v)]
        if not (args.json or args.json_edits or any(is_image_url(value) for value in inputs)):
            for field, value in body.items():
                validate_multipart_field(field, value)
            return endpoint, "multipart", body
        body["images"] = [reference(value) for value in args.image]
        if args.mask:
            body["mask"] = reference(args.mask)
        if args.markup:
            body["markup"] = reference(args.markup)
    return endpoint, "json", body


def validate_gpt_image_options(options, args, endpoint):
    output_format = options.get("output_format")
    if output_format in ("gif", "svg"):
        if options.get("stream") or options.get("partial_images") or args.previews:
            raise ValueError(f"{output_format.upper()} does not support streaming or partial images.")
        if options.get("output_compression") is not None:
            raise ValueError(f"{output_format.upper()} does not support output compression.")
    if output_format == "svg" and (endpoint == "edits" or options.get("n") not in (None, 1)):
        raise ValueError("SVG uses text-to-image generation and a single result.")
    if output_format == "gif" and args.mask:
        raise ValueError("GIF accepts still references through edits. Masks are unavailable for GIF.")
    for field, low, high in (("frame_count", 2, 16), ("frame_duration_ms", 20, 2000)):
        value = options.get(field)
        if value is not None and (output_format != "gif" or type(value) is not int or not low <= value <= high):
            raise ValueError(f"{field} requires GIF and an integer from {low} through {high}.")


def mapped_request(value, args, prompt, options, reference):
    def url(value):
        item = reference(value)
        if "image_url" not in item:
            raise ValueError("This request mapping requires an image URL. Use images to pass file IDs as objects.")
        return item["image_url"]

    def resolve(token):
        if token == "prompt":
            return prompt
        if token == "model":
            return args.model
        if token == "options":
            return options
        if token.startswith("options.") and token[8:] in options:
            return options[token[8:]]
        if token == "images":
            return [reference(path) for path in args.image]
        if token == "image_urls":
            return [url(path) for path in args.image]
        if token == "first_image":
            if not args.image:
                raise ValueError("The request mapping requires a reference image.")
            return url(args.image[0])
        if token == "mask":
            return url(args.mask) if args.mask else None
        if token == "markup":
            return reference(args.markup) if args.markup else None
        raise ValueError(f"Unknown or unset request mapping value: {token!r}.")

    def render(node):
        if isinstance(node, list):
            return [render(item) for item in node]
        if isinstance(node, dict):
            if "$imagegen" in node:
                token = node["$imagegen"]
                if len(node) != 1 or not isinstance(token, str):
                    raise ValueError("Use one string-valued $imagegen field per request placeholder.")
                return resolve(token)
            return {key: render(item) for key, item in node.items()}
        return node

    return render(value)


def request_data(args, directory):
    endpoint, mode, body = request_spec(args)
    flags = []
    if args.command == "request":
        flags = ["--head"] if args.method == "HEAD" else ["--request", args.method]
    if mode is None:
        return endpoint, flags
    if mode == "multipart":
        return endpoint, multipart_body(body, args, directory)
    if mode == "form":
        uploads = []
        for field, value in args.uploads:
            path = Path(value).resolve(strict=True)
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            uploads.append((field, path, mime))
        return endpoint, flags + form_parts(args.form, uploads, directory)
    if mode == "data-file":
        media_type = args.content_type or "application/octet-stream"
        return endpoint, flags + ["--header", f"Content-Type: {media_type}", "--data-binary", "@" + str(body)]
    payload = directory / "request.json"
    payload.write_bytes(body if mode == "raw" else json.dumps(body, ensure_ascii=False).encode("utf-8"))
    media_type = getattr(args, "content_type", None) or "application/json"
    return endpoint, flags + ["--header", f"Content-Type: {media_type}", "--data-binary", "@" + str(payload)]


def validate_multipart_field(field, value):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", field):
        raise ValueError(f"Invalid multipart field name {field!r}.")
    if isinstance(value, (dict, list)) or value is None:
        raise ValueError(f"The {field} field needs JSON. Use --json with this edit.")


def multipart_body(body, args, directory):
    uploads = [(args.image_field, *file_input(value)) for value in args.image]
    if args.mask:
        uploads.append((args.mask_field, *file_input(args.mask)))
    if args.markup:
        uploads.append((args.markup_field, *file_input(args.markup)))
    return form_parts(body.items(), uploads, directory)


def form_parts(fields, uploads, directory):
    flags = []
    for index, (field, value) in enumerate(fields):
        field_file = directory / f"field-{index}.txt"
        text = value if isinstance(value, str) else json.dumps(value)
        field_file.write_bytes(text.encode("utf-8"))
        flags += ["--form", f'{field}=<"{field_file.as_posix()}"']
    for field, path, mime in uploads:
        # Curl form syntax has its own double-quote escaping, independent of shell quoting.
        name = path.as_posix().replace('"', '\\"')
        flags += ["--form", f'{field}=@"{name}";type={mime}']
    return flags


def error_text(data):
    detail = data.get("error", data)
    if isinstance(detail, dict):
        return str(detail.get("message") or detail.get("code") or "Unspecified image API error")
    return str(detail)


def image_bytes(item, curl, args):
    encoded = item.get("b64_json") or item.get("partial_image_b64")
    if encoded:
        if not isinstance(encoded, str):
            raise ValueError("Image base64 data must be a string.")
        return base64.b64decode(encoded, validate=True)
    url = item.get("url", "")
    if not isinstance(url, str):
        raise ValueError("Image result URL must be a string.")
    if url.startswith("data:image/") and ";base64," in url:
        return base64.b64decode(url.split(";base64,", 1)[1], validate=True)
    if url.startswith("https://") and args.download_urls:
        result = subprocess.run(
            [curl, "-q", "--globoff", "--silent", "--show-error", "--fail", "--location", "--max-redirs", "3",
             "--proto", "=https", "--proto-redir", "=https", "--max-time", str(args.timeout), url],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if result.returncode:
            raise ValueError(f"Downloading the image URL failed with curl status {result.returncode}.")
        return result.stdout
    if url:
        raise ValueError("A result contains a URL. Save it with --response, or opt in using --download-urls for HTTPS results.")
    raise ValueError("The response contained no image data.")


def verified_raster_extension(data, extension, format_name, animated=False):
    try:
        from PIL import Image, ImageSequence
    except ImportError:
        raise ValueError("Image verification requires Pillow. Use the bundled Python or install Pillow.") from None
    try:
        with Image.open(BytesIO(data), formats=[format_name]) as image:
            image.verify()
        with Image.open(BytesIO(data), formats=[format_name]) as image:
            is_animated = bool(getattr(image, "is_animated", False))
            for frame in ImageSequence.Iterator(image):
                frame.load()
    except (OSError, EOFError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValueError(f"The returned {format_name} is incomplete or could not be decoded.") from None
    if animated and not is_animated:
        raise ValueError("The provider returned a one-frame GIF. An animated GIF was requested.")
    return extension


def image_extension(data, animated=False):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return verified_raster_extension(data, ".png", "PNG")
    if data.startswith(b"\xff\xd8\xff"):
        return verified_raster_extension(data, ".jpg", "JPEG")
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return verified_raster_extension(data, ".webp", "WEBP")
    if data.startswith((b"GIF87a", b"GIF89a")):
        return verified_raster_extension(data, ".gif", "GIF", animated)
    if data.removeprefix(b"\xef\xbb\xbf").lstrip().startswith(b"<"):
        try:
            root = fromstring(data)
        except ParseError:
            pass
        else:
            if root.tag in ("{http://www.w3.org/2000/svg}svg", "svg"):
                return ".svg"
    raise ValueError("The returned bytes are not PNG, JPEG, WebP, GIF, or SVG.")


def save_bytes(path, data, announce=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
    if announce:
        print(path.resolve(), flush=True)


def response_path(value, path):
    for key in path:
        if isinstance(key, str) and isinstance(value, dict) and key in value:
            value = value[key]
        elif type(key) is int and isinstance(value, list) and key < len(value):
            value = value[key]
        else:
            raise ValueError(f"Custom image result path does not match the response at {key!r}.")
    return value


def record_response_model(payload, models):
    name = payload.get("model") if isinstance(payload, dict) else None
    if isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/@+-]{0,127}", name):
        models.add(name)


def mapped_items(data, mapping, models):
    if mapping["encoding"] == "binary":
        return [{"bytes": data}]
    try:
        value = json.loads(data)
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Expected a JSON response for the configured image result.") from exc
    record_response_model(value, models)
    return mapped_json(value, mapping)


def mapped_json(value, mapping):
    value = response_path(value, mapping.get("path", []))
    values = value if isinstance(value, list) else [value]
    key = "b64_json" if mapping["encoding"] == "base64" else "url"
    items = []
    for value in values:
        if "match" in mapping and (
                not isinstance(value, dict) or any(value.get(name) != expected for name, expected in mapping["match"].items())):
            continue
        item = response_path(value, mapping.get("each", []))
        if not isinstance(item, str) or not item:
            raise ValueError("The configured image result must select a nonempty string per image.")
        items.append({key: item})
    return items


def read_response(lines, raw, curl, args, secrets, announce, models):
    regular = bytearray()
    event_data = []
    event_name = ""
    finals = []
    previews = 0
    failure = None
    mapping = args.result_mapping
    completion = mapping.get("event") if mapping else None

    def dispatch():
        nonlocal previews, failure
        if not event_data or event_data == [b"[DONE]"]:
            return
        item = json.loads(b"\n".join(event_data))
        if not isinstance(item, dict):
            raise ValueError("Expected an SSE data object.")
        kind = item.get("type") or event_name
        if not isinstance(kind, str):
            raise ValueError("Expected a string SSE event type.")
        if "error" in item or kind in {"error", "response.failed"} or kind.endswith(".failed"):
            failure = error_text(item)
        elif completion and kind == completion["type"]:
            record_response_model(item, models)
            finals.extend(mapped_json(response_path(item, completion.get("path", [])), mapping))
        elif kind.endswith(".completed") and any(key in item for key in ("b64_json", "url")):
            record_response_model(item, models)
            finals.append(item)
        elif args.previews and (kind.endswith((".partial_image", ".partial")) or "partial_image_index" in item):
            data = image_bytes(item, curl, args)
            previews += 1
            save_bytes(args.previews / f"{args.out.stem}-partial-{previews:02d}{image_extension(data)}", data, announce)

    for line in lines:
        if raw:
            safe_line = line
            for secret in secrets:
                safe_line = safe_line.replace(secret.encode("ascii"), b"[redacted]")
            raw.write(safe_line)
        clean = line.rstrip(b"\r\n")
        if clean.startswith(b"event:"):
            event_name = clean[6:].strip().decode("utf-8")
        elif clean.startswith(b"data:"):
            event_data.append(clean[5:].lstrip(b" "))
        elif not clean:
            dispatch()
            event_name = ""
            event_data.clear()
        elif not clean.startswith((b":", b"id:", b"retry:")):
            regular.extend(line)
    dispatch()
    if regular.strip():
        try:
            response = json.loads(regular)
        except ValueError:
            return finals, failure, "Proxy returned neither an Images JSON response nor image SSE events."
        record_response_model(response, models)
        if mapping and not (isinstance(response, dict) and response.get("error")):
            return finals + mapped_json(response, mapping), failure, None
        if not isinstance(response, dict):
            return finals, failure, "Expected an Images JSON response object."
        if response.get("error"):
            failure = error_text(response)
        if not failure and "data" not in response:
            detail = response.get("detail") or response.get("message")
            if isinstance(detail, str) and detail:
                failure = " ".join(detail.split())[:600]
        items = response.get("data", [])
        if not failure and not isinstance(items, list):
            return finals, failure, "Expected an Images data array."
        if not failure:
            finals.extend(items)
    return finals, failure, None


def output_paths(args, allowed=frozenset()):
    out = getattr(args, "out", None)
    response = getattr(args, "response", None)
    if args.command not in {"media", "script"} and out and out.suffix.lower().lstrip(".") not in FORMAT_MIME:
        raise ValueError("Use an output filename ending in .png, .jpg, .jpeg, .webp, .gif or .svg.")
    if args.command in {"request", "adapter", "raster"} and not (out or response):
        raise ValueError("Pass --out, --response, or both.")
    if args.command == "request" and not (args.endpoint or args.route or args.operation or args.request_url):
        raise ValueError("For a raw request, pass --endpoint, --route, --request-url or --operation.")
    if args.command == "request" and args.binary and not out:
        raise ValueError("Binary image decoding requires --out.")
    if args.command == "request" and args.response_binary and (
            not response or out or args.until or args.fail_if or args.poll_interval is not None
            or args.poll_timeout is not None):
        raise ValueError("--response-binary needs --response alone. Use a separate JSON request for polling.")
    outputs = [path for path in (out, response) if path]
    if any(path.exists() and path not in allowed for path in outputs) or len({path.resolve() for path in outputs}) != len(outputs):
        raise ValueError("Use new output and response filenames. Existing files are preserved.")
    if not out and getattr(args, "previews", None):
        raise ValueError("Saving previews requires --out.")
    return out, response


def request_address(args, base, endpoint):
    if args.result_mapping and getattr(args, "previews", None) and "event" not in args.result_mapping:
        raise ValueError("SSE previews require an event in the custom response mapping.")
    absolute = getattr(args, "request_url", None)
    if getattr(args, "request_url_deferred", False):
        address = base
    elif absolute:
        address = approved_request_url(args.request_url_origins, absolute)
    else:
        address = route_address(base, args.route or args.routes[endpoint])
    separator = "&" if "?" in address else "?"
    return address + separator + urlencode(args.query) if args.query else address


def local_mask(args, deferred=frozenset()):
    if args.mask_output != "preserve" or not getattr(args, "mask", None):
        return None
    if not args.image or any(is_image_url(value) for value in (args.image[0], args.mask)):
        raise ValueError("mask_output=preserve requires a local first reference and a local PNG mask.")
    if args.out.with_suffix(".png").exists():
        raise ValueError("Use a new PNG output. Existing files are preserved.")
    if args.response and args.response.resolve() == args.out.with_suffix(".png").resolve():
        raise ValueError("Use different filenames for the preserved PNG and raw response.")
    if any(Path(value).resolve() in deferred for value in (args.image[0], args.mask)):
        return None
    from image_raster import load_mask_pair
    return load_mask_pair(args.image[0], args.mask)


def validate_request(args, deferred):
    if args.command == "script":
        from image_script import validate
        return validate(args)
    if args.command == "media":
        from image_media import validate
        return validate(args, deferred)
    if args.command == "raster":
        from image_raster import validate
        return validate(args, deferred)
    if args.command == "adapter":
        from image_adapters import adapter_command
        command, dependencies, _, model = adapter_command(args, args.out, deferred)
        return {"profile": "adapter", "program": command[0], "model": model,
                "dependencies": [str(path) for path in dependencies]}
    configured = copy(args)
    base, _, _, _ = configure(configured, resolve_secrets=False)
    if args.command == "request":
        from image_json import poll_rules
        poll_rules(configured)
    endpoint, _, _ = request_spec(configured, validate_only=True, deferred=deferred)
    local_mask(configured, deferred)
    address = request_address(configured, base, endpoint)
    if getattr(configured, "request_url", None):
        address = address.split("?", 1)[0]
    return {"profile": configured.resolved_profile, "address": address, "model": configured.model}


def normalize_models(raw, args):
    def pick(value, path):
        for key in path:
            if not isinstance(value, dict) or key not in value:
                return None
            value = value[key]
        return value

    payload = json.loads(raw)
    catalog = args.model_catalog
    rows = pick(payload, catalog.get("path", [] if isinstance(payload, list) else ["data"]))
    if not isinstance(rows, list):
        raise ValueError("The model catalog did not contain a list. Set model_catalog.path for this provider.")
    known_patterns = ("gpt-image*", "dall-e*", "imagen-*", "flux-*", "*image-generation*")
    include = catalog.get("include")
    exclude = catalog.get("exclude", [])

    def matches(value, patterns):
        return any(fnmatchcase(value.lower(), rule.lower()) for rule in patterns)

    all_ids, candidates = set(), {}
    for row in rows:
        name = row if isinstance(row, str) else pick(row, catalog.get("id", ["id"]))
        if not isinstance(name, str) or not name.strip():
            raise ValueError("The model catalog contains a row without an ID. Check model_catalog.id.")
        all_ids.add(name)
        base_name = name.rsplit("/", 1)[-1]
        modalities = pick(row, catalog.get("output_modalities", ["output_modalities"]))
        inferred = ("image" in modalities if isinstance(modalities, list) else matches(base_name, known_patterns))
        image_model = (matches(name, include) if include is not None else
                       name == args.model or inferred)
        if image_model and not matches(name, exclude):
            label = pick(row, catalog.get("label", ["name"]))
            candidates[name] = {"id": name, "label": label if isinstance(label, str) else name,
                                "configured": name == args.model}
    preferences = {purpose: model for purpose, model in catalog.get("prefer", {}).items() if model in candidates}
    return {"profile": args.resolved_profile, "configured_model": args.model,
            "configured_model_listed": args.model in all_ids, "models": list(candidates.values()),
            "preferences": preferences, "listed_count": len(all_ids)}


def run(args, *, announce=True):
    out, response = output_paths(args)
    if args.command == "script":
        from image_script import execute
        return execute(args)
    if args.command == "media":
        from image_media import execute
        return execute(args)
    if args.command == "raster":
        from image_raster import execute
        return execute(args, save_bytes, announce)
    if args.command == "adapter":
        from image_adapters import execute_adapter
        return execute_adapter(args, out, response, save_bytes, image_extension, announce)
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if not curl:
        raise ValueError("curl is required.")
    base, loopback, headers, secrets = configure(args)
    protection = local_mask(args)
    if args.command == "request":
        from image_json import poll, poll_rules
        polling = poll_rules(args)
    else:
        polling = None
    mapping = args.result_mapping
    buffered = mapping is not None and "event" not in mapping
    models = set()
    opts = [curl, "-q", "--globoff", "--silent", "--show-error", "--no-buffer", "--fail-with-body",
            "--proto", "=http,https", "--connect-timeout", "10", "--max-time", str(args.timeout), "--header", "@-"]
    if loopback:
        opts += ["--noproxy", loopback]
    with tempfile.TemporaryDirectory(prefix="imagegen-") as path:
        endpoint, request = request_data(args, Path(path))
        address = request_address(args, base, endpoint)
        command = opts + request + [address]
        if args.command == "request" and args.response_binary:
            from image_run_state import file_hash, publish_file
            staged = Path(path) / "provider-body"
            transfer = subprocess.run([*command[:-1], "--output", str(staged), address],
                                      input=headers, stdout=subprocess.DEVNULL)
            if transfer.returncode:
                raise ValueError(f"Binary response transfer failed with curl status {transfer.returncode}.")
            if not staged.is_file() or staged.stat().st_size == 0:
                raise ValueError("The provider returned an empty binary response.")
            publish_file(staged, response, file_hash(staged))
            return [response.resolve()]
        if not out:
            result = (poll(command, headers, polling, args.timeout, secrets) if polling
                      else subprocess.run(command, input=headers, stdout=subprocess.PIPE))
            data = result.stdout
            for secret in secrets:
                data = data.replace(secret.encode("ascii"), b"[redacted]")
            if args.command == "models" and args.images:
                if result.returncode:
                    raise ValueError(f"Model discovery failed with curl status {result.returncode}.")
                catalog = json.dumps(normalize_models(data, args), ensure_ascii=False, indent=2) + "\n"
                if response:
                    save_bytes(response, catalog.encode("utf-8"), announce)
                else:
                    print(catalog, end="")
            elif response:
                save_bytes(response, data, announce)
            else:
                sys.stdout.buffer.write(data)
            if result.returncode:
                raise ValueError(f"curl exited with status {result.returncode}.")
            return [response.resolve()] if response else []
        if response:
            response.parent.mkdir(parents=True, exist_ok=True)
        with (response.open("xb") if response else nullcontext()) as raw:
            with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
                process.stdin.write(headers)
                process.stdin.close()
                try:
                    if buffered:
                        mapped = process.stdout.read()
                        if raw:
                            safe = mapped
                            for secret in secrets:
                                safe = safe.replace(secret.encode("ascii"), b"[redacted]")
                            raw.write(safe)
                        failure = invalid = None
                    else:
                        finals, failure, invalid = read_response(process.stdout, raw, curl, args, secrets, announce, models)
                except BaseException:
                    process.kill()
                    raise
                status = process.wait()
    if buffered and status == 22 and len(mapped) <= 65_536:
        try:
            response_body = json.loads(mapped)
        except (ValueError, UnicodeError):
            response_body = None
        if isinstance(response_body, dict):
            detail = response_body.get("detail") or response_body.get("message")
            failure = (" ".join(detail.split())[:600] if isinstance(detail, str)
                       else error_text(response_body) if response_body.get("error") else None)
    if failure:
        for secret in secrets:
            failure = failure.replace(secret, "[redacted]")
        raise ValueError(failure)
    if status:
        if status == 7:
            raise ValueError(f"Could not connect to the configured endpoint ({urlsplit(base).netloc}).")
        raise ValueError(f"curl exited with status {status}.")
    if invalid:
        raise ValueError(invalid)
    if buffered:
        finals = mapped_items(mapped, mapping, models)
    if not finals:
        raise ValueError("The request ended without a completed image.")
    results = []
    for index, item in enumerate(finals, start=1):
        if not isinstance(item, dict):
            raise ValueError("Expected an image result object.")
        data = item["bytes"] if "bytes" in item else image_bytes(item, curl, args)
        if protection:
            from image_raster import composite_masked_output
            data = composite_masked_output(data, *protection)
        path = args.out if index == 1 else args.out.with_stem(f"{args.out.stem}-{index}")
        expected = getattr(args, "expected_format", None)
        extension = image_extension(data, animated=expected == "gif")
        if expected and extension != "." + expected:
            raise ValueError(f"The provider returned {extension[1:].upper()} for a {expected.upper()} request.")
        mime = FORMAT_MIME[extension[1:]]
        if mime != FORMAT_MIME[path.suffix.lower()[1:]]:
            origin = "the preserved output is" if protection else "the proxy returned"
            print(f"Image Gen: {origin} {mime}. Saving with the {extension} extension.", file=sys.stderr)
            path = path.with_suffix(extension)
        if path.exists():
            raise ValueError(f"Output already exists. Use a different filename from {path}.")
        results.append((path, data))
    for path, data in results:
        save_bytes(path, data, announce)
    report_provider_model = getattr(args, "report_provider_model", None)
    if report_provider_model and args.command in {"generate", "edit"} and len(models) == 1:
        model = next(iter(models))
        if not any(secret in model for secret in secrets):
            report_provider_model(model)
    return [path.resolve() for path, _ in results]


if __name__ == "__main__":
    try:
        args = arguments()
        if args.command == "pipeline":
            from image_pipeline import run_pipeline
            run_pipeline(args, arguments, run, is_image_url, output_paths, validate_request)
        elif args.command == "catalog":
            if args.features:
                catalog = Path(__file__).resolve().parents[1] / "references/image-api-features.json"
                sys.stdout.buffer.write(catalog.read_bytes())
            else:
                from image_pipeline import print_catalog
                print_catalog(args.tools_dir)
        elif args.command == "verify":
            from image_verify import verify
            passed = verify(args, Path(__file__).resolve())
            print(args.report.resolve())
            sys.exit(0 if passed else 1)
        else:
            run(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Image Gen: {exc}", file=sys.stderr)
        sys.exit(1)

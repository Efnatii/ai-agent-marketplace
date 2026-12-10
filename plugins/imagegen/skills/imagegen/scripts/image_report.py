"""Collect a bounded description from the same arguments used by ImageGen."""

import math
import re
from urllib.parse import urlsplit, urlunsplit


IMAGE_SETTINGS = (
    "size", "quality", "complexity", "background", "input_fidelity", "output_format",
    "output_compression", "frame_count", "frame_duration_ms", "n", "stream",
    "partial_images", "moderation",
)
REQUEST_SETTINGS = (*IMAGE_SETTINGS, "voice", "speed", "duration", "seconds", "language",
                    "aspect_ratio", "format", "response_format", "fps")
SCRIPT_SECRETS = re.compile(r"^(?:--?)?[\w-]*(?:api[-_]?key|token|password|secret|authorization)[\w-]*(?:=|$)", re.I)


def short(value, limit=320):
    text = str(value).strip()
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", "", text)
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def reference(value):
    if not value:
        return None
    value = str(value)
    if value.startswith("data:"):
        return "встроенные данные"
    if "://" in value:
        try:
            parts = urlsplit(value)
            host = parts.netloc.rsplit("@", 1)[-1]
            return short(urlunsplit((parts.scheme, host, parts.path, "", "")))
        except ValueError:
            return "адрес входного файла"
    return short(value)


def script_arguments(values):
    hidden = False
    shown = []
    for argument in values[:12]:
        if hidden:
            shown.append("скрыто")
            hidden = False
        elif SCRIPT_SECRETS.match(argument):
            key, equals, _ = argument.partition("=")
            shown.append(short(key) + (" = скрыто" if equals else ""))
            hidden = not equals
        else:
            shown.append(reference(argument) or "пустая строка")
    return shown + ([f"ещё {len(values) - 12}"] if len(values) > 12 else [])


def inputs(role, values):
    shown = [[role, reference(value)] for value in values[:12] if value]
    return shown + ([[role, f"ещё {len(values) - 12}"]] if len(values) > 12 else [])


def settings(options, fields):
    return {
        field: short(value) if isinstance(value, str) else value
        for field in fields
        if isinstance(value := options.get(field), (str, bool, int, float))
        and (not isinstance(value, float) or math.isfinite(value))
    }


def observe(step, args, planning):
    entry = {
        "id": step.name,
        "op": step.operation,
        "after": sorted(step.after),
        "description": short(step.description) if step.description else None,
        "planned": planning,
        "out": str(args.out or args.response),
    }
    if args.command == "script":
        entry["inputs"] = inputs("Входной файл", args.script_inputs)
        entry["script"] = reference(args.script_file)
        entry["language"] = args.language
        entry["arguments"] = script_arguments(args.script_args)
    elif args.command in {"raster", "media"}:
        entry["operation"] = args.operation
        if args.command == "raster":
            roles = {
                "overlay": ["Основа", "Наложение"],
                "compare": ["Первое изображение", "Второе изображение"],
            }.get(args.operation)
            entry["inputs"] = ([(role, reference(value)) for role, value in zip(roles, args.image)]
                               if roles else inputs("Изображение", args.image))
            fields = ("width", "height", "fit", "box", "at", "background", "quality",
                      "frame", "columns", "invert")
        else:
            entry["inputs"] = inputs("Исходное медиа", [args.input]) + inputs("Звуковая дорожка", [args.audio])
            fields = ("start", "duration", "width", "height")
        entry["settings"] = {field: getattr(args, field) for field in fields
                             if getattr(args, field, None) is not None}
    elif args.command in {"generate", "edit", "request"}:
        def capture(configured, prompt, options):
            entry["profile"] = configured.resolved_profile
            if configured.command == "request":
                entry["method"] = configured.method
                route = configured.request_url or configured.route or f"операция {configured.endpoint or 'generations'}"
                if planning:
                    route = route.replace("imagegen-value", "значение из предыдущего шага")
                entry["route"] = reference(route)
                entry["operation"] = configured.operation
                entry["inputs"] = (
                    inputs("Тело запроса", [configured.body or configured.data_file])
                    + [[short(f"Файл для поля {name}"), reference(value)]
                       for name, value in [*configured.uploads, *configured.json_base64][:12]]
                )
                entry["fields"] = [short(name) for name, _ in
                                   [*configured.form, *configured.json_text, *configured.json_field][:12]]
                entry["query"] = [short(name) for name in list(configured.query)[:12]]
                if isinstance(model := options.get("model"), str):
                    entry["model"] = short(model)
                for field in ("prompt", "text", "input"):
                    if isinstance(value := options.get(field, configured.query.get(field)), str) and value.strip():
                        entry["prompt"] = short(value, 3200)
                        break
                entry["settings"] = settings(options, REQUEST_SETTINGS)
                return
            entry["op"] = "edit" if configured.image else "generate"
            entry["model"] = short(configured.model)
            entry["prompt"] = short(prompt, 3200) if prompt else None
            entry["inputs"] = (
                inputs("Файл запроса", [configured.prompt_file])
                + inputs("Изображение для правки", configured.image[:1])
                + inputs("Референс", configured.image[1:])
                + inputs("Маска области правки", [configured.mask])
                + inputs("Разметка поверх изображения", [configured.markup])
            )
            entry["settings"] = settings(options, IMAGE_SETTINGS)
            if configured.preset:
                entry["preset"] = short(configured.preset)
            if configured.mask and configured.mask_output == "preserve":
                entry["settings"]["mask_output"] = "preserve"

        args.report_image_request = capture
    return entry

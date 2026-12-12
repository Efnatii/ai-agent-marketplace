"""Resolve OpenAI-compatible Images endpoints and request headers."""

import json
import os
from pathlib import Path
import re
import tomllib
from urllib.parse import urlsplit


PROFILE_NAMES = ("opencodex", "cliproxyapi", "openai", "codex", "custom")
OPENAI_API_URL = "https://api.openai.com/v1"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
DEFAULT_ROUTES = {
    "models": "models",
    "generations": "images/generations",
    "edits": "images/edits",
}
CONFIG_FIELDS = {
    "profile", "base_url", "model", "auth", "api_key_env", "headers",
    "headers_env", "parameters", "routes", "timeout", "json_edits",
    "image_field", "mask_field", "markup_field", "download_urls", "allow_http", "result", "request", "query",
    "model_catalog",
    "operations", "presets", "mask_output", "request_url_origins",
}
TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")


def read_object(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a JSON object in {path}.")
    return data


def codex_home():
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()


def default_config(home):
    path = home / "imagegen-connection.json"
    return path if path.is_file() else None


def connection_config(args, home):
    if args.config or args.profile or args.base_url:
        return args.config
    config_env = os.environ.get("IMAGEGEN_CONFIG")
    return Path(config_env).expanduser().resolve() if config_env else default_config(home)


def active_codex_provider(home):
    path = home / "config.toml"
    document = tomllib.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    profile_name = document.get("profile")
    profile = document.get("profiles", {}).get(profile_name, {})
    provider_name = profile.get("model_provider", document.get("model_provider", "openai"))
    provider = document.get("model_providers", {}).get(provider_name, {})
    if provider_name == "openai":
        address = (profile.get("openai_base_url") or document.get("openai_base_url")
                   or os.environ.get("OPENAI_BASE_URL"))
    else:
        address = provider.get("base_url")
    return address, provider.get("env_key")


def base_address(value, allow_http=False):
    if not isinstance(value, str) or not value or any(ch.isspace() for ch in value):
        raise ValueError("Set a valid base_url or --base-url.")
    parsed = urlsplit(value)
    if parsed.port == 0:
        raise ValueError("Use a nonzero port for the API connection.")
    local = parsed.hostname in LOOPBACK
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment or parsed.scheme not in ("http", "https")
            or (parsed.scheme == "http" and not (local or allow_http))):
        raise ValueError("Use an HTTPS or loopback URL. For trusted LAN HTTP, explicitly set allow_http in the profile.")
    return value.rstrip("/"), parsed.hostname if local else None


def opencodex_url(home, filename):
    path = home / filename
    if not path.is_file():
        return None
    return tomllib.loads(path.read_text(encoding="utf-8-sig")).get("openai_base_url")


def registered_local_url(home, base, loopback):
    sources = [opencodex_url(home, name) for name in ("config.toml", "opencodex.config.toml")]
    return loopback and all(url and base_address(url)[0] == base for url in sources)


def codex_headers(home, base, loopback, auth, resolve_secrets):
    local = registered_local_url(home, base, loopback)
    official = base == "https://api.openai.com/v1"
    if not (local or (official and auth == "codex-api")):
        raise ValueError("Codex credentials require the registered local OpenCodex URL, or official OpenAI for codex-api.")
    if not resolve_secrets:
        return {"Authorization": "Bearer placeholder"}
    path = home / "auth.json"
    document = read_object(path) if path.is_file() else {}
    mode = document.get("auth_mode")
    if auth == "codex-api" or (auth == "codex" and mode != "chatgpt"):
        key = (os.environ.get("OPENAI_API_KEY") or document.get("OPENAI_API_KEY") or "").strip()
        if not key:
            raise ValueError("Codex has no available API key. Sign in or set OPENAI_API_KEY.")
        return {"Authorization": "Bearer " + key}
    tokens = document.get("tokens") or {}
    token = tokens.get("access_token") if mode == "chatgpt" else None
    if not token:
        raise ValueError("Codex has no usable ChatGPT session. Sign in or configure a dedicated auth profile.")
    headers = {"Authorization": "Bearer " + token}
    if tokens.get("account_id"):
        headers["ChatGPT-Account-Id"] = tokens["account_id"]
    return headers


def codex_provider_key(home, base, profile, resolve_secrets):
    address, env_key = active_codex_provider(home)
    if not address or base_address(address, allow_http=True)[0] != base:
        raise ValueError("Codex API key reuse requires the exact active provider URL in Codex settings.")
    if not resolve_secrets:
        return "placeholder"
    if profile == "cliproxyapi":
        dedicated_key = os.environ.get("CLIPROXYAPI_API_KEY", "").strip()
        if dedicated_key:
            return dedicated_key
    if env_key:
        return environment_value(env_key, resolve_secrets)
    path = home / "auth.json"
    saved = read_object(path) if path.is_file() else {}
    mode = saved.get("auth_mode")
    if mode not in (None, "apikey", "api_key") or saved.get("tokens"):
        raise ValueError("The active Codex provider needs an API key. Use an explicit connection for session authorization.")
    key = saved.get("OPENAI_API_KEY")
    if not key and profile == "cliproxyapi":
        key = os.environ.get("OPENAI_API_KEY")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("Codex API key is unavailable to the CLI. Set the provider's env_key or use a profile with its own credential.")
    return key.strip()


def legacy_client_key(base, loopback):
    key = os.environ.get("CLIPROXYAPI_API_KEY", "").strip()
    path = Path(os.environ.get("CLIPROXYAPI_CONFIG_PATH") or os.environ.get("CLIPROXYAPI_CONFIG") or Path.home() / "config.yaml")
    if key or not loopback or not path.is_file():
        return key
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("Set CLIPROXYAPI_API_KEY, or install PyYAML to read the local proxy config.") from exc
    try:
        config = yaml.safe_load(path.read_bytes())
    except yaml.YAMLError as exc:
        raise ValueError(f"Cannot parse the local proxy config {path}.") from exc
    if isinstance(config, dict):
        parsed = urlsplit(base)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        server = config.get("server") or {}
        if port == int(server.get("port", config.get("port", 8317))):
            keys = (config.get("access") or {}).get("api-keys") or config.get("api-keys")
            if isinstance(keys, list) and keys and isinstance(keys[0], str):
                return keys[0].strip()
    return ""


def environment_value(name, resolve_secrets=True, *, windows_user=False):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
        raise ValueError("Expected the name of an environment variable.")
    if not resolve_secrets:
        return "placeholder"
    value = os.environ.get(name, "").strip()
    if not value and windows_user and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                stored, _ = winreg.QueryValueEx(key, name)
        except OSError:
            pass
        else:
            if isinstance(stored, str):
                value = stored.strip()
    if not value:
        raise ValueError(f"Set {name} in the local environment.")
    return value


def auth_mode(config, profile):
    return config.get("auth") or {
        "opencodex": "codex", "cliproxyapi": "cliproxyapi",
        "openai": "bearer", "codex": "codex-provider-api", "custom": "none",
    }[profile]


def request_headers(config, profile, home, base, loopback, resolve_secrets):
    auth = auth_mode(config, profile)
    headers, secrets = {}, []

    def add(name, value, secret=False):
        if (not isinstance(name, str) or not TOKEN.fullmatch(name)
                or name.lower() in {"host", "content-length", "transfer-encoding", "content-type"}
                or not isinstance(value, str) or not value.isascii()
                or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            raise ValueError("Invalid request header name or value.")
        if name.lower() in headers:
            raise ValueError(f"Duplicate request header: {name}.")
        headers[name.lower()] = f"{name}: {value}"
        sensitive = value.removeprefix("Bearer ")
        if secret and sensitive:
            secrets.append(sensitive)

    if auth in ("codex", "codex-session", "codex-api"):
        for name, value in codex_headers(home, base, loopback, auth, resolve_secrets).items():
            add(name, value, True)
    elif auth == "codex-provider-api":
        key = codex_provider_key(home, base, profile, resolve_secrets)
        add("Authorization", f"Bearer {key}", True)
    elif auth == "cliproxyapi":
        key = legacy_client_key(base, loopback) if resolve_secrets else "placeholder"
        if not key:
            raise ValueError("Set CLIPROXYAPI_API_KEY to a CLIProxyAPI client access key.")
        add("Authorization", f"Bearer {key}", True)
    elif auth == "bearer":
        name = config.get("api_key_env", "OPENAI_API_KEY")
        # A running Windows host may predate the user variable. Keep its fallback
        # credential bound to the official endpoint and never use it for an extra origin.
        use_user_key = (profile == "openai" and base == OPENAI_API_URL and name == "OPENAI_API_KEY"
                        and not config.get("request_url_origins"))
        key = environment_value(name, resolve_secrets, windows_user=use_user_key)
        add("Authorization", f"Bearer {key}", True)
    elif auth == "opencodex-key":
        key = environment_value(config.get("api_key_env", "OPENCODEX_API_AUTH_TOKEN"), resolve_secrets)
        add("x-opencodex-api-key", key, True)
    elif auth != "none":
        raise ValueError("Unknown auth mode. Use codex, codex-session, codex-api, codex-provider-api, cliproxyapi, bearer, opencodex-key or none.")
    for name, value in config.get("headers", {}).items():
        if name.lower() in {"authorization", "x-opencodex-api-key", "x-api-key", "api-key"}:
            raise ValueError("Set credential headers through headers_env.")
        add(name, value)
    for name, variable in config.get("headers_env", {}).items():
        add(name, environment_value(variable, resolve_secrets), True)
    return "\n".join(headers.values()).encode("ascii") + b"\n", secrets


def route_address(base, route):
    if not isinstance(route, str) or not route or not re.fullmatch(r"[A-Za-z0-9_./~:-]+", route):
        raise ValueError("A route must be a plain path on the configured server.")
    if route.startswith("//") or any(part in (".", "..") for part in route.split("/")):
        raise ValueError("A route must stay on the configured server.")
    if route.startswith("/"):
        parsed = urlsplit(base)
        return f"{parsed.scheme}://{parsed.netloc}{route}"
    return f"{base}/{route}"


def http_origin(parts):
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


def request_url_origins(config, base, profile):
    declared = config.get("request_url_origins", [])
    if not isinstance(declared, list):
        raise ValueError("Set request_url_origins to an array of HTTP(S) origins.")
    if declared and auth_mode(config, profile) in ("codex", "codex-session", "codex-api", "codex-provider-api"):
        raise ValueError("Reused Codex credentials must stay on the configured origin.")
    origins = {http_origin(urlsplit(base))}
    for value in declared:
        normalized, _ = base_address(value, config.get("allow_http", False))
        parts = urlsplit(normalized)
        if parts.path or (base.startswith("https:") and parts.scheme != "https"):
            raise ValueError("Additional request URL origins must contain no path and cannot downgrade HTTPS.")
        origins.add(http_origin(parts))
    return origins


def approved_request_url(origins, address):
    if not isinstance(address, str) or any(ch.isspace() or ord(ch) < 33 or ord(ch) == 127 or ch == "\\" for ch in address):
        raise ValueError("Use an absolute HTTP(S) URL on the configured origin.")
    target = urlsplit(address)
    if (target.username is not None or target.password is not None or target.fragment or target.port == 0
            or not target.netloc or http_origin(target) not in origins):
        raise ValueError("The request URL must stay on the configured origin or an explicitly approved origin.")
    return address


def result_path(parts, field):
    if not isinstance(parts, list) or not all(
            isinstance(part, str) or (type(part) is int and part >= 0) for part in parts):
        raise ValueError(f"Result {field} must be an array of field names or nonnegative indices.")


def result_mapping(value):
    if value is None:
        return None
    if not isinstance(value, dict) or value.keys() - {"encoding", "path", "each", "match", "event"}:
        raise ValueError("Config result accepts encoding, path, each, match and event.")
    encoding = value.get("encoding")
    if encoding == "binary" and value.keys() == {"encoding"}:
        return value
    if encoding not in ("base64", "url"):
        raise ValueError("Result encoding must be base64, url or binary. For binary, use encoding alone.")
    if "match" in value and (not isinstance(value["match"], dict) or any(
            not key or not isinstance(expected, (str, int, bool, float)) for key, expected in value["match"].items())):
        raise ValueError("Result match must map field names to scalar values.")
    for field in ("path", "each"):
        result_path(value.get(field, []), field)
    if "event" in value:
        event = value["event"]
        if not isinstance(event, dict) or event.keys() - {"type", "path"} or (
                not isinstance(event.get("type"), str) or not event["type"].strip()):
            raise ValueError("Result event needs a nonempty type and an optional path.")
        result_path(event.get("path", []), "event path")
    return value


def model_catalog(value):
    if not isinstance(value, dict) or value.keys() - {"path", "id", "label", "include", "exclude", "prefer", "output_modalities", "timeout"}:
        raise ValueError("Model catalog accepts path, id, label, include, exclude, prefer, output_modalities and timeout.")
    if "timeout" in value and (type(value["timeout"]) is not int or value["timeout"] < 1):
        raise ValueError("Model catalog timeout must be a positive integer.")
    for field in ("path", "id", "label", "include", "exclude", "output_modalities"):
        entries = value.get(field, [])
        if not isinstance(entries, list) or not all(isinstance(entry, str) and entry for entry in entries):
            raise ValueError(f"Model catalog {field} must be an array of nonempty strings.")
    preferences = value.get("prefer", {})
    if not isinstance(preferences, dict) or any(
            not key or not isinstance(model, str) or not model.strip() for key, model in preferences.items()):
        raise ValueError("Model catalog prefer must map purposes to model IDs.")
    return value


def named_options(config, field, requested, allowed):
    entries = config.get(field, {})
    if not isinstance(entries, dict) or any(
            not re.fullmatch(r"[A-Za-z0-9_-]+", key) or not isinstance(value, dict)
            or value.keys() - allowed for key, value in entries.items()):
        raise ValueError(f"Invalid {field} definition. Allowed settings: {', '.join(sorted(allowed))}.")
    if requested is None:
        return {}
    if requested not in entries:
        raise ValueError(f"Unknown {field} entry {requested!r}. Available: {', '.join(sorted(entries)) or 'none'}.")
    return entries[requested]


def configure(args, resolve_secrets=True):
    home = codex_home()
    config_path = connection_config(args, home)
    config = read_object(config_path) if config_path else {}
    unknown = config.keys() - CONFIG_FIELDS
    if unknown:
        raise ValueError("Unknown config settings: " + ", ".join(sorted(unknown)))
    for field in ("headers", "headers_env", "parameters", "routes", "request", "query"):
        if field in config and not isinstance(config[field], dict):
            raise ValueError(f"Config setting {field} must be an object.")
    for field in ("json_edits", "download_urls", "allow_http"):
        if field in config and type(config[field]) is not bool:
            raise ValueError(f"Config setting {field} must be true or false.")
    if config.get("mask_output", "provider") not in ("provider", "preserve"):
        raise ValueError("Config mask_output must be provider or preserve.")
    profile = args.profile or config.get("profile")
    if profile is None:
        if config_path:
            # Keep the format of existing untyped JSON profiles. New files declare a profile.
            profile = "cliproxyapi"
        elif args.base_url:
            profile = "custom"
        else:
            raise ValueError("No image connection selected. Use --profile, --config, IMAGEGEN_CONFIG or a saved imagegen-connection.json.")
    if profile not in PROFILE_NAMES:
        raise ValueError("Unknown profile. Use " + ", ".join(PROFILE_NAMES) + ".")
    defaults = {
        "opencodex": ("OPENCODEX_BASE_URL", None, "OPENCODEX_IMAGE_MODEL", "gpt-image-2"),
        "cliproxyapi": ("CLIPROXYAPI_BASE_URL", "http://127.0.0.1:8317/v1", "CLIPROXYAPI_IMAGE_MODEL", "gpt-image-2.6"),
        "openai": ("OPENAI_BASE_URL", OPENAI_API_URL, "OPENAI_IMAGE_MODEL", "gpt-image-2"),
        "codex": ("", None, "IMAGEGEN_MODEL", None),
        "custom": ("IMAGEGEN_BASE_URL", None, "IMAGEGEN_MODEL", None),
    }
    url_env, default_url, model_env, default_model = defaults[profile]
    url = args.base_url or config.get("base_url") or os.environ.get(url_env) or default_url
    if not url and profile == "opencodex":
        url = opencodex_url(home, "opencodex.config.toml")
    if not url and profile == "codex":
        url, _ = active_codex_provider(home)
        if not url:
            raise ValueError("The active Codex provider has no configured API address. Select an image profile explicitly.")
    base, loopback = base_address(url, config.get("allow_http", False))
    if profile == "cliproxyapi" and config.get("auth") != "codex-provider-api" and not urlsplit(base).path.endswith("/v1"):
        base += "/v1"
    operation = named_options(config, "operations", getattr(args, "operation", None),
                              {"route", "method", "query", "content_type", "result", "timeout"})
    preset = named_options(config, "presets", getattr(args, "preset", None), {"model", "parameters"})
    if "model" in preset and (not isinstance(preset["model"], str) or not preset["model"].strip()):
        raise ValueError("Preset model must be a nonempty string.")
    if not isinstance(preset.get("parameters", {}), dict):
        raise ValueError("Preset parameters must be an object.")
    args.model = getattr(args, "model", None) or preset.get("model") or config.get("model") or os.environ.get(model_env) or default_model
    args.model_catalog = model_catalog(config.get("model_catalog", {}))
    profile_timeout = config.get("timeout", 600)
    if type(profile_timeout) is not int or profile_timeout < 1:
        raise ValueError("Set a positive timeout in seconds.")
    if args.timeout is None:
        args.timeout = (args.model_catalog.get("timeout", min(profile_timeout, 8))
                        if args.command == "models" else operation.get("timeout", profile_timeout))
    if type(args.timeout) is not int or args.timeout < 1:
        raise ValueError("Set a positive timeout in seconds.")
    args.download_urls = args.download_urls or config.get("download_urls", False)
    args.parameters = {**config.get("parameters", {}), **preset.get("parameters", {})}
    args.mask_output = getattr(args, "mask_output", None) or config.get("mask_output", "provider")
    args.json_edits = config.get("json_edits", profile == "opencodex")
    args.image_field = config.get("image_field", "image[]")
    args.mask_field = config.get("mask_field", "mask")
    args.markup_field = config.get("markup_field", "markup")
    for value in (args.image_field, args.mask_field, args.markup_field):
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_]+(?:\[\])?", value):
            raise ValueError("Invalid multipart image_field, mask_field or markup_field.")
    args.routes = {**DEFAULT_ROUTES, **config.get("routes", {})}
    if set(args.routes) - DEFAULT_ROUTES.keys():
        raise ValueError("Routes may override models, generations and edits.")
    for route in args.routes.values():
        route_address(base, route)
    args.result_mapping = result_mapping({"encoding": "binary"} if getattr(args, "binary", False)
                                         else operation.get("result", config.get("result")))
    args.request_mapping = config.get("request", {})
    operation_query = operation.get("query", {})
    if not isinstance(operation_query, dict):
        raise ValueError("Operation query must be an object.")
    args.query = {**config.get("query", {}), **operation_query, **dict(getattr(args, "query_items", []))}
    if any(not key or not isinstance(value, str) for key, value in args.query.items()):
        raise ValueError("Config query must map nonempty names to strings.")
    if args.request_mapping.keys() - {"generations", "edits"} or any(
            not isinstance(body, dict) for body in args.request_mapping.values()):
        raise ValueError("Config request maps generations and edits to JSON objects.")
    if args.command == "request":
        args.request_url_origins = request_url_origins(config, base, profile)
        if args.request_url and (args.route is not None or args.endpoint is not None):
            raise ValueError("Use --request-url separately from --route and --endpoint.")
        if not args.request_url and args.route is None:
            args.route = operation.get("route")
        if args.route is not None:
            route_address(base, args.route)
        if args.operation and args.route is None and args.endpoint is None and not args.request_url:
            raise ValueError("A named operation needs a route, --endpoint or --request-url.")
        args.method = args.method or operation.get("method", "POST")
        if args.method not in METHODS:
            raise ValueError("Unsupported HTTP method in operation.")
        args.content_type = args.content_type or operation.get("content_type")
        if args.content_type is not None and (
                not isinstance(args.content_type, str) or not args.content_type.strip()
                or not args.content_type.isascii()
                or any(ord(char) < 32 or ord(char) == 127 for char in args.content_type)):
            raise ValueError("Invalid Content-Type value.")
    args.resolved_profile = profile
    headers, secrets = request_headers(config, profile, home, base, loopback, resolve_secrets)
    return base, loopback, headers, secrets

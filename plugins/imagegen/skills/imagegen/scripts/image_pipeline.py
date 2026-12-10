"""Compose ImageGen operations and processing scripts in reusable pipelines."""

from argparse import Namespace
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import nullcontext
from dataclasses import dataclass, replace
import json
import os
from pathlib import Path
import re

from image_profiles import codex_home, connection_config, read_object
from image_run_state import RunState, atomic_json, exclusive_run, file_hash, plan_hash


NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
TOOL_NAME = re.compile(r"[a-z][a-z0-9-]*")
TEMPLATE_NAME = re.compile(r"artifact-template-[a-z0-9]+(?:-[a-z0-9]+)*")
PLACEHOLDER = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")
OPERATIONS = {"generate", "edit", "request", "raster", "media", "adapter", "script"}
CONNECTION_OPERATIONS = {"generate", "edit", "request"}
VALUE_OPTIONS = {"--route", "--request-url", "--query", "--json-text", "--form", "--var"}
FIELDS = {"description", "profile", "config", "vars", "templates", "steps", "result"}


@dataclass(frozen=True)
class Output:
    step: str
    after: frozenset
    response: bool = False
    pointer: str | None = None
    image: int | None = None

    def path(self, result, planning):
        if self.response:
            if result.response is None:
                raise ValueError(f"Step {self.step} has no response file. Give it --response.")
            return result.response
        if self.image is None:
            return result.primary
        if result.primary == result.response:
            raise ValueError(f"Step {self.step} has no image output.")
        if not planning:
            if self.image > len(result.paths):
                raise ValueError(f"Step {self.step} did not return image {self.image}.")
            return result.paths[self.image - 1]
        if self.image == 1:
            return result.primary
        return result.primary.with_stem(f"{result.primary.stem}-{self.image}")


@dataclass(frozen=True)
class Expression:
    parts: tuple[str | Output, ...]

    def render(self, results, *, planning=False, route=False):
        def value(part):
            if isinstance(part, str):
                return part
            path = part.path(results[part.step], planning)
            if part.pointer is None:
                return str(path)
            if planning:
                return "imagegen-value"
            from image_json import scalar, select
            try:
                text = scalar(select(json.loads(path.read_text(encoding="utf-8-sig")), part.pointer))
            except (KeyError, IndexError, ValueError) as exc:
                raise ValueError(f"Cannot read scalar {part.pointer} from the JSON response of {part.step}.") from exc
            if route and (not re.fullmatch(r"[A-Za-z0-9_~.:-]+", text) or text in {".", ".."}):
                raise ValueError(f"JSON value {part.pointer} from {part.step} is not a safe path segment; use --query for free text.")
            return text

        return "".join(value(part) for part in self.parts)

    def selector(self):
        return next((part for part in self.parts if isinstance(part, Output)
                     and part.pointer is not None), None)

    def literal_prefix(self):
        prefix = []
        for part in self.parts:
            if not isinstance(part, str):
                break
            prefix.append(part)
        return "".join(prefix)

    def dependencies(self):
        return frozenset(dep for part in self.parts if isinstance(part, Output) for dep in part.after)


@dataclass(frozen=True)
class Step:
    name: str
    operation: str
    argv: list
    after: frozenset
    connection: list
    model: str | None
    script: dict | None = None
    description: str | None = None


@dataclass(frozen=True)
class Result:
    primary: Path
    response: Path | None
    paths: tuple[Path, ...] = ()


def literal(value):
    return Expression((value,))


def expression(text, values, exports):
    parts, offset = [], 0
    for match in PLACEHOLDER.finditer(text):
        parts.append(text[offset:match.start()])
        token = match[1]
        if token.startswith("steps."):
            name, response, pointer, image = step_result_key(token)
            if name not in exports:
                raise ValueError(f"Unknown or later step {name!r}.")
            target = exports[name]
            parts.append(Output(target.step, target.after, response, pointer, image))
        elif token in values:
            parts.extend(values[token].parts)
        else:
            raise ValueError(f"Unknown variable {token!r}.")
        offset = match.end()
    parts.append(text[offset:])
    return Expression(tuple(parts))


def library(path):
    if not path.is_dir():
        return {}
    entries = {
        p.parent.name: p
        for p in sorted(path.glob("*/tool.json"))
        if p.is_file() and TOOL_NAME.fullmatch(p.parent.name)
    }
    for p in sorted(path.glob("*.json")):
        if p.is_file() and TOOL_NAME.fullmatch(p.stem):
            if p.stem in entries:
                raise ValueError(f"Tool {p.stem} is defined as both a file and a directory in {path}.")
            entries[p.stem] = p
    return entries


def tool_library(directory):
    bundled = Path(__file__).resolve().parents[1] / "examples" / "tools"
    user = directory or Path(os.environ.get("IMAGEGEN_TOOLS_DIR") or codex_home() / "imagegen-tools")
    return {**library(bundled), **library(user)}


def step_result_key(token):
    _, name, *tail = token.split(".", 2)
    if not NAME.fullmatch(name):
        raise ValueError(f"Invalid step output placeholder: {token}.")
    if not tail:
        return name, False, None, None
    field = tail[0]
    if field == "response":
        return name, True, None, None
    if field.startswith("json."):
        from image_json import pointer
        path = field.removeprefix("json.")
        pointer(path)
        return name, True, path, None
    if re.fullmatch(r"image\.[1-9][0-9]{0,5}", field):
        return name, False, None, int(field.removeprefix("image."))
    raise ValueError(f"Invalid output field in {token!r}. Use .response, .json./pointer or .image.N.")


def load_tool(file, document=None):
    if document is None:
        document = read_object(file)
    if not isinstance(document, dict):
        raise ValueError(f"{file}: expected a JSON object.")
    if fields := document.keys() - FIELDS:
        raise ValueError(f"{file}: unknown tool fields: {', '.join(sorted(fields))}.")
    if "description" in document and not isinstance(document["description"], str):
        raise ValueError(f"{file}: description must be a string.")
    if "result" in document and not isinstance(document["result"], str):
        raise ValueError(f"{file}: result must be a step ID.")
    return document


def read_steps(document):
    entries = document.get("steps")
    if not isinstance(entries, list) or not entries:
        raise ValueError("A pipeline needs a nonempty steps array.")
    names = set()
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("Each step needs an id and an op.")
        name, operation = item.get("id"), item.get("op")
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in names:
            raise ValueError(f"Invalid or duplicate step ID: {name!r}.")
        if not isinstance(operation, str) or operation not in OPERATIONS | {"tool"}:
            raise ValueError(f"Step {name} needs one of: {', '.join(sorted(OPERATIONS | {'tool'}))}.")
        fields = {"id", "op", "after", "description"}
        fields.update({"tool", "vars", "templates"} if operation == "tool" else {"args"})
        if operation == "script":
            from image_script import check_definition
            fields.add("script")
            check_definition(item.get("script"))
        if item.keys() - fields:
            raise ValueError(f"Step {name} has fields unused by {operation}.")
        if "description" in item and not isinstance(item["description"], str):
            raise ValueError(f"Step {name}: description must be a string.")
        after = item.get("after", [])
        if not isinstance(after, list) or not all(isinstance(v, str) for v in after):
            raise ValueError(f"Step {name}: after must be an array of step IDs.")
        if missing := set(after) - names:
            raise ValueError(f"Step {name} depends on unknown or later steps: {', '.join(sorted(missing))}.")
        yield name, operation, after, item
        names.add(name)
    if "result" in document and document["result"] not in names:
        raise ValueError(f"Unknown exported result {document['result']!r}.")


def string_map(value, label, allow_null=False):
    if (not isinstance(value, dict) or any(not NAME.fullmatch(key)
            or not (isinstance(item, str) or (allow_null and item is None))
            for key, item in value.items())):
        raise ValueError(f"{label} must map names to {'strings or null' if allow_null else 'strings'}.")
    return value


def overrides_from_cli(assignments, label):
    overrides = {}
    for assignment in assignments:
        name, separator, value = assignment.partition("=")
        if not separator or not NAME.fullmatch(name):
            raise ValueError(f"Invalid --{label} alias: {name!r}.")
        overrides[name] = value
    return overrides


def bindings(document, field, overrides):
    values = string_map(document.get(field, {}), field, allow_null=True)
    if unknown := overrides.keys() - values.keys():
        raise ValueError(f"Unknown {field} bindings: {', '.join(sorted(unknown))}.")
    values = {**values, **overrides}
    missing = [name for name, value in values.items() if value is None]
    if missing:
        raise ValueError(f"Missing required {field}: {', '.join(missing)}. Supply them at the call site.")
    return values


def reference_from_template(directory, value):
    name = value.removeprefix("$")
    if not TEMPLATE_NAME.fullmatch(name):
        raise ValueError(f"Use an installed artifact-template skill name, received {value!r}.")
    skill = directory / name
    manifest = read_object(skill / "artifact-template.json")
    if (manifest.get("schemaVersion") != 1 or manifest.get("kind") != "image"
            or manifest.get("galleryKind", "imagegen") != "imagegen"):
        raise ValueError(f"{name} is not a Template Creator ImageGen template.")
    value = manifest.get("reference")
    if not isinstance(value, str) or Path(value).is_absolute():
        raise ValueError(f"{name} declares an invalid template reference.")
    path = (skill / value).resolve(strict=True)
    if not path.is_relative_to((skill / "assets").resolve()) or not path.is_file() or path.suffix.lower() != ".png":
        raise ValueError(f"{name} must retain a PNG under its assets directory.")
    return str(path)


def installed_templates(directory):
    templates = {}
    for path in sorted(directory.glob("artifact-template-*/artifact-template.json")):
        name = path.parent.name
        try:
            templates[name] = reference_from_template(directory, name)
        except (OSError, ValueError):
            continue
    return templates


def connection_flags(profile, config):
    flags = []
    for flag, value in (("--profile", profile), ("--config", config)):
        if value is not None:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Tool {flag[2:]} must be a nonempty string.")
            flags.extend((flag, value))
    return flags


def named_tool(library, name):
    if not isinstance(name, str) or name not in library:
        raise ValueError(f"Unknown ImageGen tool {name!r}. Use pipeline --list.")
    return library[name].resolve(strict=True)


def expand_tool(file, scope, library, templates_dir, inherited, override, stack,
                var_overrides, template_overrides, upstream=frozenset(), *, document=None):
    if file in stack:
        path = " -> ".join(str(p) for p in (*stack, file))
        raise ValueError(f"Recursive tool calls: {path}.")
    document = load_tool(file, document)
    values = {key: value if isinstance(value, Expression) else literal(value)
              for key, value in bindings(document, "vars", var_overrides).items()}
    if values.keys() & {"tool_dir", "workdir"}:
        raise ValueError("tool_dir and workdir are reserved variables.")
    if "template_reference" in inherited:
        if "template_reference" in values:
            raise ValueError("template_reference is reserved for the selected Template Creator reference.")
        values["template_reference"] = inherited["template_reference"]
    values["tool_dir"] = literal(str(file.parent))
    # workdir is shared across all tools in a single run.
    values["workdir"] = inherited["workdir"]
    for alias, name in bindings(document, "templates", template_overrides).items():
        values[f"templates.{alias}"] = literal(reference_from_template(templates_dir, name))
        values[f"template_ids.{alias}"] = literal(name)
    config = document.get("config")
    declared = connection_flags(document.get("profile"), config)
    if stack and config:
        declared[-1] = str((file.parent / config).resolve())
    connection = override or declared or inherited["connection"]
    model = inherited["model"] if not stack or override or not declared else None
    exports, steps = {}, []
    for name, operation, after, item in read_steps(document):
        identifier = f"{scope}/{name}" if scope else name
        dependencies = upstream.union(*(exports[dep].after for dep in after))
        try:
            if operation == "tool":
                child = named_tool(library, item.get("tool"))
                child_values = {key: expression(value, values, exports) for key, value in
                                string_map(item.get("vars", {}), "Child vars").items()}
                child_templates = {}
                for key, value in string_map(item.get("templates", {}), "Child templates").items():
                    # Template IDs are resolved before any network requests.
                    bound = expression(value, values, exports)
                    if bound.dependencies():
                        raise ValueError("Select template IDs before execution.")
                    child_templates[key] = bound.render({})
                child_steps, selected, _ = expand_tool(
                    child, identifier, library, templates_dir,
                    {"workdir": values["workdir"], "connection": connection, "model": model}, override,
                    (*stack, file), child_values, child_templates, dependencies)
                if purpose := item.get("description"):
                    first = child_steps[0]
                    purpose = "\n".join(filter(None, (purpose, first.description)))
                    child_steps[0] = replace(first, description=purpose)
                steps.extend(child_steps)
                exports[name] = Output(selected.step, frozenset(step.name for step in child_steps))
            else:
                argv = item.get("args", [] if operation == "script" else None)
                if not isinstance(argv, list) or not all(isinstance(value, str) for value in argv):
                    raise ValueError("args must be an array of strings.")
                argv = [expression(value, values, exports) for value in argv]
                dependencies = dependencies.union(*(value.dependencies() for value in argv))
                script = None
                if operation == "script":
                    script = {**item["script"]}
                    script["out"] = expression(script["out"], values, exports)
                    if script["out"].selector():
                        raise ValueError("Script output paths cannot come from JSON response fields.")
                    script["inputs"] = [expression(value, values, exports) for value in script.get("inputs", [])]
                    dependencies = dependencies.union(script["out"].dependencies(),
                                                      *(value.dependencies() for value in script["inputs"]))
                    if "file" in script:
                        source = expression(script["file"], values, exports)
                        if source.dependencies():
                            raise ValueError("Choose the script file before execution.")
                        script["file"] = (file.parent / source.render({})).resolve()
                steps.append(Step(identifier, operation, argv, dependencies, connection, model, script,
                                  item.get("description")))
                exports[name] = Output(identifier, frozenset((identifier,)))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Step {identifier}: {exc}") from exc
    selected = document.get("result", name)
    return steps, exports[selected], exports


def has_connection(argv):
    return any(value.split("=", 1)[0] in ("--profile", "--config", "--base-url") for value in argv)


def render_arguments(expressions, results, planning):
    argv = []
    deferred_url = False
    for argument in expressions:
        if argument.selector() is None:
            argv.append(argument.render(results, planning=planning))
            continue
        prefix = argument.literal_prefix()
        inline = prefix.startswith("--") and "=" in prefix
        option, _, value_prefix = prefix.partition("=") if inline else (argv[-1] if argv else "", "", prefix)
        if option == "--request-url":
            if value_prefix or sum(bool(part) for part in argument.parts) != (2 if inline else 1):
                raise ValueError("A response value must fill the complete --request-url.")
            deferred_url = planning
        elif option not in VALUE_OPTIONS or (option != "--route" and "=" not in value_prefix):
            raise ValueError("JSON response values can fill a route segment, a request URL or the value of --query, --json-text, --form or --var.")
        text = argument.render(results, planning=planning, route=option == "--route")
        if inline:
            argv.append(text)
        else:
            argv[-1] = option + "=" + text
    return argv, deferred_url


def compile_step(step, results, workdir, parse, is_image_url, *, planning=False):
    try:
        if step.script is not None:
            from image_script import language_for
            source = step.script.get("file")
            source_inputs = [str((workdir / value.render(results, planning=planning)).resolve())
                             for value in step.script["inputs"]]
            return Namespace(
                command="script", config=None, response=None, previews=None,
                out=(workdir / step.script["out"].render(results, planning=planning)).resolve(),
                code=step.script.get("code"), script_file=str(source) if source else None,
                script_args=[value.render(results, planning=planning) for value in step.argv],
                script_inputs=source_inputs, script_cwd=str(workdir),
                language=language_for(step.script, source), timeout=step.script.get("timeout", 120),
            )
        argv, parsed_deferred_url = render_arguments(step.argv, results, planning)
        if step.operation in CONNECTION_OPERATIONS and not has_connection(argv):
            if step.model and step.operation != "request" and not any(
                    value.partition("=")[0] == "--model" for value in argv):
                argv = ["--model", step.model, *argv]
            argv = step.connection + argv
        parsed = parse([step.operation, *argv])
        parsed.request_url_deferred = parsed_deferred_url
    except SystemExit as exc:
        raise ValueError(f"Invalid CLI arguments in pipeline step {step.name}.") from exc
    except ValueError as exc:
        raise ValueError(f"Step {step.name}: {exc}") from exc
    for field in ("config", "out", "response", "previews", "body", "data_file", "prompt_file"):
        path = getattr(parsed, field, None)
        if path is not None:
            setattr(parsed, field, (workdir / path).resolve())
    if step.operation == "adapter":
        parsed.input = [(name, str((workdir / value).resolve())) for name, value in parsed.input]
        parsed.adapter_cwd = workdir
        return parsed
    if step.operation == "raster":
        parsed.image = [(workdir / path).resolve() for path in parsed.image]
        return parsed
    if step.operation == "media":
        parsed.input = (workdir / parsed.input).resolve()
        if parsed.audio:
            parsed.audio = (workdir / parsed.audio).resolve()
        return parsed
    parsed.config = connection_config(parsed, codex_home())
    if step.operation == "request":
        parsed.uploads = [(field, str((workdir / value).resolve())) for field, value in parsed.uploads]
        parsed.json_base64 = [(field, str((workdir / value).resolve())) for field, value in parsed.json_base64]
    else:
        parsed.image = [v if is_image_url(v) else str((workdir / v).resolve()) for v in parsed.image]
        for field in ("mask", "markup"):
            value = getattr(parsed, field)
            if value and not is_image_url(value):
                setattr(parsed, field, str((workdir / value).resolve()))
    return parsed


def preflight(steps, build, is_image_url, output_paths, validate, report, state):
    results, plan, identity, input_hashes = {}, [], [], {}
    destinations = {report} if report else set()
    if state:
        destinations.update((state.path, state.lock, state.scratch))
        if report and (report in (state.path, state.lock, state.scratch) or report.is_relative_to(state.scratch)):
            raise ValueError("The report must use a path separate from run state.")
    for step in steps:
        args = build(step, results, planning=True)
        try:
            owned = state.artifact_paths(step.name) if state else set()
            out, response = output_paths(args, owned)
        except ValueError as exc:
            raise ValueError(f"Step {step.name}: {exc}") from exc
        inputs = {path for field in ("config", "body", "data_file", "prompt_file")
                  if (path := getattr(args, field, None)) is not None}
        if step.operation == "script":
            inputs.update(map(Path, args.script_inputs))
            if args.script_file:
                inputs.add(Path(args.script_file))
        elif step.operation == "adapter":
            inputs.update(Path(v) for _, v in args.input)
        elif step.operation == "raster":
            inputs.update(args.image)
        elif step.operation == "media":
            inputs.update(path for path in (args.input, args.audio) if path)
        elif step.operation == "request":
            inputs.update(Path(value) for _, value in [*args.uploads, *args.json_base64])
        else:
            inputs.update(Path(v) for v in [*args.image, args.mask, args.markup] if v and not is_image_url(v))
        declared = {path for dep in step.after for path in (results[dep].primary, results[dep].response)}
        declared.update(part.path(results[part.step], planning=True)
                        for argument in [*step.argv, *(step.script["inputs"] if step.script else [])]
                        for part in argument.parts
                        if isinstance(part, Output) and part.image is not None)
        static = inputs - declared
        missing = [path for path in sorted(static) if not path.is_file()]
        if missing:
            raise ValueError(f"Step {step.name}: input file does not exist: {missing[0]}.")
        try:
            connection = validate(args, declared)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Step {step.name}: {exc}") from exc
        static.update(Path(path) for path in connection.get("dependencies", []))
        claims = owned | {path for path in (out, response) if path}
        for path in claims | ({args.previews} if args.previews else set()):
            if path in destinations or (state and path.is_relative_to(state.scratch)):
                raise ValueError(f"Step {step.name}: destination is shared: {path}.")
        destinations.update(claims)
        results[step.name] = Result(out or response, response)
        plan.append({
            "id": step.name,
            "op": step.operation,
            "after": sorted(step.after),
            **connection,
            "config": str(args.config) if args.config else None,
            "out": str(args.out) if args.out else None,
            "response": str(args.response) if args.response else None,
            **({"checkpointed": bool(owned)} if state else {}),
        })
        if state:
            for path in static:
                if str(path) not in input_hashes:
                    input_hashes[str(path)] = file_hash(path)
            arguments = {key: value for key, value in vars(args).items()
                         if key != "report_image_request" and (key != "response_binary" or value)}
            if step.operation == "request":
                optional = {"json_text", "json_field", "until", "fail_if", "poll_interval", "poll_timeout"}
                arguments = {key: value for key, value in arguments.items()
                             if key not in optional or value not in (None, [])}
            entry = {"id": step.name, "after": sorted(step.after), "connection": connection, "args": arguments}
            selectors = [[(part.step, part.pointer) for part in argument.parts
                          if isinstance(part, Output) and part.pointer is not None] for argument in step.argv]
            if any(selectors):
                entry["selectors"] = selectors
            identity.append(entry)
    return plan, plan_hash({"steps": identity, "inputs": input_hashes}) if state else None


def execute_steps(steps, build, execute, jobs, state, results):
    running = {}
    pending = [step for step in steps if step.name not in results]
    failure = None

    def call(args):
        if state:
            return state.stage(args, execute)
        paths = execute(args)
        return Result(paths[0], args.response, tuple(paths))

    with ThreadPoolExecutor(max_workers=min(jobs, len(steps))) as pool:
        while running or (pending and failure is None):
            for step in (pending.copy() if failure is None else []):
                if len(running) >= jobs:
                    break
                if step.after <= results.keys():
                    try:
                        args = build(step, results)
                    except (ValueError, OSError) as exc:
                        failure = (step.name, exc)
                        break
                    running[pool.submit(call, args)] = step.name
                    pending.remove(step)
            if not running:
                break
            finished, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in finished:
                name = running.pop(future)
                try:
                    result = future.result()
                    if state:
                        paths, response = state.commit(name, result)
                        result = Result(paths[0], response, tuple(paths))
                    results[name] = result
                except Exception as exc:
                    if failure is None:
                        failure = (name, exc)
    if failure:
        name, exc = failure
        raise ValueError(f"Pipeline step {name} failed: {exc}") from exc
    return results


def describe_tool(file):
    document = load_tool(file)
    steps = list(read_steps(document))
    return {
        "file": str(file),
        "description": document.get("description", ""),
        "vars": string_map(document.get("vars", {}), "vars", allow_null=True),
        "templates": string_map(document.get("templates", {}), "templates", allow_null=True),
        "steps": {name: item.get("tool", op) for name, op, _, item in steps},
        "result": document.get("result", steps[-1][0]),
    }


def print_catalog(directory):
    from image_raster import OPERATIONS as raster
    from image_media import OPERATIONS as media

    tools = {}
    for name, file in sorted(tool_library(directory).items()):
        try:
            tools[name] = describe_tool(file)
        except (OSError, ValueError) as exc:
            tools[name] = {"file": str(file), "error": str(exc)}
    print(json.dumps({
        "quick": ["generate", "edit", "models --images", "catalog --features", "verify --suite"],
        "http": ["request", "request --json-text", "request --until"],
        "raster": {name: {"inputs": [minimum, maximum], "options": list(options)}
                   for name, (minimum, maximum, options) in raster.items()},
        "media": media,
        "extension": ["adapter", "pipeline --file", "pipeline --list-templates"],
        "tools": tools,
    }, ensure_ascii=False, indent=2))


def run_pipeline(args, parse, execute, is_image_url, output_paths, validate, *,
                 document=None, emit_plan=True, adapters_supported=True, template_reference=None,
                 observe_step=None):
    home = codex_home()
    templates_dir = args.templates_dir or home / "skills"
    if args.list_templates:
        print(json.dumps(installed_templates(templates_dir), ensure_ascii=False, indent=2))
        return
    library = tool_library(args.tools_dir)
    if args.list:
        print(json.dumps({name: str(path.resolve()) for name, path in sorted(library.items())},
                         ensure_ascii=False, indent=2))
        return
    if args.describe:
        print(json.dumps(describe_tool(named_tool(library, args.describe)), ensure_ascii=False, indent=2))
        return
    if args.jobs < 1:
        raise ValueError("Use a positive --jobs value.")
    if args.resume and not args.state:
        raise ValueError("--resume requires --state.")
    if document is not None:
        file = args.workdir / "<inline>"
    else:
        file = named_tool(library, args.tool) if args.tool else args.file.resolve(strict=True)
    workdir = (args.workdir or (Path.cwd() if args.tool else file.parent)).resolve(strict=True)
    if not workdir.is_dir():
        raise ValueError("--workdir must be a directory.")
    if document is not None:
        file = workdir / "<inline>"
    report = (workdir / args.report).resolve() if args.report else None
    existing_report = report and report.exists()
    if existing_report and not args.resume:
        raise ValueError(f"Report already exists: {report}.")
    inputs = read_object(args.inputs) if args.inputs else {}
    if inputs.keys() - {"vars", "templates"}:
        raise ValueError("--inputs accepts vars and templates.")
    variables = {**string_map(inputs.get("vars", {}), "vars"), **overrides_from_cli(args.var, "var")}
    templates = {**string_map(inputs.get("templates", {}), "templates"),
                 **overrides_from_cli(args.template, "template")}
    connection = connection_flags(args.profile, str(args.config.resolve()) if args.config else None)
    inherited = {"workdir": literal(str(workdir)), "connection": [], "model": args.model}
    if template_reference:
        inherited["template_reference"] = literal(template_reference)
    steps, selected, exports = expand_tool(
        file, "", library, templates_dir, inherited,
        connection, (), variables, templates, document=document)
    if any(step.operation == "adapter" for step in steps):
        if not adapters_supported:
            raise ValueError("Adapter steps require the trusted local ImageGen CLI.")
        if not (args.allow_adapters or args.dry_run):
            raise ValueError("This pipeline runs local programs. Use --allow-adapters for a trusted pipeline.")

    def build(step, results, *, planning=False):
        parsed = compile_step(step, results, workdir, parse, is_image_url, planning=planning)
        if observe_step:
            observe_step(step, parsed, planning)
        return parsed

    path = (workdir / args.state).resolve() if args.state else None
    lock = exclusive_run(path.with_name(path.name + ".lock")) if path and not args.dry_run else nullcontext()
    with lock:
        state = RunState(path, args.resume) if path else None
        plan, signature = preflight(steps, build, is_image_url, output_paths, validate, report, state)
        if state:
            state.match_plan(plan_hash({"plan": signature, "result": selected.step}))
        results = {}
        if state and args.resume:
            if state.records.keys() - {step.name for step in steps}:
                raise ValueError("Run state contains unknown steps.")
            try:
                for step in steps:
                    if record := state.records.get(step.name):
                        if not step.after <= results.keys():
                            raise ValueError(f"Missing dependency in checkpoint for {step.name}.")
                        paths, response = state.finish(step.name, record, readonly=args.dry_run)
                        results[step.name] = Result(paths[0], response, tuple(paths))
            except (KeyError, TypeError) as exc:
                raise ValueError("Invalid checkpoint artifact data.") from exc
        if args.dry_run:
            if emit_plan:
                print(json.dumps(plan, ensure_ascii=False, indent=2))
            return {"plan": plan}
        if existing_report and len(results) != len(steps):
            raise ValueError(f"Report already exists: {report}.")
        if state and not args.resume:
            state.write()
        results = execute_steps(steps, build, execute, args.jobs, state, results)
        data = {
            "result": str(results[selected.step].primary),
            "steps": {name: describe_result(results[target.step]) for name, target in exports.items()},
        }
        if existing_report:
            if read_object(report) != data:
                raise ValueError(f"Existing report does not match this run: {report}.")
        elif report:
            atomic_json(report, data, replace=False)
        return data


def describe_result(result):
    return {"path": str(result.primary), "paths": [str(path) for path in result.paths],
            "response": str(result.response) if result.response else None}

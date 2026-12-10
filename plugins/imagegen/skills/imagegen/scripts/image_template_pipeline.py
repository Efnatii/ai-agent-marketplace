"""Store a reusable pipeline next to an existing Template Creator image reference."""

import os
from pathlib import Path

from image_pipeline import TEMPLATE_NAME, load_tool, read_steps, reference_from_template, string_map
from image_profiles import codex_home
from image_run_state import atomic_json, exclusive_run, file_hash, plan_hash


def directory_for(call):
    return Path(call["templates_dir"]) if "templates_dir" in call else codex_home() / "skills"


def template_files(directory, name):
    if not TEMPLATE_NAME.fullmatch(name):
        raise ValueError("Use the exact artifact-template-NAME skill ID.")
    root = directory.resolve(strict=True)
    skill = root / name
    assets = skill / "assets"
    if assets.resolve(strict=True) != assets or not assets.is_dir():
        raise ValueError(f"{name} must use a real assets directory under the selected skill library.")
    reference = Path(reference_from_template(root, name))
    pipeline = assets / "imagegen-pipeline.json"
    if pipeline.resolve() != pipeline:
        raise ValueError(f"The pipeline file for {name} must be inside its assets directory.")
    return pipeline, reference


def describe(directory, name):
    pipeline, reference = template_files(directory, name)
    result = {"template": name, "reference": str(reference), "pipeline_file": None}
    if pipeline.is_file():
        result.update(pipeline_file=str(pipeline), pipeline=load_tool(pipeline), sha256=file_hash(pipeline))
    return result


def save(call):
    directory = directory_for(call)
    name = call["template"]
    path, _ = template_files(directory, name)
    document = load_tool(path, call["pipeline"])
    list(read_steps(document))
    variables = string_map(document.get("vars", {}), "vars", allow_null=True)
    if variables.keys() & {"tool_dir", "workdir", "template_reference"}:
        raise ValueError("tool_dir, workdir and template_reference are reserved.")
    string_map(document.get("templates", {}), "templates", allow_null=True)
    lock_root = Path(os.environ["IMAGEGEN_MCP_TMP"]) / "template-locks"
    lock = lock_root / f"{plan_hash(str(path))}.lock"
    with exclusive_run(lock):
        if path.is_file():
            if load_tool(path) == document:
                status = "already_saved"
            else:
                if call.get("expected_sha256") != file_hash(path):
                        raise ValueError("A different pipeline is saved. Read the stored file's SHA-256 before replacing it.")
                atomic_json(path, document)
                status = "updated"
        else:
            if call.get("expected_sha256"):
                raise ValueError("The pipeline to update no longer exists.")
            atomic_json(path, document, replace=False)
            status = "saved"
        return {**describe(directory, name), "status": status}

"""Persist successful steps and publish their files without overwriting user data."""

from contextlib import contextmanager
from copy import copy
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from image_profiles import read_object


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def plan_hash(plan):
    encoded = json.dumps(plan, default=str, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return sha256(encoded).hexdigest()


@contextmanager
def exclusive_run(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"Cannot acquire the run lock {path}. Check for an active invocation.") from exc
        yield


def atomic_json(path, data, *, replace=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        if replace:
            for delay in (0.02, 0.05, 0.1, 0.2, None):
                try:
                    os.replace(temp, path)
                    break
                except PermissionError as exc:
                    if delay is None or getattr(exc, "winerror", None) not in {5, 32, 33}:
                        raise
                    time.sleep(delay)
        else:
            move_new_file(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def move_new_file(source, target):
    if os.name == "nt":
        source.rename(target)
    else:
        os.link(source, target)


def publish_file(source, target, expected):
    if target.is_file() and file_hash(target) == expected:
        return
    if target.exists() or target.is_symlink():
        raise ValueError(f"Output already exists or was changed: {target}.")
    if not source.is_file() or file_hash(source) != expected:
        raise ValueError(f"Staged output is missing or changed: {source}.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        shutil.copyfile(source, temp)
        move_new_file(temp, target)
    finally:
        temp.unlink(missing_ok=True)


class RunState:
    def __init__(self, path, resume):
        self.path = path
        self.lock = path.with_name(path.name + ".lock")
        self.scratch = path.with_name(path.name + ".files")
        self.resume = resume
        if resume:
            self.data = read_object(path)
            if (self.data.get("version") != 1 or not isinstance(self.data.get("plan"), str)
                    or not isinstance(self.data.get("steps"), dict)):
                raise ValueError(f"Invalid run state: {path}.")
        else:
            if path.exists():
                raise ValueError(f"Run state already exists: {path}. Use --resume or choose a new path.")
            self.data = {"version": 1, "plan": None, "steps": {}}
        self.records = self.data["steps"]

    def match_plan(self, signature):
        if self.resume and self.data["plan"] != signature:
            raise ValueError("The workflow, resolved connection or input files changed. Use a new state and output paths.")
        self.data["plan"] = signature

    def write(self):
        atomic_json(self.path, self.data)

    def artifact_paths(self, name):
        record = self.records.get(name)
        if not record:
            return set()
        try:
            return {Path(entry["target"]) for entry in record["files"]}
        except (TypeError, KeyError) as exc:
            raise ValueError(f"Invalid checkpoint for step {name}.") from exc

    def stage(self, args, execute):
        self.scratch.mkdir(exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="step-", dir=self.scratch))
        staged = copy(args)
        for field in ("out", "response", "previews"):
            path = getattr(args, field)
            if path:
                setattr(staged, field, directory / field / path.name)
        try:
            paths = execute(staged, announce=False)
            images = [args.out.parent / path.name for path in paths] if args.out else []
            pairs = list(zip(paths, images))
            if args.response:
                pairs.append((staged.response, args.response))
            if args.previews and staged.previews.is_dir():
                pairs.extend((path, args.previews / path.name) for path in sorted(staged.previews.iterdir()))
            return {
                "phase": "prepared",
                "directory": str(directory),
                "images": [str(path) for path in images],
                "response": str(args.response) if args.response else None,
                "files": [{"source": str(source), "target": str(target), "sha256": file_hash(source)}
                          for source, target in pairs],
            }
        except BaseException:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    def finish(self, name, record, *, readonly=False):
        directory = Path(record["directory"]).resolve()
        if directory.parent != self.scratch.resolve() or not directory.name.startswith("step-"):
            raise ValueError(f"Invalid staging directory for step {name}.")
        if record["phase"] not in {"prepared", "done"}:
            raise ValueError(f"Invalid checkpoint status for step {name}.")
        for entry in record["files"]:
            source, target = Path(entry["source"]).resolve(), Path(entry["target"]).resolve()
            if not source.is_relative_to(directory):
                raise ValueError(f"Invalid staged artifact for step {name}.")
            expected = entry["sha256"]
            if record["phase"] == "prepared" and not readonly:
                publish_file(source, target, expected)
            elif not (target.is_file() and file_hash(target) == expected):
                if (record["phase"] == "done" or target.exists() or not source.is_file()
                        or file_hash(source) != expected):
                    raise ValueError(f"Checkpoint artifact is missing or changed: {target}.")
        if not readonly:
            if record["phase"] != "done":
                record["phase"] = "done"
                self.write()
            if directory.is_dir():
                shutil.rmtree(directory)
        response = Path(record["response"]) if record["response"] else None
        images = [Path(value) for value in record["images"]]
        return images or [response], response

    def commit(self, name, record):
        paths = [Path(entry["target"]) for entry in record["files"]]
        try:
            if len(paths) != len(set(paths)) or any(
                    set(paths) & self.artifact_paths(other) for other in self.records):
                raise ValueError(f"Output paths from step {name} overlap other artifacts.")
            if any(path.exists() or path.is_symlink() for path in paths):
                raise ValueError(f"An output path from step {name} already exists.")
        except ValueError:
            shutil.rmtree(record["directory"], ignore_errors=True)
            raise
        self.records[name] = record
        self.write()
        result = self.finish(name, record)
        for path in paths:
            print(path, flush=True)
        return result

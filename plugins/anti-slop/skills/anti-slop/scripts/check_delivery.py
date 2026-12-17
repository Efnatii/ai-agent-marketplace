#!/usr/bin/env python3
"""Compare delivered files to SHA-256 digests from an approved inventory."""

import argparse
import hashlib
import json
import ntpath
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
from zipfile import BadZipFile, ZipFile


def checked_name(name):
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or path.as_posix() != name
            or any(ord(c) < 32 or c in '\\:*?"<>|' for c in name)
            or any(part in {"..", "."} or part.endswith((".", " "))
                   or (ntpath.isreserved(part) if hasattr(ntpath,"isreserved") else PureWindowsPath(part).is_reserved()) for part in path.parts)):
        raise ValueError(f"Invalid relative path: {name!r}")
    return name


def unique_names(pairs, directories=()):
    entries = {}
    seen = set()
    for name, value in pairs:
        checked_name(name)
        key = ntpath.normcase(name)
        if key in seen:
            raise ValueError(f"Duplicate relative path: {name!r}")
        seen.add(key)
        entries[name] = value
    paths = [PurePosixPath(checked_name(name)) for name in directories]
    folders = {ntpath.normcase(p.as_posix()) for p in paths}
    if len(folders)!=len(paths):
        raise ValueError("Duplicate directory in archive")
    for relative in [*map(PurePosixPath, entries), *paths]:
        folders.update(ntpath.normcase(parent.as_posix()) for parent in relative.parents if parent.parts)
    if seen & folders:
        raise ValueError(f"File and directory use the same path: {sorted(seen & folders)[0]!r}")
    return entries


def read_manifest(path):
    approved = json.loads(path.read_bytes(), object_pairs_hook=unique_names)
    if not isinstance(approved, dict) or not approved:
        raise ValueError("Supply a nonempty object mapping relative paths to approved SHA-256 digests")
    if any(not isinstance(value, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", value)
           for value in approved.values()):
        raise ValueError("Each approved digest must be a SHA-256 value")
    return {name: digest.lower() for name, digest in approved.items()}


def sha256(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def walk_error(error):
    raise error


def folder_items(root):
    for folder, dirs, files in os.walk(root, onerror=walk_error, followlinks=False):
        for dirname in dirs:
            child = Path(folder, dirname)
            if child.is_symlink() or getattr(child,"is_junction",lambda:False)() or not child.resolve().is_relative_to(root):
                raise ValueError(f"Linked directory in delivered folder: {child}")
        for name in files:
            path = Path(folder, name)
            relative = path.relative_to(root).as_posix()
            if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
                raise ValueError(f"Expected a regular file in the delivered folder: {relative}")
            yield relative, path


def zip_index(archive):
    files = []
    directories = []
    for entry in archive.infolist():
        if stat.S_ISLNK(entry.external_attr >> 16):
            raise ValueError(f"Link entry in delivered ZIP: {entry.filename!r}")
        if entry.is_dir():
            directories.append(entry.filename[:-1])
        else:
            files.append((entry.filename, entry))
    return unique_names(files, directories)


def compare(approved, items, open_file, exact):
    available = approved.keys() & items.keys()
    mismatches = []
    for name in sorted(available):
        with open_file(items[name]) as stream:
            found = sha256(stream)
        if found != approved[name]:
            mismatches.append({"path": name, "expected": approved[name], "observed": found})
    missing = sorted(approved.keys() - items.keys())
    extra = sorted(items.keys() - approved.keys()) if exact else []
    return {
        "ok": not (missing or extra or mismatches),
        "approved_files": len(approved),
        "matched_files": len(available) - len(mismatches),
        "missing": missing,
        "extra": extra,
        "changed": mismatches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("delivery", type=Path)
    parser.add_argument("--exact", action="store_true", help="reject additional files")
    args = parser.parse_args()
    try:
        approved = read_manifest(args.manifest)
        if args.delivery.is_dir():
            items = unique_names(folder_items(args.delivery.resolve()))
            result = compare(approved, items, lambda path: path.open("rb"), args.exact)
        else:
            with ZipFile(args.delivery) as archive:
                result = compare(approved, zip_index(archive), archive.open, args.exact)
    except (OSError, ValueError, RuntimeError, BadZipFile) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

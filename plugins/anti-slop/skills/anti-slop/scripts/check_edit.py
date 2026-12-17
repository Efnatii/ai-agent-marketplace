#!/usr/bin/env python3
"""Verify that a candidate makes exactly the authorized text edits."""

import argparse
import codecs
import hashlib
import json
import re
from pathlib import Path


BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"),
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
    (codecs.BOM_UTF8, "utf-8"),
)
ENCODINGS = tuple(encoding for _, encoding in BOMS) + ("cp1251", "cp866")


def expected_bytes(original, plan, encoding=None):
    edits = plan.get("replacements") if isinstance(plan, dict) else None
    if not isinstance(edits, list) or not edits:
        raise ValueError("A nonempty replacements list is required")
    bom, detected = next(((bom, name) for bom, name in BOMS if original.startswith(bom)), (b"", None))
    if encoding and detected and encoding != detected:
        raise ValueError(f"Declared encoding {encoding} disagrees with the original BOM ({detected})")
    encoding = encoding or detected or "utf-8"
    text = original[len(bom):].decode(encoding)
    spans = []
    for index, edit in enumerate(edits, 1):
        if not isinstance(edit, dict) or not {"old", "new"} <= set(edit) <= {"old", "new", "occurrence", "line"}:
            raise ValueError(f"Replacement {index} must have old and new fields")
        before, after = edit["old"], edit["new"]
        if not isinstance(before, str) or not before or not isinstance(after, str) or before == after:
            raise ValueError(f"Replacement {index} requires a nonempty anchor and a distinct replacement")
        lo, hi = 0, len(text)
        for name in ("line", "occurrence"):
            if name in edit and (type(edit[name]) is not int or edit[name] < 1):
                raise ValueError(f"Replacement {index} requires a positive {name}")
        if "line" in edit:
            n = 1
            for newline in re.finditer(r"\r\n|[\r\n]", text):
                if n == edit["line"]:
                    hi = newline.start()
                    break
                lo = newline.end()
                n += 1
            if n != edit["line"]:
                raise ValueError(f"Replacement {index} names a nonexistent line")
        # All positions refer to the original. Count non-overlapping occurrences
        # inside the specified line, or the entire original if no line is given.
        offset = lo
        for _ in range(edit.get("occurrence", 1)):
            start = text.find(before, offset, hi)
            if start < 0:
                raise ValueError(f"Replacement {index} has no match in the requested range")
            offset = start + len(before)
        offset = start
        if "occurrence" not in edit and text.find(before, offset + 1, hi) >= 0:
            raise ValueError(f"Replacement {index} is ambiguous in the original")
        spans.append((offset, offset + len(before), after))
    result = []
    end = 0
    for start, stop, replacement in sorted(spans):
        if start < end:
            raise ValueError("Authorized replacement ranges overlap")
        result.extend((text[end:start], replacement))
        end = stop
    result.append(text[end:])
    return bom + "".join(result).encode(encoding)


def unique_fields(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:raise ValueError("Duplicate plan field: "+key)
        obj[key]=value
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--encoding", choices=ENCODINGS, help="known original encoding when there is no BOM")
    args = parser.parse_args()
    try:
        original = args.original.read_bytes()
        observed = args.candidate.read_bytes()
        plan = json.loads(args.plan.read_bytes(),object_pairs_hook=unique_fields)
        if not isinstance(plan,dict) or set(plan)!={"replacements"}:
            raise ValueError("Plan requires exactly the replacements field")
        expected = expected_bytes(original, plan, args.encoding)
    except (OSError, ValueError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 2
    ok = expected == observed
    first = next((i for i, (a, b) in enumerate(zip(expected, observed)) if a != b), min(len(expected), len(observed)))
    print(json.dumps({
        "ok": ok, "replacements": len(plan["replacements"]), "first_different_byte": None if ok else first,
        "original_sha256": hashlib.sha256(original).hexdigest(),
        "candidate_sha256": hashlib.sha256(observed).hexdigest(),
    }))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

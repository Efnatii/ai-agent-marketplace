#!/usr/bin/env python3
"""Verify an explicitly authorized set of UTF-8 text edits, byte for byte."""

import argparse
import hashlib
import json
from pathlib import Path


def expected_bytes(original, plan):
    edits = plan.get("replacements") if isinstance(plan, dict) else None
    if not isinstance(edits, list) or not edits:
        raise ValueError("A nonempty replacements list is required")
    spans = []
    for index, edit in enumerate(edits, 1):
        if not isinstance(edit, dict) or set(edit) != {"old", "new"}:
            raise ValueError(f"Replacement {index} must have old and new fields")
        before, after = edit["old"], edit["new"]
        if not isinstance(before, str) or not before or not isinstance(after, str) or before == after:
            raise ValueError(f"Replacement {index} requires a nonempty anchor and a distinct replacement")
        needle = before.encode("utf-8")
        offset = original.find(needle)
        if offset < 0:
            raise ValueError(f"Replacement {index} has no match in the original")
        if original.find(needle, offset + 1) >= 0:
            raise ValueError(f"Replacement {index} is ambiguous in the original")
        spans.append((offset, offset + len(needle), after.encode("utf-8")))
    result = []
    end = 0
    for start, stop, replacement in sorted(spans):
        if start < end:
            raise ValueError("Authorized replacement ranges overlap")
        result.extend((original[end:start], replacement))
        end = stop
    result.append(original[end:])
    return b"".join(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        original = args.original.read_bytes()
        observed = args.candidate.read_bytes()
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        expected = expected_bytes(original, plan)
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

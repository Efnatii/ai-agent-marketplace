"""Recompute session, overlap and transfer assertions for each installed version."""

import ast
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "kit/tests"
RECEIPT = ROOT / "evidence/runtime-112-installed.json"
DIGEST = "5ffd0f2c637ecd92dddf0d3156fe472961589b8c00ee033530cb0b7103fbebd6"
LANGUAGES = {"python", "powershell", "node", "bun"}
CURRENT = ROOT / "evidence/runtime-113-installed.json"
CURRENT_DIGEST = "ad49547aa97cb25030448f1541c1b6f947f414991ca951d1b71257938be08697"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def groups(rows, key):
    result = {x[key]: x for x in rows}
    assert len(result) == len(rows)
    return result


def verify_threads(record):
    assert record["threads"] == len(record["other"]) == 39
    assert len({record["thread"], *(row["thread"] for row in record["other"])}) == 40
    assert record["current"] == record["initial"] > 0
    assert record["marker"] == 531 and record["edit"] == [record["initial"], 532]
    assert record["inference"] is False


def verify_lifetime(record):
    assert record["controlledExit"] == 0
    warm, guard, before, after, *rest = record["events"]
    assert [r["phase"] for r in (warm, guard, before, after)] == ["warm", "guard", "before", "after"]
    assert guard["independent"] and before["t"] < 300 < after["t"] - warm["t"]
    assert set(before["alive"]) == set(warm["pids"]) == LANGUAGES | {"script"}
    assert not after["alive"] and after["detached"] == after["active"] == "running"
    *reopened, final = rest
    assert set(groups(reopened, "runtime")) == set(warm["pids"])
    for row in reopened:
        assert row["phase"] == "reopened" and row["reason"] == "idle"
        assert row["pid"] != warm["pids"][row["runtime"]]
    assert final["phase"] == "final" and final["t"] > 300
    assert final["ownedTreeStopped"] == "cancelled"
    assert final["runningSurvived"] and final["samePid"] and final["exchangeAfterIdle"]


def verify_parallel(record):
    checks = groups(record["cases"], "name")
    expected = {f"{lang} {mode}" for lang in LANGUAGES for mode in ("named", "pool", "serial", "reset only left")}
    expected |= {f"{lang} files {mode}" for lang in LANGUAGES - {"powershell"} for mode in ("first", "reuse")}
    assert record["ok"] and expected == set(checks)
    for name, pair in checks.items():
        if name.endswith("reset only left"):
            continue
        a, b = pair["rows"]
        assert {a["tag"], b["tag"]} == {"A", "B"}
        assert all(v["end"] > v["start"] for v in (a, b))
        measured = min(a["end"], b["end"]) - max(a["start"], b["start"])
        assert pair["overlap"] == measured
        if name.endswith(" serial"):
            assert measured <= 0 and a["slot"] == b["slot"]
        else:
            assert measured > 0 and a["slot"] != b["slot"]


def verify_recovery(record):
    checks = groups(record["checks"], "check")
    assert len(checks) == 17
    for kernel in LANGUAGES - {"node"} | {"node.exe", "node_repl.exe"}:
        row = checks[f"{kernel} restart"]
        assert row["old"] != row["new"] and row["reason"] == "connection"
    assert checks["Node timeout recovery"]["report"]
    for lang in LANGUAGES:
        for mode in ("isolated", "detached"):
            assert checks[f"{lang} {mode}"]["status"] == "completed"
    assert checks["closed leader"]["gone"] > 0
    assert checks["unknown cancellation"]["denied"] and checks["owned cancellation"]["stopped"]


def verify_values(exchange, pairs):
    assert exchange["ok"] and pairs["ok"] and not pairs["failures"] and pairs["model"] is None
    typed = groups(exchange["cases"], "name")
    assert len(typed) == 17
    for lang in LANGUAGES:
        assert set(typed[f"roundtrip {lang}"]["types"]) == {
            "bool", "null", "UTF-8", "large integer", "number", "bytes", "array", "object"
        }
    assert typed["65536 binary bytes"]["replyBytes"] < 65536
    cases = groups(pairs["cases"], "name")
    assert len(cases) == 34 and all(x["passed"] and not x.get("issues") for x in cases.values())
    for key in ("zero", "zero_bytes", "empty_list", "empty_map", "one_null", "empty_string", "null", "false", "nested", "wide"):
        written = cases[f"publish {key}"]["results"]
        read_back = ast.literal_eval(cases[f"read {key}"]["results"])
        assert all(len(row) == 4 and all(v is True for v in row) for row in [written, read_back])
    matrix = ast.literal_eval(cases["all directions equality"]["results"])
    assert len(matrix) == 4 and all(len(row) == 4 and all(v is True for v in row) for row in matrix)
    for round_no in range(6):
        race = cases[f"one writer {round_no}"]
        assert set(race["order"]) == LANGUAGES
        assert len(race["winners"]) == len(race["languages"]) == 1
        assert race["languages"][0] in LANGUAGES and race["errors"] == 3
        assert cases[f"winning version {round_no}"]["passed"]


def verify_capture(r, version, number):
    installation = json.loads((ROOT / f"installation-{version}.json").read_bytes())
    assert r["version"] == installation["version"] == version
    previous = ROOT / ("kit/inventory.json" if number == 113 else f"kit/evidence/inventory-{number}.json")
    assert r["inventory"] == installation["inventory"] == digest(previous)
    assert r["engine"] == installation["engineLoaded"]
    assert r["inference"] is False
    assert r["entry"] == json.loads(previous.read_bytes())["plugins/native-code-mode/agent.mjs"]
    results = r["results"]
    assert set(results) == set(r["sources"]) == {"allpairs", "thread40", "parallel", "exchange", "idle", "resilience"}
    assert all(results[k]["ok"] for k in ("exchange", "parallel", "allpairs"))
    assert results["thread40"]["cli"] == installation["cli"]
    for name, info in r["sources"].items():
        base = ROOT if name == "allpairs" else TESTS
        assert info["driver"] == digest(base / info["file"])
    for key in ("idle", "resilience"):
        assert results[key]["server"]["version"].endswith("+" + r["engine"])
        assert results[key]["entry"] == r["entry"]
    assert results["exchange"]["server"] == results["allpairs"]["entry"] == r["entry"]
    assert results["allpairs"]["inventory"] == results["thread40"]["archive"] == r["inventory"]
    for group, field in [("allpairs", "driver"), ("parallel", "test"), ("exchange", "test"), ("thread40", "script")]:
        assert results[group][field] == r["sources"][group]["driver"]
    verify_threads(results["thread40"])
    verify_lifetime(results["idle"])
    verify_parallel(results["parallel"])
    verify_recovery(results["resilience"])
    verify_values(results["exchange"], results["allpairs"])


def verify():
    if not __debug__:
        raise SystemExit("Здесь нужны включённые проверки assert.")
    for path, expected, version, number in ((CURRENT, CURRENT_DIGEST, "1.0.13", 113), (RECEIPT, DIGEST, "1.0.12", 112)):
        assert digest(path) == expected
        verify_capture(json.loads(path.read_bytes()), version, number)
        print(version, "Сверены 40 чатов, 300 секунд простоя, 22 проверки параллельности, 17 отказов, 17 проверок обмена и 34 проверки данных.")


if __name__ == "__main__":
    verify()

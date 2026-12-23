"""Check each recorded App Server turn, including errors. Does not call an API or start Codex."""

import hashlib
import json
import math
import random
import statistics
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
EXPECTED = {
    "kns": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "e7": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
}
CONTROL = "598e0cbacafdcb8ce1a058e8ea89faf61cd7d7afdb18c449070f1c115e44d32b"
CANDIDATE = "aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def median(a):
    return round(statistics.median(a), 4)


def percentile(a, p):
    return sorted(a)[math.ceil(len(a) * p) - 1]


def check_data(case, row):
    data = row["check"]
    assert row["requests"] >= 2 and all(c["status"] == "completed" for c in row["calls"])
    if case == "kns":
        assert data["item"] == "template.api7-object-access"
        assert data["pages"] == 6 and data["detailBytes"] == 11144
        assert sorted(c["name"] for c in row["calls"]) == [
            "js",
            "kompas3d_read_catalog",
            "kompas3d_search_catalog",
            "kompas3d_search_sdk",
        ]
        events = {s["name"]: s for s in data["events"]}
        assert len(data["events"]) == len(events) == 4
        assert events["rg"]["bytes"] == 43 and events["detail"]["bytes"] == data["detailBytes"]
        assert events["detail"]["start"] >= max(events[x]["end"] for x in ("rg", "catalog", "sdk"))
        independent = [events[k] for k in ("catalog", "sdk")]
        overlap = min(s["end"] for s in independent) - max(s["start"] for s in independent)
        assert overlap == data["overlap"]
    else:
        assert len(row["calls"]) >= 11 and all(c["name"] == "js" for c in row["calls"])
        assert data["amount"] == 56761 and data["last"] == data["rows"] == 100
        assert data["unique"] and data["position"] == "SQ-S" and data["aux"] == "ON"
        assert data["match"] == "96977877207b360fbef420e0f2d0be5a32baeb28e9bb93bd782bafab0d338a98"
        assert [v[0] for v in data["timing"]] == list(range(11))


def expected_fields(case):
    if case == "kns":
        return dict(
            top="TopPart", children="Parts", item="Part", source="template.api7-object-access"
        )
    return dict(
        page=10, key="DOOR_SERVICE", position="SQ-S", quantity=None, aux="ON", blocked="QF3 CLOSE"
    )


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def check_turn(case, row):
    assert row["inputVerified"]
    check_data(case, row)
    answer = row["endpoint"]
    assert row["ms"] >= row["beforeFinalMs"] > 0 and answer["service"] == "standard"
    assert answer["route"] == EXPECTED[case]
    assert answer["totalMs"] > 0 and row["ms"] + 1 >= row["beforeFinalMs"] + answer["totalMs"]
    tokens = answer["usage"]
    assert tokens.get("cost", 0) == 0
    if "total_tokens" in tokens:
        assert tokens["total_tokens"] == tokens["prompt_tokens"] + tokens["completion_tokens"]
    actual = (
        answer.get("provider") == "Nvidia"
        and answer.get("model") == EXPECTED[case]
        and tokens.get("cost") == 0
    )
    assert row["modelOk"] == actual
    expected = expected_fields(case)
    canonical = row["normalizedFields"]
    wrong = sorted(k for k, v in expected.items() if canonical.get(k) != digest(v))
    assert row["wrongFields"] == wrong
    assert row["correct"] == (not wrong and not row["extraFields"])
    assert row["accepted"] == (
        row["correct"] and actual and answer.get("http") == 200 and not row["modelToolCalls"]
    )
    if row["accepted"]:
        assert actual and answer["http"] == 200 and row["correct"]
    assert row["ok"] == (row["accepted"] and row["returned"])


def arm(rows):
    hits = [t["endpoint"] for t in rows]
    usages = [x["usage"] for x in hits]
    return {
        "turns": len(rows),
        "valid": sum(t["ok"] for t in rows),
        "answersWithUsage": sum("total_tokens" in u for u in usages),
        "tokens": sum(u.get("total_tokens", 0) for u in usages),
        "tokensIn": sum(u.get("prompt_tokens", 0) for u in usages),
        "tokensOut": sum(u.get("completion_tokens", 0) for u in usages),
        "answersOnModel": sum(s["modelOk"] for s in rows),
        "cost": sum(u.get("cost", 0) for u in usages),
        "toEndpointMedian": median([r["beforeFinalMs"] for r in rows]),
        "endpointMedian": median([h["totalMs"] for h in hits]),
        "endpointP90": percentile([h["totalMs"] for h in hits], 0.90),
        "realMcpCalls": sum(len(r["calls"]) for r in rows),
    }


def comparison(case, groups):
    ordered = [sorted([x for x in groups if x["i"] == i], key=lambda x: x["block"]) for i in (0, 1)]
    a, b = [[r for v in group for r in v["turns"]] for group in ordered]
    assert len(a) == len(b) == 20
    x, y = [[t["ms"] for t in data] for data in (a, b)]
    d = [1 - j / i for i, j in zip(x, y, strict=True)]
    # A fresh connection and its second turn stay together in every resample.
    rng = random.Random(4373)
    sims = sorted(
        statistics.median(
            [d[block * 2 + t] for block in rng.choices(range(10), k=10) for t in (0, 1)]
        )
        for _ in range(50000)
    )
    lo, hi = [percentile(sims, q) for q in (0.025, 0.975)]
    p, q = [percentile(t, 0.9) for t in (x, y)]
    valid = sum(u["ok"] and v["ok"] for u, v in zip(a, b, strict=True))
    all_correct = valid == 20
    overlap = sum(v["check"]["overlap"] > 0 for v in a + b) if case == "kns" else None
    gain = statistics.median(d)
    passed = all_correct and gain >= 0.15 and lo > 0 and q <= 1.1 * p and overlap in (40, None)
    return dict(
        layer="OpenRouter Free",
        case=case,
        model=EXPECTED[case],
        test="КНС V643" if case == "kns" else "Э7/AUX",
        control="1.0.9",
        target="1.0.10",
        medianBefore=median(x),
        medianAfter=median(y),
        p90Before=p,
        p90After=q,
        gain=round(100 * gain, 5),
        interval=[round(100 * lo, 5), round(100 * hi, 5)],
        delta=round(100 * (q / p - 1), 5),
        wins=sum(n > 0 for n in d),
        pairs=20,
        validPairs=valid,
        source="evidence/live-pairs-110.json",
        gainOfMedians=round(100 * (1 - median(y) / median(x)), 5),
        cold=round(100 * statistics.median(d[::2]), 5),
        warm=round(100 * statistics.median(d[1::2]), 5),
        coldTimes=[median(x[::2]), median(y[::2])],
        warmTimes=[median(x[1::2]), median(y[1::2])],
        setup=[median([r["setupMs"] for r in group]) for group in ordered],
        arms=[arm(a), arm(b)],
        passed=passed,
        allCorrect=all_correct,
        overlaps=overlap,
        times="end of turn, errors included",
    )


def calculate(protocol):
    assert __debug__
    assert set(protocol["series"]) == set(EXPECTED)
    assert len(protocol["pilots"]) == 3
    discarded = protocol["pilots"][0]
    assert discarded["discarded"] and not discarded["observations"][0]["ok"]
    early = discarded["observations"][0]["turns"]
    assert [_["ok"] for _ in early] == [True, False] and early[1]["wrongFields"] == ["item"]
    for turn in early:
        check_turn("kns", turn)
    assert all(x["ok"] for p in protocol["pilots"][1:] for x in p["observations"])
    hashes = set()
    stats = []
    faults = []
    clients = set()
    for case, model in EXPECTED.items():
        original = protocol["series"][case]
        fixed = original["pinned"]
        assert fixed["freeOnly"] and fixed["endpoint"] == model and fixed["case"] == case
        assert fixed["launcher"] == "openrouter/" + model
        assert fixed["tier"] == fixed["speed"] == "standard" and fixed["effort"] == "medium"
        assert fixed["approval"] == "never" and fixed["sandbox"] == "readOnly"
        assert fixed["inventories"] == [CONTROL, CANDIDATE]
        clients.add(fixed["cli"])
        (pilot,) = [
            p for p in protocol["pilots"] if p["pinned"]["case"] == case and not p["discarded"]
        ]
        assert all(pilot["pinned"][k] == v for k, v in fixed.items() if k != "tag")
        all_turns = []
        for sample in [pilot, original]:
            series = sample["observations"]
            indices = [-1] if sample is pilot else list(range(10))
            assert len(series) == 2 * len(indices)
            assert [q["block"] for q in series] == [b for b in indices for _ in range(2)]
            for block in indices:
                part = [o for o in series if o["block"] == block]
                assert [o["place"] for o in part] == [0, 1]
                assert [o["i"] for o in part] == (
                    [0, 1] if (block + int(case == "e7")) % 2 == 0 else [1, 0]
                )
                for o in part:
                    assert o["version"] == ["1.0.9", "1.0.10"][o["i"]]
                    assert (
                        o["engine"] == ["native-f30c4e5640ba2eea", "native-ae2d98ebd8f01acb"][o["i"]]
                    )
                    assert o["setupMs"] > 0 and [row["heat"] for row in o["turns"]] == [
                        "cold",
                        "warm",
                    ]
                    assert o["ok"] == all(row["ok"] for row in o["turns"])
                    for row in o["turns"]:
                        check_turn(case, row)
                        if not row["ok"]:
                            faults.append(
                                dict(
                                    case=case,
                                    block=block,
                                    version=o["version"],
                                    heat=row["heat"],
                                    http=row["endpoint"].get("http"),
                                    finish=row["endpoint"].get("finish"),
                                    reason=row["endpoint"].get("failure"),
                                    correct=row["correct"],
                                    fields=row["wrongFields"] if row.get("normalizedFields") else [],
                                )
                            )
                        assert row["raw"] not in hashes
                        hashes.add(row["raw"])
                        all_turns.append(row)
        assert len({r["question"] for r in all_turns}) == 1
        assert len({r["endpoint"]["fingerprint"] for r in all_turns}) == 1
        for i in (0, 1):
            assert len({r["config"] for r in original["observations"] if r["i"] == i}) == 1
        stats.append(comparison(case, original["observations"]))
    assert len(clients) == 1 and len(hashes) == 88
    return dict(
        stats=stats,
        turns=80,
        fresh=40,
        reused=40,
        faults=faults,
        valid=sum(t["valid"] for v in stats for t in v["arms"]),
        tokens=sum(t["tokens"] for v in stats for t in v["arms"]),
        realMcpCalls=sum(t["realMcpCalls"] for v in stats for t in v["arms"]),
    )


def check_local_reader(protocol, local):
    test = load(local)
    assert test["source"] == sha(FOLDER / "check_derived_fields.js")
    assert test["inventory"] == CANDIDATE and test["version"] == "1.0.10"
    assert not test["inference"] and not test["changedMeasuredResults"]
    assert test["inputs"] == protocol["series"]["e7"]["pinned"]["inputs"]
    rows = [r for obs in protocol["series"]["e7"]["observations"] for r in obs["turns"]]
    assert len(rows) == 40 and test["modelResponses"] == [r["answer"] for r in rows]
    assert test["realCalls"] >= 11
    observed = test["check"]
    assert observed["actual"] == expected_fields("e7")
    assert observed["alternate"] == dict(
        expected_fields("e7"), aux="OFF", blocked="QF7 OPEN", quantity=0
    )
    assert len(observed["checksums"]) == 11 and observed["bytes"] == 56761
    assert observed["faults"] == [
        "missing",
        "truncated",
        "duplicate",
        "row-index",
        "quantity",
        "unknown-wording",
        "ambiguous",
    ]
    assert [bool(x) for x in observed["verdicts"]] == [not row["correct"] for row in rows]
    assert test["mismatches"] == sum(not row["correct"] for row in rows)


def verify(source=None):
    if not __debug__:
        raise RuntimeError("Run without -O")
    path = source or FOLDER.parent / "evidence/live-pairs-110.json"
    reference = load(path.with_name("summary-live-pairs-110.json"))
    assert reference["source"] == sha(path) and reference["script"] == sha(Path(__file__))
    protocol = load(path)
    local = path.with_name("derived-e7-110.json")
    assert reference["reader"] == sha(local)
    check_local_reader(protocol, local)
    result = calculate(protocol)
    assert all(result[k] == reference[k] for k in result)
    return result


if __name__ == "__main__":
    data = verify()
    print(
        "Проверены парные ходы",
        data["turns"],
        "из них верны",
        data["valid"],
        "вызовов MCP",
        data["realMcpCalls"],
    )
    for item in data["stats"]:
        print(
            item["test"],
            item["validPairs"],
            item["gain"],
            item["interval"],
            item["delta"],
            item["passed"],
        )

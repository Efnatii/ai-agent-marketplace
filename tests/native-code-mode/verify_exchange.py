"""Exercise all ordered language pairs on the local plugin. Requires an isolated stdio test profile."""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
if not __debug__:
    raise SystemExit("Run without -O")
root = Path(__file__).resolve().parent
kit = root / "kit"
sys.path.insert(0, str(root))
from assemble import collect

# Check the same sealed inventory as the installer before loading its test client.
sealed = collect()
prefix = "plugins/native-code-mode/"
release = json.loads(sealed[prefix + ".codex-plugin/plugin.json"])["version"]
active, = (
    record
    for name, data in sealed.items()
    if name.startswith("evidence/release-") and name.endswith(".json")
    for record in [json.loads(data)]
    if isinstance(record, dict) and record.get("version") == release
)
index = json.loads(sealed["inventory.json"])
assert {name for name in sealed if name.startswith(prefix)} == {
    name for name in index if name.startswith(prefix)
}
del sealed
sys.path.insert(0, str(kit / "tests"))
from session_client import Client, compact, content, digest, read

parser = argparse.ArgumentParser(description="Проверка сериализации Native через MCP без модели.")
parser.add_argument(
    "--profile", type=Path, required=True, help="Подготовленный профиль workspace-read-v1"
)
parser.add_argument(
    "--result", type=Path, required=True, help="Новый файл протокола вне тестового проекта"
)
parser.add_argument("--plugin", type=Path, default=root.parents[1] / "plugins/native-code-mode")
args = parser.parse_args()
profile = args.profile.resolve(strict=True)
manifest = read(profile / "native-mcp.json")["mcpServers"]["native_js"]
work = Path(manifest["cwd"]).resolve(strict=True)
plugin = args.plugin.resolve(strict=True)
out = args.result.resolve()
assert out.suffix == ".json" and not out.exists() and out.parent.is_dir()
assert not any(out.is_relative_to(p) for p in (profile, work, plugin))
assert profile == Path(manifest["env"]["NATIVE_AGENT_HOME"]).resolve(strict=True)
assert work == Path(manifest["env"]["NATIVE_WORKSPACE"]).resolve(strict=True)
assert read(profile / "native-agent-profile.json") == {"policy": "workspace-read-v1"}
assert active["inventory"] == digest(kit / "inventory.json")
expected = {
    Path(k).relative_to(prefix): v
    for k, v in index.items()
    if k.startswith(prefix)
}
assert Path("agent.mjs") in expected
for name, checksum in expected.items():
    entry = (plugin / name).resolve(strict=True)
    assert entry.is_relative_to(plugin) and digest(entry) == checksum, name
r = dict(
    version=active["version"],
    inventory=active["inventory"],
    driver=digest(Path(__file__)),
    entry=digest(plugin / "agent.mjs"),
    model=None,
    cases=[],
    failures=[],
)
langs = ["python", "powershell", "node", "bun"]


def check(name, passed, **data):
    r["cases"].append(dict(name=name, passed=passed, **data))
    if not passed:
        r["failures"].append(name)


def params(language, source, session="precision", **kw):
    o = dict(
        title="Сверить передачу " + language,
        code=source,
        output_format="raw",
        session_id=session,
        **kw,
    )
    if language != "node":
        o.update(language=language, yield_after_ms=15000)
    return o


def collect(c, params):
    seq = [c.invoke(p) for p in params]
    return [c.until(c.wait(q)) for q in seq]


def saved(d, k):
    return (
        not d.get("isError")
        and d.get("structuredContent", {}).get("transfer", {}).get("saved", {}).get("name") == k
    )


def printval(resp):
    a = compact(resp)
    return (a["stdout"] or a["text"]).strip()


def debug(res):
    return [(compact(t).get("stderr") or content(t))[:160] for t in res if t.get("isError")]


def expressions(py, ps, js):
    return [
        "native_send(" + py + ")",
        "$NativeExport = " + ps,
        "nativeSend(" + js + ")",
        "nativeSend(" + js + ")",
    ]


def refs(k):
    return ["native_values['" + k + "']", "$NativeValues['" + k + "']", "nativeValues['" + k + "']"]


cases = [
    ("zero", ["0", "0", "0"], 0),
    ("zero_bytes", ["bytes()", "[byte[]]@()", "new Uint8Array()"], b""),
    ("empty_list", ["[]", "@()", "[]"], []),
    ("empty_map", ["{}", "@{}", "{}"], {}),
    ("one_null", ["[None]", "@(,$null)", "[null]"], [None]),
    ("empty_string", ["''", "''", "''"], ""),
    ("null", ["None", "$null", "null"], None),
    ("false", ["False", "$false", "false"], False),
    (
        "nested",
        [
            "{'x':[[[]],[False,None,1.5],{},b'\\x00\\xff'],'Я':'ц🌻\\r\\n'}",
            '@{x=@(@(,@()),@($false,$null,[double]1.5),@{},[byte[]]@(0,255)); "Я"="ц🌻`r`n"}',
            "{x:[[[]],[false,null,1.5],{},new Uint8Array([0,255])],'Я':'ц🌻\\r\\n'}",
        ],
        {"x": [[[]], [False, None, 1.5], {}, bytes([0, 255])], "Я": "ц🌻\r\n"},
    ),
    (
        "wide",
        [
            "-(2**95+7)",
            "[System.Numerics.BigInteger]::Parse('-39614081257132168796771975175')",
            "-(2n**95n+7n)",
        ],
        -(2**95 + 7),
    ),
]
try:
    with Client(profile, work, plugin / "agent.mjs") as c:
        assert active["engine"] in c.server["version"]
        for label, values, expected in cases:
            ids = [label + "_" + a for a in langs]
            batch = collect(
                c, [params(a, b, save_as=k) for a, b, k in zip(langs, expressions(*values), ids)]
            )
            mask = [saved(d, k) for d, k in zip(batch, ids)]
            check("publish " + label, all(mask), results=mask, issues=debug(batch))
            if not all(mask):
                continue
            test = "def shaped(x):\n if type(x) is dict:return (dict,sorted((k,shaped(v))for k,v in x.items()))\n if type(x) is list:return (list,[shaped(v)for v in x])\n return type(x),x\n"
            compare = (
                "print([shaped(native_values[k])==shaped("
                + ascii(expected)
                + ") for k in "
                + repr(ids)
                + "])"
            )
            result = c.until(c.run("python", test + compare, load_values=ids))
            check(
                "read " + label,
                printval(result) == str([True] * 4),
                results=printval(result)[:100],
                issues=debug([result]),
            )
        # Every ordered pair of languages, and strong typing even for a string key with Cyrillic letters.
        letters = ["Ёж_" + a for a in langs]
        keys = ["nested_" + a for a in langs]
        sources = expressions(
            *[
                "@(" + ",".join(refs(k)[i] for k in keys) + ")"
                if i == 1
                else "[" + ",".join(refs(k)[i] for k in keys) + "]"
                for i in range(3)
            ]
        )
        resp = collect(
            c, [params(a, s, save_as=k, load_values=keys) for a, s, k in zip(langs, sources, letters)]
        )
        check("all directions", all(saved(d, k) for d, k in zip(resp, letters)), issues=debug(resp))
        m = c.until(
            c.run(
                "python",
                test
                + "print([[shaped(v)==shaped("
                + ascii(cases[-2][2])
                + ") for v in native_values[k]] for k in "
                + repr(letters)
                + "])",
                load_values=letters,
            )
        )
        check(
            "all directions equality",
            printval(m) == str([[True] * 4] * 4),
            results=printval(m)[:170],
            issues=debug([m]),
        )
        # Atomic replacement in four independent engines. Exactly one version advances.
        start = c.until(c.run("python", "native_send(77)", save_as="race"))
        v = start["structuredContent"]["transfer"]["saved"]["version"]
        # Vary the leading language as well as the write order. The last two rounds run
        # at natural speed. Never require a particular scheduler or use timing as proof.
        delay = [
            "import time\ntime.sleep(.34)\n",
            "Start-Sleep -Milliseconds 340\n",
            "await new Promise(resolve => setTimeout(resolve, 340));\n",
            "await Bun.sleep(340);\n",
        ]
        for roundNo in range(6):
            snapshot = v
            serial = roundNo * 10
            calls = [
                params(
                    lang,
                    (delay[i] if roundNo < 4 and i != roundNo else "")
                    + expressions(*[str(serial + i)] * 3)[i],
                    save_as="race",
                    if_version=v,
                )
                for i, lang in enumerate(langs)
            ]
            order = [(roundNo + i) % len(langs) for i in range(len(langs))]
            replies = collect(c, [calls[i] for i in order])
            result = [replies[order.index(i)] for i in range(len(langs))]
            good = [i for i, t in enumerate(result) if saved(t, "race")]
            failed = [t for t in result if t.get("isError")]
            check(
                "one writer " + str(roundNo),
                len(good) == 1
                and len(failed) == 3
                and all("изменил" in content(t).lower() for t in failed),
                winners=good,
                languages=[langs[i] for i in good],
                order=[langs[i] for i in order],
                errors=len(failed),
                reasons=debug(failed)[:1],
            )
            if not good:
                break
            v = result[good[0]]["structuredContent"]["transfer"]["saved"]["version"]
            loaded = c.until(c.run("python", "print(native_values['race'])", load_values=["race"]))
            check(
                "winning version " + str(roundNo),
                snapshot < v
                and printval(loaded) == str(serial + good[0])
                and loaded["structuredContent"]["transfer"]["loaded"][0]["version"] == v,
            )
        r["totalMessages"] = c.id
        r["winners"] = sorted(
            {language for case in r["cases"] for language in case.get("languages", [])}
        )
finally:
    r["ok"] = not r["failures"] and len(r["cases"]) == 34
    with out.open("xb") as dest:
        dest.write((json.dumps(r, ensure_ascii=False, indent=2) + "\n").encode())
    print(len(r["cases"]), r["failures"], flush=True)
assert r["ok"]

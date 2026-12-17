"""Offline acceptance from the same CLI and the same stdio endpoint used by Codex."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/anti-slop/scripts"
VERSION = json.loads((ROOT / ".codex-plugin/plugin.json").read_bytes())["version"]


def run(script, *args, expected=0, text=None):
    with tempfile.TemporaryDirectory(prefix="anti-slop-") as folder:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-u", str(SCRIPTS / (script + ".py")), *args],
            input=text.encode("utf-8") if text else b"", capture_output=True, cwd=folder,
            env={**os.environ, "PYTHONIOENCODING": "cp1251"}, timeout=60,
        )
    if result.returncode != expected:
        raise AssertionError((script, result.returncode, (result.stdout + result.stderr)[-800:]))
    return result.stdout.decode("utf-8")


def message(i, method, **opts):
    m = dict(jsonrpc="2.0", method=method, params=opts)
    if i is not None:
        m["id"] = i
    return json.dumps(m, ensure_ascii=False)


class Release(unittest.TestCase):
    def test_installed_scope(self):
        folder = ROOT / "skills"
        self.assertEqual(list(folder.rglob("SKILL.md")), [SCRIPTS.parent / "SKILL.md"])
        self.assertTrue((ROOT / ".mcp.json").is_file())
        stats = json.loads(run("review", "stats"))
        self.assertEqual(stats["version"], VERSION)
        self.assertEqual((len(stats["profiles"]), stats["rules"], stats["conflicts"]), (22, 177, 30))
        self.assertEqual((stats["sources"], stats["links"]), (135, 511))
        self.assertEqual(stats["document_screen"]["documents"], 5017)

    def test_one_decision_changed_without_changing_the_file(self):
        with tempfile.TemporaryDirectory(prefix="anti-slop-case-") as folder:
            target = Path(folder, "Материалы")
            results = json.loads(run("selftest", str(target)))
            self.assertEqual(results["passed"], results["total"])
            self.assertGreaterEqual(results["passed"], 19)
            pin = str(target / "scope.lock.json")
            baseline = json.loads(run("verify_result", "check", pin))
            self.assertEqual(baseline["state"], "declared_checks_passed")
            src = target / "decisions.json"
            selection = json.loads(run("select_sources", str(src)))
            self.assertEqual(selection["sources"]["copy"]["path"], "accepted.txt")
            self.assertEqual(run("select_sources", str(src), "--summary").strip(),
                             "accepted.txt — " + selection["sources"]["copy"]["authority"])
            log = json.loads(src.read_bytes())
            log["events"].append(dict(log["events"][0], seq=7, status="withdrawn", where="Протокол, пункт 9"))
            src.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
            declined = run("verify_result", "check", pin, expected=1)
            self.assertIn("Протокол, пункт 9", declined)
            self.assertNotIn('"state": "declared_checks_passed"', declined)
            self.assertIs(json.loads(declined)["may_deliver"], False)
            self.assertEqual(json.loads(declined)["inactive"]["copy"]["seq"], 7)
            self.assertEqual(json.loads(declined)["decision_log"], "decisions.json")
            outcome = run("verify_result", "check", pin, "--summary", expected=1)
            self.assertIn("decisions.json · Протокол, пункт 9", outcome)
            self.assertIn("Протокол, пункт 9", outcome)
            self.assertIn("Действующей замены нет", outcome)
            self.assertNotIn("draft.txt", outcome)
            self.assertNotIn("запись 3", outcome)

    def test_one_failed_amount_is_not_an_editing_failure(self):
        with tempfile.TemporaryDirectory(prefix="anti-slop-summary-") as folder:
            target = Path(folder, "Проверка")
            run("selftest", str(target))
            pin = str(target / "scope.lock.json")
            path = target / "calc.txt"
            before = path.read_bytes()
            path.write_bytes(before.replace(b"571,34", b"571,32"))
            report = run("verify_result", "check", pin, "--summary", expected=1)
            self.assertIn("Не пройдено · 1 · DT-05 (sum)", report)
            self.assertIn("Пройдено · 5 · ED-02 (word)", report)
            self.assertIn("calc.txt · 571.32 руб. · отклонение -0.02 руб.", report)
            self.assertIn("offer.txt · 571.34 руб. · совпадает", report)
            self.assertEqual(report.splitlines()[-1], "Основания для остановки · DT-05 (sum).")
            path.write_bytes(before)
            passed = run("verify_result", "check", pin, "--summary")
            self.assertIn("Пройдено · 6", passed)
            self.assertNotIn("Основания для остановки", passed)

    def test_standalone_entry(self):
        keys = json.loads(run("review", "references", "--ids", "DT-05", "K17", "DM2"))
        self.assertEqual(keys[0]["rule"]["id"], "DT-05")
        self.assertTrue(keys[1]["conflict"]["response"])
        self.assertTrue(keys[2]["source"]["locator"])
        self.assertTrue(keys[2]["source"]["url"].startswith("https://"))
        self.assertTrue(json.loads(run("review", "lookup", "расхождение сумм"))["matches"])

    def test_stdio(self):
        req = [
            ("review", dict(task="Зачем нужен J28?")),
            ("review", dict(task="Зачем нужен J28?", context="Схема электрическая принципиальная.")),
            ("review", dict(task="Зачем нужен J28?", context="Ячейки расчётной книги Excel.")),
            ("papers", dict(query="2026.wmt-main.108", limit=1)),
            ("compare_amounts", dict(expected="571,34", unit="руб.", readings=[dict(where="КП", value="571,32")])),
            ("references", dict(ids=["DT-05", "K17", "DM2"])),
            ("case_commands", dict(action="select")),
            ("case_commands", dict(action="verify")),
        ]
        rates = [dict(line=1, unit="л/мин", expected="60/3"), dict(line=1, unit="л/с", expected="60/180", optional=True)]
        criteria = [
            (dict(answer="20 л/мин", quantities=rates), True),
            (dict(answer="20 л/мин (1/3 л/с)", quantities=rates), True),
            (dict(answer="20 л/мин (1 л/с)", quantities=rates), False),
            (dict(answer="В‑9  0", source="В‑9  0"), True),
            (dict(answer="B‑9  0", source="В‑9  0"), False),
            (dict(answer="В‑9 0", source="В‑9  0"), False),
            (dict(answer="Строки", expected_items=["A", "B", "B"], actual_items=["A", "A", "B"]), False),
            (dict(answer="Оплата прошла.\nЗагрузить", choice_groups=[dict(phrases=["Загрузить"], whole_line=True)]), True),
            (dict(answer="Оплата прошла. Загрузить", choice_groups=[dict(phrases=["Загрузить"], whole_line=True)]), False),
        ]
        req += [("check_answer", x) for x, _ in criteria]
        batch = [
            message(1, "initialize", protocolVersion="2025-06-18", clientInfo=dict(name="test", version="1"), capabilities={}),
            message(None, "notifications/initialized"),
            message(2, "tools/list"),
            *[message(i, "tools/call", name=op, arguments=args) for i, (op, args) in enumerate(req, 3)],
        ]
        result = run("tools_server", text="\n".join(batch) + "\n")
        rows = {r["id"]: r["result"] for r in map(json.loads, result.splitlines())}
        self.assertEqual({x["name"] for x in rows[2]["tools"]}, {k for k, v in req})
        answers = []
        for i, (op, _) in enumerate(req, 3):
            item = rows[i]
            t = item["content"][0]["text"]
            self.assertFalse(item.get("isError"), (op, t[:140]))
            answers.append(t if op == "review" else json.loads(t))
        self.assertIn("context", answers[0])
        self.assertIn("EL-07", answers[1])
        self.assertIn("DT-05", answers[2])
        self.assertNotIn("EL-07", answers[2])
        p = answers[3]["records"][0]
        self.assertTrue(p["reading_check"])
        self.assertTrue(p["body"]["locations"]["limit"]["href"].endswith("#page=5"))
        self.assertEqual(answers[4]["readings"][0]["delta"], "-0.02")
        self.assertEqual(answers[5][1]["conflict"]["id"], "K17")
        self.assertEqual(answers[6]["args"], ["decisions.json", "--summary"])
        for x in answers[6:8]:
            self.assertEqual(Path(x["script_path"]).resolve().parent, SCRIPTS)
        self.assertEqual([x["ok"] for x in answers[8:]], [v for _, v in criteria])
        self.assertEqual(answers[12]["exact_edit"]["text"], "В‑9  0")
        self.assertEqual(answers[14]["item_counts"][0], dict(item="A", expected=1, actual=2, delta=1))
        self.assertEqual(answers[14]["item_counts"][1], dict(item="B", expected=2, actual=1, delta=-1))
        self.assertTrue(answers[14]["item_counts_complete"])
        self.assertEqual(answers[14]["item_totals"]["missing"], 1)
        self.assertEqual(answers[14]["item_totals"]["extra"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

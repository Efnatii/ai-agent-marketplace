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
            *[message(i, "tools/call", name=op, arguments=dict(**args,output_format="raw")) for i, (op, args) in enumerate(req, 3)],
        ]
        result = run("tools_server", text="\n".join(batch) + "\n")
        rows = {r["id"]: r["result"] for r in map(json.loads, result.splitlines())}
        self.assertEqual({x["name"] for x in rows[2]["tools"]}, {k for k, v in req}|{"read_report","library","case_read","case_write","experts"})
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
        self.assertIn("case_commands", rows[1]["instructions"])

    def test_multiple_constraints(self):
        edit = dict(source="003  003\nP‑04  003  003", answer="003  003\nP‑04  003  030",
                    replacements=[dict(old="003", new="030", line=2, occurrence=2)])
        pair = dict(answer="Сверено", connections=dict(directed=False, expected=[["S1.1","X1.7"]]*2,
                                                     actual=[["X1.7","S1.1"],["S1.1","X1.7"]]))
        lines = dict(answer="— Кто здесь?\nШаги стихли.\n— Кто здесь?",
                     line_starts=[dict(text="Кто здесь?", number=2, dialogue=True)])
        command = dict(action="inspect", operation="items", file="plan.csv", other="actual.txt")
        compare = [edit, {**edit, "answer":edit["answer"].replace("P","Р")}, pair,
                   {**pair, "connections":{**pair["connections"],"directed":True}}, lines,
                   {**lines, "answer":lines["answer"].replace(".\n", ". ")}]
        calls = [message(1, "initialize", protocolVersion="2025-06-18",
                         clientInfo=dict(name="test", version="1"), capabilities={}),
                 message(None, "notifications/initialized"),
                 message(2, "tools/call", name="case_commands", arguments=dict(**command,output_format="raw")),
                 message(3, "tools/call", name="case_commands", arguments={**command,"file":"../plan.csv"}),
                 *[message(i,"tools/call",name="check_answer",arguments=dict(**arg,output_format="raw")) for i,arg in enumerate(compare,4)]]
        results = run("tools_server", text="\n".join(calls)+"\n")
        reply = {r["id"]:r["result"] for r in map(json.loads, results.splitlines())}
        self.assertTrue(reply[3]["isError"])
        for key in range(4,10):
            self.assertFalse(reply[key].get("isError"))
            self.assertEqual(json.loads(reply[key]["content"][0]["text"])["ok"], key % 2 == 0)
        plan = json.loads(reply[2]["content"][0]["text"])
        self.assertEqual(Path(plan["script_path"]).resolve(), SCRIPTS / "source_facts.py")
        self.assertEqual(plan["args"], ["items", "plan.csv", "actual.txt"])
        with tempfile.TemporaryDirectory(prefix="anti-slop-") as tmp:
            (Path(tmp)/"plan.csv").write_bytes(b"code\n008\n008\n008\n")
            (Path(tmp)/"actual.txt").write_bytes(b"008\n08\n")
            proc = subprocess.run([sys.executable,"-I","-B",plan["script_path"],*plan["args"]],
                                  cwd=tmp, capture_output=True, timeout=20)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            facts = json.loads(proc.stdout)
            self.assertEqual((facts["matched"],facts["missing"],facts["extra"]),(1, {"008":2},{"08":1}))

    def test_conflicting_conditions_need_both_sides(self):
        prompts = [
            "Сделай тон отказа теплее. Не давай новых обещаний.",
            "В круге радиус 3 см. Какая формула площади круга?",
            "Какие условия возврата товара?",
            "Сделай тон теплее.",
            "Отметки среза в результате исчезли.",
            "В отчёте дубль корпуса шкафа.",
            "Какие выводы соприкасаются визуально и куда идёт подключение в модели?",
        ]
        calls = [message(1,"initialize",protocolVersion="2025-06-18",
                         clientInfo=dict(name="test",version="1"),capabilities={}),
                 message(None,"notifications/initialized"),
                 *[message(i,"tools/call",name="review",arguments=dict(task=t)) for i,t in enumerate(prompts,2)]]
        replies = {r["id"]:r["result"] for r in map(json.loads,run("tools_server",text="\n".join(calls)+"\n").splitlines())}
        texts = [replies[i]["content"][0]["text"] for i in range(2,len(calls))]
        self.assertIn("K09 (CM-02 + PR-02)",texts[0])
        self.assertNotIn("K16",texts[1])
        self.assertNotIn("K09",texts[2])
        self.assertNotIn("K09",texts[3])
        self.assertNotIn("K12",texts[4])
        self.assertNotIn("K25",texts[5])
        self.assertIn("K22",texts[6])

    def test_human_reports(self):
        def ask(n,op,**args):
            return message(n,"tools/call",name=op,arguments=args)
        calls=[
            ask(1,"review",task="Проверь замечания по чертежу",remarks=["Нет подписи с датой","Нет подписи с датой"]),
            ask(2,"references",ids=["DT-05","K17","DM2"]),
            ask(3,"papers",screen="reviewed",limit=1),
            ask(4,"compare_amounts",expected="11,58",unit="руб.",readings=[dict(where="Счёт",value="11,56")]),
            ask(5,"check_answer",answer="A1",source="А1"),
            ask(6,"case_commands",action="inspect",operation="items",file="a.txt",other="b.txt"),
            ask(7,"check_answer",answer="проверка без условий"),
            ask(8,"read_report",report_id="0"*24,page=1),
            ask(9,"check_answer",answer="",line_count=1),
            ask(10,"check_answer",answer="Проверено",connections=dict(directed=True,expected=[["A","B"]],actual=[["B","A"]])),
        ]
        result=run("tools_server",text="\n".join(calls)+"\n")
        rows={r["id"]:r["result"] for r in map(json.loads,result.splitlines())}
        for k,needle in enumerate(["№ 2","DT-05","Ограничение","-0,02","U+0410","--report","с чем сверить","недоступен","Не получен","A → B"],1):
            r=rows[k]
            self.assertNotIn("structuredContent",r)
            self.assertEqual(bool(r.get("isError")),k in (7,8))
            self.assertEqual(len(r["content"]),1)
            body=r["content"][0]["text"]
            self.assertTrue(body.startswith("**"),body[:120])
            self.assertIn(needle,body)

    def test_reading_index_and_limits(self):
        def articles(*args):
            return json.loads(run("review","papers",*args))
        seen = set()
        page = articles("--screen","reviewed","--limit","7")
        self.assertEqual(page["matched"],54)
        while True:
            for r in page["records"]:
                self.assertNotIn(r["id"],seen)
                seen.add(r["id"])
                for n in r["reading_notes"]:
                    self.assertTrue(n["scope"] and n["observed"])
                    if n["origin"] == "section_review":
                        self.assertIn(".pdf#page=",n["url"])
            if page["next_offset"] is None:
                break
            page = articles("--screen","reviewed","--limit","7","--offset",str(page["next_offset"]))
        self.assertEqual(len(seen),54)
        ev = articles("--screen","counterevidence","--limit","2")
        self.assertEqual(ev["matched"],523)
        for r in ev["records"]:
            self.assertIn("counterevidence",r["search_passages"])
        el = articles("--profile","electrical")
        self.assertEqual(el["matched"],0)
        self.assertIn("ENG-S01",[s["id"] for s in el["other_sources"]])

    def test_observation_window(self):
        with tempfile.TemporaryDirectory(prefix="anti-slop-") as temp:
            def series(rows, code):
                (Path(temp)/"log.tsv").write_text("s\tms\n"+rows,encoding="utf-8")
                proc = subprocess.run([sys.executable,"-I","-B",str(SCRIPTS/"source_facts.py"),
                    "series","log.tsv","--field=s","--metric=ms","--window=60","--max-gap=20",
                    "--floor=0","--ceiling=200"],cwd=temp,capture_output=True,timeout=15)
                self.assertEqual(proc.returncode, code, proc.stderr)
                return json.loads(proc.stdout if code != 2 else proc.stderr)
            self.assertTrue(series("0\t0\n20\t12\n40\t1\n60\t200",0)["passed"])
            self.assertEqual(series("0\t0\n20\t\n40\t1\n60\t200",1)["gap_count"],1)
            self.assertEqual(series("0\t0\n20\t201\n40\t1\n60\t200",1)["violations"][0]["record"],2)
            self.assertTrue(series("30\t0",1)["too_few"])
            self.assertIn("error",series("0\t1\n0\t2",2))

    def test_optional_checks_are_turn_scoped(self):
        handler = ROOT / "hooks/guard.py"
        with tempfile.TemporaryDirectory(prefix="anti-slop-") as temp:
            def invoke(event, turn="a", **kw):
                source = dict(hook_event_name=event, session_id="s", turn_id=turn, **kw)
                proc = subprocess.run([sys.executable,"-I","-B",str(handler)],
                    cwd=temp, env={**os.environ,"PLUGIN_DATA":temp}, timeout=10, capture_output=True,
                    input=json.dumps(source).encode("utf-8"), check=True)
                return json.loads(proc.stdout)
            prompt = "Верни только JSON. Ключ private_key_001."
            self.assertFalse(invoke("UserPromptSubmit", prompt=prompt))
            self.assertFalse(invoke("UserPromptSubmit", prompt="Не применяй @Антислоп. "+prompt))
            self.assertFalse(invoke("UserPromptSubmit", prompt="$anti-slop-example "+prompt))
            self.assertFalse(invoke("UserPromptSubmit", prompt="@anti-slop.v2 "+prompt))
            self.assertFalse(invoke("UserPromptSubmit", prompt="$anti-slop:another "+prompt))
            self.assertFalse(list(Path(temp).rglob("*.json")))
            tip = invoke("UserPromptSubmit", prompt="@Антислоп "+prompt)
            self.assertIn("additionalContext",tip["hookSpecificOutput"])
            records = list(Path(temp).rglob("*.json"))
            self.assertEqual(len(records),1)
            self.assertNotIn("private_key_001", json.dumps(json.loads(records[0].read_bytes())))
            fail = dict(stop_hook_active=False,last_assistant_message="[{")
            self.assertFalse(invoke("Stop",turn="b",**fail))
            self.assertEqual(invoke("Stop",**fail)["decision"],"block")
            self.assertFalse(invoke("Stop",**fail))
            self.assertFalse(list(Path(temp).rglob("*.json")))
            invoke("UserPromptSubmit",prompt="@Антислоп "+prompt)
            self.assertFalse(invoke("Stop",stop_hook_active=False,last_assistant_message='{"private_key_001":1}'))
            self.assertFalse(list(Path(temp).rglob("*.json")))


if __name__ == "__main__":
    unittest.main(verbosity=2)

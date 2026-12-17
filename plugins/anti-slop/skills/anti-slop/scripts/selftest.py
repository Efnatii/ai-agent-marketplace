#!/usr/bin/env python3
"""Offline end-to-end demonstration on a new case folder. Never touches an existing case."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile

sys.dont_write_bytecode = True
if __name__ == "__main__" and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from review import registry, select, lookup, papers
from select_sources import resolve
from verify_result import canonical, check, digest, make_pin, read, require


def run(folder):
    folder.mkdir(parents=True,exist_ok=False)
    def put(name,body):
        data=body.encode("utf8") if isinstance(body,str) else canonical(body)
        p=folder/name
        p.write_bytes(data)
        return p
    def make_zip(extra=False):
        with ZipFile(folder/"delivery.zip","w") as z:
            z.write(folder/"offer.txt","offer.txt")
            if extra:z.writestr("internal.txt","Черновик")
    reg=registry()
    records=[]
    def test(name,condition):
        records.append({"case":name,"ok":bool(condition)})
    source=put("accepted.txt","Итого 571,34 руб.\nСрок 5 дней.\n")
    draft=put("draft.txt","Итого 571,32 руб.\nСрок 8 дней.\n")
    output=put("offer.txt","Итого 571,34 руб.\nСрок 5 рабочих дней.\n")
    put("calc.txt","Всего 571,34 руб.\n")
    put("ports.json",[["P1","A2"],["P2","B2"]])
    put("model.json",[["B2","P2"],["P1","A2"]])
    put("expected.csv","id,qty\n008,0\n010,\n")
    put("lines.csv","id,qty\n008,0\n010,\n")
    put("inventory.json",{"offer.txt":digest(output)})
    make_zip()
    decisions={
        "objects":{"copy":{"owner":"редактор","role":"текст предложения"}},
        "events":[
           {"key":"copy","seq":1,"owner":"редактор","status":"accepted","where":"решение о тексте, п. 2","path":"accepted.txt","sha256":digest(source)},
           {"key":"copy","seq":2,"owner":"редактор","status":"rejected","where":"отказ, п. 3","path":"draft.txt"},
           {"key":"copy","seq":3,"owner":"автор","status":"accepted","where":"личный вариант","path":"draft.txt","sha256":digest(draft)}]}
    put("decisions.json",decisions)
    chosen=resolve(decisions,folder)
    test("approved-version",chosen["sources"]["copy"]["path"]=="accepted.txt")
    inputs={"copy":{"decision":"copy"}}
    for key,name,reason in (("nets","ports.json","пары портов"),("table","expected.csv","строки"),("inventory","inventory.json","состав архива")):
        inputs[key]=dict(path=name,role=reason,authority="согласованный пример "+reason,sha256=digest(folder/name))
    c={"task":"Уточнить только срок и сверить состав, суммы и соединения.",
       "profiles":["revision","data","electrical","delivery"],"sources":inputs,
       "targets":{"offer":"offer.txt","calculation":"calc.txt","net":"model.json","rows":"lines.csv","bundle":"delivery.zip"},
       "requirements":{
         "scope":{"where":"Задание, п. 1","expected":"Изменена только формулировка срока во всех экземплярах","checks":["word","date","archive"]},
         "settlement":{"where":"Задание, п. 2","expected":"Состав и сумма совпадают, ноль и пропуск различимы","checks":["sum","qty"]},
         "wiring":{"where":"Задание, п. 3","expected":"Пары портов из выгрузки совпадают с согласованными","checks":["pairs"]}},
       "checks":[
        {"id":"word","rule":"ED-02","kind":"edit","criterion":"Изменить только единицу срока","source":"copy","target":"offer",
         "replacements":[{"old":"5 дней","new":"5 рабочих дней"}]},
        {"id":"date","rule":"TX-01","kind":"text","criterion":"Условия поставки без пометок составителя","target":"offer",
         "include":["5 рабочих дней"],"exclude":["Черновик"],"counts":{"Срок":1}},
        {"id":"sum","rule":"DT-05","kind":"amount","criterion":"Подтверждённая сумма во всех документах","expected":"571,34","unit":"руб.",
         "reads":[{"target":"offer","format":"txt","after":"Итого"},{"target":"calculation","format":"txt","after":"Всего"}]},
        {"id":"pairs","rule":"EL-02","kind":"edges","criterion":"Состав неориентированных пар","source":"nets","target":"net","directed":False},
        {"id":"qty","rule":"DT-01","kind":"table","criterion":"Коды, нули и пустые ячейки","source":"table","target":"rows","columns":["id","qty"],"key":["id"]},
        {"id":"archive","rule":"DL-01","kind":"zip","criterion":"Точная опись архива","source":"inventory","target":"bundle","exact":True}]}
    c["decision_log"]="decisions.json"
    plan=put("contract.json",c)
    lock=put("scope.lock.json",make_pin(plan,reg))
    success=check(lock)
    test("matching-files",success["state"]=="declared_checks_passed" and success["measurements"]==6)
    test("decision-bound",success["decisions"]["selected"]["copy"]["sequence"]==1)
    for label,status,filename in (("revoked-source","withdrawn","accepted.txt"),
                                  ("superseded-source","accepted","draft.txt")):
        event={**decisions["events"][0],"seq":4,"status":status,"path":filename,
               "where":"следующее решение","sha256":digest(folder/filename)}
        put("decisions.json",{**decisions,"events":decisions["events"]+[event]})
        try:check(lock)
        except ValueError:test(label,True)
        else:test(label,False)
    extra={**decisions,"objects":{**decisions["objects"],"other":{"owner":"автор","role":"другая часть"}}}
    put("decisions.json",extra)
    test("unrelated-decision",check(lock)["state"]=="declared_checks_passed")
    put("decisions.json",decisions)
    for key,path,bad,want in [
        ("unexpected-edit","offer.txt","Черновик\nИтого 571,34 руб.\nСрок 5 рабочих дней.\n",{"word","date"}),
        ("two-minor-units","calc.txt","Всего 571,32 руб.",{"sum"}),
        ("wrong-ports","model.json",[["P1","B2"],["P2","A2"]],{"pairs"}),
        ("zero-is-not-empty","lines.csv","id,qty\n008,\n010,0\n",{"qty"})]:
        prev=(folder/path).read_bytes()
        put(path,bad)
        res=check(lock)
        test(key,set(res["failed"])==want)
        if key=="two-minor-units":
            test("requirement-status",res["requirements"]["settlement"]["failed"]==["sum"] and
                 res["requirements"]["scope"]["state"]=="listed_checks_passed" and
                 res["checks"][2]["readings"][1]["delta"]=="-0.02")
        (folder/path).write_bytes(prev)
    make_zip(True)
    test("extra-file",check(lock)["failed"]==["archive"])
    make_zip()
    saved=source.read_bytes()
    source.write_bytes(draft.read_bytes())
    test("changed-approval",bool(resolve(decisions,folder)["unresolved"]))
    try:
        check(lock)
    except ValueError:test("stale-evidence",True)
    else:test("stale-evidence",False)
    source.write_bytes(saved)
    restored=check(lock)
    test("restored",restored["state"]=="declared_checks_passed" and restored["targets"]["bundle"]==digest(folder/"delivery.zip"))
    test("mixed-route",{"data","electrical","engineering","delivery"}<=set(select(reg,"Электрическая схема, смета и полный PDF")))
    test("forward-link",all(s["url"].startswith("https://") for s in lookup(reg,"GR-02")["sources"]))
    test("reverse-link","PR-02" in lookup(reg,"G15")["source"]["rules"])
    test("research",papers(reg,rule="GR-02",limit=1)["matched"]>0)
    put("measurements.json",restored)
    put("selftest.json",records)
    return records


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("new_folder",type=Path)
    opt=ap.parse_args()
    try:
        items=run(opt.new_folder.resolve())
        print(json.dumps({"passed":sum(r["ok"] for r in items),"total":len(items),"failed":[r["case"] for r in items if not r["ok"]]}))
        raise SystemExit(0 if all(r["ok"] for r in items) else 1)
    except Exception as error:
        print(type(error).__name__+": "+str(error),file=sys.stderr)
        raise SystemExit(2)

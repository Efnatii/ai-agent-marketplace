#!/usr/bin/env python3
"""Resolve a recorded, scoped approval history without trusting names or modification dates.
Never invent an approval. Needs source decisions extracted from the user's actual records.
"""
from __future__ import annotations
import sys
sys.dont_write_bytecode = True
import argparse
import json
from pathlib import Path
if __name__ == "__main__" and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_result import read, require, schema, string, integer, file_at, digest, SHA, IDENT, checked_name


def resolve(history, root):
    schema(history, {"objects","events"})
    objects=history["objects"]; events=history["events"]
    require(isinstance(objects,dict) and objects and all(IDENT.fullmatch(k) for k in objects),"Expected named objects")
    require(isinstance(events,list) and events,"No recorded decisions")
    for obj in objects.values():
        schema(obj,{"role","owner"})
        require(string(obj["role"]) and string(obj["owner"]),"Specify the role and decision owner")
    by_key={k:{} for k in objects}
    for e in events:
        schema(e,{"key","seq","status","where","owner","path"},{"sha256"})
        k=e["key"]
        require(k in objects and integer(e["seq"],0),"Unrecognised object or sequence")
        require(e["seq"] not in by_key[k],"Ambiguous order for "+k)
        require(string(e["path"]) and string(e["where"]) and string(e["owner"]),"Missing path or decision locator")
        checked_name(e["path"])
        require(e["status"] in {"accepted","rejected","candidate","withdrawn"},"Unrecognised decision")
        if e["status"]=="accepted":
            require(isinstance(e.get("sha256"),str) and SHA.fullmatch(e["sha256"]),"Accepted version needs its recorded SHA-256 for "+k)
        if "sha256" in e: require(SHA.fullmatch(e["sha256"]),"Invalid fingerprint")
        by_key[k][e["seq"]]=e
    selected={}; issues={}; ignored=[]; bindings={}; inactive={}
    for k,group in by_key.items():
        obj=objects[k]; current=None;revoked=None
        for _,e in sorted(group.items()):
            if e["owner"]!=obj["owner"] or e["status"]=="candidate":
                ignored.append(dict(key=k,seq=e["seq"],reason="different owner" if e["owner"]!=obj["owner"] else "candidate"))
                continue
            if e["status"]=="accepted":
                current=e;revoked=None
            elif (current and e["path"].casefold()==current["path"].casefold()
                  and e.get("sha256",current["sha256"])==current["sha256"]):
                # Withdrawing an accepted version does not silently revive an older one.
                current=None;revoked=e
        if current is None:
            if revoked:
                action="отозвал" if revoked["status"]=="withdrawn" else "отклонил"
                issues[k]=(field(revoked["where"])+" — владелец "+field(revoked["owner"])+" "+action+" "+field(revoked["path"])+
                           " (запись "+str(revoked["seq"])+"). Действующей замены нет.")
                inactive[k]={name:revoked[name] for name in ("status","owner","path","seq","where")}
            else:issues[k]="Действующее решение владельца для этого объекта не найдено."
            continue
        try:
            path=file_at(root,current["path"])
            require(digest(path)==current["sha256"],"Bytes no longer match the accepted version")
        except (OSError, ValueError) as error:
            issues[k]=str(error)
            continue
        selected[k]=dict(path=current["path"],role=obj["role"],authority=current["where"],sha256=current["sha256"])
        bindings[k]=dict(key=k,owner=obj["owner"],sequence=current["seq"],**selected[k])
    return dict(state="unresolved" if issues else "recorded_versions_match",sources=selected,
                unresolved=issues,ignored=ignored,bindings=bindings,inactive=inactive,
                limit="The log is an input, not an approval mechanism. Check the original decision and its scope. A new hash cannot establish historical acceptance.")


def field(value):
    return json.dumps(value,ensure_ascii=False)[1:-1].replace("\u2028",r"\u2028").replace("\u2029",r"\u2029")


def summary(result):
    lines=[]
    multiple=len(result["sources"])+len(result["unresolved"])>1
    for k,s in result["sources"].items():
        lines.append((k+" · " if multiple else "")+field(s["path"])+" — "+field(s["authority"]))
    for k,reason in result["unresolved"].items():
        lines.append(k+" · Исходник не подтверждён. "+reason)
    if result["inactive"]:
        lines.append("Отказ, отзыв и решение другого владельца не дают права на выдачу. Не меняй журнал или фиксацию ради прохождения проверки.")
    return "\n".join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("history",type=Path)
    p.add_argument("--summary",action="store_true",help="Return the active path and original decision locator per object")
    opt=p.parse_args()
    result=resolve(read(opt.history),opt.history.resolve().parent)
    print(summary(result) if opt.summary else json.dumps(result,ensure_ascii=False,indent=2))
    return 1 if result["unresolved"] else 0


if __name__=="__main__":
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr,"reconfigure"):sys.stderr.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (OSError,ValueError,KeyError,TypeError) as error:
        print(json.dumps({"state":"invalid","error":str(error)},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(2)

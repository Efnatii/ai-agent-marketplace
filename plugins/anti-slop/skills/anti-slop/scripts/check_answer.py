#!/usr/bin/env python3
"""Compare an actual draft to externally specified literal constraints, without normalizing its text."""
from __future__ import annotations
import sys
sys.dont_write_bytecode=True
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import re
if __name__ == "__main__" and str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_edit import expected_bytes
from verify_result import read,require,schema,integer,words

WORD=re.compile(r"[\w]+(?:[.,‑-][\w]+)*")
ALLOWED={"answer","required","forbidden","labels","ordered","counts","line_count","max_words",
         "max_characters","source","replacements","script","expected_items","actual_items",
         "quantities","choice_groups","connections","line_starts"}
RATIONAL=re.compile(r"[+\-−]?[0-9]+(?:[.,/][0-9]+)?")
TRAILING=re.compile(r"(?<![\w.,/+\-−])([+\-−]?(?:[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+|[0-9]+)(?:[.,/][0-9]+)?)\Z")


def rational(s):
    require(type(s) is str and 1<=len(s)<=96 and RATIONAL.fullmatch(s),"Expected decimal or simple fraction")
    try:
        return Fraction(s.replace(",",".").replace("−","-"))
    except ZeroDivisionError:
        raise ValueError("Zero denominator") from None


def quantities(answer,rules,record):
    """Check each explicit unit in the indicated line, using an independent exact target."""
    require(type(rules) is list and 1<=len(rules)<=32,"Supply 1 to 32 quantity constraints")
    lines=answer.splitlines()
    used=set()
    required=False
    for row in rules:
        schema(row,{"line","unit","expected"},{"optional"})
        unit=row["unit"]
        n=row["line"]
        option=row.get("optional",False)
        require(integer(n) and n<=65000 and type(option) is bool,"Invalid line number or optional flag")
        require(type(unit) is str and 0<len(unit)<=36 and unit.strip()==unit and len(unit.splitlines())==1
                and (unit[0].isalpha() or unit[0] in "%‰°₽$€"),"Invalid unit")
        require((n,unit) not in used,"One value per unit and line")
        used.add((n,unit))
        expected=rational(row["expected"])
        if not option:required=True
        line=lines[n-1] if len(lines)>=n else ""
        found=0
        issues=[]
        for hit in re.finditer(r"(?<![^\W\d]|/)" + re.escape(unit) + r"(?![\w/])",line):
            found+=1
            require(found<=256,"Narrow the check to fewer units")
            prefix=line[max(0,hit.start()-192):hit.start()].rstrip()
            token=TRAILING.search(prefix)
            got=None
            prior=prefix[:token.start()].rstrip() if token else ""
            ambiguous=prior.endswith(("-","−","+")) or (prior[-1:].isdigit() and "/" in (token[1] if token else ""))
            if prior.endswith("/"):
                left=prior[:-1].rstrip()
                ambiguous=not left or left[-1:].isdigit()
            if token and not (not token.start() and hit.start()>=192) and not ambiguous:
                raw=re.sub(r"[ \u00a0\u202f]","",token[1])
                try:got=rational(raw)
                except ValueError:pass
            if got!=expected:
                issues.append(dict(position=hit.start()+1,observed=str(got) if got is not None else None))
        record("quantity",not issues and (found>0 or option),line=n,unit=unit,expected=str(expected),
               occurrences=found,disagreements=issues[:8])
    require(required,"At least one quantity must be required")


def difference(expected,actual):
    index=next((i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b),min(len(actual),len(expected)))
    char=lambda s:dict(symbol=s[index],code="U+%04X"%ord(s[index])) if index<len(s) else {"end":True}
    return dict(position=index+1,expected=char(expected),observed=char(actual))


def pairs(spec):
    """Count complete port pairs. Never infer direction from the drawing."""
    schema(spec,{"directed","expected","actual"})
    directed=spec["directed"]
    require(type(directed) is bool,"Specify whether connection order matters")
    def collect(rows):
        require(type(rows) is list and len(rows)<=512,"Supply at most 512 port pairs in each list")
        result=Counter()
        for ports in rows:
            require(type(ports) is list and len(ports)==2 and
                    all(type(p) is str and p.strip() and len(p)<=160 for p in ports),"Expected two exact port names")
            result[tuple(ports if directed else sorted(ports))]+=1
        return result
    expected,actual=map(collect,(spec["expected"],spec["actual"]))
    require(bool(expected or actual),"Two empty lists cannot attest a connection check")
    diff=lambda rows:[dict(ports=list(k),count=n) for k,n in sorted(rows.items())]
    return {"equal":expected==actual,"directed":directed,
            "matched":sum((expected & actual).values()),"expected":sum(expected.values()),
            "actual":sum(actual.values()),"missing":diff(expected-actual),"extra":diff(actual-expected)}


def check(q):
    schema(q,{"answer"},ALLOWED-{"answer"})
    answer=q["answer"]
    require(type(answer) is str and len(answer)<=65000,"Supply the actual answer up to 65000 characters")
    require(len(q)>1,"Specify independent constraints from the request")
    problems=[];passed=[];evidence={}
    def record(key,ok,**detail):
        if ok:passed.append(key)
        else:problems.append(dict(check=key,**detail))
    record("present",bool(answer.strip()))
    for k in ("required","forbidden","labels","ordered","actual_items","expected_items"):
        if k not in q:continue
        a=q[k]
        require(type(a) is list and len(a)<=128 and (a or k=="actual_items")
                and all(type(t) is str and 0<len(t)<=2048 and t.strip() for t in a),"Invalid list "+k)
        if k in {"required","forbidden","labels"}:require(words(a),"Repeated entry in "+k)
    if "counts" in q:
        require(type(q["counts"]) is list and 0<len(q["counts"])<=128,"Expected counts list")
        counted=set()
        for entry in q["counts"]:
            schema(entry,{"text","number"})
            t=entry["text"]
            require(type(t) is str and 0<len(t)<=2048 and t not in counted and integer(entry["number"],0),"Invalid count rule")
            counted.add(t)
    positive=list(q.get("required",[]))+list(q.get("labels",[]))+list(q.get("ordered",[]))
    negative=list(q.get("forbidden",[]))
    for rule in q.get("counts",[]):
        (positive if rule["number"] else negative).append(rule["text"])
    require(not any(b in a for b in negative for a in positive),"Required text also forbidden")
    if "choice_groups" in q:
        groups=q["choice_groups"]
        require(type(groups) is list and 1<=len(groups)<=32,"Supply 1 to 32 groups")
        lines=set(answer.splitlines())
        for i,entry in enumerate(groups,1):
            schema(entry,{"phrases"},{"whole_line"})
            exact=entry.get("whole_line",False)
            a=entry["phrases"]
            require(type(exact) is bool and type(a) is list and 1<=len(a)<=16 and words(a)
                    and all(len(t)<=500 and t.strip() and (not exact or t.splitlines()==[t]) for t in a),
                    "Expected distinct alternatives")
            require(any(not any(b in t for b in negative) for t in a),"Every alternative is forbidden")
            record("group:"+str(i),any(t in (lines if exact else answer) for t in a),alternatives=a)
    if "quantities" in q:
        quantities(answer,q["quantities"],record)
    if "line_starts" in q:
        starts=q["line_starts"]
        require(type(starts) is list and 1<=len(starts)<=64,"Expected line start constraints")
        lines=answer.splitlines()
        seen=set()
        for i,a in enumerate(starts,1):
            schema(a,{"text","number"},{"dialogue"})
            fragment=a["text"]
            dialogue=a.get("dialogue",False)
            require(type(fragment) is str and fragment.strip() and len(fragment)<=2048 and fragment.splitlines()==[fragment]
                    and integer(a["number"],0) and type(dialogue) is bool and (fragment,dialogue) not in seen,
                    "Check start text, count and dialogue flag")
            seen.add((fragment,dialogue))
            def content(s):
                if not dialogue:return s
                return re.sub(r"^\s*(?:[—–-]\s*)?[«“„\"‘]?", "", s)
            n=sum(content(line).startswith(fragment) for line in lines)
            record("line_start:"+str(i),n==a["number"],expected=a["number"],actual=n)
    for k in ("required","forbidden","labels"):
        if k not in q:continue
        if k=="labels":
            missing=[t for t in q[k] if re.search(r"(?<!\w)"+re.escape(t)+r"(?!\w)",answer) is None]
            record(k,not missing,missing=missing)
        elif k=="required":
            missing=[t for t in q[k] if t not in answer]
            record(k,not missing,missing=missing)
        else:
            found=[t for t in q[k] if t in answer]
            record(k,not found,found=found)
    if "ordered" in q:
        index=0
        for i,t in enumerate(q["ordered"]):
            k=answer.find(t,index)
            if k<0:
                record("ordered",False,position=i+1,missing_after_previous=t)
                break
            index=k+len(t)
        else:record("ordered",True)
    for rule in q.get("counts",[]):
        t=rule["text"];n=answer.count(t)
        record("count:"+t,n==rule["number"],expected=rule["number"],actual=n)
    for key,n in (("line_count",len(answer.splitlines())),("max_characters",len(answer)),("max_words",len(WORD.findall(answer)))):
        if key in q:
            require(integer(q[key]),"Invalid limit "+key)
            record(key,n==q[key] if key=="line_count" else n<=q[key],expected=q[key],actual=n)
    if "script" in q:
        scripts={"Cyrillic":r"[А-Яа-яЁё]","Latin":r"[A-Za-z]"}
        require(q["script"] in scripts,"Expected Cyrillic or Latin")
        record("script",bool(re.search(scripts[q["script"]],answer)),expected=q["script"])
    if "source" in q or "replacements" in q:
        source=q.get("source")
        require(type(source) is str and 0<len(source)<=65000,"Supply the original with exact whitespace")
        if "replacements" in q:
            edits=q["replacements"]
            require(type(edits) is list and 0<len(edits)<=80,"Specify replacements")
            wanted=expected_bytes(source.encode("utf-8"),q,"utf-8").decode("utf-8")
        else:wanted=source
        record("bounded_edit",wanted==answer,**({} if wanted==answer else difference(wanted,answer)))
        if wanted!=answer and len(wanted)<=4096:
            evidence["exact_edit"]=dict(text=wanted,scope="Только результат явно заданной замены или дословной копии. Остальные ограничения проверяются на новом ответе отдельно.")
    if "connections" in q:
        report=pairs(q["connections"])
        evidence["connections"]=report
        record("connections",report["equal"],matched=report["matched"],
               missing=report["expected"]-report["matched"],extra=report["actual"]-report["matched"])
    if "expected_items" in q or "actual_items" in q:
        require("actual_items" in q and "expected_items" in q,"Both item lists are necessary")
        wanted=Counter(q["expected_items"]);got=Counter(q["actual_items"])
        record("items",wanted==got,missing=dict(wanted-got),extra=dict(got-wanted))
        evidence["item_totals"]=dict(expected=sum(wanted.values()),actual=sum(got.values()),
                                     missing=sum((wanted-got).values()),extra=sum((got-wanted).values()))
        if wanted!=got:
            different=sorted((wanted-got).keys() | (got-wanted).keys())
            evidence["item_counts"]=[dict(item=s,expected=wanted[s],actual=got[s],delta=got[s]-wanted[s])
                                     for s in different[:32]]
            evidence["different_items"]=len(different)
            evidence["item_counts_complete"]=len(different)<=32
    return dict(ok=not problems,passed=passed,problems=problems,**evidence,
                scope="Проверены только заданные фрагменты, числа, списки и пары. Файлы не читались. Сверь смысл, язык, единицы, действующие решения, истинность оснований и полноту условий отдельно.")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",type=Path)
    result=check(read(p.parse_args().case))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result["ok"] else 1


if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):stream.reconfigure(encoding="utf-8")
    try:raise SystemExit(main())
    except (ValueError,OSError,KeyError,TypeError) as ex:
        print(json.dumps(dict(error=str(ex)),ensure_ascii=False),file=sys.stderr)
        raise SystemExit(2)

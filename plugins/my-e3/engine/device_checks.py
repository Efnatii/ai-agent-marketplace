"""Equipment checks tied to a revision. The compiler chooses, the client only constrains."""
from __future__ import annotations
from functools import lru_cache
import math
from . import atlas
from .common import ensure, fields, integer, number, pick, sequence, string, symbol, unique

RULES = ("catalog", "dc_source", "drive_window")
SCOPE = {
    "catalog":"Только заданные свойства и распределение независимых групп.",
    "dc_source":"Номинал выхода и запас тока источника. Нагрузка исследованной цепи 24 В DC.",
    "drive_window":"Длительность команды на входе привода. Питание двигателя и коммутация требуют отдельных проверок.",
}


def validate(rule):
    role=pick(rule.get("role"),RULES)
    common=("kind","role","category","articles")
    extra=("criteria","contacts")
    if role=="dc_source":
        fields(rule,common+("reserve_pct",),extra)
        integer(rule["reserve_pct"],0,500)
        pick(rule["category"],("SUPPLY","DC_UPS","PSU"))
    elif role=="drive_window":
        fields(rule,common+("output","command"),extra)
        symbol(rule["output"])
        pick(rule["command"],("S2","S4"))
        pick(rule["category"],("MOTOR",))
    else:
        fields(rule,common+("output",),extra)
        symbol(rule["output"])
        ensure(rule.get("criteria") or rule.get("contacts"),"Укажите проверяемые признаки")
    string(rule["category"],48)
    unique(rule["articles"],24)
    if "contacts" in rule:
        counts=fields(rule["contacts"],(),("NO","NC","CO"))
        ensure(sum(integer(v,0,99) for v in counts.values())>0,"Нужна хотя бы одна группа")
    if "criteria" in rule:
        for condition in sequence(rule["criteria"],18):
            fields(condition,("property","unit","op","value"))
            string(condition["property"],100)
            string(condition["unit"],45)
            pick(condition["op"],(*atlas.OPS,"contains"))
            number(condition["value"],-1e10,1e10)


@lru_cache(maxsize=3)
def _load(sha):
    book=atlas.view()
    items={}
    for c in book["cards"]:
        items.setdefault((c["kind"],c.get("article")),[]).append(c)
    return items


def _results(rule,criteria,sha):
    items=_load(sha)
    for article in rule["articles"]:
        rows=items.get((rule["category"],article))
        if not rows:
            yield dict(article=article,state="unknown",detail="Нет карточки этого артикула и класса")
            continue
        tests=[atlas.evaluate(r,criteria,rule.get("contacts")) for r in rows]
        # Never combine the most favourable fields of two different cards.
        states={t["state"] for t in tests}
        if "match" in states and "miss" in states:
            yield dict(article=article,state="unknown",detail="Разные карточки противоречат друг другу",
                       ids=[t["id"] for t in tests])
        else:
            yield min(tests,key=lambda t:("match","miss","unknown").index(t["state"]))


def _dc(rail,checked,reserve):
    base=dict(nominal_mv=rail["mv"],design_ma=rail["limit_ma"],reserve_pct=reserve)
    if checked is not None:
        dc=checked["dc"]
        fixed=next((x for x in dc["matrix"]if x["key"]=="feed"),None)
        peak=(checked["transfers"].get("switching")or{}).get("peak")or{}
        bound=checked["separation"].get("supply") or {}
        static=fixed and fixed.get("observed")
        base.update(steady_ma=static[1] if static else None,peak_ma=peak.get("ma"),
                    bound_ma=bound.get("upper_ma"),bound_status=bound.get("status"),
                    completed=checked["transfers"].get("state")=="complete")
    measured=max([v for k,v in base.items() if k.endswith("_ma") and v is not None])
    # Round upwards to a microampere, including the requested margin.
    base["required_ma"]=math.ceil(measured*(100+reserve)*10)/1000
    return base


def _pulse(t):
    if not t or not t.get("ok"):
        return None
    tests={}
    for z in t["selected"]["cases"]:
        if z["mode"] not in ("normal","gap"):
            continue
        time=next((u for u in z["measures"] if u["check"]=="continuous"),None)
        if time and time.get("ok") and time.get("calculated") and time.get("simulated"):
            tests[z["mode"]]=dict(calculated_ms=time["calculated"],simulated_ms=time["simulated"])
    if set(tests)!={"normal","gap"}:
        return None
    return dict(cases=tests,minimum_ms=min(min(v["calculated_ms"][0],v["simulated_ms"][0])for v in tests.values()))


def check(rule,model,checked=None,timing=None):
    catalog_hash=atlas.index(atlas.PUBLIC)["equipment"]["sha256"]
    role=rule["role"]
    conditions=list(rule.get("criteria",[]))
    inputs={}
    complete=True
    if role=="dc_source":
        inputs=_dc(model["supply"],checked,rule["reserve_pct"])
        conditions.extend([dict(property="output_voltage",unit="V DC",op="eq",value=inputs["nominal_mv"]/1000),
                           dict(property="output_current",unit="A",op="ge",value=inputs["required_ma"]/1000)])
        if checked is not None:
            complete=bool(inputs["completed"] and inputs.get("steady_ma") is not None and
                          inputs.get("peak_ma") is not None and inputs["bound_status"] not in ("open","failed"))
    if role=="drive_window":
        out=rule["output"]
        point=_pulse((timing or {}).get(out))
        if point is None:
            return None,dict(role=role,scope=SCOPE[role],waiting="pulse",catalog=catalog_hash)
        inputs=dict(point,command=rule["command"],output=out)
        conditions.append(dict(property=rule["command"].lower()+"_strict_min",unit="ms",
                               op="lt",value=point["minimum_ms"]))
        if checked is not None:
            starts=[phase["starts"].get(out,0)for phase in checked["matrix"]["modes"]]
            inputs["starts"]=starts
            complete=bool(starts and all(starts) and checked["matrix"]["ok"] and checked["waves"]["ok"])
    choices=list(_results(rule,conditions,catalog_hash))
    chosen=next((r for r in choices if r["state"]=="match"),None)
    result=True if chosen and complete else None
    if all(v["state"]=="miss" for v in choices):
        result=False
    return result,dict(role=role,scope=SCOPE[role],catalog=catalog_hash,inputs=inputs,choices=choices,
                       selected=chosen["id"] if chosen else None,article=chosen["article"] if chosen else None,
                       complete=complete)


def conflicts(m):
    for k,item in m["active"].items():
        rule=item["check"]
        if rule["kind"]=="equipment":
            good,proof=check(rule,m)
            if good is False:
                yield dict(ref=k,reason="equipment_domain",role=rule["role"],
                           candidates=len(proof["choices"]))


def assignments(proof):
    return [dict(ref=k,state=r["state"],**r["evidence"])for k,r in proof.items()if r.get("kind")=="equipment"]

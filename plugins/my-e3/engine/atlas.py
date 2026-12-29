"""Bounded, read-only equipment and vector libraries. Independent from the compiled graph."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import operator
from collections import Counter
from functools import lru_cache
from .common import ROOT, home, ensure, canonical, fields

LIMIT = 48 * 1024 * 1024
PUBLIC = ROOT / "resources"
MATRIX = {"symbols":"symbols","parts":"cards","sets":"configs","positions":"items","pins":"pins",
          "limits":"limits","trials":"trials","examples":"audit","lines":"circuits","drives":"contacts",
          "coils":"coils","poles":"poles"}
# Alternatives are visual search routes, not automatic assignments to physical devices.
ROUTES = {
 "BREAKER MCB MCCB": "breaker g755_switch_1 g755_mark_automatic",
 "RESIDUAL_BLOCK RCCB RCD": "g767_q_diff",
 "FUSE INSERT FUSE_KIT": "fuse g747_fuse",
 "CONTACTOR": "g755_contactor_no g755_contactor_nc g756_coil",
 "RELAY RELAY_KIT INTERFACE_RELAY GUIDED GUIDED_RELAY SAFETY SAFETY_RELAY":
     "g756_coil g755_co g755_no g755_nc",
 "AUX_CONTACT": "g755_co g755_no g755_nc",
 "TRANSFER": "g755_co_neutral g755_co",
 "SELECTOR": "g721_move_manual8_dashed",
 "MOTOR": "g721_move_motor_dashed g721_move_motor_double",
 "TRIP": "g721_move_manual13_dashed",
 "DISCONNECTOR": "g755_switch_iso g755_isolator",
 "TRANSFORMER": "g723_fig1",
 "CT": "g723_ct_i g723_ct_ii",
 "SUPPLY PSU": "g737_convert_rectifier",
 "CONVERTER": "g737_convert_dc g737_convert_rectifier",
 "BATTERY_MODULE": "g768_bank g768_bank_short",
 "TERMINAL DISTRIBUTION DISTRIBUTOR CLAMP": "terminal_cell terminal xt2",
 "CONNECTOR": "terminal",
 "TIMER": "g756_coil g755_delay_no1l g755_delay_nc1l",
 "BUZZER ALARM": "g741_buzzer g741_bell",
 "INDICATOR LAMP": "lamp",
 "LED": "g730_led lamp",
 "SYNC SYNCHRONISM_MONITOR": "g767_q_sync",
 "METER": "meter",
 "INSULATION_MONITOR IMD": "g767_impedance28",
 "VOLTAGE": "g767_u12 g767_u11",
 "UVR": "g767_u12",
 "DIODE": "g730_diode",
 "RESISTOR": "resistor",
}
SYMBOLS = {kind: refs.split() for kinds,refs in ROUTES.items() for kind in kinds.split()}
BY_PART = {
 "3SU1002-2BF10-0AA0":["g721_move_manual8_dashed"],
 "3SU1000-1HB20-0AA0":["g721_move_manual5_dashed"],
 "3SU1000-0AB10-0AA0":["g755_button_auto"],
 "3SU1000-0AB50-0AA0":["g755_button_auto"],
 "3SU1000-0AB40-0AA0":["g755_button_auto"],
 "3SU1400-1AA10-1EA0":["g755_nc"], "3SU1400-1AA10-1FA0":["g755_nc","g755_no"],
 "3SU1400-1AA10-1BA0":["g755_no"], "3SU1400-1AA10-1DA0":["g755_no"],
 "3SU1400-1AA10-1CA0":["g755_nc"],
 "4640016935994":["g767_frequency1"], "4640016933945":["g767_u12","g767_u11"],
 "2905489":["g730_diode"], "B94053009":["g767_q_diff"],
}


def index(root):
    f=root/"index.json"
    ensure(f.is_file() and not f.is_symlink() and f.stat().st_size <= 8192,"Нет индекса библиотеки MY E3")
    return json.loads(f.read_bytes())


def private_root():
    path=home()/"library"
    ensure(not path.is_symlink() and not path.is_junction(),"Недопустимая ссылка на локальную библиотеку")
    return path


def catalog():
    pub=index(PUBLIC)
    return dict(equipment=pub["equipment"]["counts"],symbols=pub["symbols"]["counts"],
                local=(private_root()/"index.json").is_file(),read_only=True)


@lru_cache(maxsize=3)
def _decode(digest, size, raw):
    ensure(hashlib.sha256(raw).hexdigest()==digest,"Изменилось содержимое библиотеки MY E3")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        buf=stream.read(size+1)
    ensure(len(buf)==size,"Неверная длина библиотеки MY E3")
    result=json.loads(buf)
    ensure(result.get("schema")==1,"Нужна библиотека MY E3 версии 1")
    return result


def pack(key):
    ensure(key in ("symbols","equipment","project"),"Неизвестная библиотека")
    root=private_root() if key=="project" else PUBLIC
    entry=index(root).get(key)
    target=root/(key+".json.gz")
    ensure(entry and target.is_file() and not target.is_symlink() and target.stat().st_size<=LIMIT,
           "Нет запрошенной библиотеки MY E3")
    ensure(type(entry["size"]) is int and 0<entry["size"]<=LIMIT,"Размер библиотеки вне границ")
    contents=_decode(entry["sha256"],entry["size"],target.read_bytes())
    ensure(contents.get("section")==key and contents.get("counts")==entry.get("counts"),"Несовпадение раздела")
    return contents


def pins(row):
    data=row.get("data",{})
    term=data.get("term")
    ports=data.get("ports",{})
    parts=ports.get("pins") or data.get("pins") or []
    labels=[]
    def add(v):
        if v is not None and str(v).strip() and str(v) not in labels:
            labels.append(str(v))
    for pin in parts:
        if isinstance(pin,dict):
            add(pin.get("id"))
        elif isinstance(pin,list) and pin:
            add(pin[0])
        elif isinstance(pin,str):
            add(pin)
    if isinstance(term,list) and all(isinstance(x,(str,int))for x in term):
        for x in term:
            add(x)
    groups=[]
    # Keep a common movable contact together. Never expand a quantity into invented pin names.
    for g in ports.get("contact_groups",[]):
        common,nc,no=map(g.get,("common_pin","nc","no"))
        if common and (nc or no):
            groups.append([common,nc,no])
    if not groups:
        raw=data.get("groups") or (term.get("группы",[]) if isinstance(term,dict) else [])
        for g in raw:
            if isinstance(g,list) and len(g)==3 and g[0] and (g[1] or g[2]):
                groups.append(g)
    for group in groups:
        for k in group:
            add(k)
    return dict(terminals=labels,groups=groups)


def enrich(card):
    drawings=BY_PART.get(card.get("article"),SYMBOLS.get(card.get("kind"),[]))
    return dict(card,**pins(card),related=drawings,specs=specs(card))


def view(local=False):
    stock=pack("project" if local else "equipment")
    cards=[enrich(r)for r in stock["cards"]]
    return dict(stock,cards=cards,local=local)


def inline(include):
    ensure(include in ("common","local","off"),"Недопустимый состав библиотек")
    if include=="off":
        return ""
    def script(key,value):
        raw=canonical(value).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
        return f'<script type="application/json" id="atlas-{key}">{raw}</script>'
    return script("catalog",view(include=="local")) + script("symbols",pack("symbols"))


def page(rows,offset,limit):
    ensure(type(offset)is int and offset>=0 and type(limit)is int and 1<=limit<=100,"Порция от 1 до 100")
    return dict(total=len(rows),offset=offset,more=len(rows)>offset+limit,rows=rows[offset:offset+limit])


def lookup(section="parts",local=False,query="",category="",key="",profile="",offset=0,limit=20):
    ensure(section in MATRIX or section=="profiles","Неизвестный раздел")
    if section=="symbols":
        dataset=pack("symbols")
    else:
        ensure(local or section in ("parts","sets"),"Раздел доступен в локальной библиотеке")
        dataset=pack("project" if local else "equipment")
    if section=="profiles":
        source=[dict(id=k,positions=len(g["items"]),ends=len(g["pins"]),unknown_ends=g["unknown_ends"])
                for k,g in dataset["profiles"].items()]
    elif section in ("positions","pins"):
        ensure(profile in dataset["profiles"],"Выберите строку из profiles")
        source=dataset["profiles"][profile][MATRIX[section]]
    else:
        source=dataset[MATRIX[section]]
    ensure(not profile or section in ("positions","pins"),"profile применим к positions и pins")
    tokens=query.lower().replace("ё","е").split()
    records=[]
    for z in source:
        if isinstance(z,list):
            z=dict(zip(("tag","pin","net","mark","source","description","side"),z))
        if key and key not in (z.get("id"),z.get("tag"),z.get("article")):
            continue
        if category and category not in (z.get(k) for k in ("family","kind","scope","status","model","result")):
            continue
        if tokens:
            body=" ".join(str(v)for k,v in z.items()if k not in ("image","draw","box","continuity","origins"))
            compact=body.lower().replace("ё","е")
            if not all(t in compact for t in tokens):
                continue
        if section=="parts":
            z=enrich(z)
        if not key:
            z={k:v for k,v in z.items() if k not in ("image","data","draw","media","angles","params",
                                                    "continuity","source","refs","adjust","box","test","specs")}
        elif section=="examples":
            z={k:v for k,v in z.items() if k!="image"}
        records.append(z)
    return dict(section=section,library=dataset["section"],read_only=True,
                **page(records,offset,limit))


OPS={"eq":operator.eq, "ge":operator.ge, "le":operator.le, "gt":operator.gt, "lt":operator.lt}



# Only spelling variants of the same unit. No implicit scaling, DC/AC or rating conversions.
UNIT_NAMES = {"А":"A","мА":"mA","В":"V","мВ":"mV","мс":"ms","с":"s","Вт":"W","Гц":"Hz",
              "кА":"kA","шт.":"шт","мм":"mm","А·ч":"Ah","°С":"°C","Ом":"Ω","В·А":"VA"}
DROP_CLASSES=("PROJECT","ASSUME","ASSUMED_HIGH","SET","SETTING")
BREAKER_RATING=("rated","rated_A","nominal_a","rated_current","In","In_A")


def property_name(kind,key,unit):
    if kind in ("BREAKER","MCB","MCCB") and key in BREAKER_RATING and unit=="A":
        return "rated"
    if kind in ("SUPPLY","PSU") and key=="nominal_a" and unit=="A":
        return "output_current"
    return key


def specs(card):
    data=card.get("data") or {}
    rows=[]
    def put(name,unit,source,value=None,low=None,high=None):
        if not name or not unit or source in DROP_CLASSES:
            return
        unit=UNIT_NAMES.get(unit,unit)
        valid=lambda n:type(n) in (float,int) and math.isfinite(n)
        v=dict(property=property_name(card["kind"],name,unit),raw=name,unit=unit,basis=source)
        if valid(value):
            rows.append(dict(v,value=value))
        elif valid(low) and valid(high) and low<=high:
            rows.append(dict(v,min=low,max=high))
    for z in data.get("parameters",[]):
        put(z["property"],z.get("unit"),z.get("class"),z.get("value"),z.get("min"),z.get("max"))
    a=data.get("characteristics")
    if isinstance(a,dict):
        for name,pair in a.items():
            if isinstance(pair,list) and len(pair)>=2 and isinstance(pair[1],str):
                put(name,pair[1],pair[2] if len(pair)>2 else "CARD",pair[0])
    for name in ("width","height","depth","mass_kg","ma_typ","operate_typ_ms","release_typ_ms"):
        if name in data:
            unit="ms" if name.endswith("_ms") else "mA" if name=="ma_typ" else "kg" if name=="mass_kg" else "mm"
            put(name,unit,"CARD",data[name])
    # A card explicitly rated AC/DC includes each of the two supply types.
    # The source label remains visible, and the reverse conversion is not allowed.
    rows.extend([dict(v,unit=unit,original_unit=v["unit"]) for v in rows
                 if v["unit"]=="V AC/DC" for unit in ("V AC","V DC")])
    return rows


def evaluate(card, criteria, members=None):
    reasons=[]
    def add(field,state,detail):
        reasons.append(dict(field=field,state=state,detail=detail))
    for item in criteria:
        name,unit,op,value=(item[k]for k in ("property","unit","op","value"))
        unit=UNIT_NAMES.get(unit,unit)
        name=property_name(card["kind"],name,unit)
        values=[p for p in card["specs"] if p["property"]==name and p["unit"]==unit
                and (("min" in p)==(op=="contains"))]
        distinct={(p.get("value"),p.get("min"),p.get("max")) for p in values}
        if len(distinct)!=1:
            add(name,"unknown","Нет однозначного значения в единице "+unit)
        else:
            z=values[0]
            interval=op=="contains"
            ok=z["min"]<=value<=z["max"] if interval else OPS[op](z["value"],value)
            add(name,"match" if ok else "miss",dict(actual=[z["min"],z["max"]] if interval else z["value"],
                unit=unit,op=op,target=value,source_class=z["basis"],original=z["raw"],
                original_unit=z.get("original_unit",unit)))
    if members:
        available=Counter()
        invalid=False
        seen=set()
        for common,nc,no in card["groups"]:
            group=[str(pin) for pin in (common,nc,no) if pin]
            if len(group)!=len(set(group)) or seen.intersection(group):
                invalid=True
            seen.update(group)
            available["CO" if nc and no else "NC" if nc else "NO"]+=1
        # A change-over contact is one movable part even if both throws appear in the source.
        shortage=sum(max(members.get(t,0)-available[t],0) for t in ("NO","NC"))
        fit=shortage+members.get("CO",0)<=available["CO"]
        state="unknown" if invalid or not available else "match" if fit else "miss"
        detail=dict(available=dict(available),required=members,shared_terminal=invalid)
        add("contact_groups",state,detail)
    state="miss" if any(r["state"]=="miss" for r in reasons) else (
        "unknown" if any(r["state"]=="unknown" for r in reasons) else "match")
    return dict(id=card["id"],article=card.get("article"),kind=card["kind"],title=card["title"],
                state=state,reasons=reasons)


def select(category,criteria=None,contacts=None,local=False,offset=0,limit=20):
    ensure(criteria or contacts,"Задайте числовое условие или требуемые группы")
    if contacts is not None:
        fields(contacts,[],("NO","NC","CO"))
        ensure(all(type(n) is int and 0<=n<=999 for n in contacts.values()) and sum(contacts.values())>0,
               "Задайте количество контактных групп")
    candidates=[card for card in view(local)["cards"] if card["kind"]==category]
    ensure(candidates,"Неизвестный класс оборудования")
    rows=[evaluate(card,criteria or [],contacts) for card in candidates]
    rows.sort(key=lambda row:(("match","unknown","miss").index(row["state"]),row["id"]))
    return dict(read_only=True,scope="Сопоставлены только заданные свойства. Проверка применения остаётся отдельно.",
                counts=dict(Counter(row["state"] for row in rows)),**page(rows,offset,limit))

"""Recalculate all timings from matched processes. No connection to an external model."""
from pathlib import Path
import hashlib, json, re, sys
from collections import Counter
from statistics import median
from math import ceil
from random import Random
def pct(arr,q):return sorted(arr)[max(0,ceil(q*len(arr))-1)]
def describe(v):
 assert len(v)>0 and all(type(i)in(int,float)and i>=0 for i in v)
 return dict(n=len(v),median=round(median(v),4),p90=round(pct(v,.9),4),min=round(min(v),4),max=round(max(v),4))
def pairs(a,b,steps=10000):
 assert len(a)==len(b)and min(a)>0
 delta=lambda s,t:100*(1-median(t)/median(s))
 rng=Random(136)
 boot=[]
 for _ in range(steps):
  ix=rng.choices(range(len(a)),k=len(a))
  boot.append(delta([a[i]for i in ix],[b[i]for i in ix]))
 boot.sort()
 ci=[round(boot[ceil(len(boot)*p)-1],2)for p in (.025,.975)]
 new=describe(b);base=describe(a)
 return dict(old=base,new=new,gain=round(delta(a,b),2),ci=ci,wins=sum(aa>bb for aa,bb in zip(a,b)),gate=bool(len(a)>=20 and delta(a,b)>=15 and ci[0]>0 and pct(b,.9)<=1.1*pct(a,.9)))

def metrics(observations):
    by = {}
    for v in observations:
        key = v["slot"], v["arm"]
        assert key not in by and len(v["readings"]) == 2
        cold, warm = v["readings"]
        assert [cold["phase"], warm["phase"]] == ["first", "repeat"]
        assert v["ready"] > 0 and all(o["ms"] > 0 and o["toolText"] == o["tx"] + o["rx"] and
            o["requestBytes"] > 0 and o["requestJsonTokens"] > 0 for o in (cold,warm))
        assert abs(cold["total"] - cold["ms"] - v["ready"]) < .01
        assert abs(warm["total"] - warm["ms"]) < .01
        by[key] = dict(start=v["ready"], first=cold["ms"], repeat=warm["ms"],
            withStartup=cold["total"], mean=(cold["ms"]+warm["ms"])/2,
            cycle=cold["total"]+warm["ms"], tools=(cold["toolText"]+warm["toolText"])/2,
            payload=(cold["requestJsonTokens"]+warm["requestJsonTokens"])/2)
    return by

def series(obj, kind):
    rows = obj["records"]
    arms = "abcde" if kind=="kns" else "abce"
    assert len(rows)==20*len(arms)
    index = {(v["slot"],v["arm"]):v for v in rows}
    answers=set()
    for i in range(20):
        seq = "".join(arms[(i+x)%5] for x in (0,1,4,2,3)) if kind=="kns" else ("abec","bcae","ceba","eacb")[i%4]
        if kind=="kns" and (i//5)%2:
            seq=seq[::-1]
        for pos,arm in enumerate(seq):
            row=index[(i,arm)]
            assert row["pos"] == pos
            for o in row["readings"]:
                assert o["requests"] == ((3 if kind=="kns" else 12) if arm=="a" else 2)
                assert re.fullmatch(r"[0-9a-f]{64}",o["answer"])
                answers.add(o["answer"])
                if kind=="kns":
                    assert o["verified"] == 4 and o["proof"]==obj["catalog"]
                else:
                    assert o["verified"]==11 and o["last"] and o["rows"]>0 and o["mcpBytes"]>0
    assert len(answers)==1 and obj["failed"]==0
    by=metrics(rows)
    def sample(a,k):
        return [by[(i,a)][k] for i in range(20)]
    out={}
    for key in by[(0,"a")]:
        out[key]=dict(arms={a:describe(sample(a,key)) for a in arms})
        if key in ("first","repeat","withStartup","cycle","mean","start"):
            out[key]["change"]=pairs(sample("e",key),sample("c",key))
    return out

def catalog(obj):
    rows=obj["rows"]
    assert len(rows)==20 and obj["expected"]==["networkx","rapidfuzz","openpyxl","ImportExcel","iconv-lite","ajv","decimal.js","yaml"]
    for i,row in enumerate(rows):
        assert row["order"] == ("ba" if i%2 else "ab")
        for key in ("operation","batch","sequential","parallel"):
            for a in "ab":
                b=row[a][key]
                assert len(b["warm"])==6 and min(b["warm"])>0 and b["first"]>0
                assert b["names"]==(["table.check"] if key=="operation" else obj["expected"])
                assert b["hash"]==rows[0][a][key]["hash"]
                assert row[a]["sequential"]["hash"]==row[a]["parallel"]["hash"]
    return {k:pairs(*[[median(row[a][k]["warm"]) for row in rows] for a in "ab"])
            for k in ("operation","batch","sequential","parallel")}

def recalc(record):
    assert not record["inference"]
    assert record["kns"]["cli"]==record["pages"]["cli"]
    return {"search":catalog(record["search"]),**{n:series(record[n],n) for n in ("kns","pages")}}

def verify():
    if not __debug__: raise RuntimeError("Run without -O")
    root=Path(__file__).resolve().parents[1]
    obj=json.loads((root/"evidence/benchmarks-139.json").read_bytes())
    assert obj["inventory"]==hashlib.sha256((root/"inventory.json").read_bytes()).hexdigest()
    assert obj["method"]==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    assert recalc(obj)==obj["statistics"]
    return obj["statistics"]

if __name__=="__main__":
    result=verify()
    for name in ("kns","pages"):
        print(name, {k:(result[name][k]["change"]["gain"],result[name][k]["change"]["ci"]) for k in ("first","repeat","withStartup","cycle")})
    print("Search",result["search"]["batch"])

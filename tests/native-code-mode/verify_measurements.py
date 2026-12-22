"""Пересчитать сравнения 1.0.7 без сети, модели, Codex или рабочего профиля."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import math
import random
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
PACKAGE = "918377d9299439cfc58fb42fa96910258e478557624fa3c545e97302b43ae599"
EXPECTED = {
    "short": ["direct", "parallel", "cell"],
    "bundle": ["direct", "parallel", "cell"],
    "server-kns": ["direct", "cell"],
    "server-e7": ["direct", "cell", "reduced"],
    "desktop-kns": ["direct", "cell"],
    "desktop-e7": ["direct", "reduced"],
    "versions-kns": ["old", "new"],
    "versions-e7": ["old", "new"],
    "cli-kns": ["stock", "stockcell", "direct", "previous", "cell"],
    "cli-e7": ["stock", "stockcell", "direct", "previous", "cell"],
}
PAIR = {
    "short": [("direct","cell"), ("parallel","cell")],
    "bundle": [("direct","cell"), ("parallel","cell")],
    "server-kns": [("direct","cell")],
    "server-e7": [("direct","cell"), ("direct","reduced"), ("cell","reduced")],
    "desktop-kns": [("direct","cell")],
    "desktop-e7": [("direct","reduced")],
    "versions-kns": [("old","new")],
    "versions-e7": [("old","new")],
}
for family in ("cli-kns","cli-e7"):
    PAIR[family] = [("stock","stockcell"), ("stock","cell"), ("stockcell","cell"),
                    ("direct","cell"), ("previous","cell")]


def require(test, label):
    if not test:
        raise ValueError("Не пройдена проверка " + label)


def is_hash(val):
    return isinstance(val, str) and re.fullmatch("[a-f0-9]{64}", val) is not None


def interval(gains, key):
    # Paired bootstrap. Keep the second visit to a live process with the first.
    if key in ("short", "bundle"):
        rng = random.Random(4373)
        draws = (rng.choices(range(10), k=10) for _ in range(50000))
    elif key.startswith("cli-"):
        rng = random.Random(2741598)
        draws = (rng.choices(range(20), k=20) for _ in range(50000))
    else:
        rng = random.Random(10720261222)
        draws = ([rng.randrange(10) for _ in range(10)] for _ in range(50000))
    if key.startswith("cli-"):
        vals = sorted(statistics.median(gains[i] for i in draw) for draw in draws)
    else:
        vals = sorted(statistics.median(gains[2*i+j] for i in draw for j in (0,1)) for draw in draws)
    return vals[1249], vals[48749]


def compare(a,b,key):
    dif = [1-y/x for x,y in zip(a,b,strict=True)]
    lo,hi = interval(dif,key)
    med = statistics.median
    p,q = sorted(a)[17],sorted(b)[17]
    gain = med(dif)
    quotient = 1 - med(b)/med(a)
    qualifies = gain >= .15 and lo > 0 and q/p <= 1.10
    return dict(before=round(med(a),3),after=round(med(b),3),
        before90=round(p,3),after90=round(q,3),gain=round(100*gain,3),
        ratioGain=round(100*quotient,3),lo=round(100*lo,3),hi=round(100*hi,3),
        p90Change=round(100*(q/p-1),3),wins=sum(i>0 for i in dif),
        paired=qualifies,conservative=qualifies and quotient>=.15)


def load_data(payload):
    require(payload["inventory"] == PACKAGE, "описи Native 1.0.7")
    require(payload["inference"] is False and payload["tokens"] is None, "границ измерений")
    require(payload["version"]=="1.0.7" and not payload["failed"], "версии и полноты")
    require(set(payload["groups"])==set(EXPECTED), "перечня сценариев")
    total=0
    series={}
    for key,arms in EXPECTED.items():
        src=payload["groups"][key]
        require(set(src["arms"])==set(arms) and is_hash(src["source"]),key)
        facts=set()
        cols={}
        seen=set()
        processes=set()
        for name in arms:
            rows=src["arms"][name]
            require(len(rows)==20,key+" / 20 запусков")
            for n,r in enumerate(rows):
                require(r["index"]==n and r["ok"] is True,key+" / порядок")
                require(r["temp"]==("cold" if key.startswith("cli-") or n%2==0 else "warm"),key+" / прогрев")
                require(math.isfinite(r["ms"]) and r["ms"]>0 and r["requests"]>=2,key+" / время")
                require(is_hash(r["verified"]) and is_hash(r["receipt"]),key+" / квитанция")
                require(r["receipt"] not in seen,key+" / повторная квитанция")
                seen.add(r["receipt"])
                require(is_hash(r["trace"]),key+" / идентификатор источника")
                if key.startswith("cli-") or n%2==0:
                    require(r["trace"] not in processes,key+" / разные процессы")
                    processes.add(r["trace"])
                else:
                    require(r["trace"]==rows[n-1]["trace"],key+" / повтор в том же процессе")
                facts.add(r["verified"])
                if key.startswith("desktop-"):
                    require(r["widget"] is True and r["frames"]>=15 and r["changes"]==0,key+" / кадры")
                if key.startswith("cli-"):
                    require(r["position"] in range(1,6),key+" / позиция")
                if key.endswith("kns"):
                    require(r["calls"]==4,key+" / вызовы КНС")
                if key.endswith("e7"):
                    require(r["calls"]==(2 if name=="reduced" or key=="versions-e7" else 11),key+" / части Э7")
                if key in ("short","bundle"):
                    require(r["calls"]==(5 if key=="bundle" else 1),key+" / число вызовов")
            if key.startswith("cli-"):
                require(Counter(r["position"] for r in rows)==Counter({i:4 for i in range(1,6)}),key+" / порядок CLI")
            total+=len(rows)
            cols[name]=[r["ms"] for r in rows]
        require(len(facts)==1,key+" / идентичность результата")
        if key.startswith("cli-"):
            for n in range(20):
                require({src["arms"][arm][n]["position"] for arm in arms}==set(range(1,6)),key+" / перестановка")
        series[key]=cols
    require(total==580,"размера набора")
    return series


def recalculate(data):
    series=load_data(data)
    result={}
    for key,cols in series.items():
        for first,last in PAIR[key]:
            name="/".join((key,first,last))
            result[name]=compare(cols[first],cols[last],key)
    require(len(result)==22,"числа сравнений")
    return result


def main():
    payload=json.loads((HERE/"measurements-1.0.7.json").read_bytes())
    catalog=HERE/"kit/evidence/inventory-107.json"
    if catalog.is_file():
        require(hashlib.sha256(catalog.read_bytes()).hexdigest()==PACKAGE,"измеренной версии 1.0.7")
    result=recalculate(payload)
    require(result==payload["statistics"],"парного интервала и сводки")
    print("Проверено 580 наблюдений, 22 сравнения. Новых вызовов модели нет.")
    for key,v in result.items():
        print(f"{key:34} {v['gain']:7.2f}%  [{v['lo']:6.2f}, {v['hi']:6.2f}]  p90 {v['p90Change']:+7.2f}%  "
              +("порог пройден" if v["conservative"] else "ускорение не заявлено"))


if __name__=="__main__":
    main()

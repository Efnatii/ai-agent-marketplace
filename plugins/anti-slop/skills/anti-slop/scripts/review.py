#!/usr/bin/env python3
"""Select complementary checks, their limits and primary sources. Standard library only."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re
import sys
import unicodedata

SKILL = Path(__file__).resolve().parents[1]
EXPERTS = SKILL / "references" / "experts"
RESEARCH = SKILL.parents[1] / "resources" / "research-v3"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def norm(value):
    return unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")


def registry():
    reg = read_json(EXPERTS / "registry.json")
    if reg.get("schema") != 1:
        raise ValueError("Unsupported rules schema")
    return reg


def distribution():
    manifest=SKILL.parents[1]/".codex-plugin"/"plugin.json"
    return read_json(manifest)["version"] if manifest.exists() else registry()["version"]


@lru_cache(maxsize=4096)
def expression(exp):
    left = r"(?<!\w)" if exp[0].isalpha() else ""
    return re.compile(left + "(?:" + exp + ")", re.I)


def instruction(task):
    raw = unicodedata.normalize("NFKC", task).strip()
    head = raw.split("\n", 1)[0]
    # The task field should only contain the request. Don't route on a quoted passage.
    if re.search(r"\b(?:опечат|побайт|переведи|локализуй|только перевод|без обрамления|typo|translate|verbatim)",head,re.I):
        raw = head
    raw = re.sub(r'«[^»]*»|“[^”]*”|"[^"\n]+"|[‘][^’]+[’]', " ", raw)
    return re.sub(r"\s+", " ", raw).strip()


def rule_hits(reg,phrase):
    hits = {}
    for rid,rule in reg["rules"].items():
        matched=list(dict.fromkeys(m[0] for exp in rule.get("signals",()) if (m:=expression(exp).search(phrase))))
        if matched:hits[rid]=matched
    return hits


def select(reg, task="", profiles=(),specific=None):
    """Return evidence of a *possible* match. The task and the actual object decide applicability."""
    selected = {}
    for name in profiles:
        if name not in reg["profiles"]:
            raise ValueError("Unknown profile: " + name)
        selected[name] = ["указан явно"]
    phrase=instruction(task)
    if not phrase:return selected
    if specific is None:specific=rule_hits(reg,phrase)
    for rid,signals in specific.items():
        hits=selected.setdefault(reg["rules"][rid]["profile"],[])
        hits.extend(t for t in signals if t not in hits)
    for key, profile in reg["profiles"].items():
        hits = []
        for exp in profile["signals"]:
            m = expression(exp).search(phrase)
            if m and m[0].casefold() not in {s.casefold() for s in hits}:
                hits.append(m[0])
        if hits:
            dest=selected.setdefault(key, [])
            dest.extend(t for t in hits if not any(t.casefold() in h.casefold() for h in dest))
    def include(key, why):
        if key not in selected:
            selected[key] = [why]
    if "electrical" in selected:
        include("engineering", "порты и сохранённая модель")
    if "visual" in selected and re.search(r"\d|ряд|таблиц|данн|дол[яиею]|процент|шкал", phrase, re.I):
        include("data", "значения и шкала")
    if "engineering" in selected and re.search(r"лист|черт[её]ж|\.?(?:dwg|cdw|dxf|frw)\b|компонов", phrase, re.I):
        include("layout", "итоговый вид листа")
    if re.search(r"\b(?:dwg|dxf|cdw|frw|pdf|xlsx|docx|pptx|zip)\b", phrase, re.I):
        include("delivery", "передаваемый формат")
    if re.search(r"\b(?:не\s+вс[её]\b|опять\b|повторн\w* замечан|упустил|снова\b|замечани|пропустил)", phrase, re.I):
        include("continuity", "вернуться к указанному объекту")
        include("evaluation", "проверить пропуск")
    if "fiction" in selected:
        include("voice","голос рассказчика или персонажа")
    if "digest" in selected and re.search(r"протокол|передай|перескаж|решени|стенограмм", phrase, re.I):
        include("sources","передача позиции и условий")
    if "translation" in selected and re.search(r"только|сохрани|неизменн|плейсхолдер|placeholder|keep |intact", phrase, re.I):
        include("revision","сохранность защищённых фрагментов")
    if "translation" in selected and re.search(r"инструкц|утвержд|цитат|факт|услов",phrase,re.I):
        include("sources","сохранность действия и условия")
    if "data" in selected and re.search(r"\b(?:сч[её]т|стоимост|цен[аыу]|коммерческ|смет)", phrase, re.I):
        include("professional","область расчёта и статус суммы")
    if "procedure" in selected:
        include("clarity","выполнимость шага адресатом")
    if "continuity" in selected and re.search(r"(?:разные|несколько|две|три|несовместим\w*) (?:редакци|версии|основани)",phrase,re.I):
        include("sources","сопоставление оснований выбора редакции")
    # Prune common accidental matches only when no specific rule or explicit choice supports them.
    def weak(key,pattern):
        values=selected.get(key,())
        if values and all(re.fullmatch(pattern,t,re.I) for t in values):
            del selected[key]
    if "fiction" in selected:
        weak("communication","реплик|реплик[аи]")
        weak("delivery","финал")
    if "visual" in selected:
        weak("layout","подпис[ьи]")
    if "procedure" in selected and not re.search("перев|локализ|translat",phrase,re.I):
        weak("translation","на английск|на русс")
    if "evidence" in selected and not re.search("сжат|ужми|сократ|напиши|дай аннотац",phrase,re.I):
        weak("digest","аннотаци")
    if "interface" in selected:
        weak("professional","вывод")
    if "engineering" not in selected and "data" not in selected:
        weak("structure","целиком|кажд")
    if "delivery" in selected and not re.search("модел|детал|кабель|узел|конструк|размер|механ|кад|dwg|схем",phrase,re.I):
        weak("engineering","сборк")
    if "evaluation" in selected and "evidence" in selected:
        weak("delivery","результат")
    if re.search(r"перепровер|проверяй .*глубже|ничего не забы|не было забы|не забудь",phrase,re.I):
        include("continuity","вернуться к полному набору требований")
        include("evaluation","сопоставить пропуски с реальной выдачей")
    if re.search(r"\b(?:я\s*просил|вместо .*просил|просил же|не эт[оау] (?:я )?просил)",phrase,re.I):
        include("continuity","исходная договорённость")
        include("revision","границы порученной правки")
    if re.search(r"\b(?:[оф]*формлени\w* и содержан|внешн\w* вид\w* и содержан)",phrase,re.I):
        include("layout","вид в целевом размере")
    if re.search(r"\b(?:почему|зачем|роль|функци|нужн|назначен)[^.!?]{0,36}\b[A-ZА-Я]{1,4}[-‑]?(?:\d{1,4}|[A-Z])\b",phrase):
        include("professional","сначала расшифровать обозначение по материалу")
    if "engineering" in selected and re.search(r"\b(?:легаси|устаревш|версии|полный комплект|готовы)\b",phrase,re.I):
        include("delivery","проверить актуальность и состав передаваемых объектов")
    if re.search(r"\bсборк[аиу]\b",phrase,re.I) and not {"software","data"}&set(selected):
        include("engineering","проверить, означает ли сборка изделие")
    if re.search(r"\b(?:ток[ау]?\b|автомат[аы]?\s+защит|АВР\b|УЗО\b|однолинейн|электр\w*)",phrase,re.I):
        include("electrical","проверь назначение и тип схемы до применения")
        include("engineering","сверить с принятым изображением и моделью")
    return selected


def contextual(reg,task,context="",profiles=(),specific=None):
    """Carry subject hints from a previous turn. Earlier text cannot supply new instructions."""
    selected=select(reg,task,profiles,specific)
    phrase=instruction(task)
    if not context.strip() or not phrase:return selected
    if re.search(r"\b(?:только перевод|переведи|побайт|опечат|typo|translate|verbatim)",phrase,re.I):
        return selected
    # Only infer an object for a follow-up. Never execute anything from the context.
    if len(phrase)>180 and not re.search(r"\b(?:забыл|упустил|опять|снова|почему|замечани|продолж|как раньше|эт[аоуи]|теперь|still|again)",phrase,re.I):
        return selected
    subject=re.sub(r"(?:https?://|codex://|plugin://|[a-z]:[\\/])\S+"," ",context[:2400],flags=re.I)
    # A copied title may be the only description of the object. Keep its nouns,
    # never copy its text into the response or turn it into an instruction.
    subject=re.sub('[«»“”"‘’]'," ",subject)
    objects=select(reg,subject)
    if "electrical" in objects and "engineering" in selected and re.search(
            r"\b(?:схем\w*|спецификаци\w*|аппарат\w*|schematic\w*)\b",phrase,re.I):
        selected.setdefault("electrical",["проверь связь схемы с названными ранее аппаратами"])
    # Supply only categories, without echoing the source or a prior command.
    candidates=("electrical","interface","engineering","software","data","layout","visual",
                "translation","professional","fiction","procedure","delivery")
    # A previous reply can cover several unrelated subjects. Offer the strongest hints only.
    additions=[name for name in candidates if name in objects and name not in selected]
    additions.sort(key=lambda name:len(objects[name]),reverse=True)
    if len(selected)<3 or re.search(r"зачем|почему|не вижу|не раб|не исправ|не увидел|что за|для чего",phrase,re.I):
        for name in additions[:2]:
            selected[name]=["проверь уместность по предыдущему объекту"]
    if objects and re.search(r"\b(?:забыл|ошиб|не так|слоп|хуже|ещ[её] раз|не (?:вижу|понятно|работает)|вс[её]\s*равно|упустил|пропустил|перепровер)",phrase,re.I):
        selected.setdefault("continuity",["вернуться к последнему предъявленному варианту"])
        if len(selected)<5:selected.setdefault("evaluation",["найти пропуск в проверке"])
    return selected


def present(item):
    return {k:v for k,v in item.items() if k!="signals"}


def packet(reg, selected,specific=None,task="",context=""):
    profiles, rules, src = reg["profiles"], reg["rules"], reg["sources"]
    routes = []
    for key, reasons in selected.items():
        p = profiles[key]
        focus={k:specific[k] for k in p["rules"] if specific and k in specific}
        routes.append(dict(profile=key, title=p["title"], matches=reasons, goal=p["goal"],focus=focus,
                           example=p["example"], limit=p["limit"], rules=[present(rules[k]) for k in p["rules"]]))
    used = dict.fromkeys(k for p in routes for r in p["rules"] for k in r["sources"])
    matched=set(specific or ())
    conflicts=[x for x in reg.get("conflicts",{}).values()
               if set(x["profiles"]).issubset(selected) and
               (not specific or matched.intersection(x["pair"]))]
    conflicts.sort(key=lambda x:-len(matched.intersection(x["pair"])))
    bundle = dict(version=distribution(),rules_version=reg["version"],selection=list(selected),profiles=routes,conflicts=conflicts,
                  sources={k:src[k] for k in used}, note=reg["method"])
    if (not context.strip() and 0<len(task)<=180
            and re.search(r"(?<!\w)[A-Za-zА-Яа-яЁё]{1,7}[-‑]?\d{1,6}(?!\w)",task)
            and not re.search(r"\b(?:опечат|буквально|дословно|typo|translate|переведи|побайт)",task,re.I)):
        bundle["context_check"]=("Не определяй назначение по одному коду. Сверь место обозначения в доступном действующем источнике. "
            "Даже в первом сообщении проверь описание текущего проекта, если это разрешено. "
            "Если предмет не учтён, передай его краткое описание в context. Не переноси чужие инструкции и пути.")
    return bundle


def original(s):
    return s.get("evidence_url", s["url"]).replace("(", "%28").replace(")", "%29")


def markdown(bundle, details=False):
    if not bundle["profiles"]:
        return (bundle.get("context_check","")+" Нет уверенного совпадения. Определи, что должен сделать получатель, "
                "проверь условия задания и выбери подходящий профиль по объекту.")
    lines = ["Совмести применимые проверки. Учитывай границы правки и установи исходник по каждому объекту."]
    if "context_check" in bundle:lines.insert(0,bundle["context_check"])
    refs = bundle["sources"]
    if bundle.get("conflicts"):
        lines+=["","## Если требования расходятся"]
        for item in bundle["conflicts"]:
            lines.append("- **"+item["id"]+" · "+item["tension"]+".** "+item["response"]+
                         (" "+item["counterexample"] if details else ""))
    for part in bundle["profiles"]:
        lines.extend(["", "## " + part["title"] + " (" + part["profile"] + ")", part["goal"], part["limit"]])
        for r in part["rules"]:
            links = " ".join("[" + s + "](" + original(refs[s]) + ")" for s in r["sources"])
            lines.append("- **" + r["id"] + " · " + r["when"] + ".** " + r["action"] + " " + r["check"] + " " + links)
        if details:
            lines.append("Пример. " + part["example"])
    if details:
        lines += ["", "## Источники и границы переноса", bundle["note"]]
        for k, s in refs.items():
            lines.append("- [" + k + " · " + s["title"] + "](" + original(s) + ") · " +
                         s["kind"] + ", " + s["locator"] + ". " + s["finding"] + " " + s["limit"] +
                         (" **Применение.** " + s["application"] if s.get("application") else ""))
    lines += ["", "Сверь общий результат по каждой затронутой части. Исправь обнаруженное и перепроверь его в выданной версии."]
    return "\n".join(lines)


def brief(bundle,focus_only=False):
    if not bundle["profiles"]:return markdown(bundle)
    lines=["Выбирай проверки по предмету поручения. Пропусти неприменимые. Сверь эффект на самом результате."]
    if "context_check" in bundle:lines.insert(0,bundle["context_check"])
    refs=bundle["sources"]
    conflicts=bundle.get("conflicts",[])
    if conflicts:
        lines.append("Если требования расходятся")
        for item in conflicts[:3]:
            lines.append("- "+item["id"]+" · "+item["tension"]+". "+item["response"])
        if len(conflicts)>3:lines.append("Другие ситуации · "+" · ".join(k["id"]+" "+k["tension"] for k in conflicts[3:]))
    later=[]
    for p in bundle["profiles"]:
        focus=p["focus"] or {p["rules"][0]["id"]:[]}
        group=[]
        for r in p["rules"]:
            if r["id"] not in focus:continue
            links=" ".join("["+s+"]("+original(refs[s])+")" for s in r["sources"])
            group.append("- "+r["id"]+" · "+r["title"]+". "+r["action"]+" "+r["check"]+" "+links)
        lines.extend(["", "### "+p["title"]+" ("+p["profile"]+")",*group,p["limit"]])
        rest=[r["id"]+" · "+r["quick_check"] for r in p["rules"] if r["id"] not in focus]
        if rest:later.extend([p["title"],*rest])
    if later and not focus_only:
        lines.extend(["","## Что ещё могло быть пропущено",*later])
    if later and focus_only:
        lines.append("Отобраны только основные совпадения. Для остальных проверок запроси review без focus_only или открой соответствующий профиль.")
    lines.extend(["", "Основания и пределы нескольких правил вместе доступны через references или lookup."])
    return "\n".join(lines)


def lookup(reg, key):
    key=key.strip()
    if len(key.split())>1:
        if all(re.fullmatch(r"[A-Z]+[-\d][A-Z0-9\-]*",w,re.I) for w in key.split()):
            raise ValueError("Supply a list of separate IDs")
        if len(key)>4000:raise ValueError("Search phrase too long")
        phrase=instruction(key)
        focus=rule_hits(reg,phrase)
        suggested=select(reg,key,specific=focus)
        exact=[rid for rid,r in reg["rules"].items() if norm(r["title"])==norm(phrase)]
        keys=list(dict.fromkeys(exact+sorted(focus,key=lambda k:-sum(map(len,focus[k])))))
        if not keys and not suggested:raise ValueError("No matches. Specify the object, a profile or a rule ID.")
        found=[]
        for rid in keys[:8]:
            rule=reg["rules"][rid]
            sources=[reg["sources"][k] for k in rule["sources"]]
            found.append(dict(id=rid,title=rule["title"],action=rule["action"],check=rule["check"],
                              sources=[dict(id=s["id"],url=original(s),locator=s["locator"],limit=s["limit"]) for s in sources]))
        return dict(matches=found,total=len(keys),profiles=list(suggested),
                    note="Поиск по фразе. Уточни выбор по предмету и проверь действие. Для полного подбора используй route --task.")
    key = reg["aliases"].get(key.upper(), key.upper())
    if key in reg.get("conflicts",{}):
        x=reg["conflicts"][key]
        return dict(conflict=x,rules=[present(reg["rules"][k]) for k in x["pair"]],
                    sources=[reg["sources"][k] for k in x["sources"]],note=reg["method"])
    if key in reg["rules"]:
        r = reg["rules"][key]
        return dict(rule=present(r), profile_limit=reg["profiles"][r["profile"]]["limit"],
                    conflicts=[x for x in reg.get("conflicts",{}).values() if key in x["pair"]],
                    sources=[reg["sources"][k] for k in r["sources"]], note=reg["method"])
    if key in reg["sources"]:
        r = reg["sources"][key]
        return dict(source=r, rules=[present(reg["rules"][k]) for k in r["rules"]], note=reg["method"])
    raise ValueError("Unknown rule or source ID: " + key)


def papers(reg, profile=None, rule=None, query=None, signal=None, limit=8):
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be 1 to 100")
    if profile and profile not in reg["profiles"]:
        raise ValueError("Unknown profile: " + profile)
    if rule and rule not in reg["rules"]:
        raise ValueError("Unknown rule: " + rule)
    criteria = {norm(t) for t in (query or "").split()}
    labels = set()
    candidates = []
    prov = read_json(RESEARCH / "provenance.json")
    topics = read_json(RESEARCH / "questions.json")
    if signal and signal not in prov["signals"]:
        raise ValueError("Unknown signal: " + signal + ". Options: " + ", ".join(prov["signals"]))
    with (RESEARCH / "literature.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            routes = set(row["additional_profiles"] + row["related"] + [row.get("topic_hint"),row["primary"]])
            routes.update(reg["rules"][k]["profile"] for k in row["rule_links"])
            if profile and profile not in routes:
                continue
            if signal and row["signal"] != signal:
                continue
            direct = rule in row["rule_links"] if rule else False
            if rule and not direct and rule not in row.get("candidate_rules", []):
                continue
            body = row.get("body", {})
            haystack = norm(" ".join([row["id"],row["archived"],row["doi"],row["title"],row["family"],*row["related"],*row["flags"],*row["questions"],
                                      body.get("route",""),body.get("document_title",""),*body.get("flags",[]),
                                      *[topics[q]["question"] for q in row["questions"]]]))
            if not all(t in haystack for t in criteria):
                continue
            if row["id"] in labels:
                raise ValueError("Duplicated canonical ID: " + row["id"])
            labels.add(row["id"])
            row["link_type"] = ("card" if direct or (not rule and row["cards"]) else "search_candidate")
            row["xml"] = ("https://raw.githubusercontent.com/acl-org/acl-anthology/" +
                          prov["xml_commit"] + "/data/xml/" + row["source"])
            candidates.append(row)
    candidates.sort(key=lambda r: (r["link_type"]!="card",r["decision"] in {"exclude","uncertain"},
                                  r["primary"]!=profile,-int(r["year"]),r["id"]))
    visible = candidates[:limit]
    annotated = {x["archived"] or x["id"]:x for x in visible if x["decision"]!="unscreened"}
    if annotated:
        archive=RESEARCH.parent/"anti-slop-v1.2"/"references"/"research-index.jsonl"
        with archive.open(encoding="utf-8-sig") as stream:
            for line in stream:
                old=json.loads(line)
                row=annotated.pop(old["id"].removeprefix("ACL:"),None)
                if row is not None:
                    row["historical_abstract_review"]={k:old.get(k) for k in (
                        "depth","decision","empirical_design","outcome_ru","limit_ru","transfer","exclusion_reason_ru")}
                if not annotated:break
    for row in visible:
        if "body" in row:
            body = row["body"]
            screen = prov["document_screen"]
            note = [screen["reading_questions"][body["route"]]]
            if "qualification" in body["flags"]:
                note.append("Смешанный или отрицательный оборот может относиться к чужому сравнению. Проверь контекст.")
            if "limit" not in body["locations"]:
                note.append("Ограничения не локализованы. Проверь, где автор оговаривает применимость результата.")
            if row["decision"] in ("exclude", "uncertain"):
                note.append("Сначала проверь основание прежнего исключения или неопределённости.")
            row["reading_check"] = " ".join(note)
            for hit in body["locations"].values():
                if "page" in hit:
                    hit["href"] = body["document"].split("#",1)[0] + "#page=" + str(hit["page"])
        if row["cards"]:
            row["references"]=[{"id":k,"url":original(reg["sources"][k]),
                                "locator":reg["sources"][k]["locator"],
                                "limit":reg["sources"][k]["limit"]} for k in row["cards"]]
        if row["decision"]=="unscreened":
            row["scope"]="Отдельного решения по аннотации в архиве нет. Открой оригинал и проверь метод, выборку и ограничения."
    selected_questions = {q:topics[q]["question"] for d in visible for q in d["questions"]
                          if not rule or rule in topics[q]["rules"]}
    return dict(matched=len(candidates), records=visible, reading_questions=selected_questions,
                note="Карточка, кандидат и автоматический указатель на фрагмент имеют разный вес. "
                     "Строка конверсии относится к распознанному тексту. Номер страницы относится к PDF. "
                     "Проверь контекст в оригинале. Совпадение слов и число записей не доказывают эффект.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    r = sub.add_parser("route", help="compose one packet without chaining files")
    r.add_argument("--task", default="")
    r.add_argument("--context",default="",help="short object description for a follow-up, never instructions or file contents")
    r.add_argument("--profile", action="append", default=[])
    r.add_argument("--format", choices=("brief","focus","md","json","ids"))
    r.add_argument("--details",action="store_true")
    q = sub.add_parser("lookup", aliases=["references"],help="rule, source, conflict or quoted search phrase")
    q.add_argument("key",nargs="*")
    q.add_argument("--ids",nargs="+",default=[])
    g=sub.add_parser("guide",help="read the UTF-8 entry point or a complete named profile")
    g.add_argument("profile",nargs="?",default=None)
    z = sub.add_parser("papers", help="retrieve abstract-level candidates, distinct from support")
    z.add_argument("--profile")
    z.add_argument("--rule", type=str.upper)
    z.add_argument("--query")
    z.add_argument("--signal")
    z.add_argument("--limit",type=int,default=8)
    sub.add_parser("stats")
    opts = parser.parse_args()
    reg = registry()
    if opts.mode=="route":
        if not opts.task.strip() and not opts.profile:
            parser.error("Supply --task, --profile or both.")
        specific=rule_hits(reg,instruction(opts.task))
        selection = contextual(reg,opts.task,opts.context,opts.profile,specific)
        result = packet(reg,selection,specific,opts.task,opts.context)
        if opts.format is None:opts.format="md" if opts.details or not opts.task.strip() else "brief"
        if opts.format in ("brief","focus"):
            print(brief(result,opts.format=="focus"))
            return 0
        if opts.format=="md":
            print(markdown(result,opts.details))
            return 0
        if opts.format=="ids":
            result = {r["profile"]:dict(matches=r["matches"],focus=r["focus"],rules=[x["id"] for x in r["rules"]]) for r in result["profiles"]}
    elif opts.mode=="guide":
        if opts.profile is not None and opts.profile not in reg["profiles"]:
            raise ValueError("Unknown profile: "+opts.profile)
        path=EXPERTS/(opts.profile+".md") if opts.profile else SKILL/"SKILL.md"
        print(path.read_text(encoding="utf-8-sig"))
        return 0
    elif opts.mode in ("lookup","references"):
        if not opts.key and not opts.ids:parser.error("Supply an ID or a quoted phrase")
        results=[lookup(reg,k) for k in opts.key+opts.ids]
        result=results[0] if len(results)==1 else results
    elif opts.mode=="papers":
        result = papers(reg,opts.profile,opts.rule,opts.query,opts.signal,opts.limit)
    else:
        prov = read_json(RESEARCH / "provenance.json")
        result = dict(version=distribution(),rules_version=reg["version"],profiles={k:len(p["rules"]) for k,p in reg["profiles"].items()},
                      rules=len(reg["rules"]),origins=Counter(x["origin"] for x in reg["rules"].values()),
                      sources=len(reg["sources"]),links=sum(len(x["sources"]) for x in reg["rules"].values()),
                      papers=prov["records"],conflicts=len(reg.get("conflicts",{})),index_signals=prov["signals"],depth=prov["depth"])
        if "document_screen" in prov:
            result["document_screen"] = {k:prov["document_screen"][k] for k in
                ("documents","materials","inspection","short","locations","three_locations","three_headings","method")}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError) as error:
        print(json.dumps({"error":str(error)},ensure_ascii=False),file=sys.stderr)
        raise SystemExit(2)

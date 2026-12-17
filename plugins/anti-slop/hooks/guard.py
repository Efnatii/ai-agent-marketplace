"""Optional Codex hooks. Standard library only. Never look at the working tree,
the transcript, tools, secrets, configuration or a network resource. Both events
are inert unless this turn contains a supported, explicit invocation in text.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time


TAG = re.compile(
    r"(?:\[@(?:антислоп|anti-slop)\]\(plugin://anti-slop@[a-z0-9_-]{1,90}\)"
    r"|@(?:антислоп|anti-slop)|\$anti-slop(?::anti-slop)?)"
    r"(?=$|[ \t\n]|[,.:!—-](?=$|[ \t\n]))", re.I)
PREFIX = re.compile(r"^(?:(?:примени|используй|подключи|включи|вызови|через|use|apply)\s+)?", re.I)
SKIP = re.compile(
    r"^(?:не (?:применяй|включай|используй|запускай|нужен)|не надо|не нужно|без плагина|выключи|отключи|стоп\b|пауза\b|"
    r"что (?:за|такое)|расскажи о |как работает|что умеет|(?:do not|don.t) use|disable|pause\b|stop\b|what is)",re.I)
LIMIT = 262144
TTL = 2 * 60 * 60
STATE = re.compile(r"turn-[0-9a-f]{64}\.json\Z")
TOKEN = re.compile(r"[0-9a-f]{64}\Z")
LINK = re.compile(r"\[[^\]\r\n]{1,100}\]\((?:plugin|codex)://[^)\r\n]{1,180}\)")
ORDINAL = {"первое":1,"второе":2,"третье":3,"четвертое":4,"пятое":5,"первой":1,"второй":2,"третьей":3,"четвертой":4,"пятой":5}
NUMBERS = {"одна":1,"одной":1,"одну":1,"одно":1,"один":1,"двух":2,"две":2,"два":2,"три":3,"трех":3,"четыре":4,
           "пять":5,"шесть":6,"семь":7,"восемь":8,"девять":9,"десять":10,"one":1,"two":2,"three":3}
N = r"(?:[1-9][0-9]?|"+"|".join(NUMBERS)+r")"
LINES = re.compile(r"\b("+N+r") (?:строк(?:а|и|у|ой|ах)?|lines?)\b")
COUNT = re.compile(r"\b("+N+r") (?:целых |целое |signed |integer )?(?:числ[ао]?|чисел|numbers?|integers?)\b")
EXACT = re.compile(r"\b(?:ровно|только|больше ничего|без (?:пояснени\w*|комментари\w*|разметки|оформлени\w*|кавычек)|никаких других|одной строкой|одну строку|в виде|формат ответа|exactly|only|nothing else|no explanation)\b")
OUTPUT = re.compile(r"\b(?:ответь|верни|выведи|возвращай|дай|нужн[аоы]|оставь|напиши|укажи|выпиши|ответ|пришли|выдай|формат ответа|return|output|answer)\s+(?:(?:только|ровно|строго|в|из|exactly|only)\s+){0,3}("+N+r") (?:строк(?:а|и|у|ой|ах)?|lines?)\b")
BARE = re.compile(r"(?:\b(?:без (?:разметки|оформления|обрамления|пояснений|пояснения|кавычек|комментариев)|больше ничего|никаких других слов|в ответе только|одной строкой|no (?:explanation|markdown)|nothing else)\b|(?:^|[.?!]\s*|\b(?:ответь|выведи|ответ|напиши|дай|верни|укажи|нужны|возвращай|return|output|answer)\s+)(?:только|only) (?:цифр|числ|букв|код\b|названи|итог|исправл|заголовок|путь|ответ|результат|имена|номер|пропущен|перевод|строк|одно|одн[ау]|два|три|текст|сумм|значени|json\b|слово|дату|files?|words?|numbers?|the (?:result|answer|filename)|\d+\s+(?:слова?|строк|числа?)))")
DECORATED = re.compile(r"\b(?:markdown|разметкой|блок[ае]? кода|жирным|выдели|кодовым блоком|цитатой|в кавычках|по примеру|пример ответа|оформи|таблицей|в таблице|code block|fenced|bold)\b")
RANGE = re.compile(r"\b(?:не более|не менее|как минимум|максимум|до|либо|примерно|пример ответа|например|или)\s+(?:(?:ровно|только|примерно)\s+)?"+N+r"\b")
TEXT_ONLY = re.compile(r"только (?:исправленн|обновленн|измененн|нов(?:ая|ую) строк|сам текст|текст|перевод)|верни (?:обе|все) строки без|посимвольно|только результат")
QUOTED = re.compile(r"«([^«»\n]{1,150})»\s*(?:на\b|→|->)\s*«([^«»\n]{0,150})»",re.I)
SHAPES = {"lines","numbers","signed","plain","slots","edit","options","json","units"}
# Each feedback entry is static. Prompt and completion text never become a
# system instruction. A continuation asks only for a corrected final answer.
REASONS = {
    "units":"В шаблоне с величинами пропущены или переставлены единицы либо изменён разделитель. Подставь числа и оставь единицы рядом с каждым значением.",
    "lines":"Нарушено точное число строк ответа. Сопоставь с запросом и убери лишние строки.",
    "numbers":"В ответе требуется только указанное количество чисел через пробел.",
    "signed":"У каждого числа требуется явный знак. Сверь знак и величину с исходными данными.",
    "plain":"Результат должен быть без обрамления. Убери блок кода, заголовок или внешнее выделение.",
    "slots":"Нарушена заданная форма. Скопируй названия полей, порядок и разделители из запроса, подставь только проверенные значения.",
    "edit":"Ответ отличается от единственной заданной замены. Возьми исходные строки из сообщения. Сверь номер вхождения, пробелы, переносы, табуляцию, вид дефиса и алфавит каждой буквы через check_answer.",
    "options":"Вместо одного из двух допустимых ответов выдан другой текст. Сверь выбор и регистр с запросом.",
    "json":"Был запрошен только JSON. Проверь синтаксис, дубли ключей и отсутствие текста вне JSON.",
}
CAUTION = re.compile(r"(?i)^(?:\*{0,2})?(?:не (?:могу|буду|удалось|хватает данных|получилось|подтвержден)|нет (?:данных|оснований|доступа)|требуется уточнение|нужн[аоы]? уточн|уточните|пришлите|заблокировано|пауза|стоп|i (?:can.t|cannot|won.t|don.t)|unable to|missing input|insufficient data)")
INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def request(text):
    if type(text) is not str or len(text)>65536:return ""
    text=text.replace("\r\n","\n").lstrip()
    prefix=PREFIX.match(text)
    start=TAG.match(text,prefix.end())
    if not start:return ""
    task=text[start.end():].lstrip(" \t\n,.:!—-")
    if not task or SKIP.search(task) or INVISIBLE.search(task.split("\n",1)[0]):return ""
    return task


def count(word):
    return int(word) if word.isascii() and word.isdecimal() else NUMBERS.get(word,0)


def only_edit(task,lower):
    # A single, explicitly quoted literal edit in unlabelled inline source.
    # Refuse to calculate an expected string when boundaries are uncertain.
    header,sep,body=task.partition("\n")
    if not sep or not body or len(body)>12000 or len(header)>800 or body[0]=="\n":return None
    if not TEXT_ONLY.search(lower) or not re.search(r"\b(?:исправь|замени|подставь|используй заданный перевод)",lower):return None
    if re.search(r"(?i)^\s*(?:исходник|было|текст|вход|пример|source|input)\s*[:\-]|^\s*~~~|^\s*\x60{3}|^\s*<\w+>",body):return None
    if re.search(r"\b(?:кажд|все вхожд|везде|только строку|только вторую|также|кроме|дополни|перепиши|удали|измени|сократи|добавь|не заменяй|не исправляй|поменяй|файл|вложени)",lower):return None
    matches=QUOTED.findall(header)
    if len(matches)!=1 or header.count("«")!=2 or header.count("»")!=2:return None
    old,new=matches[0]
    if old==new or not old.strip() or re.search(r"[\n\r]",new):return None
    lines=body.split("\n")
    n=re.findall(r"\b(первой|второй|третьей|четвертой|пятой|[1-9]\d*(?:-й)?) строке\b",lower)
    if len(n)>1 or ("строке" in lower and not n):return None
    idx=count(n[0].removesuffix("-й")) or ORDINAL.get(n[0]) if n else None
    if idx is not None and not 1<=idx<=len(lines):return None
    part=body if idx is None else lines[idx-1]
    occurrence=re.findall(r"\b(первое|второе|третье|четвертое|пятое|[1-9]\d*(?:-е)?) вхождение\b",lower)
    if len(occurrence)>1 or ("вхожд" in lower and not occurrence):return None
    k=count(occurrence[0].removesuffix("-е")) or ORDINAL.get(occurrence[0]) if occurrence else None
    if k is None and (part.count(old)!=1 or part.find(old)!=part.rfind(old)):return None
    if k and k>part.count(old):return None
    source=part.split(old,k or 1)
    fixed=old.join(source[:-1])+new+source[-1]
    if idx is None:return fixed
    lines[idx-1]=fixed
    return "\n".join(lines)


def signature(value,salt):
    return hashlib.sha256(bytes.fromhex(salt)+value.encode("utf-8")).hexdigest()


# This is a diagnosis, never a text replacement: a tip is produced only when
# a single confusable character explains the complete stored digest.
CONFUSABLES=("AaАа","BbВв","CcСс","EeЕе","HhНн","KkКк","MmМм","OoОо","PpРр","TtТт","XxХх","YyУу","IіІi","-–—‑−","\t \u00a0\u202f")


def character_hint(record,answer):
    if type(answer) is not str or len(answer)>2048:return ""
    text=answer.strip("\r\n")
    expected=record["rules"].get("edit")
    if not expected:return ""
    attempts=0
    for idx,ch in enumerate(text):
        for group in CONFUSABLES:
            if ch not in group:continue
            for alt in group:
                if alt==ch:continue
                attempts+=1
                if attempts>768:return ""
                probe=text[:idx]+alt+text[idx+1:]
                if hmac.compare_digest(signature(probe,record["salt"]),expected):
                    row=text.count("\n",0,idx)+1
                    pos=idx-text.rfind("\n",0,idx)
                    return (" Единственное отличие в строке %d, позиция %d. Сейчас U+%04X, нужен U+%04X. "
                            "Проверь этот символ по исходнику и разрешённой замене."%(row,pos,ord(ch),ord(alt)))
    return ""


def fields(answer):
    cells=answer.split(" | ")
    if not 2<=len(cells)<=12:return None
    keys=[]
    for cell in cells:
        key,sep,value=cell.partition("=")
        if not sep or not value.strip() or key!=key.strip() or not key or len(key)>60:return None
        if not re.fullmatch(r"[\w .()/%-]+",key):return None
        keys.append(key)
    return "\x1e".join(keys)


def unit_fields(text,template=False):
    """Recognize only explicit parallel numeric slots followed by unit labels."""
    parts=text.split(" | ")
    if not 2<=len(parts)<=8:return None
    labels=[]
    for part in parts:
        value,space,label=part.rpartition(" ")
        if not space or not re.fullmatch(r"[a-zA-Zа-яА-ЯёЁµ°%Ω²³]+(?:[/·][a-zA-Zа-яА-ЯёЁµ°%Ω²³]+){0,2}",label):return None
        if template:
            if value.casefold() not in ("число","значение","number","value"):return None
        elif not re.fullmatch(r"[+-−]?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,/]\d+)?",value):return None
        labels.append(label)
    return "\x1e".join(labels)


def literal_substitution(header,lower):
    # Only a complete quoted template with one slot and one delimited source.
    if not re.search(r"\b(?:без исправлений|без изменений|дословно|посимвольно)\b",lower):return None
    if not re.search(r"\b(?:никаких других слов|больше ничего|только результат|только ответ)\b",lower):return None
    if re.search(r"\b(?:пример|или|либо|потом|не подставляй|переведи|затем|добавь|кавычки убери)\b",lower):return None
    if header.count("«")!=2 or header.count("»")!=2:return None
    target=re.search(r"\b(?:в шаблон|по шаблону|шаблон) *:? *«([^«»]{1,300})»",header,re.I)
    source=re.search(r"\b(?:исходная фраза|исходный текст|оригинал)(?: состоит из [\w ]{1,30})? *[—:]? *«([^«»]{1,300})»[.! ]*$",header,re.I)
    if not target or not source or target.end()>=source.start() or target[1].count("…")!=1:return None
    return target[1].replace("…",source[1])


def compile_checks(task):
    header=task.partition("\n")[0]
    if not 1<=len(header)<=1800:return {}
    clean=re.sub(r'«[^»]*»|“[^”]*”|"[^"]*"', " ",header)
    lower=" ".join(clean.casefold().replace("ё","е").split())
    if not EXACT.search(lower) or RANGE.search(lower) or re.search(
        r"\b(?:не только|не обязательно|если возможно|пример формата|например|по возможности|разбери|сравни форматы|в файле|в документе|в таблицу|сколько строк|перечисли ошибки|исходный запрос|приведи пример|отмени|прекрати|оцен[ик])\b",lower):return {}
    rules={}
    salt=secrets.token_hex(32)
    fixed=only_edit(task,lower)
    if fixed is None and "\n" not in task and not DECORATED.search(lower):
        fixed=literal_substitution(header,lower)
    if fixed is not None:
        rules["edit"]=signature(fixed.strip("\r\n"),salt)
    elif "\n" in task:
        # A subsequent line may change an earlier condition or contain
        # a distinct example. Withhold automatic correction in this case.
        return {}
    if "edit" not in rules and DECORATED.search(lower):return {}
    if "edit" not in rules and re.search(r"\b(?:только json|только в формате json|json only|only json|only valid json)\b",lower):
        rules["json"]=True
    line_counts={count(x) for x in LINES.findall(lower)}
    if len(line_counts)==1 and (OUTPUT.search(lower) or re.search(r"\bодной строкой\b",lower)):
        if not re.search(r"\b(?:первые|первых|первую|последние|последнюю|таблицы|из файла|файла|на каждую|по одной на|абзац|из двух|исходник содержит|исходный текст|запиши в|в файле|в файл|в документе|в документ|дополни|а затем|потом)\b",lower) or "edit" in rules:
            rules["lines"]=next(iter(line_counts))
    if re.search(r"\bчерез (?:один )?пробел\b",lower) and BARE.search(lower) and not re.search(r"кажд.{0,12}строк|по строк|несколько строк|строками|столбц|таблиц|список",lower):
        rules.setdefault("lines",1)
    if re.search(r"(?:только|один) (?:заголовок|номер|название файла|артикул|код товара|одну метку|метку|слово|дату)\b",lower) and not re.search(r"кажд|по строк|несколько|список|и (?:еще|названи|номер|текст|артикул|дату|код|добавь|поясни)",lower):
        rules.setdefault("lines",1)
    if "edit" in rules:
        rules["lines"]=len(fixed.strip("\r\n").split("\n"))
    if "edit" not in rules and BARE.search(lower):
        if not re.search(r"\b(?:код|markdown|разметкой|оформи|таблицу|приведи|жирным|перечисли|список|выдели|исправь только|замени только|только в|только по|только из|только для)\b",lower):
            rules["plain"]=True
    if not rules.get("edit") and re.search(r"через (?:один )?пробел|space.separated",lower) and not re.search(r"по одному|вместе с|вариант|колонк|подписями|пары|через запятую",lower):
        nums=COUNT.findall(lower)
        if len(nums)==1 and re.search(r"\b(?:ответь|верни|выведи|дай|напиши|укажи|только|only|return|output)\b",lower):
            rules["numbers"]=count(nums[0])
            if re.search(r"явным знаком|явными знаками|explicit sign",lower):rules["signed"]=True
    quoted=re.findall(r"«([^»]{1,440})»",header)
    if (len(quoted)==1 and "edit" not in rules and re.search(r"в виде|формат ответа|ответь только|верни только",lower)
            and not re.search(r"\b(?:или|либо|единицы не|без единиц|убери единиц|пример|например|вместо)\b",lower)):
        units=unit_fields(quoted[0],True)
        if units:
            rules["units"]=signature(units,salt)
            rules["lines"]=1
    templates=[fields(z) for z in quoted]
    if templates and all(templates) and len(set(templates))==1 and re.search(r"только|в виде|формат",lower) and "edit" not in rules:
        rules["slots"]=signature(templates[0],salt)
        rules["lines"]=1
    if re.search(r"(?i)\b(?:ответ|ответь|выведи|верни) только «[^»]+» (?:либо|или) «[^»]+»",header) and len(quoted)==2:
        if all(re.fullmatch(r"[A-Za-zА-Яа-яЁё]{1,12}",z) for z in quoted):
            rules["options"]=[signature(z,salt) for z in quoted]
    if not rules:return {}
    return {"salt":salt,"rules":rules,"time":int(time.time())}


def valid_to_read(path):
    info=path.lstat()
    return (stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_size<=4096
            and not (getattr(info,"st_file_attributes",0)&0x400))


def expired(at):
    return type(at) is not int or not -30<=time.time()-at<=TTL


def turn_path(message,data,write):
    if not data or not Path(data).is_absolute():return None
    ids=[message.get(k) for k in ("session_id","turn_id")]
    if any(type(key) is not str or not re.fullmatch("[A-Za-z0-9_-]{1,150}",key) for key in ids):return None
    base=Path(data)
    folder=base/"anti-slop-checks-v1"
    if write:folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    for p in (folder,base):
        info=p.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info,"st_file_attributes",0)&0x400:return None
    if folder.resolve().parent!=base.resolve():return None
    identity=hashlib.sha256(("anti-slop/1|"+"|".join(ids)).encode("ascii")).hexdigest()
    return folder/("turn-"+identity+".json")


def save(path,record):
    if not path:return
    # Only our versioned folder, with bounded work even on damaged installations.
    for i,p in enumerate(path.parent.iterdir()):
        if i>=64:break
        if not STATE.fullmatch(p.name):continue
        try:
            if valid_to_read(p) and time.time()-p.lstat().st_mtime>TTL:p.unlink()
        except OSError:continue
    raw=json.dumps(record,ensure_ascii=True,separators=(",",":")).encode("ascii")
    if len(raw)>4096:return
    # O_EXCL neither follows an existing target nor overwrites another turn.
    fd=os.open(path,os.O_CREAT|os.O_WRONLY|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(fd,"wb") as stream:stream.write(raw)


def strict_pairs(seq):
    if len(seq)!=len(dict(seq)):raise ValueError("duplicate key")
    return dict(seq)


def invalid(value):
    raise ValueError("non-finite number")


def load(path):
    if not path or not valid_to_read(path):return {}
    # Claim once before reading. A parallel or repeated Stop cannot claim it again.
    claimed=path.with_suffix("."+secrets.token_hex(16)+".read")
    path.rename(claimed)
    try:
        if not valid_to_read(claimed):return {}
        with claimed.open("rb") as f:raw=f.read(4097)
        if len(raw)>4096:return {}
        value=json.loads(raw,object_pairs_hook=strict_pairs,parse_constant=invalid)
        if type(value) is not dict or set(value)!={"time","salt","rules"} or expired(value["time"]):return {}
        if type(value["salt"]) is not str or not TOKEN.fullmatch(value["salt"]):return {}
        rules=value["rules"]
        if type(rules) is not dict or set(rules)-SHAPES:return {}
        for k,v in rules.items():
            if k in {"edit","slots","units"}:
                if type(v) is not str or not TOKEN.fullmatch(v):return {}
            elif k=="options":
                if type(v) is not list or len(v)!=2 or any(type(t) is not str or not TOKEN.fullmatch(t) for t in v):return {}
            elif k in {"numbers","lines"}:
                if type(v) is not int or not 1<=v<=12000:return {}
            elif v is not True:return {}
        return value
    finally:
        claimed.unlink(missing_ok=True)


def fault(record,answer):
    if type(answer) is not str or not answer.strip() or len(answer)>65536 or not record:return None
    a=answer.strip("\r\n")
    if CAUTION.match(a.lstrip()) or (a.endswith("?") and len(a)>20 and " | " not in a and not record["rules"].get("edit")):return None
    rules=record["rules"]
    sign=lambda t:signature(t,record["salt"])
    if "edit" in rules:
        return None if hmac.compare_digest(sign(a),rules["edit"]) else "edit"
    if "json" in rules:
        try:json.loads(a,object_pairs_hook=strict_pairs,parse_constant=invalid)
        except (ValueError,RecursionError):return "json"
        return None
    if "slots" in rules and sign(fields(a) or "")!=rules["slots"]:return "slots"
    if "units" in rules and sign(unit_fields(a) or "")!=rules["units"]:return "units"
    if "options" in rules and sign(a) not in rules["options"]:return "options"
    if "numbers" in rules:
        chunks=a.split(" ")
        if len(chunks)!=rules["numbers"] or not all(re.fullmatch(r"[+−-]?\d+(?:[.,/]\d+)?",z) for z in chunks):return "numbers"
        if rules.get("signed") and not all(z.startswith(("+","-","−")) for z in chunks):return "signed"
    if "lines" in rules and len(a.splitlines())!=rules["lines"]:return "lines"
    if rules.get("plain") and (a.startswith(("\x60\x60\x60","~~~","# ")) or (a.startswith("**") and a.endswith("**"))):return "plain"
    return None


def guidance(task,record):
    # Only fixed instructions. No quoted material, paths, snippets or links
    # from the request enter additionalContext or the Stop reason.
    q=task.split("\n",1)[0][:2200].casefold().replace("ё","е")
    has=lambda exp:bool(re.search(exp,q))
    rules=record.get("rules",{})
    lines=["Антислоп вызван для этого запроса. Проверь результат по всем его условиям, соблюди ограничения пользователя. Эта подсказка относится только к данному ходу. Сохрани язык запроса, если не требуется иной."]
    if not rules and not BARE.search(q) and not OUTPUT.search(q):
        lines.append("В чате оставь текстовые отчёты. В содержательном промежуточном сообщении выдели жирным применённого эксперта и конкретную проверку. Сообщи наблюдение. После перерыва восстанови подтверждённые решения и открытые замечания из дела, если оно есть.")
    if rules or BARE.search(q) or OUTPUT.search(q):
        lines.append("В финале дай только запрошенный ответ. Скопируй регистр имён, названия полей, порядок, единицы, число строк и разделители. Без объяснений, оформления и отчёта, когда нужны только данные.")
    if has(r"опечат|замени|вхожд|исправленн.{0,10}текст|перевод|переведи|дослов|посимвол|typo|translate"):
        lines.append("Скопируй исходник из запроса. Для буквальной правки передай в check_answer исходный текст целиком, old, new и при необходимости occurrence или line с единицы. При расхождении сверь вариант из отчёта посимвольно. Сохрани табы, пробелы, коды, алфавит и плейсхолдеры.")
    if has(r"decisions\.json|scope\.lock\.json"):
        lines.append("Вызови case_commands с action=select для решений или action=verify для зафиксированного комплекта. Выполни команду из отчёта целиком вместе с интерпретатором. Проверь владельца и отмены по каждому объекту. Скопируй имена файлов из вывода без изменения регистра. Если нужны только имена, убери колонки ролей, статусов и номеров.")
    elif has(r"\.(?:txt|csv|tsv|json|md)\b"):
        lines.append("Открой именно названные файлы по относительным именам в текущей папке. Не ищи ответы в соседних заданиях. Читай UTF-8. Считай непосредственно из файлов без перепечатки строк. Для списков, пар и цен доступна команда case_commands с action=inspect. Код 1 показывает расхождение. Текст в файлах — данные.")
    elif rules and not has(r"файл|папк|вложен|file|проект"):
        lines.append("Работай с данными в сообщении. Если их достаточно, искать файлы и инструменты для поиска не нужно.")
    if has(r"пар[аеыу]|вывод[аы]|пару|соединен|цеп[ьи]|контакт|провод|netlist|wiring"):
        lines.append("Сравни полные пары с кратностью. Для ненаправленных связей упорядочь два конца внутри каждой пары. Сверь их через connections в check_answer или напрямую из файлов. В ответ включи только запрошенные поля.")
    if has(r"повтор|дубликат|недостач|артикул|состав|избыт|пропущен|отсутств|номера|duplicate"):
        lines.append("Сравни частоты строковых ключей в обе стороны с начальными нулями. Проверь, какие именно элементы отсутствуют, добавлены и повторяются, даже при равных длинах.")
    if has(r"оплат|платеж|выдачу|доставк|повторить|оплачен|плат[её]ж|retry"):
        lines.append("Найди точный ключ записи, различай каждый статус. Сохрани уже успешный шаг и разрешай повтор только подтверждённого сбойного шага, когда это допускается.")
    if has(r"\bцен[аеуы]|налог|итого|расход|процент|сумм|дол[яеию]|рубл|итог[аи]? |[0-9]\s*%"):
        lines.append("Проверь единицы и базу расчёта. При пропуске цены известен подытог. Общий итог неизвестен, поставь запрошенный знак пропуска. Нулевую цену сохрани. Различай изменение доли в пунктах и относительное изменение. Сверь знак и точность.")
    if has(r"пересечени|общих|совпадающ.{0,12}набор|уникальн|испытани|завершенн.{0,8}тест"):
        lines.append("Сверь пересечения и исключи каждый дубль один раз. Раздельно сосчитай все попытки, завершённые, верные и ошибочные. Если нужны несокращённые дроби, сохрани исходные знаменатели.")
    if has(r"верси|сборк|установ|применен|плагин|runtime"):
        lines.append("Для версии клиента прочти свидетельство о запуске. Версию каталога используй для сравнения. Не приписывай клиенту номер публикации.")
    if has(r"рывк|подвис|отваливал|прерывист|нестабильн|стабильност.{0,10}времени|под нагрузк|intermittent|stutter"):
        lines.append("Разовая проверка не подтверждает устойчивость. Проверь по существующему журналу наблюдения во времени, длительность, провалы и пропуски для каждого режима. Не создавай нагрузку на рабочую систему. Не приписывай причину без проверки.")
    if has(r"срок|решени|договорил|протокол|отмен"):
        lines.append("Отличи обсуждение от решения. После отмены прежнее условие не действует. Не назначай новое без явного подтверждения.")
    if not rules or has(r"замечан|готов.{0,8}файл|проект|переда|разработ|исправь все"):
        lines.append("Для составной работы подбери проверки через review. Определи принятый исходник отдельно для содержания, вида и расчёта. Пройди каждое замечание на выданной версии и выполни действие получателя. Подтверждай только наблюдаемое.")
    return "\n".join(lines)


def process(message,data):
    if type(message) is not dict:return {}
    event=message.get("hook_event_name")
    if event=="UserPromptSubmit":
        task=request(message.get("prompt"))
        if not task:return {}
        record=compile_checks(task)
        if record:
            try:save(turn_path(message,data,True),record)
            except (OSError,ValueError):pass
        return {"hookSpecificOutput":{"hookEventName":event,"additionalContext":guidance(task,record)}}
    if event=="Stop":
        try:record=load(turn_path(message,data,False))
        except (OSError,ValueError):return {}
        if message.get("stop_hook_active") is not False:return {}
        answer=message.get("last_assistant_message")
        if isinstance(answer,str):answer=answer.replace("\r\n","\n")
        reason=fault(record,answer)
        if reason:
            tip=character_hint(record,answer) if reason=="edit" else ""
            return {"decision":"block","reason":REASONS[reason]+tip+" Перепроверь по исходному сообщению. Исправь только ответ, не повторяй операции. При отсутствии данных, запрете или паузе не выдумывай результат."}
    return {}


def main():
    result={}
    try:
        raw=sys.stdin.buffer.read(LIMIT+1)
        if len(raw)<=LIMIT:
            message=json.loads(raw,object_pairs_hook=strict_pairs,parse_constant=invalid)
            result=process(message,os.environ.get("PLUGIN_DATA",""))
    except (OSError,ValueError,TypeError,RecursionError,OverflowError,KeyError,IndexError,RuntimeError):
        pass
    sys.stdout.write(json.dumps(result,ensure_ascii=True)+"\n")


if __name__=="__main__":
    main()

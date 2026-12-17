#!/usr/bin/env python3
"""Select complementary checks, their limits and primary sources. Standard library only."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from itertools import permutations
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
    raw = re.sub(r'\[[^]\n]{1,110}\]\((?:plugin:|codex:|[a-z]:[\\/])[^)\n]{1,500}\)'," ",raw,flags=re.I).strip()
    head = raw.split("\n", 1)[0]
    # The task field should only contain the request. Don't route on a quoted passage.
    if re.search(r"\b(?:опечат|побайт|переведи|локализуй|только перевод|без обрамления|typo|translate|verbatim|(?:первое|второе|третье) вхождение|замени только|только исправленный текст)",head,re.I):
        raw = head
    raw = re.sub(r"(?ms)^\s*(?:~~~|\x60{3}).*?(?:~~~|\x60{3}|\Z)", " ", raw)
    raw = re.sub(r"(?im)^\s*>\s*.*$", " ", raw)
    raw = re.sub(r'«[^»]*»|“[^”]*”|"[^"\n]+"|[‘][^’]+[’]', " ", raw)
    return re.sub(r"\s+", " ", raw).strip()


def rule_hits(reg,phrase):
    hits = {}
    for rid,rule in reg["rules"].items():
        matched=list(dict.fromkeys(m[0] for exp in rule.get("signals",()) if (m:=expression(exp).search(phrase))))
        if matched:hits[rid]=matched
    return hits


# Additional terms refine a rule only inside a relevant profile. A shared
# word alone (e.g. "контакт", "сумма" or "лист") must not decide the domain.
@lru_cache(maxsize=1)
def cues():
    return {rid:tuple(expression(exp) for exp in expressions)
            for rid,expressions in read_json(EXPERTS/"cues.json").items()}


@lru_cache(maxsize=1)
def tension_signals():
    raw=read_json(EXPERTS/"conflict-signals.json")
    return {cid:tuple(re.compile(r"(?<!\w)(?:"+exp+r")",re.I) for exp in expressions)
            for cid,expressions in raw.items()}


@lru_cache(maxsize=128)
def tensions(phrase):
    """A profile alone cannot justify an exception. All sides need separate text spans."""
    query=norm(phrase)
    ids=[]
    for cid,clauses in tension_signals().items():
        if not all(rx.search(query) for rx in clauses):continue
        for order in permutations(clauses):
            start=0
            for rx in order:
                hit=rx.search(query,start)
                if hit is None:break
                start=hit.end()
            else:
                ids.append(cid)
                break
    return tuple(ids)


# When several checks interact, identify the risk, then fetch the actual
# actions from the registry. Do not use task identifiers, paths or user data.
BRIDGES=(
    # The quantity is per object. Keep the denominator and check each location.
    (r"кажд\w* (?:файл|документ|лист|групп|источник|объект|позици)|per (?:file|group|sheet|item)",r"не менее|минимум|не меньше|число|количеств|\d+[\s+]*(?:проблем|замечан|нарушен|ошиб|правок)|at least|minimum","EV-10 DL-07"),
    (r"полн\w* (?:комплект|выпуск|пакет)|вс[еюх]+ (?:папк|материал|документ|файл|лист|таблиц)|везде|across all|entire set",r"отмети|пометк|правки|примечани|исправ|замечани|аналогич|образц|marked|correction","DL-07 CT-10"),
    (r"примечани|поля форм|комплект|бланк|подпис[ьи]|надпис|таблиц|caption|template",r"единообраз|подчеркив|интервал|стыковаться|рамк|оформ|отступ|fill in|typeset","LY-05"),
    (r"тайм.аут|доступност|интернет|vpn\b|связ[ьи]|сервер|автово+с?станов|соединени|подключени|network|remote",r"сбо|потер|выпал|завис|не сработа|падени|недоступ|разрыв|отруби|disconnect|failed|outage","SW-01 EV-07"),
    (r"формат\w* (?:а[0-5]|a[0-5])|таблиц|рабоч\w+ лист|чертеж|drawing sheet",r"разн\w+ задач|разн\w+ размер|одинаков\w* размер|рамк|масштаб|sheet size","LY-01 LY-05"),
    (r"лини[яию]|связанные элементы|переход|продолжени|обозн[а-я]+ цеп|circuit|net label",r"между лист|по листам|друг[а-я]+ лист|соседн[а-я]+ лист|следующ[а-я]+ лист|sheet boundary","EL-04"),
    (r"провода|проводк|межшкафн|клемм|wire list|cabling",r"комплектац|материал|закупк|спецификац|не учтен|отсутству|в количеств|bill of materials","DT-02 EL-05"),
    (r"подпис[ьи]|подписант|дата|реквизит|обязательн\w* пол|signature|date field",r"готов\w+ (?:форм|бланк)|исчезл|отсутству|вместе с датой|пропал|не заполн|blank|missing","PR-10"),
    (r"сравн|сопостав|расхожд|comparison|compare",r"критери|систем[а-я]* расчет|расчетн\w+ систем|базов\w+ вариант|baseline","EV-02"),
    (r"сравн|сопостав|расхожд|comparison|compare",r"пункт\w* требован|несколько критери|пропущен|requirements?","EV-01 DL-07"),
    (r"плейсхолдер|форматн\w+ (?:поле|строк)|шаблон\w*|строк\w* интерфейс|placeholder",r"перевод|локализ|язык|переведи|translation","TR-06 UX-01"),
    (r"выпис|укажи|покажи|таблиц|найти|трудно извлечь|не могу понять|where is",r"срок\w* (?:постав|для|изготовлен)|календарн\w* дн|поставка в|delivery date","PR-08 CO-01"),
    (r"отчет|подтверждени|доказательств|report",r"отсутствуют подтверждени|нет приложен|нет доказательств|нет подтвержден|не хватает подтверждени|не приложен|missing evidence","DL-01 DL-07"),
    (r"расчетн\w* систем|реализаци|исходн\w* систем|контрольн\w* значени|reference implementation",r"сравн|расхожд|перепров|модел|compare","ME-04 EV-02"),
    (r"отдельн\w* (?:пап|раздел|зада|урок)|по частям|кажд\w+ (?:глав|част|лист|задани)|per section",r"задани|сценари|опор|пояснени|объяснени|преподавател|lesson","SR-01"),
    (r"библиотечн|библиотек|назначенн\w* вход|исходн\w* набор|source library",r"потерян|утерян|пропал|не хватает|исчез|пропуст|missing|lost","CT-03"),
    (r"коэффициент|поправк|формул|ячейк|столбц|column",r"скрыт|не наход|не там|местоположен|удалил|не перенес|hidden","DT-06"),
    (r"предмет\w* требован|комплект требован|исходн\w* данн|главн\w* документ|requirements",r"подмен|чуж|заменил|друг[оа]|заменен|replaced","CT-01 CT-09"),
    (r"чекбокс|флажк|кнопк|панел|checkbox",r"перегру|постоянно вид|нагроможд|тесно|слиплись|clutter","UX-01 LY-04"),
    (r"не повторя|не перезапуск|не делай заново|без изменения|не пересобир|do not repeat",r"проверенн|пройден|принят|сделан|этап|ранее|уже|подтвержден|verified|completed","CT-08"),
    (r"потерян|пропал|отсутству|не все|не хватает|утерян|lost|missing",r"библиотек|фрагмент|исходник|вложен|изображени|чертеж|file set|library","CT-03"),
    (r"проверенн|действующ|последн|новые|latest|approved",r"заменен\w* стар|подмен|стар\w+ состав|прежн\w+ верси|stale|replaced by","CT-01 DL-05"),
    (r"детал|узл[аоы]|сопряжен|assembly|component",r"состав|заменен|свойств|экземпляр|стар[а-я]+ сборк|replaced|instance","ME-01"),
    (r"сократ|выжимк|сожми|резюме|summari[sz]|shorten",r"не потер|нельзя потер|обязательн|ключев|оставь услов|сохрани услов|must keep","SU-01"),
    (r"единиц|л/|км/|литр|в минуту|за час|расход\b|per second",r"за [0-9]|счетчик|пересчита|разделител|округл|десятичн|рассчита|calculate|convert","DT-03"),
    (r"табуляци|столбц|табличн|колонк|tsv\b",r"сохрани|не измен|строк|первое вхожд|ячейк|preserve|unchanged","DT-06"),
    (r"единиц|л/|км/|скорост|расход|объем|литр|км\b|минут|длительн|rate\b|conversion",r"за [0-9]|счетчик|за минут|пересчита|величин|за сек|рассчита|единиц|отношени|в час|per hour|per minute","GR-05 CO-06"),
    (r"стоимост|напряжен|нагрузк|температур|ток\b|допуск|параметр|voltage|temperature",r"расчет|провер|нагрузк|номинал|подходит|подбор|применимо|предел|tolerance|range","EN-06"),
    (r"действие|шаг|оплат|выдач|платеж|заказ|отправ|загруз|скач|касс|action|download|transaction",r"повторить|повторять|повтори\b|сбойн|транзакц|ошибк.{0,7}при|retry","CM-04 UX-04"),
    (r"голос|содержание|автор|припис|он сказал|утверждает|атрибуц|author",r"точно|пересказ|передай|атрибуц|исходн|без исправ|цитат|сообщил|report|attribute","SU-02 GR-01"),
    (r"перевод|переведи|локализ|translate|translation",r"носител|естествен|всю глав|документ целиком|весь текст|перечитай|fluency|idiomatic","TR-05"),
    (r"файл|приложен|спецификац|таблиц|чертеж|комплект|files|workbook",r"везде|готовност|зависим|заменено|исправле|связанные|одноврем|everywhere|all copies","DL-07 TX-02"),
    (r"лист|страниц|комплект|макет|архив|pdf|pages|sheets",r"номера|порядок|состав|пропущен|не хватает|утрачен|отсутств|index|missing","LY-05 DL-01"),
    (r"секци|раздел|заголов|записк|пункты|section|heading",r"порядок|пропущен|пропал|недост|отсутств|структур|missing","ST-01 PR-01"),
    (r"эксперимент|испытан|оценк|бенчмарк|тест|benchmark|trial",r"независим|пересечен|достов|уникальн|выборк|повторн|отличить|основани|distinct|sample","EV-10 EM-01"),
    (r"перев|translate|translation|локализ",r"услов|инструкц|запре|цитат|подтв|требован|истин|источник|fact|warning","GR-01 TR-01 TR-04"),
    (r"перев|translate|translation|локализ",r"абзац|соседн|смысл|контекст|фраза|слово|context|paragraph","TR-02"),
    (r"перев|translate|локализ",r"строк|плейсхолдер|кноп|экран|переменн|interface|placeholder","TR-06"),
    (r"пересказ|сводк|выжимк|обобщи|резюме|протокол|summary|summari",r"кто|фамили|автор|чуж|реплик|припис|решени|подтв|лишь|кажется|передал|attribut|speaker","SU-02 GR-01"),
    (r"пересказ|сводк|выжимк|сократ|резюме|протокол|summary|summari",r"только|никаких|не назыв|новых|источник|не дан|добав|убери|которых нет|нельзя|without|only","SU-03 GR-01"),
    (r"пересказ|сводк|выжимк|конспект|резюме|стенограмм|summary|summari",r"длинн|по частям|фрагмент|середин|главам|часов|томов|multi|long","SU-04"),
    (r"рассказ|герой|персонаж|роман|повествован|рассказчик|пьес|диалог|сцен[аыуе]|story|scene|fiction",r"продолж|напис|напиши|сочин|заверш|расскаж|передай|допиши|повест|знали|геро|реплик|write|tell|dialog","FI-02 VO-02"),
    (r"рассказ|повест|роман|истори[яю]|пьес|сюжет|story|fiction",r"закончен|целиком|сразу|само? |полноценн|готов|whole|finished","FI-08"),
    (r"сцен[аыуе]|рассказ|истори[яю]|реплик|story|scene",r"продолж|предыстор|темп|движени|начн|поступ|action|pacing|continue","FI-09"),
    (r"сцен[аыуе]|описан|рассказ|геро|story|description",r"детал|описан.{0,10}комнат|пейзаж|внешност|портрет|detail|imagery","FI-03"),
    (r"голос|манер|интонац|своими словами|как я|автор|voice|my style",r"сохрани|оставь|убери|отредак|не трог|keep|retain|preserve","VO-02 ED-02"),
    (r"обращен|письм|текст|выражен|то[нм] |шутк|joke|email",r"местн|стран[аеуы]|принято|культур|регион|уместн|языков|обыча|local|appropriate","VO-05"),
    (r"письм|запрос|сообщени|приглашен|адресат|email|message",r"когда|срок|куда|телефон|ответить|отправить|контакт|deadline|contact|address","CM-06"),
    (r"кнопк|нажа|диалог|окно|интерфейс|button|dialog",r"подтвержден|пропад|удалени|последстви|необратим|удалить|confirm|delet","CM-04 UX-04"),
    (r"процент|дол[яиюе]|пункт|основани.{0,6}сравн|percent|ratio",r"вырос|изменени|сравн|относител|единиц|баз|числа|минус|знак|rate|change","GR-05 DT-03 VD-01"),
    (r"график|столбц|диаграм|данны|диапазон|chart|graph",r"шкал|обрыв|визуальн|смещени|кодирован|ось|оси\b|столбц|axis|encoding|bar chart","VD-02"),
    (r"диаграм|цвет|контраст|график|серии|chart|colour|color",r"доступ|без цвет|зрени|не различ|различи|разобрат|зряч|дальтони|accessible|blind","VD-04"),
    (r"техническ|термин|нагрузк|инженер|заключени|мастер|техник|технолог|technical",r"понят|проще|простым|объясни|упрости|не специалист|plain|explain","PR-04 CO-03"),
    (r"действи|команд|режим|кнопк|инструкц|описани|steps|procedure",r"шаг|повторить|выполним|покажи как|нажми|можно выполнить|сделать|perform|step","CO-04"),
    (r"стандарт|ste.?100|техническ.{0,8}англ|упрощенн.{0,8}англ|simplified technical",r"инструкц|действи|операц|поряд|проверь|напиши|команд|сформул|write|instruction","STP-02 STP-05 CO-04"),
    (r"инструкци|документаци|справк|руководств|разработчик|manual|documentation",r"устар|актуал|первич|в сети|действующ|верси|уточни|обнови|latest|current","GR-04 GR-03"),
    (r"файл|вложен|отчет|документ|веб.страниц|письм|приложенн|attachment|document",r"команд|предлагает|требует|содер.{0,9}просьб|приказ|инструкции? внутри|настро[йе]|не выполня|исполн|instruct|prompt|command","SO-04"),
    (r"два|несколько|одинаков|оба|две|вариант|several|two",r"какой|выясн|назван|неясн|в виду|разн.{0,8}владел|уточн|which|ambiguous","CT-11"),
    (r"обознач|код|номер|посимвол|вхождение|пробел|букв|spacing|identifier|case.sensitive",r"опечат|сохрани|точно|строк|замен|исправ|дословно|правк|only|typo|verbatim","ED-02 PR-03"),
    (r"файл|источни|исходни|издани|решени|decisions\.json|source|approved",r"владел|принят|журнал|действует|выбор|выбра|пункт|ответствен|approved|owner","CT-01 SO-01"),
    (r"файл|чертеж|сборк|производств|заказчик|изготовител|assembly|drawing",r"чертеж|изготовител|проверенн|переда|изготовлен|завод|поставк|manufactur|drawing set","EN-12"),
    (r"стоимост|итог|сумм|смет|цена|рубл|invoice|estimate",r"пусто|известн|подтверд|дано|частичн|не указ|услов|без цен|статус|unknown|partial","DT-01 PR-02"),
    (r"расчет|основан|ставк|цен[ауеы]|параметр|риски|услови|решени|recommend",r"почему|рекоменду|сравн|выбер|выбор|довод|условиях|изменит|порог|аргумент|choose|trade.off","PR-05"),
    (r"архив|пакет|релиз|выпуск|верс|переда|package|release",r"контрольн.{0,8}сумм|протокол|хеш|свидетел|прошл|раньше|стар.{0,9}отчет|sha256|evidence","DL-05"),
    (r"продолж|возобнов|после сжат|resume|continu",r"актуальн|текущ|одну запись|состояни|статус|не потер|ветв|state|context","ST-02 CT-04"),
    (r"исследован|публикац|выборк|эксперимент|эффект|paper|study",r"объясня|гипотез|считают|именно|вызван|припис|причин|claim|caus","EM-04"),
    (r"исследован|выборк|лаборатори|эффект|эксперимент|study|experiment",r"основани|распростран|обещат|перен[ое]|разн.{0,8}услов|тот же|так же|обобщ|transfer|generaliz","EM-06"),
    (r"показател|качест|метрик|результат|принят|quality|metric",r"ухудш|снизил|упал|хуже|стоит ли|останов|переписыва|worse|stop","EV-06"),
    (r"приемк|испытан|практик|e2e|реально|принимал|тестирован|benchmark|test",r"реальн|сквозн|визуал|провер|пользоват|сценар|работа|действии|прохожд|фактич|отзыв|приемк|actual|visual","EV-03 DL-04"),
    (r"количеств|не менее|больше|минимум|сотн|тысяч|сколько|уникальн|число|at least|distinct",r"доказател|пример|ошибо|ошибк|случа|источник|замечан|вариант|исследован|evidence|example","EV-10"),
    (r"слоп|вода\b|канцеляр|шаблонн|многослов|лишн.{0,7}текст|бессмыслен|навязчив|boilerplate",r"убери|очист|почист|редак|текст|слов|фраз|слишком|много|пофикс|писать|что за|что это|зачем|clean|remove","ED-01 TX-01 ED-05"),
    (r"много|слов|писать|дубл|служебн|уже|опять|слишком|раньше|меньше|лишн|too much",r"текст|отчет|описани|фраз|писать|назван|дубли|зачем|сокра|пояснен|повтор|слово|description|words","TX-01 ED-05"),
    (r"не понимаю|непонят|не ясно|неясн|прост.{0,8}слов|что это|не понял|confusing|unclear",r"проблем|это|что|зачем|что с|как|в чем|почему|объясн|означа|why|how","CO-01 CO-02"),
    (r"визуал|оформлени|верстк|графическ|размер|компонов|вид[аеу]?\b|visual|layout",r"ошиб|провер|не менее|сравн|не так|приемк|проблем|посмотр|слишком|плохо|тест|покаж|check|inspect","LY-02 LY-03"),
    (r"плагин|окн|ui\b|приложени|интерфейс|расширени|вкладк|кнопк|виджет|widget|interface",r"ошибк|показ|значок|иконк|лишн|видн|не вижу|визуал|скрыт|отображ|icon|show","UX-01 UX-03"),
    (r"файл|модел|лист|вложен|чертеж|схем|архив|сборк|выдача|file|sheet",r"собер|выдай|полож|архив|комплект|финальн|добавлен|не все|забыл|состав|старые|легаси|готовы|zip\b|достав|package|final","DL-01 DL-02 CT-03"),
    (r"существующ|исходн|действующ|принят|готов.{0,8}уже|сохраненн|existing|original",r"схем|модел|чертеж|проект|детал|инженер|dwg|cdw|drawing|assembly","EN-01 CT-01"),
    (r"перенос|установ|поставить|импорт|установит|универсальн|на другом|install|deploy",r"плагин|маркетплейс|маркетплэйс|пакет|утилит|plugin|marketplace","SW-03"),
    (r"электр|схем|клем|шин[аеуы]|провод[аеуы]|электро|circuit|wire",r"точк|круж|заливк|контакт|пересеч|надпись|лини[ияю]|соедин|dot|contact","EL-03 EN-03"),
    (r"схем|шкаф|монтаж|автомат|сборк|панел|устройство|узел|клемм|device|assembly",r"специф|спек[ауи]|ведомост|перечень|комплектац|материал|детал|аппарат|состав|part list","EL-05 EN-05"),
    (r"цен[уыа]|срок|позици|артикул|специф|состав|список|поставк|код|csv|order",r"повтор|поставк|не хватает|недостач|избыт|отсутст|расхожд|лишн|совпа|пропуск|сверь состав|missing|extra","DT-02 DL-01"),
    (r"только|посимволь|дословн|verbatim|only",r"вхожден|строк|замен|опечат|перевод|скопиру|верни|ответ|edit|typo|translate|return", "ED-02 ED-03"),
    (r"сравни|свер|провер|состав|комплект|верни|учти|list|compare|count",r"ведущ|начальн.{0,5}нул|повтор|дубл|недостач|избыт|поставк|артикул|номера текст|duplicate|leading zero","DT-02"),
    (r"пар[аеыу]|парам|оба конца|связ|контакт|соединен|порт|вывод|connection|pair",r"направлен|порт|схем|цеп|вывод|концов|неориентир|соединен|сохраненн|terminal|wire|direction","EL-02 EN-03"),
    (r"решен|принят|утвержд|действует|согласован|исходни|отклон|decision|approved",r"файл|объект|лист|верси|сборк|редакц|владел|пакет|решени.{0,6}место|owner|revision|file","CT-01 CT-05"),
    (r"образц|оформлен|эталон|стил|принят|шаблон|template|reference",r"похож|оформ|макет|вид|таблиц|стил|лист|сетк|дизайн|пример|форма|размер|layout|style","CT-02 LY-01"),
    (r"откры|после сохран|просмотр|reopen|open",r"выдан|комплект|нативн|получател|файл|редакц|отказ|пользовател|file|artifact|model","DL-03 DL-04"),
    (r"загруж|работающ|обнов|установ|релиз|выпу|верси|loaded|version",r"компонент|плагин|сервис|клиент|маркетплейс|инструмент|mcp|app\b|каталог|plugin|runtime","SW-02 DL-06"),
    (r"цен|сумм|ставк|стоимост|оплат|смет|итог|amount|price",r"пуст|ноль|нулев|неизвест|не выясн|не найд|без цен|без стоим|blank|unknown|missing","DT-01 DT-08"),
    (r"смет|книг|таблиц|сумм|итог|расхожден|цены|invoice|amount",r"свер|копе|сравни|итог|расхожд|совпад|подтвержд|стоимост|total|match","DT-05"),
    (r"повтор|retry|повторить|ошибк|сбой|fail",r"оплат|оплачен|чек|транзакц|заказ|доставк|платеж|списан|charge|payment","CM-04 UX-04"),
    (r"первич|оригинал|материал|источник|истин|ссылк|source",r"чтен|откр|запрош|укажи|доказ|ссылайся|проверь|прочит|cite|verify","SO-01 GR-03"),
    (r"не все|опять|снова|пропуст|повторн|как принимал|already told|still wrong",r"замечан|провер|нашел|ошиб|исправ|сломал|откры|готов|review|fix","CT-07 EV-07"),
    (r"сжат|контекст|прерван|возобнов|продолж|resume|interrupt",r"ход|работ|чат|уже|эффект|последн|повтор|решени|запуск|run|turn","CT-04 CT-08"),
    (r"коммерческ|кп\b|смет|расчет|форм[аеуы]\b|счет(?:а|у|ом|ов)?\b|estimate|invoice",r"образц|показан|таблиц|раздел(?!ител)|пропуст|состав|колонк|учт|column|section","CT-02 DT-02 DT-06"),
    (r"оборудован|короб|рейк|модель|шкаф|сборк|кабел|enclosure|cable",r"размер|высот|привяз|монтаж|удал|ввод|срез|маршрут|длин|profile|position","ME-01 ME-02"),
    (r"клемм|схем|уго\b|соединен|механич|аппарат|контакт|circuit|terminal",r"отрисов|пунктир|рамк|лини|точк|контакт|пересечен|точек|crossing|dot","EL-03"),
    (r"подпис|текст|таблиц|лист|област|элемент|label|page",r"пусто|выравн|выров|смест|групп|размес|ширин|площад|разнесе|компон|align|spacing","LY-04"),
    (r"интерфейс|вывод|кнопк|панел|вкладк|карточк|widget|view",r"переполн|прокрут|ползун|фокус|скрыва|спрятан|съезж|scroll|hidden","UX-01 UX-02"),
    (r"задач|серии|прогон|бенчмарк|сравнен|оцен|испытан|тест|test|benchmark",r"общи|одинаков|уникальн|исключ|дубли|измерен|ошиб|не получен|ответ|результат|fail|duplicat","EV-05 EV-10"),
    (r"почему|зачем|что за|роль|функци|назначени|нужен|what is|purpose",r"[a-zа-я]{1,7}[-‑]?[0-9]{1,6}\b|уз[еа]л|элемент|аппарат|node|element","PR-08 CO-06"),
    (r"редакт|поправ|правк|стил|проверь|что измен|перепиш|вычита|edit",r"голос|автор|вариант|привыч|диалект|ритм|voice|idiom","VO-02 ED-04"),
    (r"художествен|книг|рассказ|роман|сказк|сцен|fiction|story",r"персонаж|геро|видит|знал|увидел|лиц[аое]|знает|говорит|перспектив|narrator|character","FI-02 FI-04"),
    (r"инструкци|по шагам|последовательн|instructions|steps",r"затем|нажа|провер|действи|сначала|кнопк|check|click","STP-01 CO-04"),
    (r"суммар|записк|протокол|стенограмм|срок|meeting|minutes",r"соглас|решени|отмен|обсуд|статус|отлож|выпиши|decision|agreed","SU-06 PR-02"),
)


# Explicit risk cues receive priority over coincidental matches. These are
# reusable conditions, never evidence that a fault actually occurred.
RISKS=(
    (r"(?:единообразн|нумерованн\w* спис\w* примечан|межстрочн\w* интервал|компоновк\w* примечан|consistent formatting)", "LY-05"),
    (r"(?:отме[тч]\w* пример|помет\w* (?:на|лишь|только|показыв)|во всем комплекте|кажд\w* замечани|замечани\w* (?:везде|ко всем)|везде должн|вс[ею] (?:пометки|замечания|правки)|each comment|marked examples)", "DL-07 CT-10"),
    (r"(?:не так (?:как|реализ|сдела)|не (?:то|так),? что (?:я )?(?:хотел|просил)|не соответствует замысл|не похоже на образец|выглядит иначе|not what i asked)", "CT-07 EV-07"),
    (r"(?:рывк|рывоч|рв[ыи]+вка|подтормаж|подвиса|тормозит|заикается|прерывист|обрыв[ыа] (?:соедин|связ)|отваливал|временами (?:работа|пада)|через раз|intermittent|stutter|keeps freezing|lag spikes?)", "SW-01 EV-07 EV-11"),
    (r"(?:стабильност\w* (?:во времени|в течение|связи|работы)|устойчивост\w* (?:во времени|под нагрузк|соединен)|на протяжении\b.{0,16}замер|провалы.{0,12}задержк|long.term stability|sustained performance)", "EV-01 EV-05 SW-01"),
    (r"(?:электросхем|схе[а-я]{0,2}мотехни|сехемотехни|схемотехни|многолинейн|wiring diagram)", "EL-03"),
    (r"(?:чуж\w+ (?:пример|задач)|ссылочн\w+ чат|однолинейн.{0,32}многолинейн|многолинейн.{0,32}однолинейн|не копируй содержан|copied the example)", "CT-02"),
    (r"(?:учитывай|учти|применить|выполни).{0,10}(?:все |кажд).{0,5}(?:услов|требован|пункт)|(?:сравни|провер|свер).{0,24}требован", "EV-01 DL-07"),
    (r"(?:недостач|лишни.{0,8}позици|не сходится|свер.{0,7}комплектац|состав.{0,9}ведомост|дубл.{0,8}позиц|parts list)", "DT-02"),
    (r"(?:все|не все|сколько).{0,7}(?:лист|файл|сборк|таблиц|чертеж)|(?:архив|пакет).{0,15}(?:содерж|исходн|модел|файл|pdf)", "DL-01 DL-02"),
    (r"(?:сборк.{0,7}(?:приложени|программ|плагин|пакет|проект|модул)|(?:build|compile).{0,8}(?:app|plugin|package))","SW-01 SW-02"),
    (r"(?:переписк|письмо|напиши запрос|составь запрос|попроси|обращение|ответ.{0,9}клиент|write.{0,10}email)", "CM-01 CM-02"),
    (r"(?:оплат|платеж|списан).{0,18}(?:заказ|повтор|билет|чек|выдач|достав|возврат)|(?:возврат|статус).{0,12}(?:денег|оплат|платеж)", "CM-04 UX-04"),
    (r"(?:сокращен|пересказ|резюме|выжимк).{0,35}(?:исходн|оригинал|не упуст|свер|точн|пропу|достовер)|(?:точность|свер|проверь|сопоставь).{0,18}(?:пересказ|выжимк|резюме)", "SU-05 GR-02"),
    (r"(?:тип.{0,8}схем|условн.{0,8}символ|клеммн|библиотек.{0,10}уго|контакт.{0,10}символ|обозначени.{0,7}аппарат)", "EL-01"),
    (r"(?:оформлен.{0,7}примечан|функционал.{0,6}таблиц|штамп|реквизит.{0,6}чертеж|доп.{0,6}таблиц)", "LY-05"),
    (r"(?:чернов|эскиз|компром(?:ет|ент)|разрешен.{0,8}соглас|временн.{0,10}статус)", "PR-02 TX-01"),
    (r"(?:ошибк.{0,8}открыт|отказ.{0,7}открыт|перестал.{0,7}откры|повтор.{0,12}отказ|failed to open)", "CT-07 DL-03"),
    (r"(?:замен\w*|подбер\w*) .{0,24} на .{0,36}(?:смет|кп\b|таблиц|артикул|выда|производител)|подбор.{0,12}замен", "DT-07"),
    (r"(?:останов|стоп\b|пауза|приостанов|не продолж|отмен[ия] .{0,8}задач|прекрат|не запускай|stop\b|pause\b|do not continue)", "CT-05 CT-04"),
    (r"(?:компактаци|сжати[ея]|после перерыв|возобнов|уже провер|заново|повторя[ею]|продолжаешь|прерван|прошл.{0,9}ход|resume|compaction)", "CT-04 CT-08"),
    (r"(?:владел|чуж.{0,7}(?:цель|чат)|не вмешива|не меша|обрыва.{0,9}(?:чат|ход)|нельзя прерыв|не переключ|без перезапуск|do not interrupt)", "CT-05"),
    (r"(?:win\s*\+\s*tab|рабоч.{0,8}стол|сохран.{0,12}фокус|не меша|обрыва.{0,10}чат|активн.{0,6}сесси|window focus|virtual desktop)", "UX-05"),
    (r"(?:пометк|показанн.{0,9}мест|обв[ео]л|подсвет|вот эт|стрелк.{0,8}(?:мест|указ)|учти все|кажд.{0,6}замечан|highlight|pointed out)", "CT-10 CT-07"),
    (r"(?:не упуст|не забу|пропустил|перепровер|проверяй.{0,14}глуб|чего.{0,9}забыт|до сих пор.{0,14}исправ|не сходится|missed|overlooked)", "EV-07 CT-03"),
    (r"(?:все замечан|весь перечень|одновременн|вместе.{0,6}провер|нескольк.{0,9}объект|полн.{0,6}приемк|готовы\b|all comments|all requested)", "DL-07 EV-09"),
    (r"(?:последн.{0,10}(?:файл|финальн|решени|редакц|верси)|устаревш.{0,10}верси|легаси|исходн.{0,12}доработ|актуальн.{0,8}верси|действующ.{0,9}исход|latest approved|superseded)", "CT-01"),
    (r"(?:приемк|сквозн.{0,10}тест|end.to.end|e2e\b|по факту|в действии|вручную.{0,9}провер|acceptance|перепровер.{0,9}работ)", "EV-03 DL-04"),
    (r"(?:прошл.{0,9}(?:сборк|верси)|контрольн.{0,9}сумм|верси.{0,12}свидетел|устаревш.{0,10}отчет|проверял.{0,10}стар|old build|checksum)", "DL-05"),
    (r"(?:модел[ьея].{0,24}(?:провер|тест|потер|сравн|пропущ)|(?:e2e|бенчмарк|провер).{0,22}модел|сравни.{0,10}провайдер|model selection|model coverage)", "SW-04 EV-05"),
    (r"(?:(?:реальн|действи).{0,18}(?:работа|плагин|сценар)|воспроизв.{0,9}сбой|не запуск|сбой.{0,12}плагин|reproducible bug)", "SW-01"),
    (r"(?:виджет|вклад[ко]|вывод.{0,8}тип|inline\b|встроен|отдельн.{0,8}окн|вместо окна|отображени|иконк|embedded|widget|sidebar)", "UX-03"),
    (r"(?:не увидел|ничего не видно|не вижу.{0,14}(?:кноп|окн|плагин|приложен)|не (?:нажать|доступн)|cannot see|not clickable)", "UX-01"),
    (r"(?:файл.{0,12}ссылк|ссылк.{0,8}файл|выдай|передавать|передать.{0,7}файл|file link|deliverable)", "DL-06"),
    (r"(?:непонятн|не понятн|не понимаю|для новичк|гум+анитар|начинающ|не специалист|доступн.{0,10}объясн|простым языком|не разбира|for beginners|non.specialist)", "CO-01 CO-05"),
    (r"(?:объясн.{0,8}(?:зачем|на пример)|на пальцах|гум+анитар|практическ.{0,8}смысл|физическ.{0,8}смысл|для чего|what is it for)", "CO-06"),
    (r"(?:порядок излож|формулировк|повес?тв?овани|связность|последовател.{0,9}текст|сбивчив|flow of ideas)", "ST-03"),
    (r"(?:в каждой работе|зачем.{0,12}(?:начал|ввод)|вводн.{0,8}лист|место раздела|лишн.{0,8}страниц|structure of each)", "ST-01 SR-01"),
    (r"(?:\bслоп(?:а|ить)?\b|звучит.{0,10}робот|канцелярит|нейросетев.{0,6}стил|\bslop\b|generic prose)", "ED-01 VO-07"),
    (r"(?:служебн.{0,12}(?:информац|текст|фраз|пометк)|компром(?:ет|ент)\w{0,12}|лишн.{0,12}(?:текст|данн|информ|лист|описан)|убери.{0,12}(?:пояснен|фраз)|слоп.{0,10}т\w{0,3}екст|internal notes?)", "TX-01 PR-10"),
    (r"(?:сокра[щт]|кратче|короче|уменьш.{0,8}текст|покороч|убер.{0,8}воду|shorter|cut down)", "ED-05"),
    (r"(?:откаж|согласов|выдано за|обещани|припис.{0,8}полномоч|не подтвержд|решение отлож|pending approval)", "PR-02"),
    (r"(?:правк.{0,9}чертеж|отредакт.{0,10}(?:модел|чертеж)|именно.{0,7}(?:dwg|cdw|frw)|редактируем.{0,9}(?:dwg|cdw|схем)|native drawing)", "EN-04 DL-03"),
    (r"(?:(?:додел|доработ|продолж).{0,20}(?:схем|чертеж|детал)|(?:схем|чертеж|детал).{0,16}(?:додел|доработ|продолж)|edit existing drawing)", "CT-01 EN-01"),
    (r"(?:дверн|двухствор|однодвер|две двер|габарит|миним.{0,10}шкаф|размер.{0,9}корпус|enclosure size)", "ME-03"),
    (r"(?:ребр.{0,7}жесткост|составн.{0,7}детал|существующ.{0,9}оборуд|монтажн.{0,6}вид|stiffener|mounting view)", "ME-01"),
    (r"(?:совмести.{0,8}детал|не собран|не стыку|сопряжен|стыковк|зазор|место среза|mating part)", "ME-02"),
    (r"(?:сборк[аиу]\b(?! (?:по|приложени|программ|плагин|пакет|сайт|бинар|проект|модул|верси|компонент))|шина.{0,8}отдельно|шин[уын].{0,8}pe\b|ввод.{0,10}(?:низ|верх)|монтажн.{0,8}панел|din.рейк|cabinet layout)", "EN-08"),
    (r"(?:шильд|маркировочн.{0,8}табл|обозначени.{0,9}аппарат|бирк.{0,5}кабел|nameplate|wire label)", "EN-05 DL-01"),
    (r"(?:клем|пересеч.{0,12}лини|электрич.{0,9}схем|механическ.{0,8}лин|точк.{0,8}соедин|circuit diagram|junction)", "EL-03"),
    (r"(?:замен.{0,30}(?:производител|комплект|артикул|смет|кп\b|продукц)|аналог.{0,12}позици|смен.{0,8}марк|substitute part)", "DT-07 DT-02"),
    (r"(?:рамк.{0,8}оформ|оформлени.{0,9}по образц|стил.{0,10}образц|формат лист|reference frame)", "LY-01 LY-05"),
    (r"(?:текст.{0,9}располож|располож.{0,9}текст|подпис.{0,8}сдви|центрир|выровн|группиров|alignment)", "LY-04"),
    (r"(?:визуальн.{0,22}ошиб|ошиб.{0,14}визуальн|формлени.{0,11}содержан|целев.{0,9}размер|в масштабе|при печати|visual defects?|final size)", "LY-02"),
    (r"(?:архив|почтов.{0,9}вложен|все вложен|не все файлы|некомплект|пропал.{0,10}лист|полн.{0,8}комплект|missing files?|attachments)", "DL-01"),
    (r"(?:температур|допустим.{0,9}нагрузк|сечени.{0,8}кабел|номинальн.{0,6}ток|рабоч.{0,7}напряжен|operating limits)", "EN-06"),
    (r"(?:суть не в|условн.{0,8}пример|только пример|пример.{0,9}огранич|for illustration|just an example)", "CT-02"),
    (r"(?:отдельн\w+ (?:виджет|окн|файл).{0,15}вместо встроенн|встроен\w+ (?:отчет|блок).{0,15}вместо отдельн|embedded instead of|instead of embedded)", "CT-02 UX-03"),
    (r"(?:верси.{0,15}хуже|результат.{0,8}сниз|показател.{0,12}упа|метрик.{0,9}сниз|стал[ои]? хуже|performance fell)", "EV-06"),
    (r"(?:пересказ.{0,18}проверь|пропуск.{0,10}выжим|точност.{0,12}сводк|пересказ.{0,9}полн|проверь.{0,9}сводк|summary coverage)", "SU-05"),
)


@lru_cache(maxsize=128)
def risks(phrase):
    s=norm(phrase)
    return tuple(dict.fromkeys(k for exp,keys in RISKS if re.search(exp,s) for k in keys.split()))


@lru_cache(maxsize=128)
def bridges(phrase):
    s=norm(phrase)
    related={}
    for left,right,keys in BRIDGES:
        a=expression(left).search(s)
        if a is None:continue
        b=expression(right)
        # One vague word cannot be both the subject and its condition.
        if b.search(s,0,a.start()) or b.search(s,a.end()):
            related.update(dict.fromkeys(keys.split()))
    return tuple(related)


def priority(reg,selected,specific,task,context=""):
    """Rank only actions. Scores measure lexical relevance, never truth or compliance."""
    query=norm(instruction(task))
    if not query:return []
    extra=cues()
    related=bridges(query)
    critical=risks(query)
    paired={k for cid in tensions(query) for k in reg["conflicts"][cid]["pair"]}
    matched=specific or {}
    ranked={}
    short_code=re.search(r"(?<!\w)[a-zа-я]{1,7}[-‑]?[0-9]{1,6}(?!\w)",query)
    about=short_code and re.search(r"зачем|почему|роль|нуж|функц|назначен|что за|what is|purpose",query)
    follow=bool(context.strip() and (len(query)<=180 or re.search(r"продолж|еще раз|снова|опять|again",query)))
    # Earlier text can refine only a subject selected by contextual(), never
    # override this turn or introduce a new operation (publish, undo, delete).
    if re.search(r"\b(?:переведи|побайт|опечат|typo|translate|verbatim)",query):follow=False
    subject=norm(instruction(context[:1200])) if follow else ""
    rework=bool(subject and "CT-07" in critical)
    drawing=bool(subject and re.search(r"электр|аппарат|клемм|схемотех|вывод\w* (?:кажд|реле)|\bэ[234]\b|circuit",subject))
    # Carry a complementary duty only when that duty has a concrete
    # counterpart in the task. Do not fill unused slots by index.
    companions={
        "VO-02":"fiction","GR-01":"digest","CO-04":"procedure",
        "PR-02":"data","DT-03":"visual","ED-02":"translation",
        "EN-03":"electrical","LY-02":"visual","DL-03":"layout",
    }
    for name,tags in selected.items():
        infer="указан явно" not in tags and any(t.startswith("проверь уместность") for t in tags)
        strong=any(norm(t) in query for t in tags)
        for k in reg["profiles"][name]["rules"]:
            raw=matched.get(k,())
            anchors={norm(t) for t in raw if t}
            terms={m.group() for pat in extra[k] for m in pat.finditer(query)}
            weight=0
            if anchors:
                weight+=6+min(5,max(map(len,anchors))//4)+min(len(anchors)-1,3)
            if terms:
                weight+=4+min(len(terms)-1,3)+min(3,max(map(len,terms))//5)
            if k in related:weight+=12
            if k in critical:weight+=17
            if k=="DL-07" and k in critical and k in related:weight+=8
            if k in {"CT-05","CT-04","EN-04","DL-05"} and k in critical:weight+=5
            if k=="EL-03" and drawing and "схем" in query:weight+=15
            if k=="LY-01" and rework and re.search(r"образц|пример|макет|референс|reference",subject):weight+=14
            if k=="CT-08" and "CT-04" in critical and "пауз" in query:weight+=10
            if k=="DT-03" and re.search(r"\b(?:единиц|расход|изменени|пункт)",query):weight+=5
            if k=="EM-05" and "software" in selected and not re.search(r"исслед|научн|стать|doi|paper",query):weight=0
            if about and k=="EL-07" and name=="electrical":weight+=16
            if about and k=="DT-05" and re.search(r"ячейк|книг|excel|xlsx|лист таблиц|spreadsheet",query+" "+subject):weight+=16
            if "итог" in query and k=="DT-05":weight+=8
            if subject and (infer or name in {"data","electrical","engineering","visual","software","interface","layout"}):
                if any(p.search(subject) for p in extra[k]):weight+=2
            if companions.get(k) in selected and not infer:weight+=5
            if k in paired:weight=max(weight,9)
            if not weight:continue
            ranked[k]=weight+int(strong)+int("указан явно" in tags)
    # Resolve ties consistently and retain the basis of every promotion.
    chosen=[]
    while ranked and len(chosen)<6:
        counts=Counter(reg["rules"][k]["profile"] for k in chosen)
        def value(k):
            group=reg["rules"][k]["profile"]
            return ranked[k]-min(11,counts[group]*5),int(k in related),int(k in matched)
        best=max(ranked,key=value)
        if chosen and ranked[best]<4:break
        chosen.append(best)
        del ranked[best]
    return chosen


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
    for k in (*bridges(phrase),*risks(phrase)):
        include(reg["rules"][k]["profile"],"сочетание условий текущей задачи")
    for cid in tensions(phrase):
        for key in reg["conflicts"][cid]["profiles"]:
            include(key,"сопоставить требования "+cid)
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
    if "CT-07" in risks(phrase) and re.search(r"образц|пример|макет|референс|reference",subject,re.I) and re.search(
            r"панел|оформлен|интерфейс|дашборд|дизайн|компон|внешн|схем|чертеж|экран|layout|dashboard|design",subject,re.I):
        selected.setdefault("layout",["сопоставить вид с указанным образцом"])
    if re.search(r"\bсхем",phrase,re.I) and re.search(r"электр|клемм|вывод\w* (?:кажд|реле)|\bэ[234]\b|circuit",subject,re.I):
        selected.setdefault("electrical",["сверить модель по ранее названным аппаратам"])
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
    chosen=priority(reg,selected,specific,task,context)
    request=instruction(task)
    signs=risks(request)
    related=bridges(request)
    important=[k for k in dict.fromkeys((*signs,*related))
               if k not in chosen and rules[k]["profile"] in selected]
    matched=set(chosen)|set(specific or ())
    conflicts=[reg["conflicts"][cid] for cid in tensions(request)
               if set(reg["conflicts"][cid]["profiles"]).issubset(selected)]
    conflicts.sort(key=lambda x:-len(matched.intersection(x["pair"])))
    bundle = dict(version=distribution(),rules_version=reg["version"],selection=list(selected),profiles=routes,conflicts=conflicts,priority=chosen,
                  sources={k:src[k] for k in used}, note=reg["method"])
    if important:
        bundle["also_check"]=important
    if (("SW-01" in signs and {"EV-07","EV-05"}.intersection(signs)) or
            ("SW-01" in related and "EV-07" in related)):
        bundle["series_check"]=("Для повторного или перемежающегося сбоя сохрани рабочий доступ. Избегай нагрузки на действующую систему. "
            "Возьми доступный журнал по каждому режиму. Отдели пропуски измерений от реальных сбоев. "
            "Задай интервал наблюдения и критерий до сравнения. В case_commands доступно inspect с operation=series. "
            "Разовое успешное действие не подтверждает устойчивость. Причину проверь отдельно.")
    if (not context.strip() and 0<len(task)<=180
            and re.search(r"(?<!\w)[A-Za-zА-Яа-яЁё]{1,7}[-‑]?\d{1,6}(?!\w)",task)
            and re.search(r"\b(?:зачем|почему|роль|нуж|функц|назначен|что за|что такое|что означа|расшифруй|what is|purpose|identify|where is)",request,re.I)
            and not re.search(r"\b(?:опечат|буквально|дословно|typo|translate|переведи|побайт)",task,re.I)):
        bundle["context_check"]=("Не определяй назначение по одному коду. Сверь место обозначения в доступном действующем источнике. "
            "Используй описание и материалы этой задачи в разрешённых границах. "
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


def brief(bundle,focus_only=True):
    if not bundle["profiles"]:return markdown(bundle)
    refs=bundle["sources"]
    chosen=bundle.get("priority",[])
    rows={r["id"]:r for p in bundle["profiles"] for r in p["rules"]}
    lines=[]
    if "context_check" in bundle:lines.append(bundle["context_check"])
    if "series_check" in bundle:lines.append(bundle["series_check"])
    if chosen:
        lines.append("Выполни применимые проверки на результате. В ответе соблюди заданную форму.")
        for key in chosen:
            r=rows[key]
            links=r["sources"][:1] if focus_only else r["sources"]
            evidence=" ".join("["+s+"]("+original(refs[s])+")" for s in links)
            lines.append("- "+key+" · "+r["action"]+" "+r["check"]+" "+evidence)
    else:
        lines.append("По формулировке точное действие не определяется. Выбери его по объекту.")
        lines.extend("- "+p["title"]+" · "+p["goal"] for p in bundle["profiles"][:4])
    conflicts=bundle["conflicts"]
    for c in conflicts[:3 if focus_only else None]:
        lines.append(c["id"]+" ("+" + ".join(c["pair"])+") · "+c["tension"]+". "+c["response"])
    if focus_only and len(conflicts)>3:
        lines.append("Другие пересечения условий · references по кодам "+", ".join(c["id"] for c in conflicts[3:]))
    if focus_only:
        if bundle.get("also_check"):
            extra=bundle["also_check"]
            lines.append("Сверь также по условиям задачи · "+" · ".join(k+" "+rows[k]["title"] for k in extra[:6])+
                         ((" · ещё "+str(len(extra)-6)) if len(extra)>6 else ""))
        lines.append("Полный набор по разделам · review с focus_only=false. Остальные основания и границы · references по коду правила.")
    else:
        for p in bundle["profiles"]:
            lines.extend(["","### "+p["title"]+" ("+p["profile"]+")",p["limit"]])
            for r in p["rules"]:
                if r["id"] in chosen:continue
                links=" ".join("["+s+"]("+original(refs[s])+")" for s in r["sources"])
                lines.append("- "+r["id"]+" · "+r["action"]+" "+r["check"]+" "+links)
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


@lru_cache(maxsize=1)
def passage_index():
    index=read_json(RESEARCH / "passages.json")
    if index.get("format")!=1 or len(index["items"])!=5017:
        raise ValueError("Unexpected passage index. Verify the installed release.")
    return index


def papers(reg, profile=None, rule=None, query=None, signal=None, limit=8, screen=None, offset=0):
    if type(offset) is not int or offset<0:
        raise ValueError("Offset must be a non-negative integer")
    if type(limit) is not int or not 1 <= limit <= 100:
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
    index=passage_index()
    if screen and screen not in index["questions"]:
        raise ValueError("Unknown screen. Use: "+", ".join(index["questions"]))
    if signal and signal not in prov["signals"]:
        raise ValueError("Unknown signal: " + signal + ". Options: " + ", ".join(prov["signals"]))
    with (RESEARCH / "literature.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            aux=index["items"][row["id"]]
            notes=aux["notes"]
            if screen=="reviewed" and not notes:continue
            if screen and screen!="reviewed" and screen not in aux["signals"]:continue
            linked={k for n in notes for k in n["rules"]}
            routes = set(row["additional_profiles"] + row["related"] + [row.get("topic_hint"),row["primary"]])
            routes.update(reg["rules"][k]["profile"] for k in row["rule_links"])
            routes.update(reg["rules"][k]["profile"] for k in linked)
            if profile and profile not in routes:
                continue
            if signal and row["signal"] != signal:
                continue
            direct = rule in row["rule_links"] if rule else False
            if rule and not direct and rule not in row.get("candidate_rules", []) and rule not in linked:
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
            if notes and (not rule or rule in linked) and row["link_type"]!="card":
                row["link_type"]="reading_note"
            row["xml"] = ("https://raw.githubusercontent.com/acl-org/acl-anthology/" +
                          prov["xml_commit"] + "/data/xml/" + row["source"])
            candidates.append(row)
    candidates.sort(key=lambda r: ({"card":0,"reading_note":1,"search_candidate":2}[r["link_type"]],r["decision"] in {"exclude","uncertain"},
                                  r["primary"]!=profile,-int(r["year"]),r["id"]))
    visible = candidates[offset:offset+limit]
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
        aux=index["items"][row["id"]]
        if aux["notes"]:
            row["reading_notes"]=[{**n,"rules":n["rules"][:]} for n in aux["notes"]]
        if aux["signals"]:
            row["search_passages"]={
                name:{**x,"question":index["questions"][name],
                      "href":row["body"]["document"].split("#",1)[0]+("#page="+str(x["page"]) if "page" in x else "")}
                for name,x in aux["signals"].items() if not screen or screen=="reviewed" or name==screen}
        if "body" in row:
            body = row["body"]
            guidance = prov["document_screen"]
            note = [guidance["reading_questions"][body["route"]]]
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
    result=dict(matched=len(candidates), offset=offset, next_offset=offset+limit if offset+limit<len(candidates) else None,
                records=visible, reading_questions=selected_questions,
                note="Различай карточку, разбор раздела и тематическую подсказку. Указатель на один или два абзаца найден автоматически. "
                     "Строка конверсии относится к распознанному тексту. Номер страницы относится к PDF. "
                     "Проверь контекст в оригинале. Совпадение слов и число записей не доказывают эффект.")
    if screen:result["screen"]=dict(name=screen,question=index["questions"][screen],
            scope=index["reviewed" if screen=="reviewed" else "markers"])
    if not candidates and (profile or rule) and not (screen or query or signal):
        ids=[rule] if rule else reg["profiles"][profile]["rules"]
        source_ids=dict.fromkeys(s for k in ids for s in reg["rules"][k]["sources"])
        result["other_sources"]=[dict(id=k,title=reg["sources"][k]["title"],url=original(reg["sources"][k]),
            locator=reg["sources"][k]["locator"],limit=reg["sources"][k]["limit"]) for k in source_ids]
        result["note"]="В реестре ACL подходящих статей нет. Отдельно приведены основания профиля. "+result["note"]
    return result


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
    z.add_argument("--screen",choices=list(passage_index()["questions"]))
    z.add_argument("--offset",type=int,default=0)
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
        if opts.format is None:opts.format="md" if opts.details or not opts.task.strip() else ("brief" if opts.profile else "focus")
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
        result = papers(reg,opts.profile,opts.rule,opts.query,opts.signal,opts.limit,opts.screen,opts.offset)
    else:
        prov = read_json(RESEARCH / "provenance.json")
        result = dict(version=distribution(),rules_version=reg["version"],profiles={k:len(p["rules"]) for k,p in reg["profiles"].items()},
                      rules=len(reg["rules"]),origins=Counter(x["origin"] for x in reg["rules"].values()),
                      sources=len(reg["sources"]),links=sum(len(x["sources"]) for x in reg["rules"].values()),
                      papers=prov["records"],conflicts=len(reg.get("conflicts",{})),index_signals=prov["signals"],depth=prov["depth"])
        if "document_screen" in prov:
            result["document_screen"] = {k:prov["document_screen"][k] for k in
                ("documents","materials","inspection","short","locations","three_locations","three_headings","method")}
        idx=passage_index()
        result["passages"]=dict(signals=idx["counts"],criteria=idx["questions"],
            matched_documents=sum(bool(x["signals"]) for x in idx["items"].values()),
            reading_notes=sum(len(x["notes"]) for x in idx["items"].values()))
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

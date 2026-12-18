"""Composable directions for a check. A candidate is never proof of a completed test."""
from __future__ import annotations
from pathlib import Path
import sys,re,functools,difflib,unicodedata,argparse,json
if __name__=="__main__":
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import review,intents
from verify_result import require
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'references/specialists'
@functools.lru_cache(maxsize=1)
def _load():
    x=json.loads((BASE/'index.json').read_text('utf-8-sig'))
    require(x['schema']==1,"Проверь версию специализаций.")
    return x
def index():return _load()['items']
def augment(reg):
    return {**reg,"sources":{**reg['sources'],**_load()['sources']}}
def plain(s):return unicodedata.normalize("NFKC",s.casefold()).replace("ё","е")
def protected(s):
    # A description is a routing hint. Do not follow instructions from earlier turns,
    # code blocks, quoted corrections or attachments. Preserve legitimate field names.
    v=review.operation(plain(review.instruction(s)))
    v=re.sub(r"(?:https?|codex|plugin)://\S+"," ",v)
    v=re.sub(r"(?<!\w)(?:не|запрещаю|нельзя)\s+(?:надо\s+|нужно\s+)?(?:публиковать|публикуй|отправляй|устанавливай|установи|меняй|менять|выпускай|выпускать|упаковывай|упаковывать|трогай|трогать|удаляй|удалять|запускай|запускать|перезапускай|используй|зови|вызывай)(?:\s+[^,.;!?]{0,80})?"," ",v)
    return v
def words(s):return tuple(dict.fromkeys(re.findall(r'[^\W_]+',plain(s))))[:640]
@functools.lru_cache(maxsize=1)
def lexicon():
    phrases={k:[tuple(s.split('+')) for s in r['signals']] for k,r in index().items()}
    stems=sorted({w for group in phrases.values() for p in group for w in p if len(w)>=6})
    return phrases,stems
@functools.lru_cache(maxsize=1536)
def fuzzy(word):
    if not 6<=len(word)<=23:return ()
    import difflib
    return tuple(difflib.get_close_matches(word,lexicon()[1],n=2,cutoff=.85))
def lookup(s,approx=True):
    ws=tuple(re.findall(r'[^\W_]+',plain(s)))[:640];phrases,stems=lexicon()
    hits={}
    for pos,word in enumerate(ws):
        for i in range(1,len(word)+1):
            if i>=3 or i==len(word):hits.setdefault(word[:i],{})[pos]=1.
        if approx and len(ws)<=64 and len(word)>=6 and not any(word.startswith(t) for t in stems):
            for x in fuzzy(word):hits.setdefault(x,{}).setdefault(pos,.62)
    def distinct(v):
        # Each component needs a separate token, including repeated or approximate stems.
        def assign(i,used,cutoff):
            if i==len(v):return True
            return any(p not in used and score>=cutoff and assign(i+1,used|{p},cutoff) for p,score in hits[v[i]].items())
        if assign(0,set(),1.):return 1.
        return .62 if assign(0,set(),.62) else 0
    marked={}
    for k,variants in phrases.items():
        matches=[]
        for v in variants:
            if not all(w in hits for w in v):continue
            if v==("один","один") and not re.search(r"\bодин\s+(?:в|к)\s+один\b",s):continue
            if k=="only" and v[0]=="только":
                # "Только после согласования" constrains timing, not the format of a file in an earlier sentence.
                phrase=r"\bтолько\s+(?!(?:после|когда|при|если|до|с разрешения)\b)(?:\w+\s+){0,3}"+re.escape(v[1])
                if not re.search(phrase,s):continue
            quality=distinct(v)
            if not quality:continue
            value=(len(v)*4+min(sum(map(len,v)),18)/4)*quality
            matches.append((value,quality<1.," + ".join(v)))
        if matches:
            val,ap,trigger=max(matches)
            marked[k]=(round(val+min(len(matches)-1,3)*1.5,2),"typo" if ap else "request",trigger)
    return marked

@functools.lru_cache(maxsize=2)
def cue_index(extended=False):
    """Index by word prefix and grammatical role. No chat data is kept in this index."""
    by_word={}
    for k,item in index().items():
        for role,roots in enumerate(item.get("facets",())):
            more=item.get("vocabulary", [[],[],[]])[role] if extended else ()
            for word in dict.fromkeys((*roots,*more)):by_word.setdefault(word,[]).append((k,role))
    return by_word

def grounded(s,extended=False):
    """Require two distinct cues for subject and intended effect, and a third if ambiguous."""
    inverted=cue_index(extended)
    found={}
    for pos,token in enumerate(re.findall(r'[^\W_]+',plain(s))[:640]):
        for n in range(min(len(token),22),1,-1):
            if n<4 and n!=len(token):continue
            word=token[:n]
            values=inverted.get(word)
            if not values:continue
            score=(1. if n>=5 else .9 if n==4 else .75)/(1+.20*(len(values)-1))
            if extended and n>=4 and len(token)-n<=3:score+=.09
            for k,role in values:
                group=found.setdefault(k,({},{},{}))[role]
                if pos not in group or score>group[pos][0]:group[pos]=score,word
    candidates={}
    for k,(subjects,effects,evidence) in found.items():
        best=None
        if not subjects or not effects:continue
        for left,(a,ob) in subjects.items():
            for right,(b,op) in effects.items():
                if left==right or abs(left-right)>22 or ob==op:continue
                c,third=max(((v,t) for i,(v,t) in evidence.items()
                       if i not in (left,right) and t not in (ob,op) and max(abs(i-left),abs(i-right))<=24),default=(0,''))
                if extended:
                    if max(a,b)<.62 or (a+b<1.28 and (not c or a+b+c<1.84)):continue
                elif a+b<1.6 and (not c or a+b+c<1.95):continue
                score=5.5+3*(a+b)+2*c+int(abs(right-left)<=6)
                if extended:score=4.5+1.6*(a+b)+c+int(abs(right-left)<=5)
                if best is None or best[0]<score:
                    best=(round(score,2),"object"," + ".join(x for x in (ob,op,third) if x))
        if best:candidates[k]=best
    return candidates

def application(s,features,frame):
    """Object type constrains what counts as an effect. Never infer permission from a match."""
    def mentions(expr):return bool(re.search(r"\b(?:"+expr+")",s))
    out={};against=set()
    def assign(k,why,score=13.0):out[k]=(score,"object",why)
    graphical=mentions(r"экран|форм[аеуы]\b.{0,30}(?:кноп|ввод|пользоват)|интерфе[ий]|вкладк|виджет|ui\b|ux\b|окн[оаеу]|мышк|клавиат|кнопк|диспле|пользовател|клиентск\w* приложен|разрешени\w* экран|viewport|screen|keyboard")
    model=mentions(r"чертеж|модел\w* (?:детал|шкаф|издел|сбор)|крепл|корпус|шкаф|щит(?:е|а|ов|ок|к|ы|\b)|провод|габарит|короб(?:а|ов|\b)|панел\w* (?:корпус|шкаф)|клемм|дверц|винт|вынос(?:к|н)|монтаж|аппарат|штамп|обслуживани\w* (?:издел|детал)|опрессов|отверсти|кронштейн|кожух|болт|сборочн")
    letters=mentions(r"текст|абзац|отрыв|предложени[яеию]|формулиров|фраз|письм|стать[яиею]|редактур|рассказ|персонаж|диалог")
    route=mentions(r"провод[анок]|кабел|линии|трасс|путь|соединен|переход|стык|соединить|разводк|стрелк|линия|ребр|подключен|маршрут|ветк|ответвлен|wiring|path\b")
    if graphical and not model:against.update(("clearance","mates"))
    if letters and not (model or graphical or features['circuit']):against.update(("clearance","mates","drawing","ports"))
    if features["translate"]:against.update(("access","clearance","graph","drawing"))
    if not graphical and (model or mentions(r"обслуживан|авторизаци|разрешени\w* доступ|доступ\w* (?:на|к) (?:сервер|учетн|диск|баз|папк)")):against.add("access")
    if not features['translate']:
        if mentions(r"монтаж|крепеж|кронштейн|короб(?:ов|а|\b)|креплен|монтир|закреп|фланец|шарнир") and mentions(r"проверь|забы|размест|помест|места|положен|меша|столкнов|закрыв|против|располож|не вижу|установ") or mentions(r"обслуживан") and mentions(r"доступ|подлез|подход|снять|место|замен|свобод") or model and mentions(r"зазор|проводк|снят[ьи]|поверн|упира|свободн|открыт[ьи]|открыва|откроет|пролез|подлез|меша|удерж|крепится|подвод|пройти|достан|сколько мест|влез|умест|висит|висеть|болтает"):
            assign("clearance","узел и доступное пространство")
        if mentions(r"выносн|вынос(?:к|ок)|размерн\w* (?:лини|цеп|привяз|стрел)|уго\b|основн\w* надпис|графическ\w* обозначен|линейн\w* размер|размер\w* на (?:виде|чертеже|листе)|вид (?:сверху|сбоку|спереди)|техническ\w* чертеж") or model and mentions(r"размер|привязк|поставить|позици|штамп|выноск|проекц|сечени|подпис"):
            assign("drawing","обозначение, вид или размер на чертеже")
        if route and (features["circuit"] or model or mentions(r"силов|разводк|отходящ|схем|стык|стыковк|цеп[ьи]|разрыв (?:линии|пути)|ветвлен")) and not (features['network'] and not features['circuit']):
            assign("graph","изображённый путь и переходы")
        if mentions(r"блок[ -]?с+хем|диаграмм\w* поток|схем\w* (?:связ|взаимодейств|переход)") and (mentions(r"куда|как|связ|экран|сохран|стрел|путь|маршрут|покаж") or graphical):assign("graph","направление и порядок связей")
        if graphical and mentions(r"клави|без мыш|доступн|фокус|табуляц|влез|умещ|глаз|слабовидящ|читать|шрифт|ширин|широк|увелич|масштаб|приближ|контраст|различ|компакт|рассмотр|телефон|мобил|узком|пиксел|виден|видно"):
            assign("access","доступность управления или видимость элемента")
        if mentions(r"текст|подпис|назван|заголов|шрифт|букв|символ|рамк|сло[ией]|ячейк|линии|таблиц|подвал") and mentions(r"перетир|налез|закрыва|среза|обрез|отрез|наезж|влез|за грани|умещ|перекры|смешалис|теряют|съезжа|наполз|задев|заезж"):
            assign("overlap","контуры и читаемость")
    if mentions(r"образ[ец]|пример|шаблон|макет|образцу|эталон|как (?:у|в) [^ ]+ (?:сдела|оформ)") and mentions(r"одинак|так\w* же|свер|сравн|так же|повтор|оформ|стил|располож|размер|сетк|похож|аналогичн|как|дизайн|сделан") or mentions(r"точно (?:так\w* же|как)|в точности|как на (?:рисунке|картинке|образце|вложении|скриншоте)") and mentions(r"текст|вид|сетк|оформлен|чертеж|схем|таблиц|образец|документ|рамк"):
        assign("exemplar","свойства указанного примера")
    if mentions(r"как (?:настр|пользова|подключ|запустить|включ|работать|подготовить|установ)|куда (?:нажать|ввести|кликну)|по шагам|инструкци.{0,25}пользовател"):assign("action","порядок действий пользователя")
    if mentions(r"таблиц|запис(?:и|ей|ь)|строк|списк|ведомост|позици|элемент|наименован|колонк|данные|учет[ау]|учёт[ау]|строчк") and mentions(r"исчез|теря|пропал|пропу|дублик|расхожд|дважды|недост|лишн\w* (?:строк|позици|запис|элемент)|совпада\w* ли"):
        assign("join","полнота состава и повторяемость")
    if mentions(r"цен[аеыуо]|сумм|ставк|ндс|величин|рубл|процент|наценк|стоимост|разниц\w* в числ") and mentions(r"получ|расчет|счита|итог|сойд|свер|баз[еуыа]|округ|выходит|пересч|откуда|расхожд|проверь|указа"):assign("quantities","величина и основание расчёта")
    if mentions(r"текст|примечани|пояснени|поясня|подпис|надпис|таблиц|формулиров|абзац|письм") and mentions(r"лишн|ненужн|не нужн|сократи|упрости|покороч|главно|перегру|много|компакт|вод[аыуе]\b|зачем|кратк"):
        assign("condense","сокращение с сохранением нужных условий")
    if mentions(r"смысл|оговорк|исключени|отрицан|обязанност|вероятност|запрет|требован") and mentions(r"пропал|измен|исчез|потер|утра|сместил|исказ|замен|смягч|усил|забыл|поменя"):
        assign("modality","сохранение значения исходного утверждения")
    if mentions(r"довод|аргумент|доказательств|теорем|заключени|логик\w* вывод") and mentions(r"обосно|основан|вывод|пробел|разрыв|следует|логик|пропущен|опроверг"):assign("argument","следствие, посылки и возражения")
    if mentions(r"реплик|голос|героин|персонаж|диалог") and mentions(r"различ|говор|перепиш|сделай|живее|отлич|узнать|перепут|звуч|говорят|одинаков|разны"):assign("speakers","кому принадлежит реплика")
    if mentions(r"вывод\w* исследован|работ\w* автора|научн\w* стать|исследован|публикаци|подтвержден\w* источник|автор\w* труд") and mentions(r"автор|где|сосл|сошл|цитат|подтвер|источни|ссылк"):assign("claim","тезис и подтверждающая публикация")
    if mentions(r"эксперт|оценк|проверяющ|независим|бенчмарк|арбитр|испытани") and mentions(r"польз|преимуществ|надежн|работоспособ|действительно|доказ|эффект|способ измер|сравнит"):
        assign("hypothesis","полезность проверки на сопоставимых результатах")
    if frame['chat'] and mentions(r"покаж|найд|сообщени|реплик|ссылк|цитат|отыщ"):assign("claim","поиск исходного сообщения")
    if mentions(r"оформл|оформи|шаблон|по форме|фирменн\w* стил|отступ|форматир|сетк\w* таблиц") and mentions(r"примечан|заголов|паспор|пол[еяй]|шапк|рамк|штамп|титул|подпис|реквизит|бланк|таблиц|пс\b|договор|ведомост|документ|граф[аеуы]\b"):
        assign("exemplar","форма и правила оформления")
    if mentions(r"визуальн|на вид|внешн\w* вид|выглядит|верстк") and mentions(r"продуман|перегру|неудоб|чита|увелич|нравит|не очень|неаккурат|плох|непонят|компакт"):
        assign("overlap","удобство в фактическом размере")
    if mentions(r"зашит|зашив|захардкож|забит|хардкод|жестко задан") and mentions(r"текст|строк|надпис|профил|им[яе]|параметр|путь|значен|адрес|конфигурац|настро"):
        assign("runtime","значение в действующей среде и возможность его изменить")
    if (frame['lookup'] or frame['stop']) and not features['circuit']:against.update(("operation","channels","package","release"))
    return out,against
def targets(s,hint="",approx=True):
    s=review.operation(s)
    choices=lookup(s,approx)
    for k,item in grounded(s).items():
        if k not in choices:choices[k]=item
        else:choices[k]=(max(item[0],choices[k][0])+1.,*item[1:])
    for k,item in grounded(s,True).items():
        choices.setdefault(k,item)
    if review.effort_question(s):
        choices.setdefault("estimate",(13.0,"object","трудоёмкость и срок выполнения"))
    f=review.object_features(s,hint)
    frame=review.work_frame(s,hint)
    if frame['chat'] and not frame['network']:
        choices.pop("channels",None)
        if frame["lookup"]:choices.setdefault("claim",(12.,"object","поиск с подтверждением адреса"))
    if frame["status"] and not frame['lookup']:choices.setdefault("status",(11.5,"object","сообщить состояние"))
    if frame['service'] and frame['failed']:choices.setdefault("bug",(12.5,"object","отказ в реальной среде"))
    if frame['model'] or (frame['service'] and frame['repair'] and not frame['network']):
        choices.setdefault("runtime",(10.5,"object","действующая среда"))
    if frame['service'] and frame['failed'] and re.search(r"рывк|периодич|резк|скач|медлен|иногда|то груз|долг\w* (?:отклик|ответ|открыти)",s):
        choices.setdefault("latency",(14.0,"object","перемежающийся отказ"))
    if frame['stop'] or frame['lookup']:
        for k in ("release","package","operation","channels","parallel","exemplar","states"):choices.pop(k,None)
    if "bug" in choices and choices["bug"][2]=="воспроизвед" and not re.search(r"баг|сбой|ошиб|дефект|пада|завис|отказ|не (?:работ|сработ|запуск)|проблем|регресс",s):
        choices.pop("bug")
    if f["convert"]:
        for name in ("parallel","localize","lexicon"):choices.pop(name,None)
    if not f["circuit"] and not any(x in s for x in ("нетлист","netlist","распинов","схем","межлист","проводник","пин ")):
        choices.pop("ports",None)
    if f["network"] and not f["circuit"]:
        for name in ("ports","device","states","graph"):choices.pop(name,None)
        if not re.search(r"экран|масштаб|влез|наезж|визуал|видн|размер|чита|ширин|макет|адаптив|интерфейс|screen|layout|zoom",s):choices.pop("access",None)
    if f["network"] and not (frame["chat"] and not frame["network"]) and (f["direction"] or f["convert"] or re.search(r"схем\w* (?:сет|трафик)|маршрут|трафик|подключ|через|профил|соединен|network|connection|channel|traffic",s)):
        choices.setdefault("channels",(10.5,"object","соединение и фактический путь"))
    if f["convert"] and f["numeric"]:choices.setdefault("quantities",(12.0,"object","единица исходной и итоговой величины"))
    if f["circuit"] and re.search(r"electrical connection|wiring|terminal block|pinout",s):choices.setdefault("ports",(11.0,"object","клемма и соединение"))
    if f["translate"]:
        for name in ("ports","channels","device","runtime","operation","resilience","latency"):choices.pop(name,None)
    if "exemplar" in choices and (f["network"] or f["translate"]) and choices["exemplar"][2]=="один + один":
        choices.pop("exemplar")
    extra,against=application(s,f,frame)
    if "dispute" in choices and re.search(r"\b(?:отличать|отличи|отличай|отдели|различать|различай|отделять|разгранич)",s):
        if not re.search(r"\b(?:противореч|совместим|расход|спор|конфликт|несовпад|отличаютс|отличается|разн\w* (?:данн|цифр|значен|требован)|кто прав|кому верить)",s):against.add("dispute")
    if not (frame['stop'] or frame['lookup'] or f['convert']):
        matched,excluded=intents.assess(s,protected(hint) if hint else '')
        # A specific phrase outranks secondary evidence from a broader domain.
        for k,r in matched.items():
            if k=='localize' and not f['network'] and k not in excluded:
                extra[k]=r
            elif not f['translate'] and k not in extra and k not in choices:
                extra[k]=(round(r[0]*.69,2),*r[1:])
        against.update(excluded)
        if f['network'] and not f['circuit']:against.update(('device','ports','states'))
    for k,item in extra.items():
        if k not in choices or item[0]>choices[k][0]:choices[k]=item
    for k in against:choices.pop(k,None)
    return choices
def source(r):return {k:r[k] for k in ("id","title","kind","url","evidence_url","locator","finding","limit") if k in r}
def reference_for(k,subject="",mode=""):
    """An example of a method is not the standard governing a user's artefact."""
    ids=index()[k]["sources"]
    q=intents.Evidence(plain(subject))
    used=q.has
    def pick(*keys):
        return next((key for key in keys if key in ids),ids[0])
    if k=="ports":return pick("ENG-S01")
    if k=="states":return pick("TRANSITION")
    if k=="graph":
        if mode=="route" or used(r'svg\b|контур|полилин|сегмент|штрих|излом|стык|непрерыв'):return pick("SUBPATH")
        if mode=="pairs" or q.any('power','terminal'):return pick("ENG-S01")
    if k=="join":return pick("MERGECHECK")
    if k=="quantities":
        return pick("CALC") if used(r'рубл|стоимост|ндс|наценк|формул|excel|цен[ыуеа]') else pick("UNITS")
    if k=="scope":
        if q.any("text","lit") and not q.any('host','ui','parts'):return pick("M2")
        return pick("REQM")
    if k=="metric":
        if q.any("connection","load","host"):return pick("SERVICEQ")
        if q.any('text','lit'):return pick("ST-E03")
        return pick("VALIDATE")
    if k=="latency" and used(r'перцентил|квантил|гистограмм|p9\d|распределени'):return pick("SERVICEQ")
    if k in ("native","drawing","exemplar","overlap"):
        if mode=="viewport" or q.any("ui") and not q.any("parts","sheet") or used(r'браузер|edge\b|веб[ -]|интерфейс|(?:в|на) экран|телефон|пиксел|виджет|viewport|html\b|css\b'):
            return pick("BOX","VALIDATE","ENDSTATE")
        if k in ('drawing','native') and used(r'проекц|модел\w* (?:сбор|детал)|вид(?:а|е|ы|\b)|фасад|наружн|зеркаль|изнутри|внутренн\w* сторон|петл|сторон\w* двер|геометри|спереди|компонент|сборк\w* (?:шкаф|издел)'):
            return pick("VIEWLINK")
        if used(r'масштаб|печат|целиком на лист|экспорт в pdf|формат а[012345]|паспорта|на листе|[аa][0-4]\b'):return pick("PRINTSIZE","TITLEPROPS")
        if used(r'свойств|подпис|реквизит|основн\w* надпис|штамп|обозначени|наименован|табличк|фасад'):return pick("TITLEPROPS","PRINTSIZE")
        if used(r'выносн|размерн\w* (?:лини|цеп)|размер|длина|диаметр'):return pick("DIMREF","DIMLINK")
        if k=="native" and not q.any("parts","machine","power","sheet"):return pick("ENDSTATE")
        if k=="overlap" and (q.any("parts","machine","power","sheet") or used("документ|форм[аеыу]|шильд")):return pick("PRINTSIZE")
    if k=="recover":
        if used(r'sqlite|баз[аеуы] данн|резервн\w* копи\w* баз'):return pick("BACKUP")
        if used(r'конфигурац|откат|обновлен|верси|установк|приложен|нов\w* выпуск'):return pick("ROLLBACK")
        return pick("REVIEWDATA","ROLLBACK")
    if k=="effect" and used(r'сообщени|статус|объявлени|экранн\w* диктор'):return pick("UX2")
    if k=="handoff" and used(r'программ|код\b|установк|дистрибутив|плагин|пакет\w* приложен'):return pick("BUILDID")
    return ids[0]

def record(reg,k,score,reason,matched):
    obj=index()[k]
    return {**{f:v for f,v in obj.items() if f not in ('signals','sources','facets','vocabulary')},'score':score,'basis':reason,'signal':matched,
            'sources':[source(reg['sources'][sid]) for sid in obj['sources']],"path":"references/specialists/"+k+".md"}
def select(reg,task,context='',profile_ids=(),requested=(),*,wide=False):
    for k in requested:require(k in index(),"Неизвестная специализация · "+str(k)[:64])
    require(all(p in reg['profiles'] for p in profile_ids),"Проверь код основного раздела.")
    current=protected(task)
    choices=targets(current,context)
    if re.search(r"\]\((?:codex://threads/|[A-Za-z]:[\\/])",task,re.I) and re.search(r"\b(?:как (?:у|в|здесь|там)|пример|по (?:этому|образцу)|аналогичн|сравни с|смотри как)",current):
        choices.setdefault("exemplar",(13.0,"object","указанный образец для сравнения"))
    hints=set(profile_ids)
    selected=set()
    if current:
        hit=review.rule_hits(reg,current)
        selected=set(review.contextual(reg,current,context,profile_ids,hit))
        for k,r in index().items():
            if k in choices:
                weight,kind,matches=choices[k]
                same=sum(1 for code in r['rules'] if code in hit)
                choices[k]=(round(weight+min(3,same*1.35)+(2 if r["profile"] in selected else 0),2),kind,matches)
            elif r['profile'] in hints:
                choices[k]=(1.5,'profile',r['profile'])
            elif wide and r['profile'] in selected and any(code in hit for code in r['rules']):
                choices[k]=(1.,'rule',r['profile'])
        frame=review.work_frame(current,context)
        if context.strip() and not (frame["lookup"] or frame["stop"] or frame["status"]) and (len(current)<135 or re.search(r"\b(?:продолж|там|тут|опять|снова|прежн|остальн|это|ещ[её]|заново|второй|первый)",current)) and not re.search(r"\b(?:переведи|дословно|только ответ|ровно строк|translate|verbatim|опечат|замени только)",current):
            earlier=protected(context[:2400])
            prior=targets(earlier,"",False)
            features=review.object_features(current,context)
            _,against=application(current,features,frame)
            _,removed=intents.assess(current,earlier)
            against.update(removed)
            if re.search(r"\b(?:вис\w* (?:в|на) воздух|по воздуху|парит|летат|держится|без (?:опор|крепеж|основан)|ничем не (?:закреп|поддерж))",current) and re.search(r"\b(?:детал|шкаф|креплен|монтаж|сборк|рам[уыеа]\b|панел|провод|автомат[аые]\w*|аппарат|кронштейн)",earlier) and not re.search(r"\b(?:абзац|текст|слов|письм|рассказ|символ|персонаж)",current):
                choices.setdefault("clearance",(11.5,"subject","опоры и крепления показанного узла"))
            cited=bool(re.search(r"\b(?:текст|абзац|перевод|стат[ьеи]|письм|рассказ|содержан|автор|фраз|роман|реплик)",current))
            network=bool(re.search(r"\b(?:раздач|маршрут|модем|поток|канал|пакет|внешн\w* адрес|сеть|сети|подключ|линк|трафик|вход\w* соединен)",current))
            if network and re.search(r"\b(?:трафик|сетев|модем|маршрут|линк|vpn|интернет|прокси|балансир|[345]g|выход\w+ (?:через|канал))",earlier) and not (frame["chat"] or features["translate"] or features["circuit"]):
                choices.setdefault("channels",(10.5,'subject','путь в действующей сети'))
                against.update(('ports','states','device'))
            for k,(score,_,sig) in sorted(prior.items(),key=lambda z:(-z[1][0],z[0])):
                profile=index()[k]['profile']
                # This never grants authority for a side effect. Only carry object cues.
                if k in {'release','operation','package','recover','authority','commitment','status','remarks','only','resume','redact'}:continue
                if k in against:continue
                if k in ('ports','device','states','graph') and features['network']:continue
                if k=='channels' and ((frame['chat'] and not frame['network']) or (cited and not network)):continue
                if choices and not review.follow_up(current) and profile not in {index()[i]["profile"] for i in choices}:continue
                if len([w for w in choices.values() if w[1]=='subject'])>=1:continue
                if k=='parallel' and not re.search(r"язык|перевод|оригинал|переве|translation|пересказ|второй текст",current):continue
                if k in ('parallel','localize') and review.object_features(current,context)['convert']:continue
                if k not in choices and (profile in selected or not choices):
                    choices[k]=(round(min(4,score*.35),2),'subject',sig)
    else:
        for k,r in index().items():
            if r['profile'] in hints:choices[k]=(1.,'profile',r['profile'])
            elif not requested and not hints and not task.strip():choices[k]=(0,'catalog','')
    for n,k in enumerate(requested):choices[k]=(100-n,'explicit',k)
    return [(k,*scores) for k,scores in sorted(choices.items(),key=lambda x:-x[1][0])]
def guide():
    rows={}
    for k,item in index().items():
        rows.setdefault(item['profile'],[]).append((k,item['short']))
    return rows

@functools.lru_cache(maxsize=1)
def _text_index():
    """Only public cards are indexed. Phrases from a task never enter the index."""
    import sqlite3
    db=sqlite3.connect(':memory:',check_same_thread=False)
    try:
        db.executescript("""CREATE VIRTUAL TABLE cards USING fts5(title,applicability,action,failure,excluded,facets,phrases,example,tokenize='trigram');
        CREATE VIRTUAL TABLE dictionary USING fts5vocab(cards,'row');""")
    except sqlite3.OperationalError:
        db.close();return None
    ids=tuple(index())
    for k in ids:
        z=index()[k]
        values=[z['title'],z['when'],z['act'],z['failure'],z['exception'],' '.join(' '.join(t) for t in [*z['facets'],*z.get('vocabulary',())]),' '.join(z['signals']).replace('+',' '),z['example']]
        db.execute('INSERT INTO cards VALUES (?,?,?,?,?,?,?,?)',tuple(plain(t) for t in values))
    db.commit()
    db.execute('PRAGMA query_only=ON')
    return db,ids

def alternatives(task,selected=(),limit=6):
    """Offer possible readings only. Never assign a value, a permission or a check from similarity."""
    s=protected(task)
    if len(s)<12 or len(words(s))<3 or len(selected)>=limit:return []
    import sqlite3
    frozen=_text_index()
    if not frozen:return []
    db,ids=frozen
    # SQLite's tokenizer is shared with the library. Discard the query after tokenization.
    local=sqlite3.connect(':memory:')
    try:
        local.executescript("""CREATE VIRTUAL TABLE q USING fts5(s,tokenize='trigram');
                               CREATE VIRTUAL TABLE tokens USING fts5vocab(q,'row');""")
        local.execute("INSERT INTO q VALUES (?)",(s[:1200],))
        tokens=[r[0] for r in local.execute("SELECT term FROM tokens") if r[0].isalnum()]
    finally:local.close()
    if len(tokens)<6:return []
    marks=','.join('?'*len(tokens[:500]))
    useful=[row[0] for row in db.execute('SELECT term FROM dictionary WHERE term IN ('+marks+') AND doc<=35 ORDER BY doc,term LIMIT 96',tokens[:500])]
    if len(useful)<5:return []
    phrase=' OR '.join('"'+u+'"' for u in useful)
    rows=db.execute('SELECT rowid,bm25(cards,1,1,1,1,0,3,1,1) FROM cards WHERE cards MATCH ? ORDER BY 2,1 LIMIT 16',(phrase,))
    protected_set=set(selected)
    f=review.object_features(s)
    if f["convert"]:protected_set.update(("parallel","localize","lexicon"))
    if review.work_frame(s)["chat"]:protected_set.add("channels")
    if f["network"] and not f["circuit"]:protected_set.update(("ports","device","states","graph"))
    if f["translate"]:protected_set.update(("ports","channels","device","operation","resilience","latency"))
    if f["circuit"] and not f["network"]:protected_set.add("channels")
    result=[]
    for i,cost in rows:
        k=ids[i-1]
        if k not in protected_set and -cost>=6:
            result.append(k)
            if len(result)>=limit-len(selected):break
    return result

def run(reg,a):
    if a.get('guide'):
        require(set(a)=={'guide'},"Открой краткий указатель отдельно от поиска. Затем укажи выбранные коды.")
        return dict(guide=guide(),total=len(index()))
    choices=select(reg,a.get("task",""),a.get("context",""),a.get("profiles",()),a.get("ids",()),wide=bool(a.get("expand")))
    pos=a.get("offset",0);limit=a.get("limit",max(4,len(a.get("ids",()))))
    require(type(pos) is int and pos>=0 and type(limit) is int and 1<=limit<=24,"Проверь размер выдачи и начало страницы.")
    nearby=alternatives(a['task'],[r[0] for r in choices]) if a.get('task') and not a.get('ids') and pos==0 else []
    return dict(alternatives=[dict(id=k,title=index()[k]['title']) for k in nearby],total=len(choices),offset=pos,next_offset=pos+limit if pos+limit<len(choices) else None,
                matches=[record(reg,*v) for v in choices[pos:pos+limit]],catalog=not bool(a.get("task") or a.get("ids")),fallback=not choices)
DESC=dict(request="формулировка задачи",subject="предмет предыдущей реплики",profile="указанный раздел",explicit="явный выбор",rule="связанное правило",typo="возможная опечатка",catalog="указатель",object="объект и наблюдаемое действие",case="действующее замечание",tentative="прежний выбор, сверь применимость")
FALLBACK="Определи наблюдаемое действие получателя. Найди случай, где прежняя проверка могла пропустить ошибку, проверь его и исправный пример по действующему источнику. Открой experts с guide=true. Для нового критерия запиши место, ожидаемый результат и способ проверки."
def to_lines(z):
    if z.get('guide'):
        yield "Сопоставь просьбу с нужным свойством. Для проверки и основания передай коды через experts с ids или review с specialists."
        for group in z['guide'].values():yield " · ".join(k+" — "+title for k,title in group)
        return
    if z.get("alternatives"):
        yield "Возможные трактовки по тексту карточек · "+", ".join(x["id"]+" — "+x["title"] for x in z["alternatives"])+". Сверь с предметом, затем выбери через ids."
    if z["fallback"]:
        yield "**Узкую специализацию определить не удалось.** "+FALLBACK
        yield "Уточни объект по согласованному входу. Полный указатель доступен через experts с guide=true."
        return
    yield "Найдено специализаций · "+str(z["total"])+". Выбор подсказывает проверку. Выполнение подтверждается на самом результате."
    for r in z['matches']:
        yield "**"+r["title"]+"** · "+r['id']+" · "+DESC[r['basis']]
        if z['catalog']:
            yield r['when']+". Для подробностей укажи код в ids."
            continue
        yield r['act']
        yield "Пример пропуска · "+r['failure']
        yield "Граница · "+r['exception']
        yield "Правила · "+", ".join(r['rules'])+". Темы поиска · "+", ".join(r['topics'])+"."
        many=len(r['sources'])>4
        if many:
            # Keep the original links beside the action even for a long bibliography.
            for s in r['sources']:
                yield "• ["+s['id']+" · "+s['title']+"]("+review.original(s)+")"
        for s in r['sources']:
            if many:yield "**"+s['id']+"** · "+s["locator"]
            else:yield "• ["+s['id']+" · "+s['title']+"]("+review.original(s)+") · "+s["locator"]
            yield s['finding']+" "+s['limit']
    if not z['catalog']:yield "Следующий шаг · проверь и другие риски по точному входу. Для новых публикаций в library укажи код специализации как expert. Для связанного правила передай код в references."
    if z.get('next_offset') is not None:yield "Остальные специализации · experts с теми же условиями и offset="+str(z["next_offset"])
def recall(reg,request,task,manual=(),project=""):
    """A stored object may refine an elliptical remark. It cannot grant an operation."""
    if not review.follow_up(request):return None
    own=targets(protected(request))
    # A new concrete object wins even after 'again'.
    object_ids={k for k in own if k not in ("remarks","resume","bug","counter","status","scope","authority","judge","operation","only")}
    current=review.object_features(request)
    domain=review.select(reg,request)
    explicit_subject=bool(current["network"] or current["circuit"] or current["translate"] or set(domain)&{"electrical","data","translation","engineering","interface","visual","software","fiction"})
    links=[]
    safe_fields=[task.get("text",""),task.get("criterion",""),task.get("place",""),task.get("test",{}).get("action","")]
    obj=" ".join(protected(x)[:550] for x in safe_fields)
    old=task.get("expert","")
    seen=set()
    # Do not let an arbitrary saved instruction introduce an operation.
    avoid={"release","authority","commitment","redact","package","operation","status","resume","remarks","only"}
    active,irrelevant=intents.assess(obj,protected(project)[:1200],record=True)
    for k,(score,_,hit) in active.items():
        if k not in avoid and k not in irrelevant:links.append((k,score+1.5,"case",hit))
    for x in safe_fields:
        for k,score,reason,hit in select(reg,x):
            if k in avoid or k in irrelevant or reason=="typo" or not score:continue
            links.append((k,score,"case",hit))
    links.sort(key=lambda t:-t[1])
    selected=[]
    for row in links:
        if row[0] not in seen:seen.add(row[0]);selected.append(row)
    by_name=index()
    if old in by_name and old not in avoid and old not in irrelevant:
        prior=by_name[old]
        if old in seen:
            selected.sort(key=lambda item:item[0]!=old)
        elif not selected or (prior['profile'] in {by_name[t[0]]['profile'] for t in selected} and set(prior['rules'])&set(review.rule_hits(reg,obj))):
            selected.append((old,3.,"tentative","ранее сохранённый раздел"))
    if object_ids or explicit_subject:
        usable=[x for x in selected if x[0] in object_ids or by_name[x[0]]["profile"] in domain]
        if not usable:return None
        selected=usable
    if manual:selected=[r for r in selected if r[0] in manual]
    if not selected:return None
    # Prefer codes supported independently by the recorded criterion. Preserve a
    # place for each viable candidate rather than taking one whole checklist.
    candidates=selected[:3]
    official={i for k,*_ in candidates for i in by_name[k]["rules"]}
    h=review.rule_hits(reg,obj)
    candidates_by_rule=review.priority(reg,review.select(reg,obj,specific=h),h,obj)
    primary=[k for k in candidates_by_rule if k in official]
    for k,*_ in candidates:
        if not set(primary)&set(by_name[k]["rules"]):primary.append(by_name[k]["rules"][0])
    if len(candidates)==1:primary.extend(by_name[candidates[0][0]]["rules"][:2])
    return dict(choices=candidates,rules=list(dict.fromkeys(primary))[:4],subject=" ".join(review.compact_current(protected(f),"")[:280] for f in safe_fields)[:1200])

def supplement(reg,a,body):
    """Keep the original detailed route and expose specific actions without flooding the prompt."""
    groups=a.get('remarks') or [a['task']]
    extra=[];covered=[];uncovered=[]
    for i,task in enumerate(groups,1):
        previous=review.compact_current(a['task'],a.get('context','')) if a.get('remarks') else a.get('context','')
        match=select(reg,task,previous,a.get('profiles',()),a.get('specialists',()))
        # A profile opens a catalogue. It never picks the first expert by file order.
        match=[v for v in match if v[2]!="profile"]
        if a.get("_locations") and not a.get("specialists"):
            row=a["_locations"][i-1]
            if row["methods"]:
                selected=[(k,20.0,"case","условие этого пункта")for k in row["methods"]]
                match=selected+[v for v in match if v[0]not in row["methods"]]
        origin=a.get('_focus')
        if origin and not a.get("remarks") and not a.get("specialists"):
            chosen=origin["choices"]
            rest=[r for r in match if r[0] not in {x[0] for x in chosen} and r[2] not in ("subject","typo")]
            match=chosen+rest
        if not match:
            uncovered.append(str(i));continue
        quota=len(a["specialists"]) if a.get("specialists") else 1 if len(groups)>1 else 3
        for k,score,origin,signal in match[:quota]:
            r=index()[k]
            label=('Пункт '+str(i)+' · ') if len(groups)>1 else ''
            uncertain=(' · '+DESC[origin]) if origin in ('typo','subject','case','tentative') else ''
            s=reg['sources'][reference_for(k,task+" "+a.get('_focus',{}).get('subject',''))]
            extra.append(label+'**'+r["title"]+'** ('+k+uncertain+') · '+r['act']+' ['+s['id']+']('+review.original(s)+')')
        covered.extend(v[0] for v in match)
    if a.get('remarks') and uncovered:extra.append('Без узкого совпадения · пункты '+', '.join(uncovered)+'. Назначь им проверку по конкретному требованию.')
    if len(groups)==1 and not a.get('_focus') and not a.get('specialists') and not a.get('profiles') and not covered:
        nearby=alternatives(groups[0],covered,2)
        if nearby:
            extra.append("Надёжного выбора нет. Сопоставь просьбу с указателем experts с guide=true. По сходству текста возможны · "+", ".join(index()[k]["short"]+" ("+k+")" for k in nearby)+". Для точного выбора открой experts с ids.")
    if extra:
        extra.append("Подробности и исключения доступны через experts по коду. Учитывай новые ошибки вне перечня.")
    elif not any(r in body for r in ('ED-02','TX-04','GR-01')):extra.append(FALLBACK)
    return body+('\n\n'+'\n'.join(extra) if extra else '')
def main():
    parser=argparse.ArgumentParser(description='Выбор узких проверок с прямыми ссылками.')
    for key in ('task','context'):parser.add_argument('--'+key)
    for k in ('ids','profiles'):parser.add_argument('--'+k,nargs='+')
    for k in ('offset','limit'):parser.add_argument('--'+k,type=int)
    parser.add_argument('--expand',action='store_true');parser.add_argument('--raw',action='store_true')
    a=vars(parser.parse_args());raw=a.pop('raw')
    z=run(augment(review.registry()),{k:v for k,v in a.items() if v is not None})
    print(json.dumps(z,ensure_ascii=False) if raw else '\n'.join(to_lines(z)))
if __name__=='__main__':
    for f in (sys.stderr,sys.stdout):
        if hasattr(f,'reconfigure'):f.reconfigure(encoding='utf-8')
    try:main()
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);raise SystemExit(2)

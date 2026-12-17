"""Composable directions for a check. A candidate is never proof of a completed test."""
from __future__ import annotations
from pathlib import Path
import sys,re,functools,difflib,unicodedata,argparse,json
if __name__=="__main__":
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(Path(__file__).resolve().parent))
import review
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
            quality=distinct(v)
            if not quality:continue
            value=(len(v)*4+min(sum(map(len,v)),18)/4)*quality
            matches.append((value,quality<1.," + ".join(v)))
        if matches:
            val,ap,trigger=max(matches)
            marked[k]=(round(val+min(len(matches)-1,3)*1.5,2),"typo" if ap else "request",trigger)
    return marked

@functools.lru_cache(maxsize=1)
def cue_index():
    """Index by word prefix and grammatical role. No chat data is kept in this index."""
    by_word={}
    for k,item in index().items():
        for role,words in enumerate(item.get("facets",())):
            for word in words:by_word.setdefault(word,[]).append((k,role))
    return by_word

def grounded(s):
    """Require two distinct cues for subject and intended effect, and a third if ambiguous."""
    inverted=cue_index()
    found={}
    for pos,token in enumerate(re.findall(r'[^\W_]+',plain(s))[:640]):
        for n in range(min(len(token),22),1,-1):
            if n<4 and n!=len(token):continue
            word=token[:n]
            values=inverted.get(word)
            if not values:continue
            score=(1. if n>=5 else .9 if n==4 else .75)/(1+.20*(len(values)-1))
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
                if a+b<1.6 and (not c or a+b+c<1.95):continue
                score=5.5+3*(a+b)+2*c+int(abs(right-left)<=6)
                if best is None or best[0]<score:
                    best=(round(score,2),"object"," + ".join(x for x in (ob,op,third) if x))
        if best:candidates[k]=best
    return candidates

def targets(s,hint="",approx=True):
    s=review.operation(s)
    choices=lookup(s,approx)
    for k,item in grounded(s).items():
        if k not in choices:choices[k]=item
        else:choices[k]=(max(item[0],choices[k][0])+1.,*item[1:])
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
    return choices
def source(r):return {k:r[k] for k in ("id","title","kind","url","evidence_url","locator","finding","limit") if k in r}
def record(reg,k,score,reason,matched):
    obj=index()[k]
    return {**{f:v for f,v in obj.items() if f not in ('signals','sources','facets')},'score':score,'basis':reason,'signal':matched,
            'sources':[source(reg['sources'][sid]) for sid in obj['sources']],"path":"references/specialists/"+k+".md"}
def select(reg,task,context='',profile_ids=(),requested=(),*,wide=False):
    for k in requested:require(k in index(),"Неизвестная специализация · "+str(k)[:64])
    require(all(p in reg['profiles'] for p in profile_ids),"Проверь код основного раздела.")
    current=protected(task)
    choices=targets(current,context)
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
            prior=targets(protected(context[:2400]),"",False)
            for k,(score,_,sig) in prior.items():
                profile=index()[k]['profile']
                # This never grants authority for a side effect. Only carry object cues.
                if k in {'release','operation','package','recover','authority','commitment','status','remarks','only','resume','redact'}:continue
                if k in ('ports','device','states','graph') and review.object_features(current,context)['network']:continue
                if k=='channels' and frame['chat'] and not frame['network']:continue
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
        values=[z['title'],z['when'],z['act'],z['failure'],z['exception'],' '.join(' '.join(t) for t in z['facets']),' '.join(z['signals']).replace('+',' '),z['example']]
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
        for s in r['sources']:
            yield "• ["+s['id']+" · "+s['title']+"]("+review.original(s)+") · "+s["locator"]
            yield s['finding']+" "+s['limit']
    if not z['catalog']:yield "Следующий шаг · проверь и другие риски по точному входу. Для новых публикаций в library укажи код специализации как expert. Для связанного правила передай код в references."
    if z.get('next_offset') is not None:yield "Остальные специализации · experts с теми же условиями и offset="+str(z["next_offset"])
def recall(reg,request,task,manual=()):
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
    obj=" ".join(protected(x) for x in safe_fields)
    old=task.get("expert","")
    seen=set()
    # Do not let an arbitrary saved instruction introduce an operation.
    avoid={"release","authority","commitment","redact","package","operation","status","resume","remarks","only"}
    for x in safe_fields:
        for k,score,reason,hit in select(reg,x):
            if k in avoid or reason=="typo" or not score:continue
            links.append((k,score,"case",hit))
    links.sort(key=lambda t:-t[1])
    selected=[]
    for row in links:
        if row[0] not in seen:seen.add(row[0]);selected.append(row)
    by_name=index()
    if old in by_name and old not in avoid:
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
            s=reg['sources'][r['sources'][0]]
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

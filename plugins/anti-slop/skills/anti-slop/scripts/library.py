"""Bounded, offline publication search. Never treat a retrieval signal as approval."""
from __future__ import annotations
import sys,csv,io,re,sqlite3,json,gzip,hashlib,os,argparse,threading,functools
from pathlib import Path
if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    sys.dont_write_bytecode=True
from verify_result import require
from urllib.parse import quote
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]/"resources/library"
CATALOG_SHA="35fed4ce73e1c32c41c286252c51d664faa0cccc33046f2c043eef918b0a31de"
LOCAL=threading.local()
FIELDS="id year title author doi handle topic topics rules type score trace legacy terms blurb file offset bytes sha256".split()
TYPES=("all","strong","reviewed","legacy","trace","excluded")
def sha(b):return hashlib.sha256(b).hexdigest()
def norm(s):return s.casefold().replace("ё","е").strip()
@functools.lru_cache(maxsize=1)
def catalog():
    raw=(ROOT/"catalog.json").read_bytes()
    require(sha(raw)==CATALOG_SHA,"Индекс библиотеки изменён. Проверь целостность установленной версии.")
    obj=json.loads(raw)
    require(obj["schema"]==1,"Версия каталога не поддерживается.")
    return obj
def rows():
    c=catalog()
    compressed=(ROOT/"catalog.tsv.gz").read_bytes()
    require(len(compressed)==c["index_bytes"] and sha(compressed)==c["index_sha256"],"Контрольная сумма каталога публикаций не совпала.")
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as inp:
        raw=inp.read(c["text_bytes"]+1)
    require(len(raw)==c["text_bytes"],"Неполная распаковка индекса.")
    inp=csv.reader(io.StringIO(raw.decode('utf8'),newline=""),delimiter="\t",strict=True)
    require(next(inp)==FIELDS,"Нарушен состав полей каталога.")
    for row in inp:
        require(len(row)==len(FIELDS),"Индекс оборван.")
        yield row
def connect():
    if getattr(LOCAL,"db",None) is not None:return LOCAL.db
    m=catalog()
    db=sqlite3.connect(':memory:')
    db.row_factory=sqlite3.Row
    db.execute("pragma trusted_schema=off")
    db.execute("pragma temp_store=memory")
    schema=', '.join(k+(' INTEGER' if k in ('year','score','trace','legacy','bytes','offset') else ' TEXT')+(' PRIMARY KEY' if k=='id' else '') for k in FIELDS)
    with db:
        db.execute("create table papers("+schema+")")
        db.executemany("insert into papers values ("+','.join('?' for _ in FIELDS)+")",rows())
        require(db.execute('select count(*) from papers').fetchone()[0]==m['count'],"Число карточек отличается от оглавления.")
        db.execute("create index bydoi on papers(doi)")
        db.execute("create index byhandle on papers(handle)")
        db.execute("create temp table topics(k text primary key, words text)")
        db.executemany("insert into topics values (?,?)",[(k,norm(t['title']+' '+t['words']+' '+k)) for k,t in m['toc'].items()])
        try:
            db.execute("create virtual table idx using fts5(title,author,terms,blurb,navigation,tokenize='unicode61 remove_diacritics 2')")
        except sqlite3.OperationalError:
            raise ValueError("Установленный Python не поддерживает FTS5. Используй комплектную среду или открой указатель Markdown.") from None
        db.execute("""insert into idx(rowid,title,author,terms,blurb,navigation)
          select p.rowid,p.title,p.author,p.terms,replace(p.blurb,'ё','е'),t.words from papers p join topics t on p.topic=t.k""")
    db.execute('pragma query_only=on')
    LOCAL.db=db
    return db
def open_card(r):
    rel=r["file"]
    require(rel in catalog()['hashes'] and re.fullmatch('[a-z_]+/[0-9]{3}.md',rel),"Неизвестный раздел.")
    doc=ROOT/rel;off,n=int(r['offset']),int(r['bytes'])
    require(doc.resolve().is_relative_to(ROOT.resolve()) and not doc.is_symlink() and 0<n<=65536 and off>=0,"Путь или объём заметки не соответствует каталогу.")
    with doc.open('rb') as s:
        s.seek(off);raw=s.read(n)
    require(sha(raw)==r['sha256'],"Карточка изменилась или повреждена. Восстанови установку перед цитированием.")
    return raw.decode('utf8').strip()
def summary(r):
    m=catalog()
    return dict(id=r['id'],year=r['year'],title=r['title'],author=r['author'],doi=r['doi'],handle=r['handle'],topic=r['topic'],topics=r['topics'].split(),
        label=m['labels'][r['type']],level=r['type'],rules=r['rules'].split(),note=r['blurb'],strong=r['score']>=m['gate_min'],
        trace=bool(r['trace']),legacy=bool(r['legacy']),relative='resources/library/'+r['file'],url='https://aclanthology.org/'+r['id']+'/',pdf='https://aclanthology.org/'+r['id']+'.pdf')
def identifier(text):
    text=text.strip()
    text=re.sub(r'^(?:https?://)?(?:www\.)?aclanthology\.org/', '',text,flags=re.I)
    text=re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)','',text,flags=re.I)
    text=re.sub(r'^(?:https?://hdl\.handle\.net/|(?:handle|hdl):\s*)','',text,flags=re.I)
    return re.sub(r'(?:\.pdf)?(?:#page=\d+)?/?$','',text,flags=re.I)
def topics_for(profile,rules,reg,modules=None):
    meta=catalog();toc=meta['toc']
    spec=modules.get(profile) if modules else None
    if spec:return list(spec['topics'])
    require(profile in reg['profiles'],"Проверь имя профиля или специализации.")
    relevant={i for i,x in reg['rules'].items() if x['profile']==profile}
    direct=[k for k,t in toc.items() if relevant.intersection(t['rules'])]
    return list(dict.fromkeys([meta['profiles'][profile]]+direct))
def related(k):
    return dict(topic=k,**{f:catalog()["toc"][k][f] for f in ("title","question","control","count","strong")})
def query(reg,a,modules=None):
    a=dict(a)
    aid=a.get('id','').strip()
    terms=a.get('query','').strip()
    chapter=a.get('topic','').strip()
    profile=a.get('expert','').strip()
    rule=a.get('rule','').upper().strip()
    scope=a.get('focus','all')
    offset=a.get("offset",0);limit=a.get("limit",4)
    floor=a.get("since",0)
    require(type(offset) is int and 0<=offset<=100000 and type(limit) is int and 1<=limit<=20,"Смещение от нуля, выдача от 1 до 20 карточек.")
    require(type(floor) is int and (floor==0 or 1900<=floor<=2150) and scope in TYPES,"Проверь год и режим поиска.")
    require(len(terms)<=320 and len(aid)<=320,"Для точного поиска оставь заголовок, идентификатор или ключевые слова.")
    m=catalog()
    if not any((aid,terms,chapter,profile,rule,floor,scope!='all')):
        keys=list(m['toc'])
        n=offset+limit
        return dict(index=True,total=len(keys),entries=m["count"],strong=m["gate_count"],topics=[related(k) for k in keys[offset:n]],next_offset=n if n<len(keys) else None,offset=offset)
    if aid:
        require(not any((terms,chapter,profile,rule,floor,offset,scope!='all')),"Точный идентификатор передай отдельно от фильтров.")
        code=identifier(aid)
        r=connect().execute("select * from papers where id=? collate nocase or (doi!='' and doi=? collate nocase) or (handle!='' and handle=? collate nocase)",(code,code,code)).fetchone()
        require(r is not None,"Такой записи нет в этой подборке. Уточни идентификатор или найди фразу из заголовка.")
        return dict(index=False,total=1,offset=0,next_offset=None,card=open_card(r),rows=[summary(r)])
    sql='papers p';where=[];params=[];sorting='';extra=[];restrict=[];origin=None
    specialist=(modules or {}).get(profile,{})
    family=specialist.get("profile",profile) or (reg['rules'][rule]['profile'] if rule in reg['rules'] else '')
    anchors=[]
    if family:
        keys=([rule] if rule in reg['rules'] else specialist.get("rules") or [k for k,v in reg['rules'].items() if v["profile"]==family])
        ids=list(dict.fromkeys(list(specialist.get("sources",[]))+[sid for k in keys for sid in reg["rules"][k]['sources']]))
        if family in ('engineering','electrical'):ids.sort(key=lambda i:not i.startswith("ENG-"))
        for sid in ids:
            if sid not in reg["sources"]:continue
            src=reg["sources"][sid]
            from review import original
            anchors.append(dict(id=sid,title=src['title'],url=src['url'],direct=original(src),locator=src['locator']))
            if len(anchors)>=3:break
    if rule:
        require(rule in reg['rules'],"Неизвестное правило. Сначала прочти его код в review.")
        if m['rule_direct'].get(rule):
            where.append("instr(' '||p.rules||' ',?)>0");params.append(' '+rule+' ')
        else:
            origin=reg['rules'][rule]['profile']
            restrict.append(topics_for(origin,None,reg))
    if chapter:
        require(chapter in m['toc'],"Проверь код темы через library без запроса.")
        restrict.append([chapter])
    if profile:restrict.append(topics_for(profile,None,reg,modules))
    for topics in restrict:
        where.append('('+' or '.join("instr(' '||p.topics||' ',?)>0" for _ in topics)+')')
        params.extend(' '+q+' ' for q in topics)
    if scope=='strong':where.append('p.score>=4')
    if scope=='reviewed':where.append("p.type IN ('seed','direct','other','adjacent','unrelated')")
    if scope=='legacy':where.append('p.legacy=1')
    if scope=='trace':where.append('p.trace=1')
    if scope=='excluded':where.append("p.type in ('unrelated','excluded','uncertain')")
    if floor:where.append('p.year>=?');params.append(floor)
    if terms:
        tokens=re.findall(r'[^\W_]+',norm(terms),flags=re.U)
        require(tokens and len(tokens)<=32,"Выбери от одного до 32 слов для поиска.")
        tokens=list(dict.fromkeys(tokens))
        phrase=' AND '.join('"'+q+'"' + ('*' if len(q)>3 and re.search('[а-я]',q) else '') for q in tokens)
        sql+=' JOIN idx ON p.rowid=idx.rowid'
        where.append("idx match ?");params.append(phrase)
        if re.search('[a-zA-Z]',terms):
            sorting="case when lower(p.title)=lower(?) then 0 when instr(lower(p.title),lower(?))=1 then 1 when instr(lower(p.title),lower(?))>0 then 2 else 3 end, bm25(idx,10,6,3,6,0.025),"
            extra=[terms]*3
        else:
            sorting="case when instr(replace(p.blurb,'ё','е'),?)>0 then 0 else 1 end,"
            extra=[norm(terms)]
    cond=(' WHERE '+' and '.join(where)) if where else ''
    db=connect();total=db.execute('select count(*) from '+sql+cond,params).fetchone()[0]
    priority=sorting+"case p.type when 'seed' then 0 when 'direct' then 1 when 'unrelated' then 9 when 'excluded' then 8 when 'uncertain' then 7 when 'adjacent' then 5 else 3 end, p.score desc,p.year desc,p.id"
    result=db.execute('select p.* from '+sql+cond+' order by '+priority+' limit ? offset ?',params+extra+[limit,offset])
    records=[summary(r) for r in result]
    return dict(index=False,total=total,rows=records,offset=offset,next_offset=offset+limit if total>offset+limit else None,focus=scope,
                topics=[related(k) for k in dict.fromkeys(t for ls in restrict for t in ls)],expanded_to=origin,anchors=anchors,domain=family)
def one_line(s,cap=260):
    v=' '.join(str(s).split())
    return re.sub(r'([\\<>\[\]*_\x60|])',r'\\\1',v[:cap])+('…' if len(v)>cap else '')
def to_lines(z):
    if z.get('card'):
        yield from z["card"].splitlines()
        yield "В поставке · "+one_line(z['rows'][0]['relative'])
        return
    if z.get('index'):
        yield "Исследований · "+str(z["entries"])+" · тем · "+str(z["total"])+" · по строгому отбору · "+str(z['strong'])+"."
        for q in z['topics']:
            yield "• **"+q['title']+"** · "+q['topic']+" · "+str(q["count"])+" работ"
            yield q["question"]
        yield "Для поиска задай код темы в topic или слова в query. По идентификатору id открывается заметка с источником."
    else:
        n=len(z["rows"]);total=z['total']
        if z.get('anchors') and not z.get('offset'):
            yield "**Предметные источники профиля**"
            for x in z["anchors"]:yield "• ["+one_line(x["title"])+"]("+x.get('direct',x['url'])+") · "+one_line(x['locator'])
        if z.get('domain') in ('engineering','electrical'):
            yield "Для вывода по схеме или модели возьми действующий чертёж, перечень, требования и документацию применимого оборудования. Публикации ACL ниже относятся только к обработке текста и связей."
        if z.get("expanded_to"):yield "Прямая связь с этим правилом не установлена. Ниже предложены темы профиля "+z["expanded_to"]+"."
        if not n:
            yield "Совпадений на этой странице нет. Убери фильтр, попробуй слова из английского заголовка или открой оглавление."
        else:
            yield "Показаны работы "+str(z["offset"]+1)+"–"+str(z["offset"]+n)+" из "+str(total)+". Чтобы открыть одну, укажи её id."
            yield "Сверь вывод и пределы применения с оригиналом. Тематический поиск даёт кандидатов для чтения."
            for r in z['rows']:
                yield "• ["+one_line(r['title'],300)+"]("+r['url']+") · "+str(r['year'])+" · "+r['id']
                yield r['label']+" · "+catalog()['toc'][r['topic']]['title']+" · [оригинал]("+r['pdf']+")"
                if r['note']:yield one_line(r['note'],280)
            if len(z.get('topics',[]))==1:yield "Проверь в своей задаче · "+z['topics'][0]['control']
    if z.get("next_offset") is not None:yield "Далее · library с теми же условиями и offset="+str(z['next_offset'])
def main():
    import review
    parser=argparse.ArgumentParser(description="Поиск по библиотеке исследований и открытие карточки без вставки остальных статей.")
    parser.add_argument('--id')
    for k in ['query','topic','rule','expert']:parser.add_argument('--'+k)
    parser.add_argument('--focus',choices=TYPES)
    for k in ['since','limit','offset']:parser.add_argument('--'+k,type=int)
    parser.add_argument('--raw',action='store_true')
    args=parser.parse_args()
    modules=None
    if args.expert and (HERE/'specialists.py').is_file():
        import specialists
        modules=specialists.index()
    reg=review.registry()
    if modules:reg=specialists.augment(reg)
    z=query(reg,{k:v for k,v in vars(args).items() if v is not None and k!='raw'},modules)
    print(json.dumps(z,ensure_ascii=False) if args.raw else '\n'.join(to_lines(z)))
if __name__=='__main__':
    for f in (sys.stdout,sys.stderr):
        if hasattr(f,'reconfigure'):f.reconfigure(encoding='utf8')
    try:main()
    except (OSError,ValueError,sqlite3.Error,csv.Error) as e:
        print("Не удалось открыть библиотеку. "+one_line(e),file=sys.stderr)
        raise SystemExit(2)

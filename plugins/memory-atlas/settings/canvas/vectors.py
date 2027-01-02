"""Один процесс FastEmbed для пользовательских запросов, без сетевого слушателя."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
from collections import OrderedDict
from contextlib import closing
from struct import pack
# stdout используется только для сообщений о ходе работы. Вызовы библиотек пишут в stderr.
pipe = sys.stdout
sys.stdout = sys.stderr
base = (Path(os.environ["ATLAS_PROFILE"]) / "Запросы").resolve()
name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
headings = OrderedDict()
label = f"FastEmbedEmbeddingProvider:{name}:384"
model = None
vectors = OrderedDict()
deep_name = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
deep_model = None


def report(key, **fields):
    print(json.dumps({"id": key, **fields}, ensure_ascii=True), file=pipe, flush=True)


def cached_embeddings(key, encoder, name_key, width, entries, stats):
    """В кэше клиента только отпечатки и векторы опубликованных текстов. Вопросы остаются в RAM."""
    import numpy as np
    db = None
    cache = Path.cwd() / 'atlas-embeddings-v1.sqlite'
    unique = {hashlib.sha256((name_key + '\0' + text).encode()).digest(): text for text in entries}
    keys = [hashlib.sha256((name_key + '\0' + text).encode()).digest() for text in entries]
    known = {}
    try:
        if not cache.is_symlink() and (not cache.exists() or cache.is_file()):
            db = sqlite3.connect(cache, timeout=0.15)
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('CREATE TABLE IF NOT EXISTS items (digest BLOB PRIMARY KEY, data BLOB NOT NULL)')
    except (OSError, sqlite3.Error):
        if db:
            db.close()
        db = None
    try:
        for digest in unique:
            if digest in headings:
                headings.move_to_end(digest)
                known[digest] = headings[digest]
            elif db:
                try:
                    row = db.execute('SELECT data FROM items WHERE digest=?', (digest,)).fetchone()
                    if row and isinstance(row[0], bytes) and len(row[0]) == width*4:
                        arr = np.frombuffer(row[0], dtype='<f4')
                        if 0.999 <= np.linalg.norm(arr) <= 1.001:
                            known[digest] = arr
                            stats["disk"] += 1
                except sqlite3.Error:
                    db.close()
                    db = None
        pending = [d for d in unique if d not in known]
        stats['total'] += len(unique)
        stats['encoded'] += len(pending)
        for offset in range(0, len(pending), 16):
            batch = pending[offset:offset + 16]
            report(key, phase="profiles", count=offset, total=len(pending))
            for digest, v in zip(batch, encoder.embed([unique[d] for d in batch], batch_size=16), strict=True):
                if v.shape != (width,) or not np.isfinite(v).all():
                    raise ValueError("dimensions")
                known[digest] = np.asarray(v / max(np.linalg.norm(v), 1e-12), dtype='<f4')
            if db:
                try:
                    with db:
                        db.executemany('INSERT OR REPLACE INTO items VALUES(?,?)',
                                       [(d, known[d].tobytes()) for d in batch])
                        db.execute('DELETE FROM items WHERE rowid IN (SELECT rowid FROM items ORDER BY rowid DESC LIMIT -1 OFFSET 8192)')
                except sqlite3.Error:
                    db.close()
                    db = None
        headings.update(known)
        while len(headings) > 8192:
            headings.popitem(last=False)
        stats['persistent'] = db is not None
        return np.asarray([known[k] for k in keys], dtype=np.float32)
    finally:
        if db:
            db.close()


def card_index(key, src, deep):
    """Вектора двух моделей сравниваются только в своих пространствах. Набор карточек задаёт каждый запрос."""
    rows = []
    titles, texts = [], []
    # На крупных срезах основной KNN по фрагментам остаётся полным. Дополнительный разбор ограничен.
    query = """SELECT rowid, name, substr(body,1,6144) FROM cards
        WHERE name NOT GLOB 'Реестр/*' AND name NOT GLOB 'Связи/*'
        AND name NOT GLOB 'Наборы/*' AND name NOT GLOB 'История/*'
        AND name NOT GLOB 'Структуры/*'"""
    size = src.execute("SELECT count(*) FROM (" + query + ")").fetchone()[0]
    if size > 512:
        query += """ AND rowid IN (
            WITH per_part AS (
             SELECT card,id,row_number() OVER(PARTITION BY id ORDER BY score,card) pos FROM hits)
            SELECT card FROM per_part WHERE pos<=32 GROUP BY card ORDER BY min(pos),card LIMIT 1536)"""
    for card, path, source in src.execute(query + ' ORDER BY rowid'):
        body = re.sub(r"\A---\r?\n[\s\S]*?\r?\n---\r?\n", '', source).strip()
        if not body:
            continue
        match = re.search(r'^#\s+([^\n#]+)', body, re.M)
        title = (match.group(1).strip() if match else Path(path).stem)[:300]
        plain = re.sub(r"(^[- *]*(?:SHA-256|Поступление|Оригинал|Тип|Путь|Автоматическое извлечение).*$|^#{1,6} .+$|\[\[[^\]]+\]\])", '', body, flags=re.M)
        if not title or re.fullmatch(r'(?:Текст|Роли|Версия) \d{6}-\d{6}-[a-f0-9]+', title):
            continue
        # Только дословная выдержка, которую можно найти в текущей версии.
        line = next((s.strip() for s in plain.splitlines() if len(s.strip()) >= 12 and s.strip() in body), '')
        rows.append((card, title, (line or body)[:590]))
        titles.append(title)
        texts.append(title + "\n\n" + ' '.join(plain.split())[:530])
    stats = dict(total=0, encoded=0, disk=0, candidates=size)
    heads = cached_embeddings(key, model, name, 384, titles, stats)
    contexts = cached_embeddings(key, deep_model if deep else model, deep_name if deep else name,
                                 768 if deep else 384, texts, stats)
    peers = cached_embeddings(key, model, name, 384, texts, stats) if deep else None
    return rows, heads, contexts, peers, stats


def nearest(dst, n, rows, table, matches, field):
    import numpy as np
    if matches is None:
        return
    close = np.flatnonzero(matches >= 0.36)
    keep = close[np.argsort(-matches[close], kind="stable")[:32]]
    dst.executemany(f"INSERT INTO {table} VALUES(?,?,?,?)",
                    ((n, rows[i][0], round(float(matches[i]), 5), rows[i][field]) for i in keep))


def word_forms(src, dst, stats):
    """Раскрываем словоформы только из текущего среза. Ранжирование остаётся за FTS5."""
    try:
        from py_rust_stemmers import SnowballStemmer
    except ImportError:
        stats["forms"] = "unavailable"
        return
    from collections import defaultdict
    stemmer = SnowballStemmer('russian')
    def stem(words):
        return stemmer.stem_words([s.replace('ё', 'е') for s in words])
    parts = defaultdict(list)
    for idx, term in src.execute("""SELECT w.id,w.term FROM wanted w JOIN unique_questions u ON u.id=w.id
               WHERE u.leader=u.id AND length(term)>=4 AND NOT EXISTS (
               SELECT 1 FROM identifiers i WHERE i.id=w.id) ORDER BY w.id,w.weight DESC,term"""):
        if re.fullmatch('[а-яё]+', term):
            parts[idx].append(term)
    words = sorted({word for row in parts.values() for word in row})
    if not words:
        stats["forms"] = 0
        return
    roots = dict(zip(words, stem(words), strict=True))
    variants = {s: [] for s in roots.values() if len(s) >= 3}
    # По одному диапазону B-tree на префикс. Варианты берём только из разрешённых документов.
    prefixes = {s[:3] for s in variants}
    for start in sorted(prefixes):
        terms = src.execute("SELECT term,doc FROM terms WHERE term>=? AND term<? AND length(term)<=100",
                            (start, start[:-1]+chr(ord(start[-1])+1))).fetchall()
        for root, (form, count) in zip(stem([w for w,_ in terms]), terms, strict=True):
            if root in variants and re.fullmatch('[а-яё]+', form):
                variants[root].append((count, form))
    total = 0
    for idx, terms in parts.items():
        found = [(w, variants[roots[w]]) for w in terms if roots[w] in variants]
        dst.executemany("INSERT INTO form_terms VALUES(?,?,?)", ((idx,w,int(bool(v))) for w,v in found))
        tokens = sorted({(count, form) for _, v in found for count, form in v})
        if not tokens:
            continue
        expr = ' OR '.join('"' + form + '"' for _, form in tokens[:96])
        rows = src.execute("""SELECT rowid,round(bm25(cards,4.0,1.0),7),snippet(cards,1,'‹','›',' … ',64)
                              FROM cards WHERE cards MATCH ? ORDER BY 2,rowid LIMIT 48""", (expr,))
        dst.executemany("INSERT INTO form_hits VALUES(?,?,?,?)", ((idx,*row) for row in rows))
        total += 1
    stats["forms"] = total


def bounded_slices(text):
    """Не отдаём хвосты длинных строк на неявное усечение токенизатором."""
    if len(text) < 384 or max(encoder.token_count([text]) for encoder in (model, deep_model)
                              if encoder is not None) < 480:
        yield text
        return
    middle = len(text) // 2
    sep = max(text.rfind(ch, middle - 65, middle + 65) for ch in ('\n', ' ', '.', ';'))
    cut = sep + 1 if sep > 0 else middle
    yield from bounded_slices(text[:cut + 36])
    yield from bounded_slices(text[cut - 36:])



def embed(key):
    global model, deep_model
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("id")
    work = (base / key).resolve(strict=True)
    if work.parent != base:
        raise ValueError("root")
    start = time.monotonic()
    cold = model is None
    if cold:
        report(key, phase="loading")
        from fastembed import TextEmbedding
        model = TextEmbedding(model_name=name, cache_dir=os.environ["ATLAS_MODELS"],
                              local_files_only=True, enable_cpu_mem_arena=False, threads=4)
    options = json.loads((work / 'options.json').read_text(encoding='utf-8-sig'))
    deep = options.get('reranker') == 'mpnet'
    if deep and deep_model is None:
        from fastembed import TextEmbedding
        report(key, phase="loading")
        cold = True
        deep_model = TextEmbedding(model_name=deep_name, cache_dir=os.environ["ATLAS_MODELS"],
                                   local_files_only=True, enable_cpu_mem_arena=False, threads=4)
    import numpy as np
    from basic_memory.repository.semantic_chunking import split_text_into_chunks
    from basic_memory.repository.embedding_provider import unit_normalized
    report(key, phase="encoding")
    output = work / "intent"
    output.mkdir(exist_ok=True)
    if output.resolve().parent != work:
        raise ValueError("intent")
    temp = output / "vectors.part"
    result = output / "vectors.db"
    if result.exists() or temp.exists():
        raise FileExistsError("intent")
    # Небольшой индекс только вопроса. Схема совместима с входными таблицами semantic.sql.
    count = hits = chunks = 0
    with closing(sqlite3.connect((work / "query.db").as_uri() + "?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(temp)) as dst:
        dst.executescript("""
            CREATE TABLE entity(id INTEGER PRIMARY KEY, file_path TEXT UNIQUE);
            CREATE TABLE search_vector_chunks(id INTEGER PRIMARY KEY, entity_id INTEGER,
                source_type TEXT, embedding_status TEXT, embedding_model TEXT);
            CREATE TABLE search_vector_embeddings(embedding BLOB NOT NULL);
            CREATE TABLE title_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT, PRIMARY KEY(id,card));
            CREATE TABLE context_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT, PRIMARY KEY(id,card));
            CREATE TABLE peer_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT, PRIMARY KEY(id,card));
            CREATE TABLE form_hits(id INTEGER,card INTEGER,score REAL,evidence TEXT, PRIMARY KEY(id,card));
            CREATE TABLE form_terms(id INTEGER,term TEXT,found INTEGER, PRIMARY KEY(id,term));
        """)
        query = """SELECT q.id, coalesce(q.subject,''), replace(replace(q.body,'[[','［［'),']]','］］')
                   FROM questions q JOIN unique_questions u ON q.id=u.id AND u.leader=q.id
                   ORDER BY q.id"""
        total = src.execute("SELECT count(*) FROM unique_questions WHERE id=leader").fetchone()[0]
        rows, titles, contexts, peers, stats = card_index(key, src, deep)
        if rows:
            word_forms(src, dst, stats)
        report(key, phase="encoding")
        for n, subject, body in src.execute(query):
            # Служебный номер и путь запроса искажают представление коротких вопросов.
            question = (subject.strip() + "\n\n" + body.strip()).strip() if subject.strip() != body.strip() else body.strip()
            texts = [s for part in split_text_into_chunks(question) or [question] for s in bounded_slices(part)]
            dst.execute("INSERT INTO entity VALUES (?,?)", (n, f"{n}.md"))
            ids = [hashlib.sha256(s.encode()).digest() for s in texts]
            batch = {k: s for k, s in zip(ids, texts) if k not in vectors}
            hits += len(ids) - len(batch)
            if batch:
                for k, vector in zip(batch, model.embed(list(batch.values())), strict=True):
                    raw = pack("<384f", *unit_normalized(vector.tolist()))
                    if len(raw) != 384 * 4:
                        raise ValueError("dimension")
                    vectors[k] = raw
            best = context = peer = None
            extra = {}
            if deep and rows:
                missing = {k: txt for k, txt in zip(ids, texts) if (deep_name, k) not in vectors}
                if missing:
                    for k, v in zip(missing, deep_model.embed(list(missing.values()), batch_size=16), strict=True):
                        vectors[deep_name, k] = v / max(np.linalg.norm(v), 1e-12)
                extra = {k: vectors[deep_name, k] for k in ids}
            for k in ids:
                chunks += 1
                dst.execute("INSERT INTO search_vector_chunks VALUES (?,?,'entity','ready',?)", (chunks, n, label))
                dst.execute("INSERT INTO search_vector_embeddings(rowid,embedding) VALUES(?,?)", (chunks, vectors[k]))
                if rows:
                    vector = np.frombuffer(vectors[k], dtype="<f4")
                    score = titles @ vector
                    best = score if best is None else np.maximum(best, score)
                    relevance = contexts @ (extra[k] if deep else vector)
                    context = relevance if context is None else np.maximum(context, relevance)
                    if peers is not None:
                        near = peers @ vector
                        peer = near if peer is None else np.maximum(peer, near)
                vectors.move_to_end(k)
            nearest(dst, n, rows, 'title_hits', best, 1)
            nearest(dst, n, rows, 'context_hits', context, 2)
            nearest(dst, n, rows, 'peer_hits', peer, 2)
            while len(vectors) > 768:
                vectors.popitem(last=False)
            count += 1
            if total > 8 and (count == 1 or count % 8 == 0):
                report(key, phase="encoding", count=count, total=total)
        if count != total or not chunks:
            raise ValueError("count")
        dst.commit()
    temp.replace(result)
    report(key, phase="ready", queries=count, chunks=chunks, cached=hits, cold=cold,
           titles=len(rows), profiles=stats, contextModel='mpnet' if deep else 'minilm',
           ms=round((time.monotonic() - start) * 1000))


for line in sys.stdin:
    token = line.strip()
    try:
        embed(token)
    except Exception as exc:
        report(token, phase="failed", reason=type(exc).__name__)

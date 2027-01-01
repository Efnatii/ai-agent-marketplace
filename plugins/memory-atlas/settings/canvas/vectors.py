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
from types import SimpleNamespace

# stdout используется только для сообщений о ходе работы. Вызовы библиотек пишут в stderr.
pipe = sys.stdout
sys.stdout = sys.stderr
base = (Path(os.environ["ATLAS_PROFILE"]) / "Запросы").resolve()
name = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
label = f"FastEmbedEmbeddingProvider:{name}:384"
model = None
vectors = OrderedDict()


def report(key, **fields):
    print(json.dumps({"id": key, **fields}, ensure_ascii=True), file=pipe, flush=True)


def embed(key):
    global model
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
    from basic_memory.repository.semantic_chunking import compose_row_source_text, split_text_into_chunks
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
        """)
        query = """SELECT q.id, coalesce(q.subject,''), replace(replace(q.body,'[[','［［'),']]','］］')
                   FROM questions q JOIN unique_questions u ON q.id=u.id AND u.leader=q.id
                   ORDER BY q.id"""
        total = src.execute("SELECT count(*) FROM unique_questions WHERE id=leader").fetchone()[0]
        for n, subject, body in src.execute(query):
            doc = SimpleNamespace(type="entity", title=str(n), permalink=f"atlas-questions/{n}",
                                  content_snippet=f"## Вопрос\n\n{subject}\n\n{body}".strip())
            texts = split_text_into_chunks(compose_row_source_text(doc))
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
            for k in ids:
                chunks += 1
                dst.execute("INSERT INTO search_vector_chunks VALUES (?,?,'entity','ready',?)", (chunks, n, label))
                dst.execute("INSERT INTO search_vector_embeddings(rowid,embedding) VALUES(?,?)", (chunks, vectors[k]))
                vectors.move_to_end(k)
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
           ms=round((time.monotonic() - start) * 1000))


for line in sys.stdin:
    token = line.strip()
    try:
        embed(token)
    except Exception as exc:
        report(token, phase="failed", reason=type(exc).__name__)

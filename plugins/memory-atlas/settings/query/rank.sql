-- Общие ведомости для поиска по тексту и смешанного поиска. До запуска сводки.
.bail on
BEGIN;
DROP TABLE IF EXISTS ranked;
DROP TABLE IF EXISTS sources;
DROP TABLE IF EXISTS coverage;
DROP TABLE IF EXISTS blocks;
DROP TABLE IF EXISTS warnings;
DROP TABLE IF EXISTS plan;
DROP TABLE IF EXISTS nearby;
-- Вес BM25 и косинус имеют разные единицы. Складываем обратные места (RRF).
-- Обозначения фильтруются до объединения. Точное условие всегда исполняется отдельно.
CREATE TABLE IF NOT EXISTS title_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE IF NOT EXISTS context_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE IF NOT EXISTS model_order(id INTEGER,card INTEGER,weight REAL,PRIMARY KEY(id,card));
CREATE TABLE IF NOT EXISTS peer_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE IF NOT EXISTS form_hits(id INTEGER,card INTEGER,score REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE IF NOT EXISTS form_terms(id INTEGER,term TEXT,found INTEGER,PRIMARY KEY(id,term));
CREATE TEMP TABLE limits AS
 WITH request AS MATERIALIZED (SELECT coalesce(CAST(readfile('options.json') AS TEXT),'{}') p)
 SELECT CASE WHEN p->>'$.depth' IN (3,5,8) THEN p->>'$.depth' ELSE 5 END depth,
   coalesce(p->>'$.semanticSources',1) admit,
   CASE WHEN p->>'$.reranker'='mpnet' THEN 0.55 ELSE 0.45 END minimum FROM request;
CREATE TEMP TABLE exact_ids AS SELECT DISTINCT id FROM identifiers;
CREATE UNIQUE INDEX exact_id ON exact_ids(id);
CREATE TEMP TABLE lexical AS
 WITH raw AS (
  SELECT h.id,h.card,h.score,h.evidence FROM hits h WHERE NOT EXISTS(SELECT 1 FROM exact_ids WHERE id=h.id)
   OR EXISTS(SELECT 1 FROM anchored a WHERE a.id=h.id AND a.card=h.card)
  UNION ALL SELECT f.id,f.card,f.score,f.evidence FROM form_hits f WHERE NOT EXISTS(SELECT 1 FROM hits h WHERE h.id=f.id AND h.card=f.card)
   AND NOT EXISTS(SELECT 1 FROM exact_ids WHERE id=f.id))
 SELECT h.*,row_number() OVER (PARTITION BY h.id ORDER BY h.score,h.card) pos,
        f.score form_score,CASE WHEN f.card IS NOT NULL THEN row_number() OVER
         (PARTITION BY h.id ORDER BY f.score IS NULL, f.score, h.card) END form_pos
 FROM raw h LEFT JOIN form_hits f USING(id,card);
CREATE UNIQUE INDEX lexical_key ON lexical(id,card);
CREATE TEMP TABLE vectors AS
 WITH pairs AS (
  SELECT id,card FROM semantic WHERE id IN (SELECT id FROM unique_questions WHERE id=leader)
  UNION SELECT id,card FROM title_hits UNION SELECT id,card FROM context_hits UNION SELECT id,card FROM peer_hits),
 combined AS (
  SELECT p.id,p.card,s.similarity passage,t.similarity heading,d.similarity context,b.similarity peer,
         coalesce(s.evidence,d.evidence,b.evidence,t.evidence) evidence,
         max(coalesce(s.similarity,0)*0.92,coalesce(t.similarity,0)*0.88,coalesce(b.similarity,0),coalesce(d.similarity,0)) relevance
  FROM pairs p LEFT JOIN semantic s USING(id,card) LEFT JOIN title_hits t USING(id,card)
  LEFT JOIN context_hits d USING(id,card) LEFT JOIN peer_hits b USING(id,card)
  JOIN cards c ON c.rowid=p.card
  WHERE c.name NOT GLOB 'Связи/*' AND c.name NOT GLOB 'Наборы/*' AND c.name NOT GLOB 'Реестр/*'
  AND NOT EXISTS(SELECT 1 FROM exact_ids WHERE id=p.id)),
 votes AS (
  SELECT *,
    CASE WHEN passage IS NOT NULL THEN 0.50/(4+row_number() OVER (PARTITION BY id ORDER BY passage DESC,card)) ELSE 0 END +
    CASE WHEN heading IS NOT NULL THEN 0.70/(4+row_number() OVER (PARTITION BY id ORDER BY heading DESC,card)) ELSE 0 END +
    CASE WHEN context IS NOT NULL THEN (CASE WHEN (SELECT minimum FROM limits)>0.50 THEN 1.65 ELSE 1.1 END)/
     (4+row_number() OVER (PARTITION BY id ORDER BY context DESC,card)) ELSE 0 END +
    CASE WHEN peer IS NOT NULL THEN 0.9/(4+row_number() OVER (PARTITION BY id ORDER BY peer DESC,card)) ELSE 0 END votes
  FROM combined)
 SELECT *,row_number() OVER (PARTITION BY id ORDER BY votes DESC,relevance DESC,card) pos FROM votes;
CREATE UNIQUE INDEX vector_key ON vectors(id,card);
-- Одиночные общие слова не подтверждают вопрос о неизвестной теме.
-- Точные запросы, коды, ссылки, вложения и явно привязанные записи проходят отдельно.
CREATE TABLE IF NOT EXISTS signals(card INTEGER,kind TEXT,weight REAL);
CREATE TEMP TABLE incomplete AS
 WITH stems AS (
   SELECT DISTINCT w.id,w.term stem,coalesce(f.found,
    EXISTS(SELECT 1 FROM terms t WHERE t.term=w.term) OR
    (length(w.term)>=6 AND EXISTS(SELECT 1 FROM terms t WHERE substr(t.term,1,5)=substr(w.term,1,5)
      AND substr(t.term,1,6)=substr(w.term,1,6)))) OR
    EXISTS(SELECT 1 FROM hints h WHERE w.term GLOB h.root||'*') present
    FROM wanted w JOIN unique_questions u ON u.id=w.id AND u.id=u.leader
    LEFT JOIN form_terms f USING(id,term)
    WHERE length(w.term)>=3 AND NOT EXISTS(SELECT 1 FROM sqlite_schema WHERE name='direct')
    AND NOT EXISTS(SELECT 1 FROM exact_ids i WHERE i.id=w.id)),
 shares AS (SELECT id,stem,max(present) found FROM stems GROUP BY id,stem)
 SELECT id FROM shares GROUP BY id HAVING count(*)>=3 AND sum(found)*2<=count(*);
CREATE UNIQUE INDEX incomplete_ids ON incomplete(id);
-- Два соседних значимых слова подтверждаем фразой FTS5. Служебный заголовок
-- раздела не должен заглушать точную формулировку в теле запроса.
CREATE TEMP TABLE phrases AS
 WITH spans AS (
  SELECT doc id,term a,lead(term,1) OVER w b,lead(term,2) OVER w c,lead(term,3) OVER w d
   FROM tokens WHERE doc IN (SELECT id FROM incomplete) WINDOW w AS (PARTITION BY doc ORDER BY offset)),
 runs AS (SELECT id,a,b FROM spans UNION ALL SELECT id,a,c FROM spans UNION ALL SELECT id,a,d FROM spans),
 pairs AS (
  SELECT DISTINCT r.id, '"'||substr(a,1,6)||'"* + "'||substr(b,1,6)||'"*' expr
  FROM runs r JOIN wanted x ON x.id=r.id AND x.term=a JOIN wanted y ON y.id=r.id AND y.term=b
  LEFT JOIN form_terms u ON u.id=r.id AND u.term=a LEFT JOIN form_terms v ON v.id=r.id AND v.term=b
  WHERE a<>b AND length(a)>=4 AND length(b)>=4 AND coalesce(u.found,1) AND coalesce(v.found,1)),
 shortlist AS (SELECT *,row_number() OVER (PARTITION BY id ORDER BY expr) ordinal FROM pairs)
 SELECT id,group_concat(expr,' OR ') phrase FROM shortlist WHERE ordinal<=96 GROUP BY id;
CREATE TEMP TABLE corroborated AS
 SELECT f.id,cards.rowid card FROM phrases f CROSS JOIN cards WHERE cards MATCH f.phrase;
CREATE UNIQUE INDEX corroborated_key ON corroborated(id,card);
CREATE TEMP TABLE weak AS SELECT l.id,l.card,l.evidence,l.pos
 FROM lexical l JOIN incomplete z USING(id) LEFT JOIN vectors v USING(id,card)
 WHERE l.score>-90 AND coalesce(v.context,0)<(SELECT minimum FROM limits) AND
   coalesce(v.passage,0)<0.50 AND coalesce(v.heading,0)<0.50 AND coalesce(v.peer,0)<0.45
   AND NOT EXISTS (SELECT 1 FROM signals s WHERE s.card=l.card)
   AND NOT EXISTS (SELECT 1 FROM corroborated m WHERE l.id=m.id AND l.card=m.card)
   AND NOT EXISTS (SELECT 1 FROM model_order m WHERE l.id=m.id AND l.card=m.card);
CREATE UNIQUE INDEX weak_pair ON weak(id,card);
CREATE TEMP TABLE candidates AS
 WITH pairs AS (
 SELECT l.id,l.card FROM lexical l WHERE NOT EXISTS (SELECT 1 FROM weak w WHERE l.id=w.id AND l.card=w.card)
 UNION SELECT id,card FROM vectors WHERE pos<=(SELECT depth FROM limits) AND (SELECT admit FROM limits)
  AND (context>=(SELECT minimum FROM limits) OR peer>=0.45 OR heading>=0.56 OR passage>=0.60 OR
   (passage>=0.44 AND heading>=0.46 AND relevance>=0.50) OR
   (id NOT IN (SELECT id FROM incomplete) AND relevance>=0.42 AND
    ((coalesce(passage,0)>=0.42)+(coalesce(heading,0)>=0.42)+(coalesce(peer,0)>=0.42)+(coalesce(context,0)>=0.42))>=2)))
 SELECT p.id,p.card,coalesce(l.evidence,v.evidence) evidence,l.score bm25,l.pos by_text,v.pos by_meaning,
        v.passage,v.heading,v.context,v.peer,l.form_pos,
        max(coalesce(v.passage,0),coalesce(v.heading,0),coalesce(v.context,0),coalesce(v.peer,0)) similarity,
        CASE WHEN l.score<=-90 OR p.id IN (SELECT id FROM exact_ids) OR NOT EXISTS(SELECT 1 FROM vectors v1 WHERE v1.id=p.id)
             THEN l.score*(CASE WHEN l.score<=-90 THEN 1 ELSE coalesce(g.weight,1) END) ELSE
         -1.0 * coalesce(g.weight,1) *
           (coalesce(0.8/(5+l.pos),0)+coalesce(0.35/(5+l.form_pos),0)+coalesce(v.votes,0)
            + CASE WHEN EXISTS(SELECT 1 FROM corroborated m WHERE m.id=p.id AND m.card=p.card) THEN 0.32 ELSE 0 END) END score
 FROM pairs p LEFT JOIN lexical l USING(id,card) LEFT JOIN vectors v USING(id,card) LEFT JOIN model_order g USING(id,card);
CREATE TABLE ranked AS
 WITH chosen AS (SELECT *,row_number() OVER (PARTITION BY id ORDER BY score,by_text IS NULL,card) position FROM candidates)
 SELECT u.id,c.card,c.score,c.evidence,nullif(c.similarity,0) similarity,c.position,c.bm25,c.by_text,c.by_meaning,c.passage,c.heading,c.context,c.peer,c.form_pos
 FROM chosen c JOIN unique_questions u ON u.leader=c.id WHERE c.position<=(SELECT depth FROM limits);
CREATE TABLE nearby AS
 WITH suggestions AS (
  SELECT v.id,v.card,c.name,max(coalesce(v.passage,0),coalesce(v.heading,0),coalesce(v.context,0),coalesce(v.peer,0)) similarity,v.evidence,
    'meaning' reason,v.pos ordinal
  FROM vectors v JOIN cards c ON c.rowid=v.card
  WHERE v.relevance>=0.46 AND NOT EXISTS(SELECT 1 FROM lexical h WHERE h.id=v.id AND h.card=v.card)
  UNION ALL SELECT w.id,w.card,c.name,null,w.evidence,'words',w.pos+1 FROM weak w JOIN cards c ON c.rowid=w.card),
 chosen AS (
  SELECT s.*,row_number() OVER (PARTITION BY s.id ORDER BY s.ordinal,s.card) position FROM suggestions s
  WHERE NOT EXISTS(SELECT 1 FROM ranked r WHERE r.id=s.id AND r.card=s.card))
 SELECT * FROM chosen WHERE position<=3;
CREATE UNIQUE INDEX nearby_rank ON nearby(id,position);
CREATE UNIQUE INDEX by_part ON ranked(id,position);
CREATE TEMP TABLE attribution AS
 SELECT card,max(by_text IS NOT NULL) words,max(by_meaning IS NOT NULL) meaning FROM ranked GROUP BY card;
CREATE TABLE sources AS
 SELECT c.rowid card,c.name,min(r.id) first_part,count(distinct r.id) parts
 FROM ranked r JOIN cards c ON c.rowid=r.card GROUP BY c.rowid,c.name;
CREATE TABLE coverage AS
 SELECT count(*) segments,count(distinct r.id) matched,count(*)-count(distinct r.id) missed,
 (SELECT count(*) FROM sources) documents,(SELECT count(*) FROM cards) library FROM questions s LEFT JOIN ranked r ON r.id=s.id AND r.position=1;
.once coverage.json
SELECT json_object('segments',segments,'matched',matched,'missed',missed,'documents',documents,'library',library,
 'missing_ids',(SELECT count(distinct term) FROM identifiers WHERE NOT present),'mode',(SELECT mode FROM methods),
 'suggested_parts',(SELECT count(distinct id) FROM nearby),'semantic_parts',(SELECT count(distinct id) FROM ranked WHERE similarity IS NOT NULL),
 'distinct_texts',(SELECT count(distinct leader) FROM unique_questions),'depth',(SELECT depth FROM limits),
 'requiredCodes',(SELECT count(*) FROM exact_ids JOIN unique_questions USING(id) WHERE id=leader),
 'lexicalCandidates',(SELECT count(distinct card) FROM lexical),'vectorCandidates',(SELECT count(distinct card) FROM vectors),
 'weakWords',(SELECT count(distinct card) FROM weak),'wordForms',(SELECT count(distinct id) FROM form_hits),
 'peerCandidates',(SELECT count(distinct card) FROM peer_hits),
 'textOnly',(SELECT count(*) FROM attribution WHERE NOT meaning),
 'both',(SELECT count(*) FROM attribution WHERE words AND meaning),
 'semanticOnly',(SELECT count(*) FROM attribution WHERE NOT words)) FROM coverage;
.once trace.jsonl
SELECT json_object('part',s.id,'block',s.part,'lines',json_array(s.start_line,s.end_line),'offset',s.offset_chars,'heading',s.subject,
 'missing_ids',json((SELECT json_group_array(term) FROM identifiers i WHERE i.id=s.id AND NOT present)),'terms',e.expr,
 'suggestions',json((SELECT json_group_array(json_object('source',name,'cosine',similarity,'reason',reason) ORDER BY position) FROM nearby n WHERE n.id=s.id)),
 'hits',json(coalesce((SELECT json_group_array(json_object('id',r.card,'source',src.name,'score',round(r.score,7),'cosine',r.similarity,
 'bm25',r.bm25,'text_rank',r.by_text,'meaning_rank',r.by_meaning,'forms_rank',r.form_pos,'heading',r.heading,'passage',r.passage,'context',r.context,'peer',r.peer,'fragment',r.evidence) ORDER BY position)
 FROM ranked r JOIN sources src ON src.card=r.card WHERE r.id=s.id),'[]'))) FROM questions s LEFT JOIN expressions e ON s.id=e.id ORDER BY s.id;
.once sources.md
SELECT '## Что проверено'||char(10)||char(10)||'Способ поиска — '||(SELECT mode FROM methods)||'. Частей запроса — '||segments||'. С совпадениями — '||matched||'. Без совпадений — '||missed||
 '. Просмотрено карточек — '||library||'. Подобрано — '||documents||'.'||char(10) FROM coverage;
.output matches.md
SELECT '## Источники и выдержки'||char(10);
SELECT '- ['||src.card||'] '||src.name||' · совпало частей '||src.parts||char(10)||'  > '||
 replace(replace(substr((SELECT evidence FROM ranked WHERE card=src.card ORDER BY position,score,id LIMIT 1),1,580),char(10),' '),char(13),' ')||char(10)
 FROM sources src ORDER BY first_part,card;
SELECT '### Части без опоры в библиотеке'||char(10)||'Номера находятся в trace.jsonl. Для них нужна отдельная проверка.'||char(10)
 WHERE (SELECT missed FROM coverage)>0;
SELECT '- № '||q.id||' · строки '||start_line||'–'||end_line||' · '||subject FROM questions q WHERE NOT EXISTS (SELECT 1 FROM ranked WHERE id=q.id);
SELECT char(10)||'### Не найдены точные обозначения с цифрами'||char(10)
 WHERE EXISTS(SELECT 1 FROM identifiers WHERE NOT present);
SELECT '- '||term||' · в частях '||group_concat(id,', ' ORDER BY id) FROM identifiers WHERE NOT present GROUP BY term ORDER BY term;
SELECT char(10)||'### Нужна проверка'||char(10)||char(10)||
 'Не хватает подтверждений. Эти карточки не служат основанием для ответа по указанной части.'||char(10)
 WHERE EXISTS(SELECT 1 FROM nearby);
SELECT '- № '||n.id||' · '||n.name||CASE WHEN n.reason='words' THEN ' · часть слов' ELSE ' · сходство '||n.similarity END||char(10)||
 '  > '||replace(replace(substr(n.evidence,1,380),char(10),' '),char(13),' ')||char(10)
 FROM nearby n JOIN unique_questions u ON u.id=n.id AND u.id=u.leader ORDER BY n.id,n.position;
.output Опоры.md
SELECT '## Основания по каждому вопросу'||char(10)||char(10)||'По одному фрагменту с наилучшим совпадением для каждой различающейся части. Номер в квадратных скобках связывает выдержку с источником ниже. Знаки ‹ › выделяют слова поиска.'||char(10);
SELECT '### № '||q.id||' · '||replace(replace(coalesce(nullif(q.subject,''),'строки '||q.start_line||'–'||q.end_line),'<','‹'),'>','›')||char(10)||char(10)||
 coalesce('['||r.card||'] '||s.name||char(10)||char(10)||'    '||replace(replace(r.evidence,char(13),''),char(10),char(10)||'    '),'Нет точного основания.')||char(10)
 FROM questions q JOIN unique_questions u ON u.id=q.id AND q.id=u.leader LEFT JOIN ranked r ON q.id=r.id AND r.position=1 LEFT JOIN sources s USING(card) ORDER BY q.id;
.output Вопросы.md
SELECT '# Проверка всех частей'||char(10)||char(10)||'Дословные повторы приведены один раз. Все строки и повторы перечислены в trace.jsonl.'||char(10);
SELECT '## № '||q.id||' · строки '||q.start_line||'–'||q.end_line||' · повторов с учётом первого '||
 (SELECT count(*) FROM unique_questions u2 WHERE u2.leader=u.leader)||char(10)||char(10)||
 '    '||replace(q.body,char(10),char(10)||'    ')||char(10)||char(10)||
 coalesce((SELECT group_concat('['||r.card||'] '||src.name||char(10)||char(10)||'    '||replace(r.evidence,char(10),char(10)||'    '),char(10)||char(10) ORDER BY position)
 FROM ranked r JOIN sources src USING(card) WHERE r.id=q.id),'Прямых совпадений нет.')||char(10)
 FROM questions q JOIN unique_questions u ON u.id=q.id AND q.id=u.leader ORDER BY q.id;
.output stdout
-- Сводка объединяет только точные повторы одного вопроса. Разные вопросы по одному основанию сохраняются.
CREATE TABLE warnings(level INTEGER,ordinal INTEGER,PRIMARY KEY(level,ordinal));
CREATE TABLE blocks(level INTEGER,ordinal INTEGER,body TEXT NOT NULL,PRIMARY KEY(level,ordinal));
WITH proposals AS (
 SELECT r.id,r.card,r.evidence,src.name,r.position,s.subject,s.body,
 u.leader
 FROM ranked r JOIN sources src USING(card) JOIN questions s ON s.id=r.id JOIN unique_questions u ON u.id=r.id
 WHERE r.position=1 OR r.score<=(SELECT score*0.82 FROM ranked WHERE ranked.id=r.id AND position=1))
INSERT INTO blocks SELECT 0,row_number() OVER (ORDER BY id,position,card),
 'Вопрос '||id||' '||subject||char(10)||body||char(10)||
 '['||card||'] '||substr(name,1,125)||char(10)||replace(replace(replace(substr(evidence,1,850),'‹',''),'›',''),char(13),'') FROM proposals WHERE id=leader;
CREATE TABLE plan AS
 WITH RECURSIVE levels(level,jobs) AS (
 SELECT 1,(count(*)+2)/3 FROM blocks HAVING count(*)>0
 UNION ALL SELECT level+1,(jobs+2)/3 FROM levels WHERE jobs>1)
 SELECT level,value job FROM levels,generate_series(1,jobs);
COMMIT;
SELECT segments||' parts, '||matched||' matched, '||documents||' sources, '||(SELECT count(*) FROM plan)||' summaries' FROM coverage;

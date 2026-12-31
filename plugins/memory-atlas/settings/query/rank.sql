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
-- Заголовок и список переходов не служат основанием для вывода по сходству.
-- Варианты без текстового совпадения доступны отдельно для ручной проверки.
CREATE TABLE nearby AS
 SELECT * FROM (
  SELECT s.id,s.card,c.name,s.similarity,s.evidence,
    row_number() OVER (PARTITION BY s.id ORDER BY s.similarity DESC,s.card) position
  FROM semantic s JOIN cards c ON c.rowid=s.card
  WHERE s.similarity>=0.57 AND NOT EXISTS(SELECT 1 FROM hits h WHERE h.id=s.id AND h.card=s.card)
    AND NOT EXISTS(SELECT 1 FROM identifiers i WHERE i.id=s.id)
    AND c.name NOT GLOB 'Связи/*' AND c.name NOT GLOB 'Наборы/*' AND c.name NOT GLOB 'Реестр/*')
 WHERE position<=3;
CREATE UNIQUE INDEX nearby_rank ON nearby(id,position);
CREATE TABLE ranked AS
 WITH joined AS (
 SELECT h.id,h.card,h.score*(1+max(0,coalesce(s.similarity,0)-0.42)*1.6) score,h.evidence,s.similarity
 FROM hits h LEFT JOIN semantic s USING(id,card)),
 chosen AS (SELECT *,row_number() OVER (PARTITION BY id ORDER BY score,card) position FROM joined j
 WHERE NOT EXISTS(SELECT 1 FROM identifiers i WHERE i.id=j.id) OR EXISTS(SELECT 1 FROM anchored a WHERE a.id=j.id AND a.card=j.card))
 SELECT u.id,c.card,c.score,c.evidence,c.similarity,c.position FROM chosen c JOIN unique_questions u ON u.leader=c.id WHERE c.position<=3;
CREATE UNIQUE INDEX by_part ON ranked(id,position);
CREATE TABLE sources AS
 SELECT c.rowid card,c.name,min(r.id) first_part,count(distinct r.id) parts
 FROM ranked r JOIN cards c ON c.rowid=r.card GROUP BY c.rowid,c.name;
CREATE TABLE coverage AS
 SELECT count(*) segments,count(distinct r.id) matched,count(*)-count(distinct r.id) missed,
 (SELECT count(*) FROM sources) documents,(SELECT count(*) FROM cards) library FROM questions s LEFT JOIN ranked r ON r.id=s.id AND r.position=1;
.once coverage.json
SELECT json_object('segments',segments,'matched',matched,'missed',missed,'documents',documents,'library',library,'missing_ids',(SELECT count(distinct term) FROM identifiers WHERE NOT present),'mode',(SELECT mode FROM methods),'suggested_parts',(SELECT count(distinct id) FROM nearby),'semantic_parts',(SELECT count(distinct id) FROM ranked WHERE similarity IS NOT NULL),'distinct_texts',(SELECT count(distinct leader) FROM unique_questions)) FROM coverage;
.once trace.jsonl
SELECT json_object('part',s.id,'block',s.part,'lines',json_array(s.start_line,s.end_line),'offset',s.offset_chars,'heading',s.subject,
 'missing_ids',json((SELECT json_group_array(term) FROM identifiers i WHERE i.id=s.id AND NOT present)),'terms',e.expr,
 'suggestions',json((SELECT json_group_array(json_object('source',name,'cosine',similarity) ORDER BY position) FROM nearby n WHERE n.id=s.id)),
 'hits',json(coalesce((SELECT json_group_array(json_object('id',r.card,'source',src.name,'score',round(r.score,7),'cosine',r.similarity,'fragment',r.evidence) ORDER BY position)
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
SELECT char(10)||'### Отдельно проверить по смыслу'||char(10)||char(10)||
 'У этих карточек нет текстового совпадения по данному вопросу. В число найденных оснований и в сводку они не включены.'||char(10)
 WHERE EXISTS(SELECT 1 FROM nearby);
SELECT '- № '||n.id||' · '||n.name||' · сходство '||n.similarity||char(10)||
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

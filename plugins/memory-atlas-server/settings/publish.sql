-- Проекции изменяемы. Архив версий, исходные материалы и закрытые пакеты не перезаписываются.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE cards(path TEXT PRIMARY KEY,body TEXT NOT NULL);
CREATE TEMP TABLE available AS
 SELECT *,topic||' · '||lower(substr(hex(sha3(family||'/'||item,256)),1,8)) object_name,
 family||' · '||lower(substr(hex(sha3(family,256)),1,8)) set_name
 FROM entries WHERE status IN ('indexed','review','ai-error');
CREATE INDEX object_view ON available(family,item,received,id);
CREATE INDEX group_view ON available(family,tag,kind);
CREATE TEMP TABLE objects AS SELECT family,item,object_name,set_name,min(received) first_seen,max(received) last_seen,count(*) n
 FROM available GROUP BY family,item,object_name,set_name;
CREATE UNIQUE INDEX by_key ON objects(family,item);
-- Совпадения по вектору без подтверждения по содержимому не публикуются.
CREATE TEMP TABLE anchors AS
 SELECT n.src,n.dst,n.similarity,group_concat(k.term,', ' ORDER BY length(k.term) DESC,k.term) common
 FROM neighbors n JOIN keywords k ON k.receipt=n.src JOIN keywords h ON h.receipt=n.dst AND h.term=k.term
 JOIN statistics s ON s.term=k.term
 WHERE s.doc<=max(CASE WHEN k.term GLOB '*[0-9]*' THEN 12 ELSE 3 END,(SELECT count(*)/12 FROM corpus))
 AND k.term NOT IN ('распознанный','проверки','фильтр','распознавания','2024','2025','2026','2027','2028','2029','2030')
 GROUP BY n.src,n.dst,n.similarity HAVING count(*)>=3 OR sum(k.term GLOB '*[0-9]*')>=1;
-- Обратные ссылки пересчитываются и при появлении цели после пометки.
CREATE TEMP VIEW edges AS
 SELECT DISTINCT a.object_name src,b.object_name dst,'указано в пометке' reason FROM available a JOIN objects b ON a.family=b.family AND a.tag=b.item
 WHERE a.kind='связь' AND a.object_name<>b.object_name
 UNION SELECT a.object_name,b.object_name,'похожий текст, требуется проверка · '||printf('%.2f',max(n.similarity))||' · совпало '||substr(n.common,1,80)
 FROM anchors n JOIN available a ON a.id=n.src JOIN available b ON b.id=n.dst
 WHERE a.policy->>'$.semantic.enabled'=1 AND n.similarity>=CAST(a.policy->>'$.semantic.minSimilarity' AS REAL)
 GROUP BY a.object_name,b.object_name
 UNION SELECT DISTINCT a.object_name,b.object_name,'одинаковый исходник' FROM available a JOIN available b USING(sha256)
 WHERE a.object_name<>b.object_name AND a.kind NOT IN ('метка','связь') AND a.bytes>0
 UNION SELECT DISTINCT a.object_name,b.object_name,'общий тег '||a.tag FROM available a JOIN available b USING(family,tag)
 WHERE a.object_name<>b.object_name AND a.kind NOT IN ('метка','связь') AND b.kind NOT IN ('метка','связь')
 AND a.status='indexed' AND b.status='indexed' AND a.tag NOT IN ('общий','без-тега','версия','отметка','сверить','новый','файл');
WITH chronology AS (
 SELECT *,lag(token) OVER win earlier,lead(token) OVER win later FROM available
 WINDOW win AS (PARTITION BY family,item,kind ORDER BY received,id))
INSERT INTO cards SELECT 'Реестр/Версия '||token||'.md',
 '# '||topic||' · '||tag||char(10)||char(10)||'[[Связи/'||object_name||']] · [[Наборы/'||set_name||']]'||char(10)||char(10)||
 CASE WHEN status IN ('indexed','ai-error') THEN '- [[Вложения/Текст '||token||']]'||char(10) ELSE '- Содержимое не опубликовано. Нужна проверка формата или отдельный разбор.'||char(10) END||
 CASE WHEN length(summary)>0 THEN '- [[Черновики/Разбор '||token||']]'||char(10) ELSE '' END||
 CASE WHEN status IN ('indexed','ai-error') AND (kind IN ('образец','навык') OR route='office') THEN '- [[Разметка/Роли '||token||']]'||char(10) ELSE '' END||
 '## Observations'||char(10)||char(10)||'- [поступление] '||replace(substr(received,1,19),'T',' ')||' UTC'||' · '||kind||' · '||coalesce(state,'проверить')||char(10)||
 '- [обработка] '||CASE status WHEN 'indexed' THEN 'в поиске' WHEN 'ai-error' THEN 'текст доступен, разбор неполный' ELSE 'требует проверки' END||' · '||ext||' · разделов '||segments||' · проверено моделью '||reviewed||char(10)||
 '- Формат '||coalesce(detected->>'$.format','не установлен')||' · '||coalesce(detected->>'$.id','')||' · '||bytes||' байт'||char(10)||
 CASE WHEN (detected->>'$.prediction') IS NOT NULL THEN '- Предположение Magika '||(detected->>'$.prediction')||char(10) ELSE '' END||
 '- SHA-256 '||sha256||char(10)||'- Оригинал '||original||char(10)||
 CASE WHEN earlier IS NOT NULL THEN '- Ранее [[Реестр/Версия '||earlier||']]'||char(10) ELSE '' END||
 CASE WHEN later IS NOT NULL THEN '- Позже [[Реестр/Версия '||later||']]'||char(10) ELSE '' END||
 char(10)||'Время поступления не определяет дату действия и полномочия редакции.'
 FROM chronology;
INSERT INTO cards SELECT 'Связи/'||o.object_name||'.md',
 '# '||o.family||' · '||o.item||char(10)||char(10)||'[[Наборы/'||o.set_name||']]'||char(10)||char(10)||
 '## События'||char(10)||char(10)||
 (SELECT group_concat('- '||replace(substr(received,1,19),'T',' ')||' UTC · '||kind||' · '||tag||' · '||state||' · [[Реестр/Версия '||token||']]',char(10) ORDER BY received DESC,id DESC)
 FROM available a WHERE a.family=o.family AND a.item=o.item)||
 char(10)||char(10)||'## Связи'||char(10)||char(10)||
 coalesce((SELECT group_concat('- '||reason||' · [[Связи/'||dst||']]',char(10) ORDER BY dst,reason) FROM
 (SELECT reason,dst FROM edges WHERE src=o.object_name UNION SELECT reason,src FROM edges WHERE dst=o.object_name)),'Явных связей с другими объектами пока нет.')||
 coalesce((SELECT char(10)||char(10)||'## Текущая редакция разрешённой ветки'||char(10)||char(10)||'[[Вложения/Текст '||token||']]'
 FROM available b WHERE b.family=o.family AND b.item=o.item AND b.editable AND b.status='indexed' ORDER BY received DESC,id DESC LIMIT 1),'') FROM objects o;
INSERT INTO cards SELECT 'Наборы/'||set_name||'.md',
 '# '||family||char(10)||char(10)||group_concat('- [[Связи/'||object_name||']] · событий '||n||' · '||replace(substr(last_seen,1,16),'T',' ')||' UTC',char(10) ORDER BY item)
 FROM objects GROUP BY family,set_name;
UPDATE cards SET body='---'||char(10)||'permalink: memory-atlas/card-'||lower(substr(hex(sha3(path,256)),1,24))||char(10)||
 'type: '||CASE WHEN path LIKE 'Реестр/%' THEN 'receipt' WHEN path LIKE 'Связи/%' THEN 'object' ELSE 'collection' END||char(10)||
 'status: generated'||char(10)||'---'||char(10)||char(10)||body;
CREATE TEMP TABLE delta AS SELECT path,body,hex(sha3(body,256)) revision
 FROM cards c WHERE NOT EXISTS (SELECT 1 FROM projections WHERE key=c.path AND revision=hex(sha3(c.body,256)));
INSERT INTO checks SELECT writefile(root||'/Библиотека/'||path,body)>0 FROM delta CROSS JOIN options;
INSERT OR REPLACE INTO projections SELECT path,revision FROM delta;
-- Карта включает только явно переданные открытые адреса. Сеть здесь не используется.
CREATE TABLE IF NOT EXISTS web_entries(receipt INTEGER PRIMARY KEY,url TEXT NOT NULL,decision TEXT NOT NULL);
WITH raw AS (
 SELECT id,tag,CAST(readfile('work/'||id||'/article.md') AS TEXT) AS body FROM available
 WHERE kind='источник' AND ext='json' AND status='indexed' AND tag IN ('просмотрено','запрет')
 AND NOT EXISTS (SELECT 1 FROM web_entries WHERE receipt=id)),
 parsed AS (
 SELECT id,tag,CASE WHEN json_valid(body) THEN body->>'$.url' END url FROM raw)
INSERT OR IGNORE INTO web_entries
 SELECT id,url,CASE tag WHEN 'запрет' THEN 'block' ELSE 'skip' END FROM parsed
 WHERE lower(url) REGEXP '^https?://[^/@ ?#]+([/?].*)?$' AND length(url)<=4096
 AND url NOT GLOB ('*[ '||char(9)||char(10)||char(13)||char(27)||']*') AND instr(url,char(92))=0;
INSERT INTO checks SELECT writefile(root||'/Библиотека/Карта.tsv',
 (SELECT group_concat(decision||char(9)||url,char(10) ORDER BY receipt) FROM web_entries))>0
 FROM options WHERE EXISTS(SELECT 1 FROM web_entries) AND (EXISTS(SELECT 1 FROM delta) OR readfile(root||'/Библиотека/Карта.tsv') IS NULL);
SELECT 'Updated '||count(*)||' cards' FROM delta;
.once status.json
SELECT json_object('utc',strftime('%Y-%m-%dT%H:%M:%fZ','now'),'items',count(*),'indexed',count(*) FILTER(WHERE status='indexed'),
 'pending',count(*) FILTER(WHERE status='queued'),'review',count(*) FILTER(WHERE status='review'),'damaged',count(*) FILTER(WHERE status='damaged'),
 'ai_error',count(*) FILTER(WHERE status='ai-error'),'ai_sections',coalesce(sum(reviewed),0),'vector_pending',(SELECT count(*) FROM corpus WHERE ready=0),'vector_candidates',(SELECT count(*) FROM neighbors),'vector_links',(SELECT count(*) FROM anchors),'objects',(SELECT count(*) FROM objects),'edges',(SELECT count(*) FROM edges),'changed',(SELECT count(*) FROM delta)) FROM receipts;
COMMIT;

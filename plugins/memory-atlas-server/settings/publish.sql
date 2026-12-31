-- Проекции изменяемы. Архив версий, исходные материалы и закрытые пакеты не перезаписываются.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE cards(path TEXT PRIMARY KEY,body TEXT NOT NULL);
CREATE TEMP TABLE available AS
 SELECT *,topic||' · '||lower(substr(hex(sha3(family||'/'||item,256)),1,8)) object_name,
 family||' · '||lower(substr(hex(sha3(family,256)),1,8)) set_name
 FROM entries WHERE status IN ('indexed','review','ai-error') AND (route<>'change' OR status='indexed');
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
 UNION SELECT DISTINCT a.object_name,b.object_name,'ссылка из текущей редакции'
 FROM branch_heads h JOIN available a ON a.id=h.id JOIN json_each(h.refs) r JOIN available b ON b.token=r.value
 WHERE h.op<>'delete' AND a.object_name<>b.object_name
 AND NOT EXISTS(SELECT 1 FROM branch_heads c WHERE c.family=b.family AND c.item=b.item AND c.op='delete')
 UNION SELECT DISTINCT a.object_name,b.object_name,'переданное вложение'
 FROM branch_heads h JOIN available a ON a.id=h.id JOIN json_each(h.assets) r JOIN available b ON b.sha256=r.value
 WHERE h.op<>'delete' AND a.object_name<>b.object_name AND b.kind<>'ветка'
 UNION SELECT a.object_name,b.object_name,'похожий текст, требуется проверка · '||printf('%.2f',max(n.similarity))||' · совпало '||substr(n.common,1,80)
 FROM anchors n JOIN available a ON a.id=n.src JOIN available b ON b.id=n.dst
 WHERE a.policy->>'$.semantic.enabled'=1 AND n.similarity>=CAST(a.policy->>'$.semantic.minSimilarity' AS REAL)
 AND (a.route<>'change' OR a.id IN (SELECT id FROM branch_heads WHERE op<>'delete'))
 AND (b.route<>'change' OR b.id IN (SELECT id FROM branch_heads WHERE op<>'delete'))
 GROUP BY a.object_name,b.object_name
 UNION SELECT DISTINCT a.object_name,b.object_name,'одинаковый исходник' FROM available a JOIN available b USING(sha256)
 WHERE a.object_name<>b.object_name AND a.kind NOT IN ('метка','связь') AND a.bytes>0
 UNION SELECT DISTINCT a.object_name,b.object_name,'общий тег '||a.tag FROM available a JOIN available b USING(family,tag)
 WHERE a.object_name<>b.object_name AND a.kind NOT IN ('метка','связь') AND b.kind NOT IN ('метка','связь')
 AND a.status='indexed' AND b.status='indexed' AND a.tag NOT REGEXP '^[0-9a-f]{32}$'
 AND a.tag NOT IN ('общий','без-тега','версия','отметка','сверить','новый','файл');
WITH chronology AS (
 SELECT *,lag(token) OVER win earlier,lead(token) OVER win later FROM available
 WINDOW win AS (PARTITION BY family,item,kind ORDER BY received,id))
INSERT INTO cards SELECT 'Реестр/Версия '||token||'.md',
 '# '||topic||' · '||tag||char(10)||char(10)||'[[Связи/'||object_name||']] · [[Наборы/'||set_name||']]'||char(10)||char(10)||
 CASE WHEN route='change' THEN '- История/'||token||'.snapshot'||char(10)
 WHEN status IN ('indexed','ai-error') THEN '- [[Вложения/Текст '||token||']]'||char(10) ELSE '- Содержимое не опубликовано. Нужна проверка формата или отдельный разбор.'||char(10) END||
 CASE WHEN length(summary)>0 THEN '- [[Черновики/Разбор '||token||']]'||char(10) ELSE '' END||
 CASE WHEN status IN ('indexed','ai-error') AND (kind IN ('образец','навык') OR route='office') THEN '- [[Разметка/Роли '||token||']]'||char(10) ELSE '' END||
 '## Observations'||char(10)||char(10)||'- [поступление] '||replace(substr(received,1,19),'T',' ')||' UTC'||' · '||kind||' · '||coalesce(state,'проверить')||char(10)||
 '- UTC '||received||char(10)||
 '- [обработка] '||CASE status WHEN 'indexed' THEN 'в поиске' WHEN 'ai-error' THEN 'текст доступен, разбор неполный' ELSE 'требует проверки' END||' · '||ext||' · разделов '||segments||' · проверено моделью '||reviewed||char(10)||
 '- Формат '||coalesce(detected->>'$.format','не установлен')||' · '||coalesce(detected->>'$.id','')||' · '||bytes||' байт'||char(10)||
 CASE WHEN (detected->>'$.prediction') IS NOT NULL THEN '- Предположение Magika '||(detected->>'$.prediction')||char(10) ELSE '' END||
 CASE WHEN detected->>'$.blockhash' IS NOT NULL THEN '- Blockhash 8 '||(detected->>'$.blockhash')||char(10) ELSE '' END||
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
 FROM available b WHERE b.family=o.family AND b.item=o.item AND b.editable AND b.status='indexed' AND b.route<>'change' ORDER BY received DESC,id DESC LIMIT 1),'')||
 coalesce((SELECT char(10)||char(10)||'## Действующая запись'||char(10)||char(10)||'[[Знания/'||h.topic||']]'
 FROM branch_heads h WHERE h.family=o.family AND h.item=o.item AND h.op<>'delete'),'') FROM objects o;
INSERT INTO cards SELECT 'Наборы/'||set_name||'.md',
 '# '||family||char(10)||char(10)||group_concat('- [[Связи/'||object_name||']] · событий '||n||' · '||replace(substr(last_seen,1,16),'T',' ')||' UTC',char(10) ORDER BY item)
 FROM objects GROUP BY family,set_name;
UPDATE cards SET body='---'||char(10)||'permalink: memory-atlas/card-'||lower(substr(hex(sha3(path,256)),1,24))||char(10)||
 'type: '||CASE WHEN path LIKE 'Реестр/%' THEN 'receipt' WHEN path LIKE 'Связи/%' THEN 'object' ELSE 'collection' END||char(10)||
 'status: generated'||char(10)||'---'||char(10)||char(10)||body;
-- Стабильное имя у текущей записи. Историю клиент открывает только по явно заданной дате.
CREATE TEMP TABLE sheets AS
 SELECT a.id,a.token,a.current_path,
 '---'||char(10)||'permalink: memory-atlas/live-'||lower(substr(hex(sha3(a.current_path,256)),1,24))||char(10)||
 'type: knowledge'||char(10)||'status: '||CASE WHEN a.op='delete' THEN 'archived' ELSE 'current' END||char(10)||
 'scope: "'||a.family||'"'||char(10)||'object_id: "'||a.item||'"'||char(10)||'version: '||a.token||char(10)||
 '---'||char(10)||char(10)||CASE WHEN a.op='delete' THEN '# Запись снята с публикации'
 ELSE '# '||replace(replace(a.title,'[[','［［'),']]','］］')||char(10)||char(10)||replace(replace(a.body,'[[','［［'),']]','］］') END||
 char(10)||char(10)||'[[Реестр/Версия '||a.token||']]' body
 FROM accepted_edits a;
INSERT INTO cards SELECT 'История/'||token||'.snapshot',body FROM sheets;
INSERT INTO cards SELECT s.current_path,s.body||
 CASE WHEN h.op='delete' THEN '' ELSE char(10)||'[[Связи/'||a.object_name||']]'||
 coalesce((SELECT char(10)||group_concat('[[Связи/'||dst||']]',char(10) ORDER BY dst)
 FROM (SELECT dst FROM edges WHERE src=a.object_name UNION SELECT src FROM edges WHERE dst=a.object_name)),'') END
 FROM sheets s JOIN branch_heads h ON h.id=s.id JOIN available a ON a.id=s.id;
-- Каталог квитанций содержит только метаданные. Заявки без решения не считаются выполненными.
CREATE TEMP TABLE notices AS
 SELECT e.id,c.request,c.decision,c.op,c.base,e.token,e.family,e.item,e.received,c.writable,
 CASE WHEN h.id=e.id THEN 1 ELSE 0 END active,
 CASE WHEN h.id=e.id AND h.op<>'delete' THEN h.title ELSE '' END title,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN h.current_path END path,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN c.refs ELSE '[]' END refs,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN c.assets ELSE '[]' END assets,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN (SELECT count(*) FROM json_each(c.refs) r WHERE
   NOT EXISTS(SELECT 1 FROM available b WHERE b.token=r.value AND b.object_name<>a.object_name
    AND NOT EXISTS(SELECT 1 FROM branch_heads d WHERE d.family=b.family AND d.item=b.item AND d.op='delete')))
   + (SELECT count(*) FROM json_each(c.assets) r WHERE NOT EXISTS(SELECT 1 FROM available b WHERE b.sha256=r.value))
   ELSE 0 END unresolved,
 CASE WHEN h.id=e.id AND h.op<>'delete' THEN coalesce((
 SELECT json_group_array(json_object('key',dst,'reason',reason) ORDER BY dst,reason)
 FROM (SELECT reason,dst FROM edges WHERE src=a.object_name UNION SELECT reason,src FROM edges WHERE dst=a.object_name)),'[]')
 ELSE '[]' END related
 FROM changes c JOIN entries e ON e.id=c.receipt LEFT JOIN available a ON a.id=e.id
 LEFT JOIN branch_heads h ON h.family=e.family AND h.item=e.item;
INSERT INTO cards SELECT 'Операции.json',json_object('v',1,'events',
 json_group_array(json_object('id',request,'decision',decision,'op',op,'base',base,'token',token,
 'scope',family,'object',item,'received',received,'editable',writable,'current',active,'title',title,
 'path',path,'edges',json(related),'refs',json(refs),'assets',json(assets),'unresolved',unresolved)
 ORDER BY id)) FROM notices HAVING count(*)>0;
CREATE TEMP TABLE delta AS SELECT path,body,hex(sha3(body,256)) revision
 FROM cards c WHERE NOT EXISTS (SELECT 1 FROM projections WHERE key=c.path AND revision=hex(sha3(c.body,256)))
 OR (path='Операции.json' AND readfile((SELECT root FROM options)||'/Библиотека/Операции.json') IS NULL);
INSERT INTO checks SELECT writefile(root||'/Библиотека/'||path,body)>0 FROM
 (SELECT * FROM delta ORDER BY path='Операции.json',path) CROSS JOIN options;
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

-- Проекции изменяемы. Архив версий, исходные материалы и закрытые пакеты не перезаписываются.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TABLE IF NOT EXISTS edit_tags(receipt INTEGER NOT NULL REFERENCES receipts(id),label TEXT NOT NULL,PRIMARY KEY(receipt,label)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS git_versions(token TEXT PRIMARY KEY,oid TEXT UNIQUE NOT NULL,location TEXT NOT NULL) WITHOUT ROWID;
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
-- Редкие термины подтверждают предметную связь. В серии однотипных образцов слова
-- быстро теряют редкость, поэтому отдельно проверяем сильное сходство обоих текстов.
CREATE TEMP TABLE anchors AS
 WITH sizes AS (SELECT receipt,count(*) terms FROM keywords GROUP BY receipt),
 overlap AS (
  SELECT n.src,n.dst,n.similarity,k.term,
   s.doc<=max(CASE WHEN k.term GLOB '*[0-9]*' THEN 12 ELSE 3 END,(SELECT count(*)/12 FROM corpus)) rare
  FROM neighbors n JOIN keywords k ON k.receipt=n.src JOIN keywords h ON h.receipt=n.dst AND h.term=k.term
  JOIN statistics s ON s.term=k.term
  WHERE k.term NOT IN ('распознанный','проверки','фильтр','распознавания','2024','2025','2026','2027','2028','2029','2030'))
 SELECT x.src,x.dst,x.similarity,group_concat(x.term,', ' ORDER BY rare DESC,length(x.term) DESC,x.term) common
 FROM overlap x JOIN sizes a ON a.receipt=x.src JOIN sizes b ON b.receipt=x.dst
 GROUP BY x.src,x.dst,x.similarity
 HAVING sum(rare)>=3 OR sum(rare AND x.term GLOB '*[0-9]*')>=1
 OR (x.similarity>=coalesce((SELECT policy->>'$.semantic.templateSimilarity' FROM options),0.88)
 AND count(*)>=12 AND count(*)>=0.75*max(a.terms,b.terms));
-- Обратные ссылки пересчитываются и при появлении цели после пометки.
-- Связь между редакциями хранит оба точных идентификатора.
-- Общие карточки объекта агрегируют связи, версии получают только свой список.
CREATE INDEX available_token ON available(token);
CREATE INDEX available_hash ON available(sha256);
CREATE INDEX available_name ON available(object_name);
CREATE TEMP TABLE arcs AS
 SELECT DISTINCT a.token source,b.token target,a.object_name src,b.object_name dst,'указано в пометке' reason
 FROM available a JOIN available b ON a.family=b.family AND a.tag=b.item
 WHERE a.kind='связь' AND a.object_name<>b.object_name
 AND NOT EXISTS(SELECT 1 FROM available l WHERE l.family=b.family AND l.item=b.item AND l.kind=b.kind AND l.ext=b.ext AND l.id>b.id)
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'ссылка из текущей редакции'
 FROM branch_heads h JOIN available a ON a.id=h.id JOIN json_each(h.refs) r JOIN available b ON b.token=r.value
 WHERE h.op<>'delete' AND a.object_name<>b.object_name
 AND NOT EXISTS(SELECT 1 FROM branch_heads c WHERE c.family=b.family AND c.item=b.item AND c.op='delete')
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'общая метка · '||p.label
 FROM edit_tags p JOIN branch_heads x ON x.id=p.receipt JOIN available a ON a.id=x.id
 JOIN edit_tags q ON q.label=p.label JOIN branch_heads y ON y.id=q.receipt JOIN available b ON b.id=y.id
 WHERE a.family=b.family AND a.object_name<b.object_name AND x.op<>'delete' AND y.op<>'delete'
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'переданное вложение'
 FROM branch_heads h JOIN available a ON a.id=h.id JOIN json_each(h.assets) r JOIN available b ON b.sha256=r.value
 WHERE h.op<>'delete' AND a.object_name<>b.object_name AND b.kind<>'ветка'
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'похожий текст, требуется проверка · '||printf('%.2f',n.similarity)||' · совпало '||substr(n.common,1,80)
 FROM anchors n JOIN available a ON a.id=n.src JOIN available b ON b.id=n.dst
 WHERE a.policy->>'$.semantic.enabled'=1 AND n.similarity>=CAST(a.policy->>'$.semantic.minSimilarity' AS REAL)
 AND (a.route<>'change' OR a.id IN (SELECT id FROM branch_heads WHERE op<>'delete'))
 AND (b.route<>'change' OR b.id IN (SELECT id FROM branch_heads WHERE op<>'delete'))
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'одинаковый исходник' FROM available a JOIN available b USING(sha256)
 WHERE a.object_name<b.object_name AND a.kind NOT IN ('метка','связь') AND b.kind NOT IN ('метка','связь') AND a.bytes>0
 UNION SELECT a.token,b.token,a.object_name,b.object_name,'общий тег '||a.tag FROM available a JOIN available b USING(family,tag)
 WHERE a.object_name<b.object_name AND a.kind NOT IN ('метка','связь') AND b.kind NOT IN ('метка','связь')
 AND a.status='indexed' AND b.status='indexed' AND a.tag NOT REGEXP '^[0-9a-f]{32}$'
 AND a.tag NOT IN ('общий','без-тега','версия','отметка','сверить','новый','файл');
-- Адреса из самого материала. Пересчитываются при появлении следующей цели.
CREATE TEMP TABLE active AS WITH current AS (
 SELECT *,row_number() OVER(PARTITION BY family,item,kind ORDER BY received DESC,id DESC) pos
 FROM available WHERE status IN ('indexed','ai-error'))
 SELECT * FROM current WHERE pos=1 AND (route<>'change' OR id IN (SELECT id FROM branch_heads WHERE op<>'delete'));
CREATE INDEX active_item ON active(family,item);
CREATE INDEX active_receipt ON active(id);
INSERT INTO arcs
 SELECT DISTINCT a.token,b.token,a.object_name,b.object_name,'адрес в исходнике · '||substr(r.value->>'$.at',1,70)
 FROM part_maps p JOIN active a ON a.id=p.receipt JOIN json_each(p.detail,'$.refs') r
 JOIN active b ON a.family=b.family AND a.object_name<>b.object_name
 WHERE r.value->>'$.target' IN (b.item,b.item||'.'||b.ext,b.family||'/'||b.item,b.family||'/'||b.item||'.'||b.ext)
 AND (SELECT count(*) FROM active c WHERE c.family=b.family AND c.item=b.item)=1;
INSERT INTO arcs
 SELECT a.token,b.token,a.object_name,b.object_name,'совпадающие коды · '||count(DISTINCT h.sku)||' · сверьте поставщика и единицы'
 FROM table_values h JOIN active a ON a.id=h.receipt JOIN table_values k ON k.sku=h.sku AND k.receipt>h.receipt
 JOIN active b ON b.id=k.receipt AND a.family=b.family AND a.object_name<>b.object_name
 WHERE h.ambiguous=0 AND k.ambiguous=0 GROUP BY a.id,b.id;
CREATE TEMP TABLE edges AS SELECT DISTINCT src,dst,reason FROM arcs;
CREATE INDEX edge_from ON edges(src);
CREATE INDEX edge_to ON edges(dst);
CREATE TEMP TABLE version_edges AS
 SELECT source who,target peer,dst label,reason,0 incoming FROM arcs
 UNION SELECT target,source,src,reason,1 FROM arcs;
-- Снимок прежнего решения всё ещё указывает на прежнюю цель. В актуальный обзор такая ссылка не попадает.
INSERT INTO version_edges SELECT a.token,b.token,b.object_name,'ссылка из прежней редакции',0
 FROM changes c JOIN available a ON a.id=c.receipt JOIN json_each(c.refs) r JOIN available b ON b.token=r.value
 WHERE c.decision='accepted' AND c.op<>'delete' AND a.object_name<>b.object_name
 AND NOT EXISTS(SELECT 1 FROM branch_heads h WHERE h.id=a.id)
 AND NOT EXISTS(SELECT 1 FROM branch_heads d WHERE d.family=b.family AND d.item=b.item AND d.op='delete');
CREATE INDEX version_neighbors ON version_edges(who);
CREATE TEMP TABLE grouped_neighbors AS SELECT who,json_group_array(json_object(
 'key',label,'token',peer,'reason',reason,'incoming',incoming) ORDER BY incoming,label,reason,peer) neighbors
 FROM version_edges GROUP BY who;
CREATE UNIQUE INDEX neighbors_for ON grouped_neighbors(who);
WITH chronology AS (
 SELECT *,lag(token) OVER win earlier,lead(token) OVER win later FROM available
 WINDOW win AS (PARTITION BY family,item,kind,ext ORDER BY received,id))
INSERT INTO cards SELECT 'Реестр/Версия '||token||'.md',
 '# '||topic||' · '||tag||char(10)||char(10)||'[[Связи/'||object_name||']] · [[Наборы/'||set_name||']]'||char(10)||char(10)||
 CASE WHEN route='change' THEN '- История/'||token||'.snapshot'||char(10)
 WHEN status IN ('indexed','ai-error') THEN '- [[Вложения/Текст '||token||']]'||char(10) ELSE '- Содержимое не опубликовано. Нужна проверка формата или отдельный разбор.'||char(10) END||
 CASE WHEN length(summary)>0 THEN '- [[Черновики/Разбор '||token||']]'||char(10) ELSE '' END||
 CASE WHEN status IN ('indexed','ai-error') AND (kind IN ('образец','навык') OR route IN ('office','pdf','image') OR ext='svg'
 OR EXISTS(SELECT 1 FROM part_maps WHERE receipt=chronology.id)) THEN '- [[Разметка/Роли '||token||']]'||char(10) ELSE '' END||
 CASE WHEN EXISTS(SELECT 1 FROM table_sequence WHERE id=chronology.id) THEN '- [[Разметка/Строки '||token||']]'||char(10) ELSE '' END||
 '## Observations'||char(10)||char(10)||'- [поступление] '||replace(substr(received,1,19),'T',' ')||' UTC'||' · '||kind||' · '||coalesce(state,'проверить')||char(10)||
 '- UTC '||received||char(10)||
 '- [обработка] '||CASE status WHEN 'indexed' THEN 'в поиске' WHEN 'ai-error' THEN 'текст доступен, разбор неполный' ELSE 'требует проверки' END||' · '||ext||' · разделов '||segments||' · проверено моделью '||reviewed||char(10)||
 '- Формат '||coalesce(detected->>'$.format','не установлен')||' · '||coalesce(detected->>'$.id','')||' · '||bytes||' байт'||char(10)||
 coalesce((SELECT '- Git '||oid||' · '||location||char(10) FROM git_versions WHERE git_versions.token=chronology.token),'')||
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
 CASE WHEN EXISTS(SELECT 1 FROM edit_tags WHERE receipt=a.id)
 THEN 'tags: '||(SELECT json_group_array(label ORDER BY label) FROM edit_tags WHERE receipt=a.id)||char(10) ELSE '' END||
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
 SELECT e.id,c.request,c.decision,c.op,c.base,e.token,e.family,e.item,e.received,
 CASE WHEN c.writable=1 OR e.editable=1 THEN 1 ELSE 0 END writable,
 CASE WHEN h.id=e.id THEN 1 ELSE 0 END active,
 CASE WHEN h.id=e.id AND h.op<>'delete' THEN h.title ELSE '' END title,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN h.current_path END path,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN c.refs ELSE '[]' END refs,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN c.assets ELSE '[]' END assets,
  (SELECT json_group_array(label ORDER BY label) FROM edit_tags WHERE receipt=e.id) labels,
  CASE WHEN h.id=e.id AND h.op<>'delete' THEN (SELECT count(*) FROM json_each(c.refs) r WHERE
   NOT EXISTS(SELECT 1 FROM available b WHERE b.token=r.value AND b.object_name<>a.object_name
    AND NOT EXISTS(SELECT 1 FROM branch_heads d WHERE d.family=b.family AND d.item=b.item AND d.op='delete')))
   + (SELECT count(*) FROM json_each(c.assets) r WHERE NOT EXISTS(SELECT 1 FROM available b WHERE b.sha256=r.value))
   ELSE 0 END unresolved,
 CASE WHEN c.decision='accepted' AND c.op<>'delete' THEN
  coalesce((SELECT neighbors FROM grouped_neighbors WHERE who=e.token),'[]') ELSE '[]' END related
 FROM changes c JOIN entries e ON e.id=c.receipt LEFT JOIN available a ON a.id=e.id
 LEFT JOIN branch_heads h ON h.family=e.family AND h.item=e.item;
INSERT INTO cards SELECT 'Операции.json',json_object('v',1,'events',
 json_group_array(json_object('id',request,'decision',decision,'op',op,'base',base,'token',token,
 'scope',family,'object',item,'received',received,'editable',writable,'current',active,'title',title,
 'path',path,'edges',json(related),'tags',json(labels),'refs',json(refs),'assets',json(assets),'unresolved',unresolved)
 ORDER BY id)) FROM notices HAVING count(*)>0;
-- В каталог клиента попадает описание открытой версии. Оригиналы остаются у оператора.
WITH history_list AS (
 SELECT a.*,lag(token) OVER v prior,lead(token) OVER v following,
   CASE WHEN EXISTS(SELECT 1 FROM git_versions g WHERE g.token=a.token) THEN 'Git'
     WHEN route='change' THEN 'изменение' WHEN status='review' THEN 'полная копия'
     WHEN ext='xlsx' THEN 'листы и ячейки' WHEN ext='docx' THEN 'абзацы и таблицы' WHEN ext='pptx' THEN 'слайды и объекты'
     WHEN route='pdf' THEN 'страницы PDF' WHEN route='text' THEN 'текст' ELSE 'полная копия' END edition
 FROM available a
 WINDOW v AS (PARTITION BY family,item,kind,ext ORDER BY received,id))
INSERT INTO cards SELECT 'Версии.json',json_object('v',1,'intake','utc-us','items',json_group_array(json_object(
 'scope',a.family,'object',a.item,'kind',a.kind,'token',a.token,'received',a.received,'processed',a.processed,'tag',a.tag,'ext',a.ext,
 'label',a.kind||'__'||a.family||'__'||a.item||'__'||a.tag||'.'||a.ext,'prior',a.prior,'next',a.following,
 'current',a.following IS NULL,'method',a.edition,'sha',a.sha256,'bytes',a.bytes,'state',a.status,'detail',a.state,
 'format',a.detected->>'$.format','sections',a.segments,'inspected',a.reviewed,
 'staticFormulas',coalesce(a.detected->>'$.staticFormulas',0),
 'renderer',a.detected->>'$.renderer','renderPending',coalesce(a.detected->>'$.renderPending',0),
 'previewPending',coalesce(a.detected->>'$.editionPending',0),
 'pages',coalesce(a.detected->>'$.pages',0),'images',json(coalesce(a.detected->'$.images','[]')),
 'git',(SELECT oid FROM git_versions g WHERE g.token=a.token),'gitPath',(SELECT location FROM git_versions g WHERE g.token=a.token),
 'original',a.file,'title',(SELECT title FROM changes WHERE receipt=a.id AND decision='accepted'),
 'addresses',json(coalesce((SELECT json_group_array(json_object('at',r.value->>'$.at','target',r.value->>'$.target','kind',r.value->>'$.kind'))
    FROM part_maps p JOIN json_each(p.detail,'$.refs') r WHERE p.receipt=a.id
    AND r.value->>'$.kind' IN ('ссылка','импорт') AND length(r.value->>'$.target')<=240
    AND instr(r.value->>'$.target',':')=0 AND instr(r.value->>'$.target','..')=0),'[]')),
 'edges',json(coalesce((SELECT neighbors FROM grouped_neighbors WHERE who=a.token),'[]'))
 ) ORDER BY a.received DESC,a.id DESC)) FROM history_list a;
-- В Markdown видны различия. В реестре остаются все строки обеих редакций.
CREATE TEMP TABLE changed_rows AS SELECT *,row_number() OVER(PARTITION BY id ORDER BY sheet,sku,identity) ordering FROM table_changes;
CREATE INDEX delta_table_id ON changed_rows(id,ordering);
INSERT INTO cards
 SELECT 'Разметка/Строки '||a.token||'.md',
 '---'||char(10)||'permalink: memory-atlas/table-'||a.token||char(10)||'type: guide'||char(10)||'status: extracted'||char(10)||
 'scope: "'||a.family||'"'||char(10)||'object_id: "'||a.item||'"'||char(10)||'---'||char(10)||char(10)||
 '# '||a.topic||' · строки'||char(10)||char(10)||'[[Реестр/Версия '||a.token||']] · [[Разметка/Роли '||a.token||']]'||char(10)||char(10)||
 'Прочитано строк с ключом '||(p.detail->>'$.rowCount')||'. Без ключа '||(p.detail->>'$.missingKeys')||
 '. Строк с повтором ключа '||(p.detail->>'$.duplicates')||'.'||char(10)||char(10)||
 CASE WHEN b.token IS NULL THEN 'Первая распознанная редакция.'
 ELSE 'Сравнение с [[Реестр/Версия '||b.token||']]. Пустое значение обозначено null. Повторные ключи обеих редакций исключены.'||
 char(10)||char(10)||'Изменившихся строк '||(SELECT count(*) FROM changed_rows WHERE id=a.id)||'.'||
 coalesce((SELECT char(10)||char(10)||group_concat(
 '    '||replace(replace(replace(replace(z.sheet||' · '||z.sku||' · '||
 CASE operation WHEN 'added' THEN 'новая строка' WHEN 'removed' THEN 'снятая строка' ELSE 'замена' END||
 ' · '||coalesce(old_line,'—')||' → '||coalesce(z.line,'—')||' · '||coalesce(z.prior,'—')||' → '||coalesce(z.current,'—'),
 '[','［'),']','］'),char(10),' '),char(13),' '),char(10) ORDER BY ordering)
 FROM changed_rows z WHERE z.id=a.id AND z.ordering<=coalesce(p.detail->>'$.visible',300)), '')||
 CASE WHEN (SELECT count(*) FROM changed_rows WHERE id=a.id)>coalesce(p.detail->>'$.visible',300)
 THEN char(10)||char(10)||'Показана часть строк. Полная сверка доступна в реестре table_changes.' ELSE '' END END
 FROM table_sequence v JOIN available a ON a.id=v.id JOIN part_maps p ON p.receipt=a.id
 LEFT JOIN available b ON b.id=v.previous;
CREATE TEMP TABLE delta AS SELECT path,body,hex(sha3(body,256)) revision
 FROM cards c WHERE NOT EXISTS (SELECT 1 FROM projections WHERE key=c.path AND revision=hex(sha3(c.body,256)))
 OR (path IN ('Операции.json','Версии.json') AND readfile((SELECT root FROM options)||'/Библиотека/'||path) IS NULL);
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
INSERT OR REPLACE INTO projections
 SELECT 'Карта.tsv',hex(sha3(group_concat(decision||char(9)||url,char(10) ORDER BY receipt),256))
 FROM web_entries HAVING count(*)>0;
SELECT 'Updated '||count(*)||' cards' FROM delta;
.once status.json
SELECT json_object('utc',strftime('%Y-%m-%dT%H:%M:%fZ','now'),'items',count(*),'indexed',count(*) FILTER(WHERE status='indexed'),
 'catalog',lower(hex(sha3(coalesce((SELECT revision FROM projections WHERE key='Версии.json'),'')||
                       coalesce((SELECT revision FROM projections WHERE key='Операции.json'),''),256))),
 'pending',count(*) FILTER(WHERE status='queued'),'review',count(*) FILTER(WHERE status='review'),'damaged',count(*) FILTER(WHERE status='damaged'),
 'office_pending',count(*) FILTER(WHERE detected->>'$.renderPending'=1),
 'preview_pending',count(*) FILTER(WHERE detected->>'$.editionPending'=1),
 'ai_error',count(*) FILTER(WHERE status='ai-error'),'ai_sections',coalesce(sum(reviewed),0),'vector_pending',(SELECT count(*) FROM corpus WHERE ready=0),'vector_candidates',(SELECT count(*) FROM neighbors),'vector_links',(SELECT count(*) FROM anchors),'objects',(SELECT count(*) FROM objects),'edges',(SELECT count(*) FROM edges),'changed',(SELECT count(*) FROM delta)) FROM receipts;
COMMIT;

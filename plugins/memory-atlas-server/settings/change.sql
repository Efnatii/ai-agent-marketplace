-- Каждая просьба об изменении поступает через ту же папку, что и другие копии.
-- В журнале сохраняется зафиксированная версия. Разрешение на правку не берётся из новой просьбы.
.bail on
.timeout 15000
PRAGMA foreign_keys=ON;
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TABLE IF NOT EXISTS edit_tags(receipt INTEGER NOT NULL REFERENCES receipts(id),label TEXT NOT NULL,PRIMARY KEY(receipt,label)) WITHOUT ROWID;
CREATE TEMP TABLE request AS
 SELECT e.*,CASE WHEN bytes>0 AND bytes<=min(coalesce(policy->>'$.changes.maxBytes',16777216),policy->>'$.maxExtractionBytes')
       THEN CAST(readfile(original) AS TEXT) END raw
 FROM entries e WHERE id IN (SELECT n FROM job) AND kind='ветка' AND ext='atlas' AND status='queued';
INSERT INTO checks SELECT count(*)=(SELECT count(*) FROM job) AND count(*)>0 FROM request;
CREATE TEMP TABLE data AS
 SELECT r.*,CASE WHEN json_valid(raw) THEN raw ELSE '{}' END packet FROM request r;
CREATE TEMP TABLE parsed AS SELECT *,
 coalesce(packet->>'$.op','') op,packet->>'$.base' base,coalesce(packet->>'$.title','') title,
 coalesce(packet->>'$.markdown','') body,packet->>'$.editable' writable,
 coalesce(packet->'$.links','[]') refs,coalesce(packet->'$.assets','[]') assets,coalesce(packet->'$.tags','[]') labels
 FROM data;
CREATE TEMP TABLE checked AS
 SELECT p.*,
   h.token current,h.op previous,h.writable marked,
   CASE
   WHEN EXISTS(SELECT 1 FROM changes x WHERE x.request=p.tag) THEN 'duplicate'
   WHEN p.raw IS NULL THEN 'size'
   WHEN p.tag NOT REGEXP '^[0-9a-f]{32}$' OR p.packet->>'$.v' IS NOT 1 OR p.packet->>'$.id' IS NOT p.tag OR
     p.packet->>'$.scope' IS NOT p.family OR p.packet->>'$.object' IS NOT p.item OR
     p.op NOT IN ('add','edit','delete') OR json_type(p.packet,'$.title') IS NOT 'text' OR length(trim(p.title)) NOT BETWEEN 1 AND 160
     OR instr(p.title,char(10)) OR instr(p.title,char(13)) OR instr(p.title,char(0)) OR
     json_type(p.packet,'$.markdown') IS NOT 'text' OR instr(p.body,char(0)) OR
     (p.op<>'delete' AND length(trim(p.body))=0) OR json_type(p.refs)<>'array' OR json_type(p.assets)<>'array' OR
     json_type(p.labels)<>'array' OR json_array_length(p.labels)>32 OR
     EXISTS(SELECT 1 FROM json_each(p.labels) WHERE type<>'text' OR length(trim(value)) NOT BETWEEN 1 AND 48 OR
       instr(value,char(10)) OR instr(value,char(13)) OR instr(value,char(0)) OR instr(value,'[') OR instr(value,']')) OR
     EXISTS(SELECT 1 FROM json_each(p.refs) WHERE type<>'text' OR value NOT REGEXP '^[0-9]{6}-[0-9]{6}-[a-f0-9]{8}$')
     OR EXISTS(SELECT 1 FROM json_each(p.assets) WHERE type<>'text' OR value NOT REGEXP '^[0-9a-f]{64}$') THEN 'invalid'
   WHEN (SELECT max(grouped) FROM job)=1 AND (p.op<>'edit' OR coalesce(p.policy->>'$.changes.batch',1)<>1
     OR (SELECT request FROM ticket_files f WHERE f.file=p.file) IS NOT (p.packet->>'$.batch')) THEN 'invalid'
   WHEN (SELECT max(grouped) FROM job)=1 AND EXISTS(
     SELECT 1 FROM json_each(p.refs) x WHERE NOT EXISTS(SELECT 1 FROM entries e WHERE e.token=x.value
     AND e.status IN ('indexed','ai-error') AND (e.route<>'change' OR e.id IN (SELECT id FROM branch_heads WHERE op<>'delete')))
     AND NOT EXISTS(SELECT 1 FROM json_each(h.refs) prior WHERE prior.value=x.value)) THEN 'conflict'
   WHEN p.op='add' AND (h.id IS NOT NULL OR p.base IS NOT NULL OR
     EXISTS(SELECT 1 FROM receipts y WHERE y.family=p.family AND y.item=p.item AND y.id<>p.id AND y.ext<>'atlas')) THEN 'exists'
   WHEN p.op='add' AND coalesce(p.policy->>'$.changes.create',0)<>1 THEN 'protected'
   WHEN p.op<>'add' AND h.id IS NULL THEN 'protected'
   WHEN p.op<>'add' AND (h.token IS NOT p.base OR h.op='delete') THEN 'conflict'
   WHEN p.op<>'add' AND h.writable<>1 AND p.editable<>1 THEN 'protected'
   WHEN p.op='edit' AND coalesce(p.policy->>'$.changes.update',0)<>1 THEN 'protected'
   WHEN p.op='delete' AND coalesce(p.policy->>'$.changes.archive',0)<>1 THEN 'protected'
    WHEN EXISTS (SELECT 1 FROM ticket_files f WHERE f.file=p.file)
     AND EXISTS (SELECT 1 FROM json_each(p.assets) a
       WHERE NOT EXISTS(SELECT 1 FROM ticket_files f JOIN receipts r ON r.file=f.file
         WHERE f.request=p.tag AND r.kind='данные' AND r.sha256=a.value AND r.status IN ('indexed','ai-error','review'))
       AND NOT EXISTS(SELECT 1 FROM json_each(h.assets) old WHERE old.value=a.value)) THEN 'invalid'
   ELSE 'accepted' END verdict
 FROM parsed p LEFT JOIN branch_heads h ON h.family=p.family AND h.item=p.item;
-- Решение по всей отмеченной ветке принимается в одной транзакции по прежним головам.
UPDATE checked SET verdict='conflict' WHERE (SELECT max(grouped) FROM job)=1 AND verdict='accepted'
 AND (EXISTS(SELECT 1 FROM checked WHERE verdict<>'accepted') OR EXISTS(
  SELECT 1 FROM branch_heads h WHERE h.family=(SELECT family FROM request LIMIT 1) AND h.op<>'delete'
  AND (h.writable=1 OR h.editable=1) AND NOT EXISTS(SELECT 1 FROM parsed p WHERE p.family=h.family AND p.item=h.item)));
INSERT INTO changes(receipt,request,op,base,decision,title,body,writable,refs,assets)
 SELECT id,tag,CASE WHEN op IN ('add','edit','delete') THEN op ELSE 'unknown' END,
 CASE WHEN base REGEXP '^[0-9]{6}-[0-9]{6}-[a-f0-9]{8}$' THEN base END,verdict,
 CASE WHEN verdict='accepted' THEN title ELSE '' END,
 CASE WHEN verdict='accepted' AND op<>'delete' THEN body ELSE '' END,
 CASE WHEN op='add' THEN json_type(packet,'$.editable')='true' ELSE coalesce(marked,0) END IS TRUE,
 CASE WHEN verdict='accepted' THEN refs ELSE '[]' END,CASE WHEN verdict='accepted' THEN assets ELSE '[]' END
 FROM checked;
INSERT OR IGNORE INTO edit_tags(receipt,label)
 SELECT p.id,trim(t.value) FROM parsed p JOIN changes c ON c.receipt=p.id JOIN json_each(p.labels) t
 WHERE c.decision='accepted' AND c.op<>'delete';
UPDATE receipts SET status=CASE WHEN c.decision='accepted' THEN 'indexed' ELSE 'review' END,
 state=CASE WHEN c.decision<>'accepted' THEN 'запрос отклонён · '||c.decision
 WHEN c.op='delete' THEN 'снято с публикации' WHEN c.op='add' THEN 'добавлено' ELSE 'новая редакция' END,
 route='change',segments=CASE WHEN c.decision='accepted' AND c.op<>'delete' THEN 1 ELSE 0 END,
 processed=strftime('%Y-%m-%dT%H:%M:%fZ','now')
 FROM changes c WHERE id=c.receipt AND id IN (SELECT n FROM job);
INSERT INTO checks SELECT writefile('work/'||receipt||'/article.md',CASE WHEN op='delete' THEN 'Версия снята с публикации.'
 ELSE '# '||title||char(10)||char(10)||body END)>0 FROM changes WHERE receipt IN (SELECT n FROM job) AND decision='accepted';
COMMIT;

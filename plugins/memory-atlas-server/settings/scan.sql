-- Серверный реестр восстанавливается из имён и содержимого версий.
-- Рабочее состояние и поисковая БД клиента находятся в разных каталогах.
.bail on
.timeout 15000
PRAGMA foreign_keys=ON;
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS options(root TEXT PRIMARY KEY,policy TEXT NOT NULL CHECK(json_valid(policy))) WITHOUT ROWID;
INSERT OR REPLACE INTO options SELECT store,policy FROM settings;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
INSERT INTO checks SELECT count(*)=1 FROM options;
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY,
 file TEXT UNIQUE NOT NULL, received TEXT NOT NULL, sha256 TEXT NOT NULL, kind TEXT NOT NULL,
 family TEXT NOT NULL, item TEXT NOT NULL, tag TEXT NOT NULL, ext TEXT NOT NULL, bytes INTEGER NOT NULL,
 route TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', state TEXT, detected TEXT, processed TEXT, summary TEXT,
 segments INTEGER NOT NULL DEFAULT 0, reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS by_object ON receipts(family,item,received,id);
CREATE INDEX IF NOT EXISTS by_digest ON receipts(sha256);
CREATE TABLE IF NOT EXISTS retried(receipt INTEGER PRIMARY KEY REFERENCES receipts(id),attempts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS projections(key TEXT PRIMARY KEY, revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS changes(
 receipt INTEGER PRIMARY KEY REFERENCES receipts(id), request TEXT NOT NULL, op TEXT NOT NULL,
 base TEXT, decision TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
 writable INTEGER NOT NULL, refs TEXT NOT NULL CHECK(json_valid(refs)), assets TEXT NOT NULL CHECK(json_valid(assets)));
CREATE INDEX IF NOT EXISTS change_request ON changes(request);
CREATE TABLE IF NOT EXISTS edit_tags(receipt INTEGER NOT NULL REFERENCES receipts(id),label TEXT NOT NULL,PRIMARY KEY(receipt,label)) WITHOUT ROWID;
CREATE TEMP TABLE incoming AS
 SELECT substr(name,length(root)+length('/Файлы/Версии/')+1) alias,-1 bytes
 FROM options,fsdir(root||'/Файлы/Версии') WHERE (mode & 61440)=32768;
WITH candidates AS (
 SELECT alias,bytes,'["'||replace(replace(alias,'__','","'),'.','","')||'"]' AS a
 FROM incoming WHERE alias NOT GLOB '*[^a-zA-Z0-9а-яА-ЯёЁ._+-]*'
 AND NOT EXISTS (SELECT 1 FROM receipts WHERE file=alias)),
 split AS (
 SELECT alias,bytes,a->>0 t,a->>1 digest,a->>2 kind,a->>3 family,a->>4 item,a->>5 tag,a->>6 ext
 FROM candidates WHERE json_array_length(a)=7),
 valid AS (
 SELECT * FROM split WHERE t REGEXP '^[0-9]{8}T[0-9]{12}Z$' AND length(digest)=64 AND digest NOT GLOB '*[^a-f0-9]*'
 AND kind IN ('данные','проект','набор','образец','правило','метка','связь','ветка','навык','источник')
 AND family REGEXP '^[-A-Za-zА-Яа-яЁё0-9]{1,24}$' AND item REGEXP '^[-A-Za-zА-Яа-яЁё0-9]{1,36}$'
 AND tag REGEXP '^[-A-Za-zА-Яа-яЁё0-9+]{1,36}$' AND ext REGEXP '^[A-Za-zА-Яа-яЁё0-9]{1,16}$')
INSERT INTO receipts(file,received,sha256,kind,family,item,tag,ext,bytes,route)
 SELECT alias,substr(t,1,4)||'-'||substr(t,5,2)||'-'||substr(t,7,2)||'T'||substr(t,10,2)||':'||substr(t,12,2)||':'||substr(t,14,2)||'.'||substr(t,16,6)||'Z',digest,kind,family,item,tag,ext,bytes,
 'new' FROM valid ORDER BY t,alias;
UPDATE receipts SET route=CASE WHEN bytes>json_extract((SELECT policy FROM options),'$.maxExtractionBytes') THEN 'large'
      WHEN bytes=0 THEN 'empty'
      WHEN ext IN (SELECT value FROM json_each((SELECT policy FROM options),'$.text')) THEN 'text'
      WHEN ext IN (SELECT value FROM json_each((SELECT policy FROM options),'$.office')) THEN 'office'
      WHEN ext IN (SELECT value FROM json_each((SELECT policy FROM options),'$.pdf')) THEN 'pdf'
      WHEN ext IN (SELECT value FROM json_each((SELECT policy FROM options),'$.images')) THEN 'image'
      ELSE 'other' END WHERE status='queued' AND route='new';
CREATE VIEW IF NOT EXISTS entries AS
 SELECT r.*,root,policy,root||'/Файлы/Версии/'||file original,root||'/Библиотека/' library,
 family||' · '||item topic,substr(file,3,6)||'-'||substr(file,10,6)||'-'||lower(substr(hex(sha3(file,256)),1,8)) token,
 CASE WHEN kind='ветка' AND family IN (SELECT value FROM json_each(policy,'$.mutableBranches')) THEN 1 ELSE 0 END editable
 FROM receipts r CROSS JOIN options;
CREATE TABLE IF NOT EXISTS git_versions(token TEXT PRIMARY KEY,oid TEXT UNIQUE NOT NULL,location TEXT NOT NULL) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS source_versions AS
 SELECT e.*,family||'/'||kind||'/'||item||'.'||ext location
 FROM entries e WHERE status IN ('indexed','ai-error') AND route='text'
 AND ext IN (SELECT value FROM json_each(e.policy,'$.versions.git'));
CREATE VIEW IF NOT EXISTS accepted_edits AS
 SELECT e.*,c.request,c.op,c.base,c.decision,c.title,c.body,c.writable,c.refs,c.assets,
 'Знания/'||e.family||' · '||e.item||'.md' current_path
 FROM changes c JOIN entries e ON e.id=c.receipt WHERE decision='accepted';
CREATE VIEW IF NOT EXISTS branch_heads AS
 SELECT a.* FROM accepted_edits a WHERE a.id=(
   SELECT b.id FROM accepted_edits b WHERE a.family=b.family AND a.item=b.item ORDER BY b.received DESC,b.id DESC LIMIT 1);
CREATE VIEW IF NOT EXISTS history AS
 SELECT family,item,received,kind,tag,sha256,original,status,state,
 lag(sha256) OVER (PARTITION BY family,item,kind ORDER BY received,id) previous_digest
 FROM entries;
SELECT count(*)||' queued' FROM receipts WHERE status='queued';
SELECT alias AS not_registered FROM incoming WHERE alias NOT IN (SELECT file FROM receipts);
COMMIT;

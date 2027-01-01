-- Однозначное соответствие выдаётся Git. После сбоя между записью и публикацией
-- следующий запуск восстанавливает его из локальной истории, повторно не коммитит.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INTEGER NOT NULL CHECK(ok=1));
CREATE TEMP TABLE commits AS WITH lines AS (
 SELECT rtrim(replace(CAST(readfile('atlas-git.log') AS TEXT),char(13),''),char(10)) s)
 SELECT substr(value,1,instr(value,' ')-1) oid, substr(value,instr(value,' ')+1) subject
 FROM lines,json_each('['||replace(json_quote(s),'\n','","')||']') WHERE length(value)>0;
INSERT INTO checks SELECT oid REGEXP '^[0-9a-f]{40}([0-9a-f]{24})?$' AND
 subject REGEXP '^Atlas [0-9]{6}-[0-9]{6}-[a-f0-9]{8}$' FROM commits;
CREATE UNIQUE INDEX once_subject ON commits(subject);
INSERT INTO checks SELECT NOT EXISTS(
 SELECT 1 FROM git_versions g LEFT JOIN commits c ON c.oid=g.oid AND c.subject='Atlas '||g.token WHERE c.oid IS NULL);
INSERT OR IGNORE INTO git_versions(token,oid,location)
 SELECT s.token,c.oid,s.location FROM commits c JOIN source_versions s ON c.subject='Atlas '||s.token;
COMMIT;

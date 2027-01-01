-- Длина задаётся в байтах. Содержимое исходника не становится инструкцией Git.
.bail on
.timeout 15000
CREATE TEMP TABLE checks(ok INTEGER NOT NULL CHECK(ok=1));
CREATE TEMP TABLE batch AS SELECT s.*,readfile(s.original) payload,
 trim(CAST(readfile('atlas-head.txt') AS TEXT),char(13)||char(10)||' ') head
 FROM source_versions s JOIN job j ON s.id=j.n WHERE NOT EXISTS (SELECT 1 FROM git_versions g WHERE g.token=s.token);
INSERT INTO checks SELECT count(*)=1 FROM batch;
INSERT INTO checks SELECT length(payload)=bytes AND bytes>0 AND
 payload=readfile('work/'||id||'/source.'||ext) AND
 location REGEXP '^[-A-Za-zА-Яа-яЁё0-9]+/[-A-Za-zА-Яа-яЁё0-9]+/[-A-Za-zА-Яа-яЁё0-9]+\.[A-Za-z0-9]+$'
 FROM batch;
WITH data AS (SELECT *,
 'commit refs/heads/atlas'||char(10)||
 'committer Atlas <atlas@localhost> '||unixepoch(substr(received,1,19)||'Z')||' +0000'||char(10)||
 'data '||length('Atlas '||token)||char(10)||'Atlas '||token||char(10)||
 CASE WHEN head='' THEN '' ELSE 'from refs/heads/atlas^0'||char(10) END||
 'M 100644 inline '||location||char(10)||'data '||bytes||char(10) info FROM batch)
INSERT INTO checks SELECT writefile('atlas.fi',CAST(info||payload||char(10)||char(10)||'done'||char(10) AS BLOB))>bytes FROM data;

-- Страницы в отдельном слое. Макет не выдается за исходник или за вывод Microsoft Office.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE src AS SELECT * FROM entries WHERE id=(SELECT n FROM job) AND route='office' AND status IN ('indexed','ai-error');
INSERT INTO checks SELECT count(*)=1 FROM src;
CREATE TEMP TABLE expected AS SELECT value p FROM json_each('['||coalesce(trim(cast(readfile('preview-pages.txt') AS TEXT),char(13)||char(10)||' '),'')||']');
CREATE TEMP TABLE preview AS
 SELECT f.name,CAST(substr(f.name,instr(f.name,'atlaspage')+9) AS INTEGER) p
 FROM fsdir('.') f WHERE f.name REGEXP '^\./atlaspage[0-9]+\.png$' AND (f.mode & 61440)=32768;
INSERT INTO checks SELECT count(*)>0 AND (SELECT count(*) FROM expected)=count(*) FROM preview JOIN expected USING(p);
INSERT INTO checks SELECT CAST(substr(CAST(readfile('pdfinfo.txt') AS TEXT),13) AS INTEGER)>0 AND length(readfile('proof.txt'))>0;
INSERT INTO checks SELECT writefile(library||'Просмотр/'||token||'-'||p||'.page',readfile(name))>8
 FROM src CROSS JOIN preview JOIN expected USING(p);
INSERT INTO checks SELECT writefile(library||'Структуры/'||token||'-листы.snapshot',
 replace(replace(replace(CAST(readfile('proof.txt') AS TEXT),char(13),''),char(160),' '),'# Page ','# Страница '))>0 FROM src;
UPDATE receipts SET detected=json_set(json_remove(detected,'$.renderPending'),
 '$.pages',CAST(substr(CAST(readfile('pdfinfo.txt') AS TEXT),13) AS INTEGER),'$.renderer','LibreOffice',
 '$.images',json((SELECT json_group_array(p ORDER BY p) FROM expected))) WHERE id=(SELECT n FROM job);
WITH generated(path) AS (
 SELECT 'Структуры/'||token||'-листы.snapshot' FROM src
 UNION ALL SELECT 'Просмотр/'||token||'-'||p||'.page' FROM src CROSS JOIN preview JOIN expected USING(p))
INSERT OR REPLACE INTO projections
 SELECT path,hex(sha3(readfile(root||'/Библиотека/'||path),256)) FROM generated CROSS JOIN options;
COMMIT;

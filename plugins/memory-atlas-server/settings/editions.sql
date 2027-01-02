-- Отдельная упорядоченная копия для сверки.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
WITH material AS (SELECT token,library,route,
 CASE WHEN route='text' THEN readfile('body.md') ELSE readfile('revision.txt') END b FROM entries
 WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error') AND route IN ('text','office','pdf'))
INSERT INTO checks SELECT writefile(library||'Структуры/'||token||'.snapshot',
 CASE WHEN route='pdf' THEN replace(replace(replace(CAST(b AS TEXT),char(13),''),char(160),' '),'# Page ','# Страница ')
 WHEN route='office' THEN ltrim(CAST(b AS TEXT),char(65279)) ELSE b END)>0
 FROM material WHERE length(b)>3 OR (route='text' AND length(b)>0);
CREATE TEMP TABLE preview AS
 SELECT e.id,e.token,e.library,f.name,CAST(substr(f.name,instr(f.name,'atlaspage')+9) AS INTEGER) p
 FROM entries e CROSS JOIN fsdir('.') f
 WHERE e.id=(SELECT n FROM job) AND e.status IN ('indexed','ai-error') AND e.route='pdf'
 AND f.name REGEXP '^\./atlaspage[0-9]+\.png$' AND (f.mode & 61440)=32768;
INSERT INTO checks SELECT writefile(library||'Просмотр/'||token||'-'||p||'.page',readfile(name))>8 FROM preview WHERE p>0;
UPDATE receipts SET detected=json_set(detected,'$.pages',CAST(substr(CAST(readfile('pdfinfo.txt') AS TEXT),13) AS INTEGER),
 '$.images',json((SELECT json_group_array(p ORDER BY p) FROM preview WHERE p>0))) WHERE id=(SELECT n FROM job) AND route='pdf';
-- Для старых таблиц обновляется только извлечённое представление. Оригинал и идентификатор остаются прежними.
CREATE TEMP TABLE books AS SELECT * FROM entries WHERE id=(SELECT n FROM job)
 AND route='office' AND ext='xlsx' AND status IN ('indexed','ai-error');
INSERT INTO checks SELECT length(readfile('cells.md'))>1 FROM books;
INSERT INTO checks SELECT writefile('article.md',readfile('cells.md'))>1 FROM books;
INSERT INTO checks SELECT writefile(library||'Вложения/Текст '||token||'.md',
 '---'||char(10)||'permalink: memory-atlas/evidence-'||token||char(10)||'type: evidence'||char(10)||
 'status: extracted'||char(10)||'scope: "'||family||'"'||char(10)||'object_id: "'||item||'"'||char(10)||'---'||char(10)||char(10)||
 '# '||topic||' · '||tag||char(10)||char(10)||'Автоматическое извлечение из [[Реестр/Версия '||token||']]. Исходник имеет приоритет.'||char(10)||char(10)||
 '    '||replace(replace(replace(CAST(readfile('cells.md') AS TEXT),'[[','［［'),']]', '］］'),char(10),char(10)||'    '))>0 FROM books;
UPDATE receipts SET detected=json_set(json_remove(detected,'$.editionPending'),'$.edition',
 CASE WHEN ext='xlsx' THEN 3 WHEN ext='pptx' THEN 2 ELSE 1 END)
 WHERE id=(SELECT n FROM job) AND route IN ('text','office','pdf');
WITH p AS (SELECT value FROM json_each('['||coalesce(trim(cast(readfile('preview-pages.txt') AS TEXT),char(13)||char(10)||' '),'')||']'))
UPDATE receipts SET detected=json_set(detected,'$.missingPages',
 (SELECT count(*) FROM p WHERE value NOT IN (SELECT p FROM preview)))
 WHERE id=(SELECT n FROM job) AND route='pdf';
INSERT INTO checks SELECT coalesce(detected->>'$.missingPages',0)=0
 AND (route<>'pdf' OR (detected->>'$.pages'>0 AND readfile('preview-pages.txt') IS NOT NULL))
 AND (route='pdf' OR length(readfile(library||'Структуры/'||token||'.snapshot'))>0)
 FROM entries WHERE id=(SELECT n FROM job);
WITH generated(path) AS (
 SELECT 'Вложения/Текст '||token||'.md' FROM books
 UNION ALL SELECT 'Просмотр/'||token||'-'||p||'.page' FROM preview WHERE p>0
 UNION ALL SELECT 'Структуры/'||token||'.snapshot' FROM entries WHERE id=(SELECT n FROM job)
 AND route IN ('text','office','pdf') AND length(readfile(library||'Структуры/'||token||'.snapshot'))>0)
INSERT OR REPLACE INTO projections
 SELECT path,hex(sha3(readfile(root||'/Библиотека/'||path),256)) FROM generated CROSS JOIN options;
COMMIT;

-- Локальный отбор. Используется существующая база и личные списки. Запросов в сеть нет.
.bail on
PRAGMA trusted_schema=OFF;
CREATE TEMP TABLE requests(raw TEXT);
CREATE TEMP TABLE checked(raw TEXT);
CREATE TEMP TABLE denied(raw TEXT);
CREATE TEMP TABLE repeat(raw TEXT);
.mode tabs
.import --schema temp Проверить.txt requests
.import --schema temp Просмотрено.txt checked
.import --schema temp Запретить.txt denied
.import --schema temp Обновить.txt repeat
.mode list
CREATE TEMP TABLE input AS
 WITH RECURSIVE pages(rest,entry) AS (
 SELECT coalesce(CAST(readfile((SELECT root FROM library)||'/Карта.tsv') AS TEXT),'')||char(10),''
 UNION ALL SELECT substr(rest,instr(rest,char(10))+1),substr(rest,1,instr(rest,char(10))-1) FROM pages WHERE instr(rest,char(10))>0)
 SELECT raw txt,'request' kind FROM requests UNION ALL SELECT raw,'skip' FROM checked
 UNION ALL SELECT raw,'block' FROM denied UNION ALL SELECT raw,'revisit' FROM repeat
 UNION ALL SELECT substr(entry,instr(entry,char(9))+1),substr(entry,1,instr(entry,char(9))-1) FROM pages WHERE instr(entry,char(9))>0
 UNION ALL SELECT url,disposition FROM main.visited UNION ALL SELECT canonical,disposition FROM main.visited;
CREATE TEMP VIEW links AS
 WITH cleaned AS (SELECT trim(txt,char(65279)||char(13)||char(9)||' ') val,kind FROM input),
 addresses AS (SELECT DISTINCT substr(val,1,instr(val||'#','#')-1) url,kind FROM cleaned WHERE length(val)>0),
 split AS (SELECT lower(substr(url,1,instr(url,':'))) scheme,substr(url,instr(url,':')+3) tail,kind FROM addresses
 WHERE lower(url) REGEXP '^https?://[^/@ ?#]+([/?].*)?$' AND url NOT GLOB ('*[ '||char(9)||char(10)||char(13)||char(27)||']*') AND instr(url,char(92))=0),
 parts AS (SELECT scheme,tail,kind,min(instr(tail||'/','/'),instr(tail||'?','?')) n FROM split),
 normalized AS (SELECT DISTINCT scheme||'//'||lower(substr(tail,1,n-1))||CASE WHEN substr(tail,n,1)='/' THEN '' ELSE '/' END||substr(tail,n) url,kind FROM parts WHERE n>1)
 SELECT a.url,coalesce(v.canonical,a.url) canonical,a.kind FROM normalized a LEFT JOIN main.visited v ON v.url=a.url;
CREATE TEMP VIEW exclusions AS
 SELECT canonical,CASE WHEN max(kind='block') THEN 'block' WHEN max(kind='revisit') THEN 'revisit' ELSE 'skip' END reason
 FROM links WHERE kind<>'request' GROUP BY canonical;
CREATE TEMP VIEW fresh_results AS
 SELECT min(l.url) url,coalesce(e.reason,'new') reason FROM links l LEFT JOIN exclusions e USING(canonical)
 WHERE l.kind='request' GROUP BY l.canonical;
CREATE TEMP TABLE export AS SELECT DISTINCT l.url url FROM links l JOIN exclusions e USING(canonical) WHERE e.reason IN ('skip','block');
.once Решения.tsv
SELECT reason||char(9)||url FROM fresh_results ORDER BY reason,url;
.once Новые.txt
SELECT url FROM fresh_results WHERE reason='new' ORDER BY url;
.once К-перепроверке.txt
SELECT url FROM fresh_results WHERE reason='revisit' ORDER BY url;
.once Исключения.goggles
SELECT '|'||url||'|$discard' FROM export WHERE length(url)<=488 AND url NOT GLOB '*[$|*^]*' ORDER BY url;
SELECT 'new '||count(*) FILTER (WHERE reason='new')||', known '||count(*) FILTER (WHERE reason='skip')||', blocked '||count(*) FILTER (WHERE reason='block') FROM fresh_results;

-- Перед переходом повторно отсеиваем запрещённые и уже виденные адреса.
.bail on
CREATE TEMP TABLE success(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO success SELECT json_valid(CAST(readfile('Brave.json') AS TEXT));
INSERT INTO success SELECT json_type(CAST(readfile('Brave.json') AS TEXT),'$.web.results')='array';
DELETE FROM input WHERE kind='request';
INSERT INTO input SELECT value->>'$.url','request' FROM json_each(CAST(readfile('Brave.json') AS TEXT),'$.web.results');
.once Отсеяно-провайдер.tsv
SELECT reason||char(9)||url FROM fresh_results WHERE reason<>'new';
.once Новые-провайдер.txt
SELECT url FROM fresh_results WHERE reason='new' ORDER BY url;

-- Сначала проверяются оглавление контейнера и размер. Макросы и ссылки не исполняются.
.bail on
.timeout 15000
CREATE TEMP TABLE manifest AS SELECT name,sz FROM zipfile('source.'||(SELECT ext FROM entries WHERE id=(SELECT n FROM job)));
UPDATE receipts SET route='review' WHERE id=(SELECT n FROM job) AND (
 (SELECT sum(sz) FROM manifest)>CAST((SELECT policy->>'$.maxUnpackedBytes' FROM options) AS INTEGER)
 OR (SELECT count(*) FROM manifest)>12000
 OR EXISTS(SELECT 1 FROM manifest WHERE lower(name) GLOB '*vbaproject*' OR lower(name) LIKE '%/externalLinks/%' OR lower(name) LIKE '%/embeddings/%' OR instr(name,'..')>0));
CREATE TEMP TABLE allowed AS SELECT route='office' ok FROM entries WHERE id=(SELECT n FROM job);
CREATE TEMP TABLE unsafe AS
 SELECT z.name FROM entries e CROSS JOIN zipfile('source.'||e.ext) z
 WHERE e.id=(SELECT n FROM job) AND e.route='office' AND
 (z.name LIKE '%.xml' OR z.name LIKE '%.rels') AND (
 lower(CAST(z.data AS TEXT)) REGEXP '(( |\t)(hidden|zeroh(eight)?) *= *["''](1|true)|state *= *["''](very)?hidden|<w:(webhidden|vanish)|targetmode *= *["'']external|display *: *none|<w:del[ >]|<w:ins[ >]| show *= *["'']0)'
 OR (e.ext='xlsx' AND CAST(z.data AS TEXT) REGEXP '<([a-z0-9]+:)?f[ />]' AND
 (coalesce(e.policy->>'$.versions.staticFormulas',0)<>1 OR lower(CAST(z.data AS TEXT)) REGEXP '(hyperlink|webservice|filterxml|_xll|_xludf|_xlws|call\(|register\.id|exec\(|rt[d]\(|dde|[|]|https?://[^ "<>]*[?])'))
 OR z.name LIKE '%/comments%.xml' OR z.name LIKE 'ppt/notesSlides/notesSlide%.xml');
UPDATE receipts SET route='review' WHERE id=(SELECT n FROM job) AND EXISTS(SELECT 1 FROM unsafe);
-- Текст формулы и сохранённое значение можно показать отдельно. Пересчёт и экспорт в Office не выполняются.
UPDATE receipts SET detected=json_set(detected,'$.staticFormulas',1) WHERE id=(SELECT n FROM job)
 AND route='office' AND ext='xlsx' AND EXISTS(SELECT 1 FROM zipfile('source.xlsx') z WHERE z.name LIKE 'xl/worksheets/%.xml'
 AND CAST(z.data AS TEXT) REGEXP '<([a-z0-9]+:)?f[ />]');
SELECT writefile('structure.md',coalesce(group_concat('- '||name||' · '||sz||' байт',char(10) ORDER BY name),''))
 FROM manifest WHERE name REGEXP '^((word|xl|ppt)/([-a-zA-Z0-9_]+/)?[-a-zA-Z0-9_]+\.xml|docProps/(core|app)\.xml)$'
 AND (SELECT route FROM receipts WHERE id=(SELECT n FROM job))='office';
-- На проверке карта служит только оператору. Не переносим исходные значения в карту.
UPDATE allowed SET ok=(SELECT route='office' FROM entries WHERE id=(SELECT n FROM job));
CREATE TEMP TABLE component AS
 SELECT name,sz,row_number() OVER (ORDER BY name) position,sum(sz) OVER (ORDER BY name) total_bytes
 FROM manifest WHERE name REGEXP '^(word/(document|(header|footer)[0-9]+)\.xml|xl/((workbook|sharedStrings|worksheets/sheet[0-9]+)\.xml|_rels/workbook\.xml\.rels)|ppt/((presentation|slides/slide[0-9]+)\.xml|_rels/presentation\.xml\.rels))$'
 AND (SELECT ok FROM allowed)=1;
CREATE TEMP TABLE material AS
 SELECT c.name,trim(cast(z.data AS TEXT),char(65279)||char(13)||char(10)||' '||char(9)) x
 FROM entries e CROSS JOIN zipfile('source.'||e.ext) z JOIN component c ON z.name=c.name
 WHERE e.id=(SELECT n FROM job) AND c.position<=128 AND c.total_bytes<=33554432;
WITH xml AS (
 SELECT name,CASE WHEN substr(x,1,5)='<?xml' THEN substr(x,instr(x,'?>')+2) ELSE x END body
 FROM material WHERE instr(x,char(0))=0 AND instr(x,'<!DOCTYPE')=0 AND instr(x,'<!ENTITY')=0)
SELECT writefile('layout.xml','<inventory total="'||(SELECT count(*) FROM component)||'">'||
 coalesce(group_concat('<part name="'||name||'">'||body||'</part>','' ORDER BY name),'')||'</inventory>') FROM xml;
SELECT writefile('objects.md','');

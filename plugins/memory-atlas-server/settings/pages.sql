-- Растеризуются только страницы с проверенными габаритами.
.bail on
CREATE TEMP TABLE pdfinfo AS WITH lines AS (
 SELECT replace(CAST(readfile('pdfinfo.txt') AS TEXT),char(13),'') body)
 -- Для границ нужны только строки # Page и Size. Литерал \n в идентификаторе PDF не является переводом строки.
 SELECT key,value FROM lines,json_each('['||replace(json_quote(replace(body,char(92),'/')),'\n','","')||']');
WITH points AS (
 SELECT CAST(substr(h.value,8) AS INTEGER) n,substr(p.value,8,length(p.value)-8) point
 FROM pdfinfo h JOIN pdfinfo p ON p.key=h.key+1
 WHERE h.value REGEXP '^# Page [0-9]+$' AND p.value REGEXP '^Size: \([0-9.]+, [0-9.]+\)$'),
 dims AS (
 SELECT n,CAST(point AS REAL) x,CAST(substr(point,instr(point,',')+1) AS REAL) y FROM points
 )
SELECT group_concat(n,',' ORDER BY n) FROM dims,options WHERE n BETWEEN 1 AND min(850,coalesce(policy->>'$.versions.pages',160))
 AND x BETWEEN 1 AND 12000 AND y BETWEEN 1 AND 12000 AND (1+x*1.65)*(1+y*1.65)<=coalesce(policy->>'$.versions.pagePixels',5800000);

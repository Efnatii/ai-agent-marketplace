-- Значения из Open XML. Строка книги образует одну строку доказательства.
-- ASCII-режим не интерпретирует кавычки. U+001F запрещён в XML 1.0.
.bail on
.mode ascii
.separator "\037" "\n"
CREATE TEMP TABLE src(line TEXT);
.import revision.txt src
.mode list
UPDATE src SET line=trim(line,char(65279)||char(13));
CREATE TEMP TABLE sheets AS SELECT rowid id,substr(line,10,instr(line,' · xl/worksheets/')-10) sheet
 FROM src WHERE line LIKE '# Лист · %' AND instr(line,' · xl/worksheets/')>10;
CREATE UNIQUE INDEX by_id ON sheets(id);
CREATE TEMP TABLE cells AS
 WITH numbered AS (SELECT line,max(CASE WHEN line LIKE '# Лист · %' THEN rowid END) OVER(ORDER BY rowid) id FROM src),
 parts AS (SELECT id,sheet,substr(line,length(sheet)+2,instr(line,char(9))-length(sheet)-2) addr,substr(line,instr(line,char(9))+1) rest
  FROM numbered JOIN sheets USING(id) WHERE instr(line,char(9))>0 AND substr(line,1,length(sheet)+1)=sheet||'!'),
 fields AS (SELECT id,sheet,addr,rtrim(addr,'0123456789') col,substr(rest,1,instr(rest||char(9),char(9))-1) val,
  instr(rest,char(9)||'=')>0 formula FROM parts WHERE addr REGEXP '^[A-Z]{1,3}[1-9][0-9]{0,6}$')
 SELECT id,sheet,addr,col,CAST(substr(addr,length(col)+1) AS INT) n,
  CASE WHEN val='' AND formula THEN '⟦формула без значения⟧' ELSE replace(val,'|','\|') END val FROM fields;
CREATE UNIQUE INDEX coords ON cells(id,n,col);
CREATE TEMP TABLE cols AS SELECT DISTINCT id,col FROM cells;
CREATE TEMP TABLE nums AS SELECT id,n,count(*) FILTER(WHERE val<>'') used FROM cells GROUP BY id,n;
CREATE TEMP TABLE layout AS
 SELECT id,min(n) FILTER(WHERE used>1) head,
  (SELECT count(*) FROM cols c WHERE c.id=a.id) width,count(*) height
 FROM nums a GROUP BY id;
-- Для разреженных матриц оставляем адреса. Не строим прямоугольник из миллионов пустых полей.
CREATE TEMP TABLE rows_out AS
 SELECT r.id,r.n,'| '||group_concat(coalesce(c.val,''),' | ' ORDER BY length(k.col),k.col)||' |'||
  CASE WHEN r.n=l.head THEN char(10)||'|'||group_concat(' --- |','') ELSE '' END body
 FROM layout l JOIN nums r USING(id) JOIN cols k USING(id) LEFT JOIN cells c ON c.id=r.id AND c.n=r.n AND c.col=k.col
 WHERE r.n>=l.head AND l.width<=100 AND l.width*l.height<=1500000 AND r.used>0
 GROUP BY r.id,r.n
 UNION ALL SELECT c.id,n,group_concat(addr||' · '||val,'     ' ORDER BY length(col),col)
 FROM cells c JOIN layout l USING(id) WHERE (n<l.head OR l.head IS NULL OR l.width>100 OR l.width*l.height>1500000) AND val<>''
 GROUP BY c.id,n;
WITH blocks AS (SELECT id,'## '||sheet||char(10)||group_concat(body,char(10) ORDER BY n) body
 FROM sheets JOIN rows_out USING(id) GROUP BY id)
SELECT writefile('cells.md',coalesce((SELECT line||char(10) FROM src WHERE rowid=1 AND line LIKE 'Частичная структура%'),'')||
 coalesce(group_concat(body,char(10)||char(10) ORDER BY id),'')||char(10)) FROM blocks;

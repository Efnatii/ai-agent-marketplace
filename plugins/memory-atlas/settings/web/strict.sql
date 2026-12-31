-- Блокировать отправку непроверенного, неполного или слишком длинного списка.
.bail on
CREATE TEMP TABLE safety(ok INTEGER NOT NULL CHECK(ok=1));
INSERT INTO safety SELECT length(trim(CAST(readfile('Запрос.txt') AS TEXT))) BETWEEN 1 AND 360;
INSERT INTO safety SELECT NOT EXISTS(SELECT 1 FROM export WHERE length(url)>488 OR url GLOB '*[$|*^]*');
INSERT INTO safety SELECT NOT EXISTS(SELECT 1 FROM input WHERE kind IN ('skip','block') AND length(trim(txt,char(65279)||char(13)||char(9)||' '))>0
 AND lower(trim(txt,char(65279)||char(13)||char(9)||' ')) NOT REGEXP '^https?://[^/@ ?#]+([/?].*)?$');
INSERT INTO safety SELECT length(readfile('Исключения.goggles')) BETWEEN 1 AND 3000;
INSERT INTO safety SELECT readfile('Исключения.goggles')=readfile('Разрешено-передать.goggles');
INSERT INTO safety SELECT readfile('Запрос.txt')=readfile('Разрешено-передать.txt');

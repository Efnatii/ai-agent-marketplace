-- Результат CLI всегда является текстом без полномочий менять источники.
.bail on
BEGIN;
DELETE FROM warnings WHERE level=(SELECT n FROM stage);
INSERT INTO warnings SELECT level,job FROM plan WHERE level=(SELECT n FROM stage)
 AND instr(cast(readfile('result-'||level||'-'||job||'.txt') AS TEXT),'[end of text]')=0;
INSERT OR REPLACE INTO blocks(level,ordinal,body)
 SELECT level,job,trim(replace(replace(CAST(readfile('result-'||level||'-'||job||'.txt') AS TEXT),'[end of text]',''),char(13),''),char(10)||' ')
 FROM plan WHERE level=(SELECT n FROM stage);
INSERT INTO checks SELECT count(*)=(SELECT count(*) FROM plan WHERE level=(SELECT n FROM stage))
 FROM blocks WHERE level=(SELECT n FROM stage) AND length(body)>0;
COMMIT;

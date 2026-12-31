-- Независимый контроль байтов до разбора. Из файла берётся только описание формата.
.bail on
.timeout 15000
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE probe AS SELECT json_extract(CAST(readfile('format.json') AS TEXT),'$.files[0]') f;
INSERT INTO checks SELECT json_valid(f) FROM probe;
BEGIN IMMEDIATE;
UPDATE receipts SET bytes=CAST((SELECT f->>'$.filesize' FROM probe) AS INTEGER),
 detected=(SELECT json_object('id',f->>'$.matches[0].id','format',f->>'$.matches[0].format','mime',f->>'$.matches[0].mime','warning',f->>'$.matches[0].warning','errors',f->>'$.errors') FROM probe),
 status=CASE WHEN sha256=(SELECT lower(f->>'$.sha256') FROM probe) THEN 'queued' ELSE 'damaged' END
 WHERE id=(SELECT n FROM job);
UPDATE receipts SET route=CASE
 WHEN status='damaged' THEN 'damaged'
 WHEN bytes=0 THEN 'empty'
 WHEN bytes>CAST((SELECT policy->>'$.maxExtractionBytes' FROM options) AS INTEGER) THEN 'large'
 WHEN route='office' AND coalesce(detected->>'$.mime','') NOT LIKE 'application/vnd.openxmlformats-officedocument.%' THEN 'other'
 WHEN route='pdf' AND coalesce(detected->>'$.mime','') NOT LIKE '%pdf%' THEN 'other'
 WHEN route='image' AND coalesce(detected->>'$.mime','') NOT LIKE 'image/%' THEN 'other'
 ELSE route END WHERE id=(SELECT n FROM job);
COMMIT;
INSERT INTO checks SELECT writefile('source.'||ext,readfile(original))=bytes FROM entries
 WHERE id=(SELECT n FROM job) AND route IN ('text','image','pdf','office');
INSERT INTO checks SELECT writefile('body.md','')=0;
INSERT INTO checks SELECT writefile('structure.md','')=0;
INSERT INTO checks SELECT writefile('ocr.txt','')=0;
INSERT INTO checks SELECT writefile('vision.txt','')=0;
UPDATE receipts SET route='encoding' WHERE id=(SELECT n FROM job) AND route='text'
 AND instr(readfile('source.'||ext),x'00')>0;
INSERT INTO checks SELECT writefile('body.md',readfile('source.'||ext))=bytes FROM entries WHERE id=(SELECT n FROM job) AND route='text';
SELECT route FROM entries WHERE id=(SELECT n FROM job);

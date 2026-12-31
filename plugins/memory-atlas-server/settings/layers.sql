-- В основном слое только извлечённый текст и OCR.
.bail on
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE layers AS SELECT trim(coalesce(CAST(readfile('body.md') AS TEXT),''),char(65279)) main,
 trim(coalesce(CAST(readfile('ocr.txt') AS TEXT),''),char(10)||char(13)||' ') ocr;
INSERT INTO checks SELECT writefile('article.md',
 CASE WHEN length(main)>0 THEN main ELSE '' END||
 CASE WHEN length(ocr)>0 THEN char(10)||char(10)||'## Распознанный текст'||char(10)||ocr ELSE '' END
 ) IS NOT NULL FROM layers;
INSERT INTO checks SELECT writefile('parts.jsonl','')=0;

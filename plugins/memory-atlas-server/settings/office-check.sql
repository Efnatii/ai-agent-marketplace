-- Office открывает только подтверждённую рабочую копию без активных частей.
.bail on
.timeout 15000
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE src AS SELECT * FROM entries WHERE id=(SELECT n FROM job)
 AND route='office' AND status IN ('indexed','ai-error') AND ext IN ('pptx','xlsx','docx');
INSERT INTO checks SELECT count(*)=1 FROM src;
INSERT INTO checks SELECT bytes>0 AND readfile(original)=readfile('source.'||ext) FROM src;
CREATE TEMP TABLE manifest AS SELECT name,sz FROM zipfile('source.'||(SELECT ext FROM src));
INSERT INTO checks SELECT count(*) BETWEEN 1 AND 12000 AND sum(sz)<=CAST((SELECT policy->>'$.maxUnpackedBytes' FROM src) AS INTEGER)
 AND count(*)=count(DISTINCT lower(name)) FROM manifest;
INSERT INTO checks SELECT NOT EXISTS(SELECT 1 FROM manifest WHERE
 (lower(name) REGEXP '(activex|vbaproject|externallinks|embeddings|macrosheets|customui|oleobject|connections\.xml|querytables|webextensions|\.bin$)'
 AND lower(name) NOT REGEXP '^ppt/printersettings/printersettings[0-9]+\.bin$')
 OR instr(name,'..') OR instr(name,char(92)));
INSERT INTO checks SELECT NOT EXISTS(
 SELECT name FROM zipfile('source.'||(SELECT ext FROM src)) WHERE (lower(name) LIKE '%.xml' OR lower(name) LIKE '%.rels') AND (
 instr(CAST(data AS TEXT),char(0)) OR
 lower(CAST(data AS TEXT)) REGEXP '(<!(entity|doctype)|targetmode|vbaproject|macroenabled|<([a-z0-9]+:)?(oleobject|hyperlink|fldsimple|instrtext|control)[ />])'
 OR ((SELECT ext FROM src)='xlsx' AND CAST(data AS TEXT) REGEXP '<([a-z0-9]+:)?f[ />]')));

-- Запуск из личной папки запроса. Для каждого запуска нужна новая папка.
.bail on
CREATE TABLE incoming(line TEXT NOT NULL);
.mode ascii
.separator "\037" "\n"
.import parts.jsonl incoming
.mode list
CREATE TABLE questions(id INTEGER PRIMARY KEY, part INTEGER, start_line INTEGER, end_line INTEGER, offset_chars INTEGER, subject TEXT, body TEXT);
WITH parsed AS (
 SELECT json_extract(line,'$.index') n,json_extract(line,'$.start_line') a,json_extract(line,'$.end_line') b,
        coalesce((SELECT group_concat(value,' / ') FROM json_each(line,'$.heading_path')),'') topic,json_extract(line,'$.text') t
 FROM incoming WHERE length(trim(line,char(13)))>0)
INSERT INTO questions(part,start_line,end_line,offset_chars,subject,body)
 SELECT n,a,b,value,substr(topic,1,160),substr(t,value+1,1400) FROM parsed,
 generate_series(0,max(0,length(t)-121),1280)
 WHERE length(trim(substr(t,value+1,1400),char(9,10,11,12,13,32,160,8199,8239,12288)))>0 ORDER BY n,value;
CREATE TABLE checks(ok INT NOT NULL CHECK(ok=1));
INSERT INTO checks SELECT count(*)>0 FROM questions;
CREATE VIRTUAL TABLE q USING fts5(body,tokenize='unicode61 remove_diacritics 2');
INSERT INTO q(rowid,body) SELECT id,subject||' '||body FROM questions;
CREATE VIRTUAL TABLE tokens USING fts5vocab(q,instance);
-- atlas:cards
CREATE VIRTUAL TABLE cards USING fts5(name,body,tokenize='unicode61 remove_diacritics 2');
-- atlas:files
-- Необязательная зафиксированная область клиента. Отбор всегда предшествует ранжированию.
CREATE TEMP TABLE requested AS SELECT CAST(readfile('scope.json') AS TEXT) spec;
CREATE TEMP TABLE allowed(name TEXT PRIMARY KEY);
INSERT INTO allowed SELECT value FROM requested,json_each(spec,'$.paths') WHERE spec IS NOT NULL;
-- Скрытые имена исключаем внутри каталога. Сам путь пользователя может содержать .memory-atlas.
WITH listed AS (
 SELECT name,substr(name,length((SELECT path FROM library))+1) rel FROM fsdir((SELECT path FROM library))
 WHERE (mode & 61440)=32768 AND (lower(name) GLOB '*.md' OR (lower(name) GLOB '*.snapshot' AND (SELECT spec FROM requested) IS NOT NULL)))
INSERT INTO cards(name,body)
 SELECT substr(rel,2),cast(readfile(name) AS TEXT) FROM listed
 WHERE rel NOT GLOB '*/.*' AND rel NOT GLOB '*/~*'
 AND rel NOT LIKE '%/Черновики/%' AND rel NOT LIKE '%/На проверку/%'
 AND (rel NOT GLOB '/Знания/*' OR instr(CAST(readfile(name) AS TEXT),'status: archived'||char(10))=0)
 AND ((SELECT spec FROM requested) IS NULL OR substr(rel,2) IN (SELECT name FROM allowed))
 ORDER BY name;
INSERT INTO checks SELECT count(*)>0 OR (SELECT spec FROM requested) IS NOT NULL FROM cards;
-- atlas:terms
CREATE VIRTUAL TABLE words USING fts5vocab(cards,row);
CREATE TABLE terms AS SELECT term,doc FROM words;
CREATE UNIQUE INDEX lookup ON terms(term);
CREATE INDEX stem ON terms(substr(term,1,5));
-- atlas:query
CREATE TABLE hints AS SELECT json_extract(value,'$.root') root,json_extract(value,'$.expand') extra FROM json_each(CAST(readfile((SELECT prefs FROM library)) AS TEXT));
CREATE TABLE wanted AS
 SELECT doc id,term,count(*) weight FROM tokens
 WHERE (length(term)>=3 OR term GLOB '*[0-9]*') AND length(term)<=100
 AND term NOT IN ('для','или','нам','нужно','где','как','что','чем','его','при','все','это','так',
   'есть','можно','без','про','the','and','with','from','for','нужен','найти','какие','какая',
   'было','найди','проверь','какой','почему','чтобы','how','can','what','who','are','where','into',
   'does','have','which','you','your','has','this','our','not','that','кто','если','нет',
   'надо','хотел','только','уже','там','эти','когда','этого','такой','такое','такая','также','этот',
   'каком','какого','какому','какими','каким','каких','какой','который','которые','которой','котором',
   'вот','сколько','своей','потом','любой','какую','мне','могу','была','будет','нас','мои','мой',
   'моя','могут','чего','чей','вам','свои','подскажи','расскажи','том','theirs','any','when','why',
   'would','will','was','could','tell','more','please','find','some','should','there','about')
 GROUP BY doc,term;
-- Не подменяем отсутствующий артикул сходством с заголовком. Список сохраняется также при частичном совпадении.
CREATE TABLE identifiers AS SELECT DISTINCT w.id,w.term,t.doc IS NOT NULL present
 FROM wanted w LEFT JOIN terms t USING(term)
 WHERE w.term GLOB '*[0-9]*' AND (length(w.term) BETWEEN 5 AND 100 OR
  (length(w.term) BETWEEN 2 AND 4 AND w.term GLOB '*[^0-9]*'))
  AND (w.term NOT IN ('2d','3d','4d','2д','3д','4д') OR
       EXISTS(SELECT 1 FROM wanted z WHERE z.id=w.id AND (z.term GLOB 'артикул*' OR z.term IN ('код','sku','арт'))) OR
       NOT EXISTS(SELECT 1 FROM wanted z WHERE z.id=w.id AND z.term!=w.term));
CREATE INDEX identifiers_lookup ON identifiers(id);
CREATE UNIQUE INDEX wanted_term ON wanted(id,term);
CREATE VIRTUAL TABLE positions USING fts5vocab(cards,instance);
CREATE TABLE anchored AS SELECT DISTINCT i.id,p.doc card
 FROM identifiers i JOIN positions p ON p.term=i.term;
CREATE UNIQUE INDEX anchored_lookup ON anchored(id,card);
CREATE TABLE expressions AS
 WITH candidates AS (
 SELECT w.id, w.term,
 CASE WHEN w.term GLOB '*[0-9]*' OR length(w.term)<5 THEN '"'||w.term||'"' ELSE '"'||substr(w.term,1,min(length(w.term)-1,5))||'"*' END token,
 CASE WHEN w.term GLOB '*[0-9]*' THEN 0 WHEN t.term IS NOT NULL THEN t.doc ELSE 1000 END freq, w.weight
 FROM wanted w LEFT JOIN terms t ON w.term=t.term
 WHERE t.term IS NOT NULL OR (length(w.term)>=5 AND w.term NOT GLOB '*[0-9]*' AND EXISTS (SELECT 1 FROM terms WHERE substr(term,1,5)=substr(w.term,1,5)))),
 expanded AS (
 SELECT id,term,token,freq,weight FROM candidates
 UNION ALL SELECT w.id,w.term,h.extra,0,10 FROM wanted w JOIN hints h ON w.term GLOB h.root||'*'),
 ordered AS (SELECT *,row_number() OVER (PARTITION BY id ORDER BY freq,weight DESC,length(term) DESC,term) n FROM expanded)
 SELECT id,group_concat(token,' OR ' ORDER BY n) expr FROM ordered WHERE n<=16 GROUP BY id;
CREATE TABLE unique_questions AS
 SELECT id,min(id) OVER (PARTITION BY subject,body) leader FROM questions;
CREATE UNIQUE INDEX by_question ON unique_questions(id);
CREATE INDEX by_leader ON unique_questions(leader);
-- FTS5 вычисляет каждое выражение один раз. Вопросы, их строки и порядок сохраняются отдельно.
CREATE UNIQUE INDEX by_expression_id ON expressions(id);
CREATE TEMP TABLE requests AS SELECT e.id,e.expr,min(e.id) OVER (PARTITION BY e.expr) lookup
 FROM expressions e JOIN unique_questions u USING(id) WHERE u.id=u.leader;
CREATE INDEX by_lookup ON requests(lookup);
CREATE TEMP TABLE first_hits AS
 SELECT r.id,cards.rowid card,round(bm25(cards,4.0,1.0),7) score,snippet(cards,1,'‹','›',' … ',64) evidence
 FROM requests r CROSS JOIN cards WHERE cards MATCH r.expr AND r.id=r.lookup;
CREATE INDEX first_lookup ON first_hits(id,card);
CREATE TABLE hits AS SELECT r.id,h.card,h.score,h.evidence FROM requests r JOIN first_hits h ON r.lookup=h.id
 WHERE NOT EXISTS(SELECT 1 FROM identifiers i WHERE i.id=r.id)
 OR EXISTS(SELECT 1 FROM anchored a WHERE a.id=r.id AND a.card=h.card);
CREATE INDEX candidates_for_part ON hits(id,card);
CREATE TABLE semantic(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE title_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE peer_hits(id INTEGER,card INTEGER,similarity REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE form_hits(id INTEGER,card INTEGER,score REAL,evidence TEXT,PRIMARY KEY(id,card));
CREATE TABLE form_terms(id INTEGER,term TEXT,found INTEGER,PRIMARY KEY(id,term));
CREATE TABLE methods(mode TEXT NOT NULL);
INSERT INTO methods VALUES('по тексту');

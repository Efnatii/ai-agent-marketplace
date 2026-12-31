-- Отдельная модель индексирует содержимое, без служебных ссылок, пометок и черновиков.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS corpus(id INTEGER PRIMARY KEY,digest TEXT NOT NULL,ready INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS neighbors(src INTEGER NOT NULL,dst INTEGER NOT NULL,similarity REAL NOT NULL,PRIMARY KEY(src,dst));
CREATE VIRTUAL TABLE IF NOT EXISTS vocabulary USING fts5(body,tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS instances USING fts5vocab(vocabulary,instance);
CREATE VIRTUAL TABLE IF NOT EXISTS statistics USING fts5vocab(vocabulary,row);
CREATE TABLE IF NOT EXISTS keywords(receipt INTEGER,term TEXT,PRIMARY KEY(receipt,term));
CREATE INDEX IF NOT EXISTS terms ON keywords(term,receipt);
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
INSERT INTO checks SELECT writefile('graph/config.json',json_object(
 'projects',json_object('atlas-graph',json_object('path',base||'/corpus','mode','local')),
 'default_project','atlas-graph','auto_update',json('false'),'ensure_frontmatter_on_sync',json('false'),
 'index_changes',json('false'),'logfire_enabled',json('false'),'semantic_embedding_provider','fastembed',
 'semantic_embedding_model','sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
 'semantic_embedding_cache_dir',models,'semantic_embedding_dimensions',384,'semantic_embedding_threads',4,'semantic_min_similarity',0.18))>0 FROM runtime;
CREATE TEMP TABLE pending AS SELECT e.id,sha256,topic,tag,kind FROM entries e
 WHERE policy->>'$.semantic.enabled'=1 AND status IN ('indexed','ai-error') AND kind NOT IN ('метка','связь')
 AND (ext<>'atlas' OR EXISTS(SELECT 1 FROM branch_heads h WHERE h.id=e.id AND h.op<>'delete'))
 AND NOT EXISTS (SELECT 1 FROM corpus c WHERE c.id=e.id AND digest=sha256);
INSERT INTO checks SELECT writefile('corpus/'||id||'.md',topic||' · '||tag||char(10)||char(10)||
 replace(replace(CAST(readfile('work/'||id||'/article.md') AS TEXT),'[[','［［'),']]','］］'))>0 FROM pending;
CREATE TEMP TABLE newly_tagged AS SELECT id FROM pending UNION SELECT id FROM corpus WHERE id NOT IN (SELECT rowid FROM vocabulary);
INSERT OR REPLACE INTO vocabulary(rowid,body)
 SELECT id,cast(readfile('work/'||id||'/article.md') AS TEXT) FROM newly_tagged;
INSERT OR IGNORE INTO keywords(receipt,term)
 SELECT DISTINCT doc,term FROM instances WHERE doc IN (SELECT id FROM newly_tagged)
 AND ((length(term) BETWEEN 4 AND 48 AND term GLOB '*[0-9]*') OR length(term) BETWEEN 6 AND 36)
 AND term NOT IN ('который','которые','которого','только','должны','образец','сейчас','раздел','следует','должен','значение','рисунок','данные','строка','таблица','графика','источник','текста','первый','сигнал','текстовый','страница','проверка','пример','наименование','сведения','данных','количество','складские','проект','использовать','данного','страницы','формат','результат','согласно','документ','документа','исходник','содержит','выводы','список','второй','section','column','number','table','source','document','content');
INSERT OR REPLACE INTO corpus(id,digest) SELECT id,sha256 FROM pending;
COMMIT;

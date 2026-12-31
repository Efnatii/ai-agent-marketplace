-- Выполняется один раз внутри нового профиля. При совпадении имён останавливается до записи.
.bail on
CREATE TEMP TABLE files(src TEXT,dst TEXT PRIMARY KEY,content BLOB);
INSERT INTO files SELECT name,substr(name,length(configs)+2),readfile(name)
 FROM runtime,fsdir(configs) WHERE (mode&61440)=32768 AND name GLOB configs||'/*.code-workspace' AND instr(substr(name,length(configs)+2),'/')=0;
INSERT INTO files SELECT name,'client/'||substr(name,length(configs)+2),readfile(name)
 FROM runtime,fsdir(configs) WHERE (mode&61440)=32768 AND (name GLOB configs||'/query/*' OR name GLOB configs||'/web/*');
INSERT INTO files SELECT 'config.json','client/index/config.json',json_set(cast(readfile(configs||'/config.json') AS TEXT),'$.projects.memory-atlas.path',base||'/client/catalog','$.semantic_embedding_cache_dir',base||'/models') FROM runtime;
INSERT INTO files SELECT 'inbox.json','client/pc-filebridge/config/roots.local.json',json_set(cast(readfile(configs||'/inbox.json') AS TEXT),'$.roots[0].path',base||'/Очередь') FROM runtime;
INSERT INTO files SELECT '','private/Веб-поиск/'||value||'.txt','' FROM json_each('["Проверить","Запретить","Обновить","Просмотрено"]');
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
INSERT INTO checks SELECT NOT EXISTS(SELECT 1 FROM files WHERE readfile(dst) IS NOT NULL OR content IS NULL);
INSERT INTO checks SELECT writefile(dst,content)=length(cast(content AS BLOB)) FROM files;

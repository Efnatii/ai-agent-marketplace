-- Из обеих баз разрешено только чтение. Для найденного источника проверяется текущий текст.
.bail on
.timeout 15000
-- Долгоживущий FastEmbed даёт тот же набор входных колонок. CLI остаётся резервным путём.
ATTACH CASE WHEN EXISTS(SELECT 1 FROM fsdir('intent') WHERE name='intent/vectors.db')
            THEN 'file:intent/vectors.db?mode=ro' ELSE 'file:intent/memory.db?mode=ro' END AS q;
ATTACH (SELECT catalog FROM runtime) AS lib;
BEGIN;
CREATE TEMP TABLE qv AS SELECT u.leader,v.id vector,v.embedding_model model
 FROM unique_questions u JOIN q.entity e ON e.file_path=cast(u.leader AS TEXT)||'.md'
 JOIN q.search_vector_chunks v ON v.entity_id=e.id AND v.source_type='entity' AND v.embedding_status='ready'
 WHERE u.id=u.leader;
INSERT INTO checks SELECT count(distinct leader)=(SELECT count(distinct leader) FROM unique_questions) FROM qv;
CREATE TEMP TABLE passages AS
 WITH raw AS (
 SELECT v.id vector,c.rowid card,v.embedding_model model,replace(c.body,char(13,10),char(10)) body,
        v.chunk_text fragment,e.title||char(10,10) title,e.permalink||char(10,10) link
 FROM lib.entity e JOIN lib.search_vector_chunks v ON e.id=v.entity_id
 JOIN cards c ON c.name=e.file_path
 WHERE v.source_type='entity' AND v.embedding_status='ready'),
 stripped AS (
 SELECT *,CASE WHEN instr(fragment,title||link)=1 THEN substr(fragment,length(title||link)+1)
               WHEN instr(fragment,title)=1 THEN substr(fragment,length(title)+1)
               ELSE fragment END excerpt FROM raw)
 SELECT vector,card,model,
  CASE WHEN length(trim(excerpt))>0 AND instr(body,trim(excerpt))>0 THEN trim(excerpt)
       WHEN length(trim(fragment))>0 AND instr(body,trim(fragment))>0 THEN trim(fragment) END citation
 FROM stripped;
CREATE INDEX passages_lookup ON passages(vector);
INSERT INTO checks SELECT EXISTS(SELECT 1 FROM passages p JOIN qv ON qv.model=p.model WHERE p.citation IS NOT NULL);
CREATE TEMP TABLE sims AS
 SELECT u.leader,p.card,round(1.0-vec_distance_cosine(a.embedding,b.embedding),5) similarity,p.citation
 FROM qv u CROSS JOIN q.search_vector_embeddings a CROSS JOIN lib.search_vector_embeddings b
 JOIN passages p ON p.vector=b.rowid AND p.model=u.model
  WHERE a.rowid=u.vector AND b.embedding MATCH a.embedding AND b.k=60
  AND b.rowid IN (SELECT vector FROM passages WHERE citation IS NOT NULL)
 AND b.project_id=(SELECT id FROM lib.project WHERE name='memory-atlas') AND p.citation IS NOT NULL;
DELETE FROM semantic;
WITH scored AS (
 SELECT *,row_number() OVER (PARTITION BY leader,card ORDER BY similarity DESC,length(citation) DESC) choice FROM sims
 WHERE similarity>=0.42)
INSERT INTO semantic SELECT u.id,s.card,s.similarity,substr(s.citation,1,620)
 FROM scored s JOIN unique_questions u ON s.leader=u.leader WHERE choice=1;
UPDATE methods SET mode='по тексту и смыслу';
COMMIT;

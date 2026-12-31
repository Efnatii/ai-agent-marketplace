-- Ищем соседей только для новых документов. Сходство не означает применимость документа.
.bail on
.timeout 15000
ATTACH 'graph/memory.db' AS emb;
BEGIN IMMEDIATE;
CREATE TEMP TABLE indexed AS
 SELECT c.id receipt,v.id vector,v.project_id project,c.ready FROM corpus c
 JOIN emb.entity e ON e.file_path=cast(c.id AS TEXT)||'.md'
 JOIN emb.search_vector_chunks v ON v.entity_id=e.id AND v.source_type='entity'
 WHERE v.embedding_status='ready' AND NOT EXISTS(
  SELECT 1 FROM emb.search_vector_chunks missing WHERE missing.entity_id=e.id AND missing.embedding_status IS NOT 'ready');
CREATE INDEX vector_lookup ON indexed(vector);
CREATE TEMP TABLE suggestions AS
 SELECT q.receipt src,m.receipt dst,max(round(1.0-vec_distance_cosine(a.embedding,b.embedding),5)) score
 FROM indexed q CROSS JOIN emb.search_vector_embeddings a CROSS JOIN emb.search_vector_embeddings b
 JOIN indexed m ON m.vector=b.rowid
 WHERE q.ready=0 AND a.rowid=q.vector AND b.embedding MATCH a.embedding AND b.k=32 AND b.project_id=q.project
 AND q.receipt<>m.receipt GROUP BY q.receipt,m.receipt;
WITH scored AS (
 SELECT s.*,row_number() OVER (PARTITION BY src ORDER BY score DESC,dst) n
 FROM suggestions s JOIN receipts x ON x.id=s.src JOIN receipts y ON y.id=s.dst
 WHERE x.sha256<>y.sha256 AND (x.family<>y.family OR x.item<>y.item))
INSERT OR REPLACE INTO neighbors SELECT src,dst,score FROM scored CROSS JOIN options
 WHERE n<=CAST(policy->>'$.semantic.maxNeighbors' AS INTEGER)
 AND score>=CAST(policy->>'$.semantic.minSimilarity' AS REAL);
UPDATE corpus SET ready=1 WHERE id IN (SELECT receipt FROM indexed);
SELECT 'Vector links '||count(*) FROM neighbors;
COMMIT;

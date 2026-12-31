-- Предыдущая версия могла записать ready=1 даже при ошибке загрузки локальной модели.
-- Также возвращаем в очередь пропущенные документы после восстановления индекса.
.bail on
.timeout 15000
ATTACH 'file:graph/memory.db?mode=ro' AS emb;
BEGIN IMMEDIATE;
WITH incomplete AS (
 SELECT c.id FROM corpus c
 LEFT JOIN emb.entity e ON e.file_path=cast(c.id AS TEXT)||'.md'
 LEFT JOIN emb.search_vector_chunks v ON v.entity_id=e.id
 WHERE c.ready=1 AND (SELECT policy->>'$.semantic.enabled' FROM options)=1
 GROUP BY c.id
 HAVING count(*) FILTER(WHERE v.source_type='entity')=0
     OR count(*) FILTER(WHERE v.embedding_status IS NOT 'ready')>0)
UPDATE corpus SET ready=0 WHERE id IN (SELECT id FROM incomplete);
COMMIT;

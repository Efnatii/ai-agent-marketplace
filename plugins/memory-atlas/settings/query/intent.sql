-- Временная личная база эмбеддингов. Один представитель каждого различающегося текста.
.bail on
INSERT INTO checks SELECT NOT EXISTS (SELECT 1 FROM blocks WHERE level>0);
INSERT INTO checks SELECT writefile('intent/config.json',json_object(
 'projects',json_object('atlas-questions',json_object('path',work||'/questions','mode','local')),
 'default_project','atlas-questions','auto_update',json('false'),'ensure_frontmatter_on_sync',json('false'),
 'index_changes',json('false'),'logfire_enabled',json('false'),'semantic_embedding_provider','fastembed',
 'semantic_embedding_model','sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
 'semantic_embedding_cache_dir',models,'semantic_embedding_dimensions',384,'semantic_embedding_threads',4,'semantic_min_similarity',0.18))>0 FROM runtime;
INSERT INTO checks SELECT writefile('questions/'||q.id||'.md',
 '## Вопрос'||char(10)||char(10)||q.subject||char(10)||char(10)||
 replace(replace(q.body,'[[','［［'),']]','］］'))>0
 FROM questions q JOIN unique_questions u ON u.id=q.id AND q.id=u.leader;

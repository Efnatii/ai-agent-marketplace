-- Все исходные совпадения доступны отдельно от выводов модели.
.bail on
INSERT INTO checks SELECT NOT EXISTS (SELECT 1 FROM plan p WHERE NOT EXISTS (SELECT 1 FROM blocks b WHERE b.level=p.level AND b.ordinal=p.job));
.output Подробности.md
SELECT '# Ответы по группам вопросов'||char(10);
SELECT '## Уровень '||level||' · группа '||ordinal||char(10)||char(10)||body||char(10) FROM blocks WHERE level>0 ORDER BY level,ordinal;
.output stdout
.once Ответ.md
SELECT '# Ответ Атласа'||char(10)||char(10)||
 CASE WHEN matched=0 THEN 'Текстовых оснований для ответа не найдено. Проверьте обозначения и раздел возможных совпадений по смыслу, если он есть.'
 ELSE '## Краткая сводка'||char(10)||char(10)||'Черновик локальной модели. Сверьте выводы по выдержкам. [Основания каждого вопроса](Опоры.md) · [Ответы по группам вопросов](Подробности.md) · [Вопросы и фрагменты](Вопросы.md) · [Все совпадения](trace.jsonl)'||char(10)||char(10)||
 CASE WHEN EXISTS(SELECT 1 FROM warnings) THEN '**Есть незавершённая генерация. Проверьте группы '||(SELECT group_concat(level||'/'||ordinal,', ') FROM warnings)||' по файлу Вопросы.md.**'||char(10)||char(10) ELSE '' END||
 (SELECT replace(replace(body,'<','‹'),'>','›') FROM blocks ORDER BY level DESC,ordinal LIMIT 1) END||char(10)||char(10)||
 cast(readfile('sources.md') AS TEXT)||char(10)||
 CASE WHEN (SELECT count(distinct leader) FROM unique_questions)<=16 AND length(readfile('Опоры.md'))<=64000
 THEN cast(readfile('Опоры.md') AS TEXT)||char(10)
 ELSE '[Все основания по порядку](Опоры.md)'||char(10)||char(10) END||cast(readfile('matches.md') AS TEXT) FROM coverage;
SELECT 'OK '||length(readfile('Ответ.md'))||' bytes' FROM coverage;

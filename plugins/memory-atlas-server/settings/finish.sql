-- Повторное чтение неполной генерации не делает её фактом.
.bail on
.timeout 15000
BEGIN IMMEDIATE;
CREATE TEMP TABLE checks(ok INT NOT NULL CHECK(ok=1));
CREATE TEMP TABLE proposed AS SELECT seq, trim(replace(CAST(readfile('result-'||seq||'.txt') AS TEXT),'[end of text]',''),char(13)||char(10)||' ') answer
 FROM fragments WHERE receipt=(SELECT n FROM job) AND selected;
UPDATE fragments SET proposal=(SELECT CASE WHEN json_valid(answer) THEN
  CASE WHEN json_type(answer,'$.facts')='text' AND length(trim(answer->>'$.facts')) BETWEEN 1 AND 152
        AND json_type(answer,'$.structure')='text' AND length(answer->>'$.structure')<=98
        AND json_type(answer,'$.review')='text' AND length(answer->>'$.review')<=84 THEN answer END END
  FROM proposed p WHERE p.seq=fragments.seq)
 WHERE receipt=(SELECT n FROM job) AND selected;
UPDATE receipts SET
 processed=strftime('%Y-%m-%dT%H:%M:%fZ','now'),
 segments=(SELECT count(*) FROM fragments WHERE receipt=receipts.id),
 reviewed=(SELECT count(*) FROM fragments WHERE receipt=receipts.id AND proposal IS NOT NULL),
 summary=(SELECT group_concat('### Строки '||first_line||'–'||last_line||char(10)||char(10)||
 'Содержание. '||coalesce(proposal->>'$.facts','')||char(10)||char(10)||
 'Устройство. '||coalesce(proposal->>'$.structure','')||char(10)||char(10)||
 'Что требует проверки. '||coalesce(proposal->>'$.review',''),char(10)||char(10) ORDER BY seq)
 FROM fragments WHERE receipt=receipts.id AND proposal IS NOT NULL),
 detected=CASE WHEN route='other' THEN json_set(detected,'$.prediction',trim(substr(CAST(readfile('guess.txt') AS TEXT),1,256),char(10)||char(13)||' ')) ELSE detected END
 WHERE id=(SELECT n FROM job);
UPDATE receipts SET detected=json_set(coalesce(detected,'{}'),'$.blockhash',lower(trim(CAST(readfile('blockhash.txt') AS TEXT),char(10)||char(13)||' ')))
 WHERE id=(SELECT n FROM job) AND route='image'
 AND trim(CAST(readfile('blockhash.txt') AS TEXT),char(10)||char(13)||' ') REGEXP '^[A-Fa-f0-9]{16}$';
UPDATE receipts SET summary=trim(replace(replace(substr(CAST(readfile('vision.txt') AS TEXT),1,2600),'<think>',''),'</think>',''),char(13)||char(10)||' ')||char(10)||char(10)||coalesce(summary,'')
 WHERE id=(SELECT n FROM job) AND route='image' AND length(readfile('vision.txt'))>0;
UPDATE receipts SET status=CASE
 WHEN route='damaged' THEN 'damaged'
 WHEN route NOT IN ('text','image','pdf','office') OR segments=0 THEN 'review'
 WHEN route='image' AND ext IN ('jpg','jpeg','png','bmp') AND (SELECT policy->>'$.ai.enabled'=1 AND policy->>'$.ai.vision'=1 FROM options) AND length(readfile('vision.txt'))=0 THEN 'ai-error'
 WHEN reviewed<(SELECT count(*) FROM fragments WHERE receipt=receipts.id AND selected) THEN 'ai-error'
 ELSE 'indexed' END,
 state=CASE WHEN kind IN ('метка','связь') THEN 'заявка'
 WHEN kind='ветка' AND (SELECT editable FROM entries WHERE id=receipts.id)=1 THEN 'изменяемая ветка'
 WHEN kind='ветка' THEN 'предложение'
 WHEN kind='правило' THEN 'требует проверки полномочий'
 ELSE 'источник' END WHERE id=(SELECT n FROM job);

-- Неизменные входные версии отделены от извлечённых текстов и от выводов модели.
INSERT INTO checks SELECT writefile(library||'Вложения/Текст '||token||'.md',
 '---'||char(10)||'permalink: memory-atlas/evidence-'||token||char(10)||'type: evidence'||char(10)||
 'status: extracted'||char(10)||'scope: "'||family||'"'||char(10)||'object_id: "'||item||'"'||char(10)||'---'||char(10)||char(10)||
 '# '||topic||' · '||tag||char(10)||char(10)||'Автоматическое извлечение из [[Реестр/Версия '||token||']]. Исходник имеет приоритет.'||char(10)||char(10)||
 '    '||replace(replace(replace(CAST(readfile('article.md') AS TEXT),'[[','［［'),']]', '］］'),char(10),char(10)||'    '))>0
 FROM entries WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error');
INSERT INTO checks SELECT writefile(library||'Черновики/Разбор '||token||'.md',
 '---'||char(10)||'permalink: memory-atlas/draft-'||token||char(10)||'type: draft'||char(10)||
 'status: draft'||char(10)||'scope: "'||family||'"'||char(10)||'object_id: "'||item||'"'||char(10)||'---'||char(10)||char(10)||
 '# '||topic||' · '||tag||char(10)||char(10)||'Черновик локальной модели по [[Реестр/Версия '||token||']]. Проанализировано разделов '||reviewed||' из '||segments||'. Нужна проверка по оригиналу.'||char(10)||char(10)||
 replace(replace(replace(replace(summary,'[[','［［'),']]','］］'),'<','‹'),'>','›'))>0
 FROM entries WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error','review') AND length(summary)>0;
INSERT INTO checks SELECT writefile(library||'Разметка/Роли '||token||'.md',
 '---'||char(10)||'permalink: memory-atlas/guide-'||token||char(10)||'type: guide'||char(10)||
 'status: extracted'||char(10)||'scope: "'||family||'"'||char(10)||'object_id: "'||item||'"'||char(10)||'---'||char(10)||char(10)||
 '# '||topic||' · '||tag||char(10)||char(10)||'## Материал'||char(10)||char(10)||
 'Оригинал [[Реестр/Версия '||token||']] · SHA-256 '||sha256||'. Меняйте только копию.'||char(10)||char(10)||
 '## Структура'||char(10)||char(10)||
 CASE WHEN length(readfile('structure.md'))>0 THEN CAST(readfile('structure.md') AS TEXT) ELSE 'Внутренние части автоматически не определены. Нужна разметка в исходном редакторе.' END||char(10)||char(10)||
 CASE WHEN length(readfile('objects.md'))>3 AND route='office' THEN trim(cast(readfile('objects.md') AS TEXT),char(65279))||char(10) ELSE '' END||
 CASE WHEN length(readfile('handling.md'))>0 THEN CAST(readfile('handling.md') AS TEXT)||char(10) ELSE '' END||
 '## Проверка результата'||char(10)||char(10)||
 CASE ext
 WHEN 'docx' THEN 'Сопоставьте текст в word/document.xml со стилями, таблицами, нумерацией, связями и колонтитулами. Проверьте разделы, переносы, поля и итоговую пагинацию в Word.'
 WHEN 'xlsx' THEN 'Сопоставьте имена листов с workbook.xml и связями. Проверьте форматы, общие строки, формулы, скрытие, диапазоны печати и контрольные суммы в Excel.'
 WHEN 'pptx' THEN 'Сверьте порядок слайдов с presentation.xml, отношения с макетами, образцы, тему, группировку объектов и итоговый показ.'
 WHEN 'pdf' THEN 'Сверьте номера, габариты, слой текста и растровое представление каждой используемой страницы. Сохраните исходные координаты и отметьте расхождения.'
 WHEN 'svg' THEN 'Проверьте viewBox, границы рисунка, названия групп, привязку заливок и обводку. При переносе сверьте фон, отступы, ссылки и масштаб на светлой и тёмной подложках.'
 ELSE 'Укажите смысловые части, зависимости, неизменные и заменяемые поля. Проверьте открытие изменённой копии в родном редакторе.' END||
 char(10)||char(10)||'Уточните для каждой части адрес, функцию, допустимую замену, зависимые элементы, контроль и основание разрешения.'||
 CASE WHEN length(summary)>0 THEN char(10)||char(10)||'Дополнительные подсказки [[Черновики/Разбор '||token||']].' ELSE '' END)>0
 FROM entries WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error');
WITH generated(path) AS (
 SELECT 'Вложения/Текст '||token||'.md' FROM entries WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error')
 UNION ALL SELECT 'Разметка/Роли '||token||'.md' FROM entries WHERE id=(SELECT n FROM job) AND status IN ('indexed','ai-error')
 UNION ALL SELECT 'Черновики/Разбор '||token||'.md' FROM entries WHERE id=(SELECT n FROM job) AND length(summary)>0
 AND status IN ('indexed','ai-error','review'))
INSERT OR REPLACE INTO projections
 SELECT path,hex(sha3(readfile(root||'/Библиотека/'||path),256)) FROM generated CROSS JOIN options;
COMMIT;

# Доказательства: смысл, источники и фактологичность

## Содержание

- [G01 — Harmful Factuality: LLMs Correcting What They Shouldn’t](#g01)
- [G02 — RARR: Researching and Revising What Language Models Say, Using Language Models](#g02)
- [G03 — CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing](#g03)
- [G04 — PAL: Program-aided Language Models](#g04)
- [G05 — Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection](#g05)
- [G06 — Corrective Retrieval Augmented Generation](#g06)
- [G07 — Chain-of-Verification Reduces Hallucination in Large Language Models](#g07)
- [G08 — R-Tuning: Instructing Large Language Models to Say “I Don’t Know”](#g08)
- [G09 — I-CALM: Incentivizing Confidence-Aware Abstention for LLM Selective Answering](#g09)
- [G10 — Improving Factuality with Explicit Working Memory (Ewe)](#g10)
- [G11 — Language Modeling with Editable External Knowledge (ERASE)](#g11)
- [G12 — Ground Every Sentence: Improving Retrieval-Augmented LLMs with Interleaved Reference-Claim Generation](#g12)
- [G13 — Large Language Models Cannot Self-Correct Reasoning Yet](#g13)
- [G14 — Training Language Models to Self-Correct via Reinforcement Learning](#g14)
- [G15 — Epistemic Erosion: An Error Class Beyond Hallucination in LLM Text Generation](#g15)

Карточки описывают конкретные результаты, а не процент эффективности всего навыка. «Методы/результаты» означает прочтение соответствующих разделов и ограничений, не каждого приложения и не воспроизведение эксперимента.

<a id="g01"></a>

## G01 — Harmful Factuality: LLMs Correcting What They Shouldn’t

Источник: [2026](https://aclanthology.org/2026.findings-eacl.46/). Глубина: `selected_fulltext_methods_results_limitations`; §4, §6, Fig.8, ограничения и приложения по сущностям.

**Дизайн.** 1 000 текстов WikiEntities с управляемой подменой сущностей; суммаризация, перефразирование и QA на нескольких GPT/Llama.
**Результат.** Для суммаризации явное ограничение знаниями источника примерно вдвое уменьшило нежелательное исправление подменённых сущностей у GPT-4.1/4o в GEP.
**Ограничение.** Искусственные ошибки, англоязычная энциклопедия; сохранение сущности не гарантирует полноту. Эффект инструкции нельзя распространить на все задачи.
**Перенос.** Условная инструкция верности источнику; не применять как запрет исправлять факты при разрешённой фактологической редактуре.

<a id="g02"></a>

## G02 — RARR: Researching and Revising What Language Models Say, Using Language Models

Источник: [2023](https://aclanthology.org/2023.acl-long.910/). Глубина: `selected_fulltext_methods_results_limitations`; Метод, §5, таблицы 1/6, ограничения.

**Дизайн.** Поиск и локальная редактура; по 150 development/test текстов на сочетание модели и набора NQ/SQA/QReCC; человеческая атрибуция и сохранение намерения.
**Результат.** PaLM/NQ: AIS 35,4→43,4 при сохранении намерения 90,0; SummEval autoAIS 18,3→16,9.
**Ограничение.** Атрибуция источнику не равна истине; исторические модели. Сложные ложные предпосылки не всегда исправимы минимальной правкой.
**Перенос.** Проверять исправление и сохранность содержания раздельно; преимущество не универсально.

<a id="g03"></a>

## G03 — CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing

Источник: [2024](https://proceedings.iclr.cc/paper_files/paper/2024/file/fef126561bbf9d4467dbb8d27334b8fe-Paper-Conference.pdf). Глубина: `selected_fulltext_methods_results_limitations`; Алгоритм, §4, таблицы 1/2, QA sample/stop.

**Дизайн.** По 500 вопросов трёх QA-наборов; сравнение CoT, внешней проверки и того же цикла без инструментов.
**Результат.** gpt-3.5-turbo AmbigNQ F1: 64,3→74,9; без инструментов 67,3. В опытах максимум три итерации.
**Ограничение.** Не измеряет литературное качество. Поиск меняется; некоторые математические сравнения отрицательны.
**Перенос.** Использовать проверяемую внешнюю обратную связь для конкретного сомнения; повторное мнение модели не считать независимым свидетельством.

<a id="g04"></a>

## G04 — PAL: Program-aided Language Models

Источник: [2023](https://proceedings.mlr.press/v202/gao23f.html). Глубина: `selected_fulltext_methods_results_limitations`; Метод, таблица 1 и описание экспериментальных задач.

**Дизайн.** Генерация программы с исполнением, 13 математических и символических задач; сопоставление с CoT.
**Результат.** При одинаковом Codex: GSM8K 65,6→72,0; GSM-HARD 23,1→61,2 по таблице 1.
**Ограничение.** Исполнение не подтверждает правильность исходных данных, единиц, модели задачи или формулы.
**Перенос.** Для расчётного текста исполнять вычисления и отдельно проверять постановку; не переносить проценты на отчёты вообще.

<a id="g05"></a>

## G05 — Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection

Источник: [2023](https://arxiv.org/html/2310.11511v1). Глубина: `selected_fulltext_methods_results_limitations`; Описание обучения, reflection tokens, таблица 2.

**Дизайн.** Обучение reflection tokens и управляемое извлечение; сравнительные опыты на знаниях и длинных ответах.
**Результат.** Self-RAG-7B превосходил дообученную базу по ряду метрик; простое добавление retrieval к ChatGPT на PubHealth снизило результат 70,1→54,7.
**Ограничение.** Числа из версии v1; метод требует обучения и специального декодирования. Retrieval иногда ухудшает ответ.
**Перенос.** Оценивать релевантность и поддержку источником; не объявлять обычный промпт реализацией Self-RAG.

<a id="g06"></a>

## G06 — Corrective Retrieval Augmented Generation

Источник: [2024](https://arxiv.org/html/2401.15884v3). Глубина: `selected_fulltext_methods_results_limitations`; Метод, таблица 1, абляции v3.

**Дизайн.** Специальный оценщик извлечения, corrective actions и очистка знаний; четыре набора, абляции.
**Результат.** Внутри SelfRAG-Llama2-7B: PopQA 54,9→61,8, Bio 81,2→86,2; ARC 67,3→67,2.
**Ограничение.** Версия v3; новая выдача и очистка не гарантируют выигрыш. Архитектурный результат, не эффект списка инструкций.
**Перенос.** При непригодной выдаче менять поисковый запрос и проверять найденный контекст.

<a id="g07"></a>

## G07 — Chain-of-Verification Reduces Hallucination in Large Language Models

Источник: [2024](https://aclanthology.org/2024.findings-acl.212/). Глубина: `selected_fulltext_methods_results_limitations`; Метод факторизации и основные таблицы.

**Дизайн.** Раздельные проверочные вопросы на Llama65B; Wikidata, MultiSpanQA, биографии.
**Результат.** Для биографий FActScore 55,9→71,4, но число фактов 16,6→12,3.
**Ограничение.** Рост точности сопровождается потерей покрытия. В G10 на другой модели CoVe существенно ухудшал LongFact.
**Перенос.** Проверять спорное утверждение без наведения исходной ошибкой; затем контролировать и верность, и полноту.

<a id="g08"></a>

## G08 — R-Tuning: Instructing Large Language Models to Say “I Don’t Know”

Источник: [2024](https://aclanthology.org/2024.naacl-long.394/). Глубина: `selected_fulltext_methods_results_limitations`; Метод refusal tuning, таблицы MMLU/ParaRel.

**Дизайн.** Дообучение с отказами; сравнения MMLU и ParaRel внутри и вне распределения.
**Результат.** У Llama13B MMLU-OOD AP 67,38→77,41; у Llama7B ParaRel-OOD AP 78,08→74,61.
**Ограничение.** AP ранжирует ответы по уверенности; это не доля правильных ответов. Модель и домен меняют эффект.
**Перенос.** При оценке воздержания показывать покрытие; не превращать сомнение в автоматический отказ от всей задачи.

<a id="g09"></a>

## G09 — I-CALM: Incentivizing Confidence-Aware Abstention for LLM Selective Answering

Источник: [2026](https://arxiv.org/html/2604.03904v2). Глубина: `selected_fulltext_methods_results_limitations`; v2: модели, matched coverage, результаты calibration/abstention.

**Дизайн.** Препринт v2; selective answering на PopQA/SimpleQA-Verified; сравнения при одинаковом покрытии.
**Результат.** Авторы сообщают улучшение abstention informedness; на части метрик GPT-5 mini confidence-threshold baseline сильнее.
**Ограничение.** Не установлена независимая репликация; вербализованная уверенность не является объективной вероятностью истины.
**Перенос.** Не печатать произвольные проценты уверенности; различать проверенное, предполагаемое и неизвестное.

<a id="g10"></a>

## G10 — Improving Factuality with Explicit Working Memory (Ewe)

Источник: [2025](https://aclanthology.org/2025.acl-long.548/). Глубина: `selected_fulltext_methods_results_limitations`; Архитектура §3, §4, таблица 1, метрики.

**Дизайн.** Изменённая KV-cache архитектура с поиском/проверкой; Llama3.1-8B/70B, четыре long-form набора; автоматические судьи.
**Результат.** 70B LongFact VeriScore F1: RAG72,7→Ewe75,9. Для 8B CoVe снизил 63,1→44,1.
**Ограничение.** Память реализована внутри self-attention, не текстовым файлом. Оценка полезности модельная; возможны зависимость от длины и поиска.
**Перенос.** Использовать как свидетельство условности верификации; не приписывать эффект ведению заметок.

<a id="g11"></a>

## G11 — Language Modeling with Editable External Knowledge (ERASE)

Источник: [2025](https://aclanthology.org/2025.findings-naacl.168/). Глубина: `selected_fulltext_methods_results_limitations`; Метод, таблица 2, разговорные сравнения.

**Дизайн.** Обновление устаревающих фактов в потоках новостей и разговоров; сравнение с добавлением памяти.
**Результат.** Для news Llama2+SelfRAG финальная точность 36,8→47,9; разговорные случаи дают смешанные результаты.
**Ограничение.** Узкий опыт обновления знаний; полная история сильнее на части разговорных задач.
**Перенос.** Хранить актуальную версию ограничения и отмечать заменённую; это не разрешение удалять исходные пользовательские файлы.

<a id="g12"></a>

## G12 — Ground Every Sentence: Improving Retrieval-Augmented LLMs with Interleaved Reference-Claim Generation

Источник: [2025](https://aclanthology.org/2025.findings-naacl.55/). Глубина: `selected_fulltext_methods_results_limitations`; Метод, таблица 2 и определение CAS.

**Дизайн.** Чередование опорных фрагментов и утверждений; ASQA, ELI5, ExpertQA; NLI-проверка цитат.
**Результат.** Полный w/IG-метод Llama3-8B получает CAS около 90; 3-shot prompting около 78.
**Ограничение.** Поддержка цитатой не доказывает истину источника. Полный алгоритм отличается от простого prompting; покрытие может снижаться.
**Перенос.** Проверять связь конкретного утверждения с конкретным фрагментом; не добавлять декоративные ссылки.

<a id="g13"></a>

## G13 — Large Language Models Cannot Self-Correct Reasoning Yet

Источник: [2024](https://arxiv.org/html/2310.01798). Глубина: `selected_fulltext_methods_results_limitations`; Постановка и результаты intrinsic self-correction.

**Дизайн.** Intrinsic self-correction без внешней обратной связи; в числе опытов 200 вопросов GSM8K для GPT-4.
**Результат.** На указанной выборке точность 95,5→91,5→89,0 после двух исправлений.
**Ограничение.** Это не запрет любой самокоррекции: обучаемые способы, например SCoRe, имеют другую постановку.
**Перенос.** Не продолжать правки без выявленной ошибки и способа подтвердить улучшение.

<a id="g14"></a>

## G14 — Training Language Models to Self-Correct via Reinforcement Learning

Источник: [2024](https://arxiv.org/abs/2409.12917). Глубина: `abstract`; Аннотация.

**Дизайн.** Первичная аннотация о многошаговом RL-обучении самокоррекции.
**Результат.** Сообщается улучшение самокоррекции после специального обучения.
**Ограничение.** Таблицы и полный протокол здесь не разобраны; не входит в число глубоких разборов.
**Перенос.** Ограничивает обобщение G13; не обосновывает дополнительный цикл самокритики неизменённой модели.

<a id="g15"></a>

## G15 — Epistemic Erosion: An Error Class Beyond Hallucination in LLM Text Generation

Источник: [2026](https://aclanthology.org/2026.aacl-long.223/). Глубина: `selected_fulltext_methods_results_limitations`; §3–5, §6.4, ограничения, таблицы A5–A7.

**Дизайн.** Суммаризация и переписывание трёх профессиональных доменов; 560 клинических эпизодов в depth-выборке, по 192 юридических/научных документов; семь стратегий prompting.
**Результат.** Для Llama/Mistral большинство инструкций дали малые изменения; у Gemma few-shot EFS 0,420→0,501. Эффект зависит от архитектуры.
**Ограничение.** EFS основан на правилах и не равен доле сохранённых оговорок. Пропуски трудно отличить от допустимого сжатия; человеческий пилот 20 пар, словари английские.
**Перенос.** Проверять сохранение модальности отдельно; одна команда сохранить оговорки не гарантирует результата.

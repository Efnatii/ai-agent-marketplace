# Состав поставки

Каталог содержит готовые конфигурации, справочные карточки и шаблоны. Исходные репозитории поставщиков подключены отдельными [подмодулями Git](../../.gitmodules). Лицензии, условия и ограничения каждого компонента определяются его собственной редакцией.

| Компонент | Закреплённая ревизия | Роль |
|---|---|---|
| [basic-memory v1.1.0](https://github.com/basicmachines-co/basic-memory/tree/51036fbadc850dc1686dcb9c22df76885d153201) | [`51036fbadc85`](../../upstream/memory-atlas/basic-memory) | MCP, граф, полнотекстовый и векторный индексы |
| [tiddlywiki v5.4.1](https://github.com/TiddlyWiki/TiddlyWiki5/tree/d391595836e2aead565480763f9bf9eb52e29e75) | [`d391595836e2`](../../upstream/memory-atlas/tiddlywiki) | Автономный просмотр с поиском |
| [organize v3.4.0](https://github.com/tfeldmann/organize/tree/2651c4601fd4900e4db4bcbea4da028f97a5d396) | [`2651c4601fd4`](../../upstream/memory-atlas/organize) | Обработка завершённых копий |
| [restic v0.20.0](https://github.com/restic/restic/tree/9c88ff768f10c192dc6a87619a65a16374080e33) | [`9c88ff768f10`](../../upstream/memory-atlas/restic) | Датированные зашифрованные снимки и восстановление |
| [ripgrep 16.0.0](https://github.com/BurntSushi/ripgrep/tree/669cb4c755db20b26c3af3d923c042ae224c7496) | [`669cb4c755db`](../../upstream/memory-atlas/ripgrep) | Подстроки и регулярные выражения |
| [markitdown v0.1.10](https://github.com/microsoft/markitdown/tree/06dd724d5ea980f03a25de87a02f5d25c68addd3) | [`06dd724d5ea9`](../../upstream/memory-atlas/markitdown) | Извлечение текста из поддерживаемых форматов |
| [uv 0.11.3](https://github.com/astral-sh/uv/tree/45da18ac317f9abdf9313066907511b5aebc476b) | [`45da18ac317f`](../../upstream/memory-atlas/uv) | Изолированный запуск публикаций Python через uvx |
| [fastembed v0.10.1](https://github.com/qdrant/fastembed/tree/d2f90e513ecb52ed85fe8ef653ec1753f3445788) | [`d2f90e513ecb`](../../upstream/memory-atlas/fastembed) | Локальные векторы для текстовых фрагментов |
| [watchexec v2.10.0](https://github.com/watchexec/watchexec/tree/6290473573505e06159aa3016bb9673deb51b345) | [`629047357350`](../../upstream/memory-atlas/watchexec) | События файлов в открытой очереди |
| [sqlite-vec v0.1.9](https://github.com/asg017/sqlite-vec/tree/e9f598abfa0c06b328d8fe5da9c3760cce74be10) | [`e9f598abfa0c`](../../upstream/memory-atlas/sqlite-vec) | Векторный поиск в SQLite |
| [onnxruntime v1.32.0](https://github.com/microsoft/onnxruntime/tree/fab30a46491a40f5e4c968b80e8a59acbbb91b53) | [`fab30a46491a`](../../upstream/memory-atlas/onnxruntime) | Выполнение локальной модели |
| [tesseract 5.5.6](https://github.com/tesseract-ocr/tesseract/tree/fd17c671c51d6f752f5497345b8cd789297042a6) | [`fd17c671c51d`](../../upstream/memory-atlas/tesseract) | Распознавание изображений |
| [tessdata-fast rus и eng](https://github.com/tesseract-ocr/tessdata_fast/tree/88169441a5a6de8aa40939d709b3db1ab4270774) | [`88169441a5a6`](../../upstream/memory-atlas/tessdata-fast) | Данные русского и английского языков |
| [ocrmypdf 17.16.1](https://github.com/ocrmypdf/OCRmyPDF/tree/7d9cd94ffdf02f31551555a0e2387f8fdcd534eb) | [`7d9cd94ffdf0`](../../upstream/memory-atlas/ocrmypdf) | Текст с растровых страниц PDF |
| [pypdfium2 5.16.1](https://github.com/pypdfium2-team/pypdfium2/tree/5aba4da57e2688567af69aaa626841b1ef8246af) | [`5aba4da57e26`](../../upstream/memory-atlas/pypdfium2) | Растеризация страниц для OCR |
| [7zip 26.07](https://github.com/ip7z/7zip/tree/c1cca6e5e2f62b5db537c5ab7c2d918e6718cc9b) | [`c1cca6e5e2f6`](../../upstream/memory-atlas/7zip) | Распаковка поставки Windows без запуска установщика |
| [Magika python-v1.0.3](https://github.com/google/magika/tree/9f225aa480e675af44343b9160f077073ed1b752) | [`9f225aa480e6`](../../upstream/memory-atlas/magika) | Локальный прогноз типа по содержимому |
| [Siegfried v1.11.9](https://github.com/richardlehane/siegfried/tree/7fb430be27d2284b2cf9390831707ae53d87a4c2) | [`7fb430be27d2`](../../upstream/memory-atlas/siegfried) | Сопоставление с сигнатурами PRONOM и проверка SHA-256 |
| [SQLite version-3.55.0](https://github.com/sqlite/sqlite/tree/65ceee7c97b1ec3db2c2e76a78f3c254abc1d473) | [`65ceee7c97b1`](../../upstream/memory-atlas/sqlite) | Набор проверенных адресов и локальный отбор выдачи |
| [PC FileBridge 0.2.5 · ревизия после тега](https://github.com/gexiro-global/pc-filebridge/tree/94ef84f15cafe475f5d742c3b6ec73b088421d69) | [`94ef84f15caf`](../../upstream/memory-atlas/pc-filebridge) | Создание копий в одной папке |
| [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/tree/7b923e60af99239b876f33c192b736623ab573cf) | [`7b923e60af99`](../../upstream/memory-atlas/llama.cpp) | Чтение изображений и обобщение текста на CPU |
| [Task 3.55.0](https://github.com/go-task/task/tree/19bf8757e1f557c36fe074eb947b44d443af3016) | [`19bf8757e1f5`](../../upstream/memory-atlas/task) | Очередность готовых программ, проверки и повтор |
| [age 1.4.0](https://github.com/FiloSottile/age/tree/27282b6f4feedd127d810e21e119d1ca61fcbadb) | [`27282b6f4fee`](../../upstream/memory-atlas/age) | Шифрование до передачи |
| [md-chunk-lite 1.2.2](https://github.com/tidybytetools/md-chunk-lite/tree/4edd04b84173473d1f7171c331fd3694466d949d) | [`4edd04b84173`](../../upstream/memory-atlas/md-chunk-lite) | Разделение Markdown и обычного текста |
| [Node-RED 5.0.12](https://github.com/node-red/node-red/tree/4e380586844b14fd78e88e50beebae2ab20f4ee4) | [`4e380586844b`](../../upstream/memory-atlas/node-red) | Локальный HTTP-узел и потоки клиента |
| [Cytoscape.js 3.35.1](https://github.com/cytoscape/cytoscape.js/tree/d954c71a97d9104a04145a0060fbe36d85d24a78) | [`d954c71a97d9`](../../upstream/memory-atlas/cytoscape) | Модель графа, панорамирование, масштаб и выбор |
| [Markdown-it 15.3.0](https://github.com/markdown-it/markdown-it/tree/7963b5fbc017ae56a0439675433b39581fd83619) | [`7963b5fbc017`](../../upstream/memory-atlas/markdown-it) | Ссылки, команды запроса и чтение сводки |
| [imghash 2.0.1](https://github.com/pwlmc/imghash/tree/0ca714e88d0cf108464383c328b7d0d56d0d13ce) | [`0ca714e88d0c`](../../upstream/memory-atlas/imghash) | Поиск похожих иллюстраций по блочному отпечатку |
| [MCP TypeScript SDK 1.32.3](https://github.com/modelcontextprotocol/typescript-sdk/tree/430ae35504035ccc309a7d199c74a12c20dd2962) | [`430ae3550403`](../../upstream/memory-atlas/typescript-sdk) | Адаптер локальных поисковых плагинов |
| [FastMCP 4.2.6](https://github.com/PrefectHQ/fastmcp/tree/f7d9a20a9b4ec554cf710f5280ed44d739e089c2) | [`f7d9a20a9b4e`](../../upstream/memory-atlas/fastmcp) | Команды агента из описания OpenAPI |
| [HTTPX2 2.18.4](https://github.com/pydantic/httpx2/tree/f670ab0a5c6bf4a1485294497704d03d8cb6f8d6) | [`f670ab0a5c6b`](../../upstream/memory-atlas/httpx2) | Обращение адаптера к локальному клиенту |
| [htmlparser2 10.1.0](https://github.com/fb55/htmlparser2/tree/57ace50bf6eb3bfab0468deafe10d0a8a2f233aa) | [`57ace50bf6eb`](../../upstream/memory-atlas/htmlparser2) | Извлечение ссылок и подписей из поисковой выдачи |
| [Acorn 8.19.0](https://github.com/acornjs/acorn/tree/0e0ece7cc7202624d4aca531be4b515b0114b5d0) | [`0e0ece7cc720`](../../upstream/memory-atlas/acorn) | Разбор символов JavaScript и подготовленного TypeScript |
| [Git for Windows 2.56.1.windows.2](https://github.com/git-for-windows/git/tree/730154c22e58a84361cf27e1c3a7fdfaee756f69) | [`730154c22e58`](../../upstream/memory-atlas/git) | История исходников, различия и сверка предложений |
| [LibreOffice 26.2.4.2](https://github.com/LibreOffice/core/tree/0229ac93fcf0d7cbc6376066c6f35021cef002dc) | [`0229ac93fcf0`](../../upstream/memory-atlas/libreoffice) | Необязательная подготовка открытых печатных страниц на сервере |

Готовые программы берут из выпусков поставщиков. Закреплены 35 ссылок на исходники. Для PC FileBridge используется точный коммит, сверяйте его вместо одного только номера версии. Отдельные [адреса дистрибутивов и SHA-256](settings/distributions.json) приведены для Windows x64. Для SQLite и модуля vec0 в конце файла указана проверка распакованных программ. Остальные сведения о подготовке приведены в [установке](README.md#setup).

### Локальный клиент и его зависимости

В [пакете клиента](settings/canvas/package.json) и [пакете оператора](../memory-atlas-server/package.json) прямые зависимости зафиксированы по версиям. Полные деревья npm сохранены в отдельных файлах `package-lock.json`. Git-подмодули указывают на исходные ревизии непосредственно выбранных технологий. Транзитивные пакеты устанавливаются по lock-файлам. FastMCP и HTTPX2 работают в том же окружении uv, что Basic Memory. При подготовке нового кэша проверьте фактические версии и доступность `FastMCP.from_openapi`.

Хост привязан к loopback. Установка расширений, административный интерфейс Node-RED и внешняя загрузка модулей во время работы отключены [настройками](settings/canvas/settings.js). Пакет `@node-red/registry` подтягивает собственную копию npm. Проверяйте и её зависимости при аудите. Отключение функций редактора не устраняет записи аудита самого lock-файла. Для рабочей копии без менеджера палитры проверяйте запуск и состав файлов отдельно.

Модель [Qwen3.5-2B в GGUF](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/f6d5376be1edb4d416d56da11e5397a961aca8ae) поставляется отдельно. Используются `Qwen3.5-2B-Q5_K_M.gguf` и для изображений `mmproj-F16.gguf` той же ревизии. Команды llama.cpp работают локально через CLI без HTTP-сервера. [Веса исходной модели](https://huggingface.co/Qwen/Qwen3.5-2B) и условия их использования опубликованы поставщиком.

Для проверки исходников из корня обычной Git-копии выполните команды ниже. Длинные пути существенны для отдельных примеров TiddlyWiki на Windows. Локальный параметр `-c` действует только в рамках вызова. Репозиторий LibreOffice велик. Для запуска на подготовленном устройстве достаточно установленных программ. Для проверки одного проекта укажите его подкаталог, как здесь для Acorn.

~~~powershell
git -c core.longpaths=true submodule update --init --depth 1 -- upstream/memory-atlas/acorn
git -c core.longpaths=true submodule status -- upstream/memory-atlas/acorn
~~~

Проверить версию установленного двоичного файла нужно отдельно. Клиент Codex получает пакет плагина. Каталог с исходниками соседних подмодулей внутри кэша установки не требуется. Для локальной сборки HTML понадобится TiddlyWiki из полной Git-копии и установленный Node.js. Для приёма потребуются uvx, а при наблюдении ещё и Watchexec. Для снимков нужен исполняемый файл restic. Оболочка по умолчанию в проверенном окружении — Windows PowerShell.

## Индекс

- В [конфигурации MCP](.mcp.json) закреплены Basic Memory 1.1.0, FastEmbed 0.10.1, [sqlite-vec 0.1.9](https://github.com/asg017/sqlite-vec) и [ONNX Runtime 1.32.0](https://onnxruntime.ai/). Остальные зависимости разрешает uv. Это не полный зафиксированный набор всех транзитивных зависимостей.
- [Настройки путей](settings/atlas.env) загружаются относительно корня плагина. Каталог индекса и моделей привязан к профилю Windows. [Параметры библиотеки](settings/config.json) задают один локальный проект, четыре потока, размерность 384 и начальный порог 0,18. При замене модели переиндексируйте в отдельной среде и перепроверьте качество.
- В [FastEmbed](https://qdrant.github.io/fastembed/) выбрана многоязычная модель [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2). Проверялась [сборка ONNX Qdrant](https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/tree/faf4aa4225822f3bc6376869cb1164e8e3feedd0). Первая загрузка по имени может разрешиться в другую ревизию. Для воспроизведения сохраните ревизию и хеши реально загруженных файлов. Модель вычисляет сходство локально. Фрагменты, возвращённые агенту, попадают в контекст его модели.
- [Описание поиска](https://docs.basicmemory.com/concepts/semantic-search) и [параметры Basic Memory](https://docs.basicmemory.com/reference/configuration) полезны для подбора порога. Фактические названия инструментов проверяйте после запуска.

## Публикация

[Документация плагинов Codex](https://developers.openai.com/plugins/build/plugins#bundled-mcp-servers-and-lifecycle-hooks) различает частные каталоги с ручной установкой и подачу в официальный каталог. Здесь используется маркетплейс GitHub. Доверие к хуку, состояние профиля и загрузка MCP проверяются независимо.

В публичный пакет входят только общие настройки и пустые формы. Базы, файлы секретов, история пользователя, журналы, результаты поиска и локальные индексы в эту директорию помещать нельзя.

# Efnatii AI Agent Marketplace

Публичный каталог плагинов для Codex.

## Подключение

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin marketplace list
```

Для обновления запустите `codex plugin marketplace upgrade efnatii-ai-agent-marketplace`.

## Instant AI-agentic KOMPAS-3D MCP

[Установка и первая задача](plugins/instant/README.md) · Windows x64, КОМПАС-3D v24, WebView2 и PowerShell 7 x64.

```sh
codex plugin add instant@efnatii-ai-agent-marketplace
```

Попросите `@instant` проверить подключение панели. В КОМПАС выберите документ и выделите объекты. Поручение можно отдать CAD-агенту или выполнить из Codex одной программой на JavaScript или Python. Команды, ход работы и результат видны в адресованном чате Instant.

## MY E3

[MY E3](plugins/my-e3/README.md) собирает расчётные модели распределения и управления по требованиям и формулам. В одном проекте `.my_e3` можно сопоставить варианты щита, найти причину пропуска команды и проверить, хватает ли заданных входных сигналов. Встроенный просмотрщик показывает схемы, события, интервалы и ход поиска.

```sh
codex plugin add my-e3@efnatii-ai-agent-marketplace
```

Для расчётов нужны Windows x64, CPython 3.12 и [установка библиотек](plugins/my-e3/README.md#install). Попросите `@MY E3` собрать [пример щита](plugins/my-e3/PANEL.md#первый-проект) и открыть локальную страницу. Моделирование не даёт допуска к изготовлению.

## Атлас памяти

В [Атласе памяти](plugins/memory-atlas/README.md) клиент показывает [полотно каждого проекта](plugins/memory-atlas/CANVAS.md), сравнивает несколько ответов на один вопрос, открывает сноски сводки, принимает длинные задания и передаёт копии или пометки в одну папку. [Узел хранения](plugins/memory-atlas-server/README.md) самостоятельно разбирает поступления, ведёт историю кода в Git, готовит страницы документов и сохраняет снимки. Перед подключением [подготовьте окружение](plugins/memory-atlas/README.md#setup). Плагины устанавливают в разных профилях.

```sh
codex plugin add memory-atlas@efnatii-ai-agent-marketplace
```

Для оператора хранилища в его отдельном профиле выполните

```sh
codex plugin add memory-atlas-server@efnatii-ai-agent-marketplace
```

## Native и Code Mode

Native запускает JavaScript в Node.js, Python, PowerShell и JavaScript или TypeScript в Bun. Штатный Code Mode объединяет инструменты в один этап. Виджет показывает код, результат, состояния фоновых задач и связанные вызовы. Плагин рассчитан на Windows x64 с установленным Codex Desktop.

```sh
codex plugin add native-code-mode@efnatii-ai-agent-marketplace
```

При первой установке [подготовьте среды и проверьте подключение](plugins/native-code-mode/README.md). Если уже используется версия из ZIP через `native-local`, сохраните одну регистрацию Native. [Документация и проверки выпуска](docs/native-code-mode/README.md).

## Антислоп

«Антислоп» помогает сохранить смысл и авторский голос, найти принятую версию и проверить, сможет ли адресат воспользоваться результатом. В версии `3.1.0-public.1` один навык объединяет 22 профиля для текстов, переводов, данных, документов, интерфейсов, программ, чертежей и электрических схем. Добавлены [сверка данных из файлов и необязательная проверка ответа](plugins/anti-slop/skills/anti-slop/references/verification.md).

```sh
codex plugin add anti-slop@efnatii-ai-agent-marketplace
```

Выберите **@Антислоп** в чате Codex или вызовите `$anti-slop:anti-slop`. Например, попросите «Исправь замечания в последней принятой редакции. Сверь суммы в книге и приложении, затем проверь файлы из архива».

Для шести локальных операций MCP нужен Python 3.10 или новее в PATH под командой `python`. Инструкции, исходные статьи и границы проверок доступны через [руководство](plugins/anti-slop/README.md). Проверку можно воспроизвести на [готовом примере](plugins/anti-slop/skills/anti-slop/references/controls.md).

## Генерация изображений

Плагин запускает JSON-рецепты с аргументами через один MCP-инструмент `imagegen.js`. Рецепт и скрипт Python или Node.js можно задать в вызове либо прочитать из файла. Рецепты объединяют генерацию, правку, обработку видео и аудио и шаги Template Creator.

```sh
codex plugin add imagegen@efnatii-ai-agent-marketplace
```

После установки подключите «Генерация изображений» и попросите в чате «Настрой установленный ImageGen для локальной работы и проверь его на тестовом PNG». Для первого запуска нужны Node.js 24, доступ к пакетам Python и uv либо Python 3.11+ с venv и pip. В корне установленного пакета выполните `node setup.mjs --install`, затем `node setup.mjs --check`. [Как найти папку и подключить провайдера](plugins/imagegen/skills/imagegen/CONNECTION.md#первый-запуск) · [Примеры рецептов](plugins/imagegen/skills/imagegen/references/mcp-pipelines.md)

Начиная с `2.3.15-public.2`, готовые расширение Google AI Mode и сервер входят в поставку. Для Google AI Search используйте `node setup.mjs --install --google`, затем подключите расширение в выбранном браузере. Для сетевых запросов нужен curl, для обработки аудио и видео — FFmpeg с ffprobe. Профили, ключи и доступ к генераторам настраиваются отдельно. [Установка и обновление Google AI Mode](docs/imagegen/google-ai-mode.md)

Рецепт `polar-intro` в ImageGen `2.3.0-public.3` собирает заставку MP4, обложку PNG и звуковую дорожку MP3. [Рецепт, готовые медиа и проверка](docs/imagegen/README.md) · [27 примеров отчётов](docs/imagegen/reports.md)

## Визуальные тесты Win+Tab

Codex запускает проверенные приложения и локальные страницы Edge на отдельном столе Windows, выполняет адресные действия и сравнивает снимки. Чтобы посмотреть результат или поработать с окном вручную, попросите поставить тест на паузу и откройте указанный стол через Win+Tab.

```sh
codex plugin add wintab-visual-tests@efnatii-ai-agent-marketplace
```

Нужна совместимая Windows 11 x64. При первом запуске плагин сам загружает Python и библиотеки в папку пользователя. Попросите Codex показать версию WinTab и список столов. [Установка и проверка счётчика](plugins/wintab-visual-tests/INSTALL.md) · [Ручное управление и ограничения](plugins/wintab-visual-tests/README.md)

## Google Поиск и Яндекс Поиск

Для обоих плагинов нужен Node.js 24 или новее в PATH. Каждый пакет можно установить отдельно. Сервер, парсер, расширение и проверка установки входят в комплект. Платные API и ключи не требуются.

```sh
codex plugin add google-search@efnatii-ai-agent-marketplace
codex plugin add yandex-search@efnatii-ai-agent-marketplace
```

- [Google Поиск](plugins/google-search/skills/google-search/SKILL.md) ищет сайты, новости, картинки, видео, места, товары, статьи Академии и патенты. Поддерживает Lens, Обзор ИИ и диалоги в AI Mode.
- [Яндекс Поиск](plugins/yandex-search/skills/yandex-search/SKILL.md) ищет сайты, картинки, видео, места и совпадения по изображению. Возвращает быстрый ответ ИИ с источниками и продолжает беседы с Алисой.

Для первого запроса без расширения попробуйте «Найди напрямую два патента Google на солнечные элементы». Доступны также подсказки, составление ссылок и чтение сохранённой выдачи. Публичный сайт может потребовать JavaScript, вход или ручную проверку.

В новом чате попросите «Покажи папку и команды установки плагина Google Поиск» или укажите Яндекс Поиск. В папке плагина выполните `node setup.mjs --check`. Для поиска с аккаунтом выполните `node setup.mjs --install`, загрузите напечатанную папку как распакованное расширение и проверьте связь командой `node setup.mjs --connect`. На оба плагина нужен один мост. [Настройка Google](plugins/google-search/README.md) · [Настройка Яндекса](plugins/yandex-search/README.md)

У Google и Яндекса отдельные списки аккаунтов. В запросе укажите «в активной вкладке» или «без открытия вкладки». Для диалога с Алисой оставьте панель браузера Codex открытой. Скрытый режим сохраняет историю на стороне сайта. Явный прямой запрос не использует мост и профиль браузера.

## Добавление плагина

Поместите пакет плагина в `plugins/<имя>/` и добавьте запись в `.agents/plugins/marketplace.json`. Укажите путь от корня репозитория, например `./plugins/<имя>`. [Формат каталога Codex](https://developers.openai.com/plugins/build/plugins#marketplace-metadata)

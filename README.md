# Efnatii AI Agent Marketplace

Публичный каталог плагинов для Codex.

## Подключение

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin marketplace list
```

Для обновления запустите `codex plugin marketplace upgrade efnatii-ai-agent-marketplace`.

## Антислоп

«Антислоп» помогает редактировать тексты и проверять смысл, данные и инженерные артефакты. Сборка `2.0.0-public.1` включает модули для точечной правки, переводов, протоколов, интерфейсов, таблиц и электрических схем. В комплекте есть карточки исследований и локальный поиск по библиографии.

```sh
codex plugin add anti-slop@efnatii-ai-agent-marketplace
```

В чате Codex вызовите `$anti-slop:anti-slop` и укажите текст или файл, нужное действие и детали, которые важно сохранить.

## Генерация изображений

Плагин запускает JSON-рецепты с аргументами через один MCP-инструмент `imagegen.js`. Рецепт и скрипт Python или Node.js можно задать в вызове либо прочитать из файла. Рецепты объединяют генерацию, правку, обработку видео и аудио и шаги Template Creator.

```sh
codex plugin add imagegen@efnatii-ai-agent-marketplace
```

Для запуска нужны Node.js 24 и Python 3.11+ с Pillow. Для запросов к провайдерам нужен curl, для локальной обработки видео и аудио — FFmpeg. В чате подключите «Генерация изображений» и укажите рецепт либо задачу. Профиль генератора и ключи настраиваются локально. [Подключение провайдера](plugins/imagegen/skills/imagegen/CONNECTION.md) · [Примеры JSON-рецептов](plugins/imagegen/skills/imagegen/references/mcp-pipelines.md)

Сборка `2.3.12-public.1` вызывает Google AI Search первым шагом и указывает рабочую папку сразу, если она ещё не настроена в Codex. Для Google AI Search можно выбрать видимое или фоновое открытие вкладки. На Windows локальный мост можно запускать при входе пользователя. Плагин также выводит каталог доступных моделей OpenAI и принимает точный ID модели для генерации или правки. [Установка и обновление Google AI Mode](docs/imagegen/google-ai-mode.md)

Рецепт `polar-intro` в ImageGen `2.3.0-public.3` собирает заставку MP4, обложку PNG и звуковую дорожку MP3. [Рецепт, готовые медиа и проверка](docs/imagegen/README.md) · [27 примеров отчётов](docs/imagegen/reports.md)

## Визуальные тесты Win+Tab

Codex запускает проверенные приложения и локальные страницы Edge на отдельном столе Windows, выполняет адресные действия и сравнивает снимки. Чтобы посмотреть результат или поработать с окном вручную, попросите поставить тест на паузу и откройте указанный стол через Win+Tab.

```sh
codex plugin add wintab-visual-tests@efnatii-ai-agent-marketplace
```

Для запуска нужны совместимая сборка Windows 11 и `uv` в PATH. Для первой проверки попросите Codex открыть встроенный счётчик Win+Tab, увеличить значение на один и показать оба снимка. [Подключение, ручное управление и ограничения](plugins/wintab-visual-tests/README.md)

## Добавление плагина

Поместите пакет плагина в `plugins/<имя>/` и добавьте запись в `.agents/plugins/marketplace.json`. Укажите путь от корня репозитория, например `./plugins/<имя>`. [Формат каталога Codex](https://developers.openai.com/plugins/build/plugins#marketplace-metadata)

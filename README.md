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

Сборка `2.3.10-public.1` выводит каталог доступных моделей OpenAI и принимает точный ID модели в обычном рецепте генерации. Для Google AI Search через встроенный браузер можно подключить расширение с автоматическим выбором «Холста». [Настройка Google AI Mode](docs/imagegen/google-ai-mode.md)

Рецепт `polar-intro` в ImageGen `2.3.0-public.3` собирает заставку MP4, обложку PNG и звуковую дорожку MP3. [Рецепт, готовые медиа и проверка](docs/imagegen/README.md) · [27 примеров отчётов](docs/imagegen/reports.md)

## Визуальные тесты Win+Tab

Плагин создаёт отдельный рабочий стол Windows для тестового окна. Он читает интерфейс через UI Automation, выполняет фоновые действия через адаптер приложения и сравнивает PNG. Рабочий стол доступен в Win+Tab для ручной проверки.

```sh
codex plugin add wintab-visual-tests@efnatii-ai-agent-marketplace
```

Для запуска нужны Windows 11 и `uv` в PATH. [Подключение и сценарий проверки](plugins/wintab-visual-tests/README.md)

## Google Поиск и Яндекс Поиск

Оба плагина получают выдачу без API-ключей и подписок. Codex отправляет запрос локальному мосту, расширение «Поисковый мост Codex» открывает фоновую вкладку в выбранном профиле Chrome или Edge и возвращает карточки. Для Google Новостей первым источником служит публичная лента RSS через `curl`.

```sh
codex plugin add google-search@efnatii-ai-agent-marketplace
codex plugin add yandex-search@efnatii-ai-agent-marketplace
```

В чате выберите «Google Поиск» или «Яндекс Поиск» и задайте запрос. Инструмент `search` возвращает структурированные карточки со ссылками, фрагментами и адресами медиа, если они присутствуют в выдаче. `search_link` строит ссылку для открытия вручную. `capabilities` показывает режимы и доступность браузера.

Для того же профиля браузера установите одно расширение на оба плагина. [Подключение поискового моста](plugins/google-search/README.md)

- Google — веб, картинки, видео, новости и AI Mode. Для Карт, Покупок, Scholar, Патентов и Lens доступны ссылки.
- Яндекс — веб, картинки и видео. Для Карт и поиска по адресу изображения доступны ссылки.

Поисковики могут ограничивать публичную выдачу. Когда сайт требует CAPTCHA, согласия или входа, инструмент возвращает статус и ссылку на запрос. Изменение разметки отражается статусом `layout_unrecognized`. [Навык Google](plugins/google-search/skills/google-search/SKILL.md) · [Навык Яндекса](plugins/yandex-search/skills/yandex-search/SKILL.md)

Сохраните открытую вручную страницу выдачи как HTML и передайте файл агенту. `read_saved_page` прочитает её без сетевых запросов и отметит источник `saved_html`.

Проверка с чистой установкой в Codex выполняется командой `node tests/search-plugins-e2e.mjs`. Она поднимает тестовый мост на свободном порту `15552` и загружает расширение в отдельном профиле Chromium. Ключ `--all-modes` требует живой выдачи во всех восьми автоматических режимах. При наличии сохранённых страниц дополнительная проверка запускается с `--saved-pages=<каталог>`.

## Добавление плагина

Поместите пакет плагина в `plugins/<имя>/` и добавьте запись в `.agents/plugins/marketplace.json`. Укажите путь от корня репозитория, например `./plugins/<имя>`. [Формат каталога Codex](https://developers.openai.com/plugins/build/plugins#marketplace-metadata)

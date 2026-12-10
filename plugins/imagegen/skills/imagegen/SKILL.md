---
name: imagegen
description: Route @Генерация изображений requests to ImageGen MCP. Requests for Nano Banana 3 or Nano Banano 3 use the existing Google Search AI Mode tab and import-image. Generate, edit, import or process media using named or inline JSON recipes.
---

# Генерация изображений

- **Nano Banana 3** (в том числе «Nano Banano 3», «Нано Банана 3» и `gemini-nano-banana-3`) в обычной просьбе о генерации означает Google Search AI Mode. Сразу используй Браузер в уже открытой вкладке Google AI Mode. Передай описание в Google, экспортируй выбранное видимое изображение через `pageAssets` и вызови `imagegen.js` с `tool: "import-image"`, `args: ["source=абсолютный путь экспорта", "out=новое имя с расширением формата"]`. Готовый результат Google можно импортировать тем же способом. Для явно выбранного API используй подтверждённое подключение Gemini. При ошибке сообщи, на каком этапе остановился.
- Для обычной генерации через сохранённое подключение сразу вызывай `imagegen.js` с `tool: "generate-image"`, `args: ["brief=…", "out=новый-файл.png"]`, абсолютным существующим `workdir` и кратким `title`. Сохраняй выбранные пользователем подключение и модель. Если указан встроенный Image Gen, используй встроенный инструмент.
- Для готового рецепта передавай `tool`, для сохранённого шаблона `template`. Для своей цепочки передай один объект `pipeline` или путь к JSON через `file`. В верхнем `args` передавай массив строк `имя=значение`. Для отдельной обработки используй `script` с `code` или `file` и `out`.
- В обычном вызове оставляй формат отчёта по умолчанию. В `title` кратко называй действие. В `steps[].description` или `script.description` поясняй назначение операции и роль её входов.
- Готовый стандартный вызов не требует чтения дополнительных файлов. Если нужны параметры другого рецепта, сверяй `imagegen://library`. При составлении сложного JSON используй `imagegen://guide/pipelines` и `dry_run: true`. Для особых режимов модели смотри [расширенные сценарии](references/workflows.md), для настройки провайдера открывай [CONNECTION.md](CONNECTION.md).

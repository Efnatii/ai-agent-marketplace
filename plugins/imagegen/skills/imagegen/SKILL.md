---
name: imagegen
description: ImageGen MCP for images, audio, video, Google AI Search, Nano Banana 3, OpenAI models and pipelines. Read this installed SKILL.md at imagegen://skill, then call tools.mcp__imagegen__js directly.
---

# Генерация изображений

Это установленный SKILL.md и справка по стандартному вызову. Следующим действием запусти `tools.mcp__imagegen__js` по примеру. Дополнительный поиск инструмента, схемы, провайдера и свободных имён не требуется. Плагин проверяет исходник и создаёт уникальное имя. Если путь и действие заданы, проверяй результат после вызова.

```js
const r = await tools.mcp__imagegen__js({title:"Рисую чайник",tool:"generate-image",args:["brief=Белый чайник на мятном фоне"],auto_out:"png"})
for (const b of r.content) {
  if (b.type === "text") text(b.text)
  if (b.type === "image") image(b)
  if (b.type === "audio") audio(b)
}
```

| Задача | tool | args | auto_out |
|---|---|---|---|
| Нарисовать | generate-image | `["brief=…"]` | png |
| Google AI Search, Nano Banana 3, Nano Banano 3, Нано Банана | google-ai-search-image | `["brief=…"]` | jpg |
| Правка | edit-image | `["source=путь","brief=…"]` | png |
| Размер | resize-image | `["source=путь","width=300","height=200"]` | png |
| Импорт без изменений | import-image | `["source=путь"]` | исходное расширение |

- `brief` — исходная короткая просьба без имени плагина и служебных слов. Сохрани явно заданные детали. Для исходника передай абсолютный путь. Для размера нужны обе стороны. Если одна неизвестна, вычисли её по пропорциям.
- В `workdir` передай известный абсолютный путь рабочей папки чата. При настроенном каталоге его можно опустить. Для явного имени замени `auto_out` на `"out=путь"` внутри args. Код выше показывает один отчёт и медиаблоки. Ссылку `resource_link` оставь в MCP без печати JSON.
- Каталог OpenAI вызывай с `{title:"Проверяю модели",list_models:true,profile:"openai"}`. Если модель указана, сразу передай `profile:"openai"` и `model` (например, `gpt-image-2.6-flare`, `gpt-image-2.6-sunburst`). Для OpenCodex используй `profile:"opencodex"`. В остальных случаях оставь сохранённое подключение. Не меняй провайдера самостоятельно.
- Google сам включает «Холст». По умолчанию действует auto. Для видимого процесса или CAPTCHA добавь `"visibility=visible"` в args, для фона — `"visibility=hidden"`. Во встроенном браузере для фона нужна открытая страница www.google.com. Ошибку сообщи по тексту моста, без автоматической повторной генерации. [Настройка Google](references/mcp-pipelines.md#google-search-ai-mode).
- Для явного запроса встроенного Image Gen используй встроенный инструмент. Для Gemini API выбери подтверждённый профиль. Фактическую модель сверяй по ответу.
- Для готового рецепта передавай `tool`, для сохранённого шаблона `template`. Для своей цепочки передай один объект `pipeline` или путь к JSON через `file`. В верхнем `args` передавай массив строк `имя=значение`. Для отдельной обработки используй `script` с `code` или `file` и `out`.
- Для включения готового рецепта в конвейер добавь шаг с `op: "tool"`, `tool` и объектом `vars`. Следующий шаг получает фактический путь из `{{steps.ID}}`, включая расширение, которое вернул провайдер.
- В обычном вызове оставляй формат отчёта по умолчанию. В `title` кратко называй действие. В `steps[].description` или `script.description` поясняй назначение операции и роль её входов.
- Готовый стандартный вызов не требует чтения дополнительных файлов. Если нужны параметры другого рецепта, сверяй `imagegen://library`. При составлении сложного JSON используй `imagegen://guide/pipelines` и `dry_run: true`. Для особых режимов модели смотри [расширенные сценарии](references/workflows.md), для настройки провайдера открывай [CONNECTION.md](CONNECTION.md).

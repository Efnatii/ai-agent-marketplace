---
name: imagegen
description: Call ImageGen media recipes with arguments. Generate, edit or process images, audio and video using saved or inline JSON, and run processing scripts from a file or inline.
---

# Генерация изображений

## Вызов MCP

- Вызови `imagegen.js` с `title`, рабочим каталогом и одним источником. Готовый JSON передавай по имени `tool`, пути `file` или ID `template`. Для разовой цепочки передай объект `pipeline` прямо в вызове. Рядом передай `args: ["brief=…", "out=новый-файл.png"]`. Имена аргументов объявляются в `vars` рецепта.
- Если нужна своя обработка, передай `script` с `code` или `file` и именем результата `out`. Для сочетания генерации и скрипта добавь шаг `op: "script"` в JSON. Скрипту передаются позиционные аргументы. Код сохраняет результат по пути из переменной окружения `IMAGEGEN_OUT`. Для локального перекодирования, кадра или замены дорожки используй готовый шаг `media`. Внешний генератор видео или аудио подключается в рецепте через `request`.
- Полные примеры и правила находятся в [инструкции](references/mcp-pipelines.md) и ресурсе `imagegen://guide/pipelines`. В `imagegen://library` есть установленные рецепты, их аргументы и шаблоны. Для нового сложного рецепта используй `dry_run: true`.
- В видимом вызове оставь формат отчёта по умолчанию. В `title` кратко назови действие для карточки. В `steps[].description` или `script.description` поясни назначение шага и роль входов, когда это помогает понять результат. Передай промпт и настройки в аргументах операции. Для программной обработки используй `output_format: "raw"` и читай `structuredContent`.
- Используй сохранённый профиль или подключение и модель, указанные пользователем. Настройка описана в [CONNECTION.md](CONNECTION.md). Для явно выбранного встроенного Image Gen используй встроенный генератор.

Keep the selected model and backend on errors. Report failed routing or unsupported options and stop the request. Switch backend or model only after the user asks for that change.

## Quick mode selection

| What the user asks for | CLI options |
| --- | --- |
| Native GIF or short loop | `generate --gif --out loop.gif`. To animate a still, use `edit --reference still.png --gif`. Set `--frame-count` and `--frame-duration-ms` if requested. |
| Editable vector | `generate --svg --out icon.svg` for text-to-SVG. |
| Marked-up edit | `edit --reference source.png --markup marks.png` with a separate transparent PNG overlay. For an area mask, use `--mask`. |
| Transparent asset | `--background transparent --format png` or `--format webp`. |
| Quick draft or detailed final | `--quality` sets rendering quality. `--complexity` sets planning on compatible models. GPT Image 2.6 supports `xhigh` and `max` quality. Use configured presets when relevant. |
| Alternate sizes, multiple images, previews or compression | `--size WIDTHxHEIGHT`, `--n`, `--stream --partial-images N --previews DIR`, `--output-compression N` for JPEG or WebP. |

Use the requested API mode directly. GPT Image 2.6 supports native GIF, SVG generation and markup-guided edits, subject to provider and account access. For a GIF request use the GIF flag even when the user describes animation only in prose. If the provider rejects the mode, report its response and keep the selected backend. Preserve the actual file format. Use `catalog --features` for the local list of API options and runnable examples. See [image API compatibility](references/current-images-api.md) for mode limits.

If the mode has a matching preset or a model ID already confirmed for this connection, use it for the first request. When a requested mode needs a different model and there is no configured choice, use the same provider's model catalog. Keep any model the user selected explicitly.

## Choose a model

- Read the model catalog of the selected connection when model choice is part of the request or the connection has no default model. See [connection commands](references/curl-powershell.md#выбор-модели).
- Match a catalog preference to the request when available. Use the configured, listed model or a single eligible candidate for a straightforward request. Ask a short choice question when available options differ materially for the user and the request leaves that tradeoff open.
- Use provider metadata, profile preferences or verified runs to establish editing, masks, price and speed. Use the same connection for discovery and generation. If image capabilities are unclear, use a model confirmed for this connection or ask the user.
- Pass the chosen ID in the MCP `model` field or use `--model` in the relevant step. The pipeline preserves explicit step models and separately connected steps.

See [model catalog and selection examples](references/curl-powershell.md#выбор-модели).

## Prompts and references

- Preserve requested text, visual constraints and output requirements. Use a UTF-8 prompt file for long prompts or shell-sensitive text.
- Put the target image first for edits, then add references in prompt order. Say which image defines the subject, style or composition. For exact preservation outside a regional edit, pass a local PNG mask with `--mask-output preserve` or set `"mask_output": "preserve"` in the provider config. Fully opaque mask pixels retain the first reference's exact RGBA values. The output is PNG at the original dimensions.
- References and masks can use local files, remote image URLs and uploaded file IDs on endpoints that accept them.
- Use the selected template's instructions to identify which visual features to preserve. For a one-off CLI call pass its retained PNG with `--reference`.
- Save to a new `--out` path. Inspect the finished image, dimensions, format and alpha when relevant. Report final paths and the backend and model used.

See [prompting.md](references/prompting.md) and [sample-prompts.md](references/sample-prompts.md) for guidance on prompt structure.

## Reusable tools

- Compose `generate`, `edit`, `request`, `raster`, `media`, `script` and named `tool` steps in JSON. Start with an existing recipe when it matches the request.
- For a multi-step run worth resuming, pass `state` from the start. On interruption use `resume: true` with the same pipeline and inputs to reuse verified steps. Use new state and output paths when intentionally changing the workflow or inputs.
- Проверь шаблон в `imagegen://library`. При наличии рецепта запускай его по `template`. Для шаблона с одним PNG используй `tool: "template-variant"`, `template_args: ["style=artifact-template-NAME"]` и `args: ["brief=…", "out=…"]`.
- Для сохранения рецепта передай `save_as_template` и `pipeline` или `file` в тот же `imagegen.js`. Если шаблона ещё нет, его создаёт Template Creator. [Пример сохранения](references/mcp-pipelines.md#сохранение-отдельного-случая-в-template-creator).

See [MCP workflow format](references/mcp-pipelines.md) and [toolkit commands and recipes](references/toolkit.md). For a server with a different wire format, see [custom requests and response mapping](references/curl-powershell.md).

## Provider API

Use `generate` or `edit` for common options, including output format, background, compression, reference fidelity, multiple images and streaming previews. Choose formats and fields supported by the selected provider and model. Pass extra fields with `--set FIELD=JSON` or in the connection profile.

Use `request --operation NAME` for configured operations or `request --route PATH --method VERB` for one-off operations on the selected server. Send JSON, multipart or a file. Save a raw response for status or usage, or extract images using a configurable result mapping. See [examples for HTTP operations and local image processing](references/curl-powershell.md#повторяемые-операции-api).

For asynchronous APIs, compose a submit step, a bounded GET using `--until` and `--fail-if`, and a download step. Pass IDs or a complete `--request-url` between steps with `{{steps.ID.json./pointer}}`. See [the queue recipe](references/toolkit.md#очередь-провайдера).

When the user selects a locally installed generator or tool, use `adapter --config PATH` with its trusted adapter config. Enable local execution in a trusted pipeline with `--allow-adapters`. See [local adapter inputs and outputs](references/curl-powershell.md#локальные-модели-и-инструменты).

When checking support on a connection or model, run `verify --suite PATH --evidence live --workdir NEW_DIR --report NEW_FILE` with explicit model IDs in the cases and checks for the observable behavior. Keep the report and distinguish image properties, API metadata and provider errors from fields merely accepted by the HTTP call. See [API verification](references/api-verification.md).

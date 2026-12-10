# CLI для PowerShell

Требуется `curl.exe`. На Windows x64 и ARM64 обёртка использует комплектный Python. Укажите путь к установленной папке навыка или к её исходнику в локальном маркетплейсе.

```powershell
$root = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skill = Join-Path $root 'local-marketplaces/personal-imagegen/plugins/imagegen/skills/imagegen'
$cli = Join-Path $skill 'scripts/imagegen.ps1'

# Одной командой через сохранённый профиль и модель.
& $cli generate --prompt 'Африканский слон у водопоя на рассвете' --out .\elephant.png

# Каталог по запросу. Для разового выбора подключения добавьте --profile или --config.
& $cli models --images

# Референсы передаются в указанном порядке. Стиль и композицию опишите в промпте.
& $cli generate --reference .\product.png --reference .\style.png --prompt-file .\brief.txt --out .\new-product.png

# Правка по маске. Размер маски соответствует первому изображению.
& $cli edit --image .\product.png --mask .\mask.png --mask-output preserve --prompt-file .\masked-edit.txt --out .\product-edit.png

# CLIProxyAPI. Задайте CLIPROXYAPI_API_KEY и при необходимости CLIPROXYAPI_BASE_URL локально.
& $cli generate --config (Join-Path $skill 'examples/cliproxyapi.json') --prompt-file .\brief.txt --out .\cliproxy.png

# Другой сервер. Скопируйте examples/custom.json, настройте адрес, модель и переменную для ключа.
& $cli generate --config .\my-gateway.json --prompt-file .\brief.txt --out .\custom.png

# Точное тело запроса. При --response без --out сохраняется исходный ответ.
& $cli request --config .\my-gateway.json --endpoint edits --body .\request.json --response .\response.json

# Отдельное изображение на каждый UTF-8 промпт.
$batch = Join-Path $skill 'examples/Invoke-ImageGenBatch.ps1'
& $batch -PromptDirectory .\prompts -OutputDirectory .\images -Reference .\style.png
```

Для собственного Python укажите путь к Python 3.11+ с установленным Pillow в `IMAGEGEN_PYTHON`. Из Bash или другого агента можно вызвать тот же CLI напрямую.

```sh
python3 -B /path/to/skill/scripts/proxy_image.py generate --config ./image-profile.json --prompt-file ./brief.txt --out ./image.png
```

## Параметры профиля

- `profile`, `base_url`, `model`, `timeout` задают подключение и параметры вызова. Доступны `--profile`, `--base-url`, `--model` и `--timeout`. По умолчанию каталог ждёт до 8 секунд или меньше, если `timeout` меньше. Можно задать отдельный `model_catalog.timeout`. Флаг `--timeout` действует на текущий вызов.
- `auth`, `api_key_env`, `headers` и `headers_env` задают авторизацию и заголовки. Примеры режимов в [профилях подключения](../CONNECTION.md).
- `allow_http: true` в JSON разрешает HTTP для доверенного сервера в локальной сети. По умолчанию внешние адреса используют HTTPS.
- `parameters` содержит значения для модели. Укажите там `size`, `quality`, `output_format` или дополнительные параметры сервера. Флаги и повторяемый `--set FIELD=JSON` перекрывают значения. Для строковых JSON-параметров в Windows PowerShell 5 удобнее JSON-файл.
- `routes` перекрывает пути `models`, `generations`, `edits`. Путь без начального слеша дописывается к `base_url`. Путь со слешем отсчитывается от корня того же сервера. `--route` изменяет путь для одного вызова.
- `json_edits` выбирает JSON для локальных файлов. `image_field` и `mask_field` позволяют поменять имена полей multipart.
- `--stream`, `--partial-images`, `--previews` и `--response` сохраняют поток и промежуточные кадры, если сервер их поддерживает. `--download-urls` разрешает загрузку HTTPS-ссылок из результата отдельным запросом без авторизации API.

Прямые примеры `curl.exe` без обёртки приведены в [справке CLIProxyAPI](cliproxyapi.md#raw-curl-examples). Для другого профиля подставьте его адрес, способ авторизации и требуемый формат тела.

## Выбор модели

```powershell
# Запрашивает каталог с выбранным подключением. Здесь используется сохранённый профиль.
$catalog = & $cli models --images | ConvertFrom-Json
$catalog.models

# ID из каталога можно использовать в одном запросе или конвейере.
$model = Read-Host 'Введите ID модели из списка'
& $cli generate --model $model --prompt 'Слон на закате' --out .\image.png
& $cli pipeline --tool draft-and-edit --model $model --inputs .\scene.json --dry-run
```

`models` возвращает исходный каталог, а `models --images` — список кандидатов с ID и названиями. Учитываются настроенная модель и выходные модальности из каталога. Путь к модальностям задаёт `model_catalog.output_modalities`. Если сервер их не передаёт, кандидатами считаются известные семейства. Для любых названий доступен фильтр `include`. Для произвольного провайдера настройте `routes.models` и при необходимости `model_catalog`. Например, для ответа с массивом `available.engines` используйте:

```json
{
  "path": ["available", "engines"],
  "id": ["code"],
  "label": ["title"],
  "include": ["draw-*"],
  "exclude": ["*-preview"],
  "prefer": {
    "quick": "draw-fast",
    "quality": "draw-detail",
    "reference": "draw-edit"
  }
}
```

Профиль предлагает предпочтение, только если нужная модель есть в ответе и проходит фильтры. Для отдельного каталога, в котором все модели рисуют, можно задать `"include": ["*"]`. Возможности конкретной модели уточняйте по данным провайдера.

## Собственный формат HTTP-ответа

Вызов `request --route /render --body body.json --out picture.png` передаёт ваш JSON на заданный маршрут. Для стандартного Images API используется встроенный разбор. Чтобы извлечь изображение из другого формата, добавьте `result` в профиль подключения.

```json
{
  "profile": "custom",
  "base_url": "https://images.example.com",
  "auth": "bearer",
  "api_key_env": "MY_IMAGES_KEY",
  "result": {
    "encoding": "base64",
    "path": ["output", "images"],
    "each": ["content"]
  }
}
```

Этот профиль читает поле `content` из каждого элемента `output.images`. Для одного значения задайте путь прямо до строки. Путь может содержать номера элементов массива с нуля. Поле `match` отбирает элементы по значениям указанных полей. `"encoding": "url"` читает ссылки или data URL. Для получения файла по HTTPS включите `--download-urls`. `"result": {"encoding": "binary"}` читает файл из тела ответа. При `--response` сохраняется также тело ответа. Для нестандартного SSE-ответа задайте `event.type` и при необходимости `event.path` до объекта результата внутри события.

## Свой формат HTTP-запроса

Чтобы прежний конвейер работал с другим JSON API, добавьте `request.generations`, `request.edits` или оба поля в профиль. Каждый шаблон описывает полное вложенное тело POST. В `routes` задайте маршруты, в `query` — общие параметры URL без секретов. Для токенов используйте настройки авторизации.

```powershell
& $cli pipeline --tool template-variant --config .\custom-mapped.json --inputs .\scene.json --dry-run
```

Объект `{"$imagegen":"prompt"}` подставляет значение с сохранением исходного типа. Доступны `prompt`, `model`, `options`, `options.ИМЯ`, `images` (массив объектов с `image_url` или `file_id`), `image_urls` (массив строк), `first_image` и `mask` (URL или null). Путь к локальному изображению преобразуется в data URL. В шаблоне можно смешивать подстановки с константами. [Пример профиля](../examples/custom-mapped.json)

## Повторяемые операции API

Команда `request` принимает метод, маршрут, параметры URL и один тип тела. Используйте `--body` для JSON, `--data-file` с `--content-type` для загрузки файла целиком или `--form` и `--file` для multipart. Тело ответа сохраняет `--response`. С `--out` CLI извлекает картинку, а `--binary` указывает, что сервер сразу возвращает файл. Маршрут разрешается внутри выбранного сервера. Относительный путь использует базовый путь профиля, начальный `/` — корень того же сервера.

Сохраните часто используемые вызовы в поле `operations` профиля. Каждая операция может задать `route`, `method`, `query`, `content_type`, `timeout` и `result`. Аргументы CLI переопределяют значения операции. `request` поддерживается и в JSON-конвейерах. Для сервисов с постановкой в очередь сценарий PowerShell может прочитать ID из JSON, опросить маршрут статуса и скачать готовый файл.

```powershell
# OpenAI Responses API с ключом OpenAI и моделями, доступными в вашем аккаунте.
$responsesProfile = Join-Path (Split-Path (Split-Path $cli)) 'examples/openai-responses.json'
@{
  model = 'gpt-6.2-astra'
  input = 'Нарисуй слона для детской книги'
  tools = @(@{ type = 'image_generation'; model = 'gpt-image-2.5-sunburst' })
} | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 .\responses-body.json
& $cli request --config $responsesProfile --operation respond --body .\responses-body.json --out .\слон.png --response .\ответ.json
# Загрузить референс и использовать полученный ID там, где провайдер принимает file_id.
& $cli request --config $responsesProfile --operation upload-reference --form purpose=vision --file 'file=.\референс.png' --response .\загрузка.json
```

## Быстрые повседневные задачи

В `presets` у каждого имени можно задать `model` и `parameters`. Приоритет от меньшего к большему — профиль, пресет, параметры команды, `--set`. Сохранённый в пресете размер или формат действует сразу. При включённой потоковой выдаче промежуточные файлы сохраняет `--previews`.

```powershell
# Сгенерировать черновик по заранее настроенному пресету draft.
& $cli generate --preset draft --prompt 'Слон в акварели' --out .\черновик.png
# Выполнить команду локально. Crop задаёт x,y,ширину,высоту области.
$resize = Join-Path (Split-Path $cli) 'Resize-ImageGen.ps1'
& $resize -Source .\слон.png -Out .\миниатюра.jpg -Width 640
& $resize -Source .\слон.png -Out .\фрагмент.png -Crop '10,20,100,100'
```

Команда `generate` или `edit` также принимает `--background`, `--complexity`, `--input-fidelity`, `--output-compression`, `--frame-count` и `--frame-duration-ms`. GIF, SVG, прозрачность, лимиты и стоимость определяет модель на сервере. Для новых или вложенных параметров используйте `--set` или тело запроса. SVG сохраняется как полученный файл. [Справочник Images API](https://developers.openai.com/api/reference/resources/images) · [Инструмент генерации в Responses API](https://developers.openai.com/api/docs/guides/tools-image-generation)

## Локальные модели и инструменты

`adapter` запускает уже установленную программу по массиву аргументов `command` из доверенного JSON. Имя программы задаётся первым элементом. В следующих элементах подставляются `{{adapter_dir}}`, `{{model}}` из поля `model`, `{{out}}` и именованные значения из `--var` или пути из `--input`. Подстановка сохраняет границы аргумента. Программа должна записать изображение по пути `{{out}}`, если указан `--out`. Для получения stdout используйте `--response`. Если генератор использует другой способ возврата файлов, подберите его CLI-аргументы или добавьте скрипт-обёртку.

```powershell
$adapter = Join-Path (Split-Path (Split-Path $cli)) 'examples/local-resize.json'
& $cli adapter --config $adapter --input 'source=.\слон.png' --var 'width=640' --out .\миниатюра.jpg
```

Добавьте шаг `"op": "adapter"` в доверенный конвейер и запускайте его с `--allow-adapters`. Передайте результат другого шага как `"source={{steps.render}}"`, а сохранённый референс — как `"source={{templates.style}}"`. Подключения HTTP-шагов и локальный инструмент настраиваются независимо. Укажите скрипты и нужные файлы модели в `dependencies`, чтобы изменения учитывались при возобновлении. [Конфиг локального уменьшения](../examples/local-resize.json)

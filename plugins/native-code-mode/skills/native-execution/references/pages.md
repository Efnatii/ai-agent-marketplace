# Чтение страниц в Code Mode

Если достаточно первых строк или уже получены нужные поля, остановись. Для точного ответа по последнему блоку работай с исходником внутри ячейки. После проверки [библиотеки Code Mode](workbench.md) передай исходный ответ Native как `await flow.report(reply, {maxBytes: 8388608})`. Допустимы ссылки `native-js-report-reference.json`, `native-js-original.json` и `native-js-original-reference.json`. Метод не исполняет исходный код. Для текста он вернёт `texts`, для полного архива — `result`. Сверь `result.isError`, `content`, `structuredContent` и медиа. В `text()` отправь итог и исключения. Не дублируй исходник.

По умолчанию бюджет составляет 8 МиБ и 512 страниц. Задай `maxBytes` и `maxPages` явно для меньшего лимита. Для архива с указанным размером слишком большой ответ будет отклонён ещё до чтения страниц. Поле `sha256` сообщает сумму источника. Метод сверяет её неизменность между страницами и проверяет диапазоны. Если нужна независимая проверка содержимого, отдельно вычисли сумму исходных байтов.

## Без загруженной библиотеки

- Для сокращённого отчёта Node.js используй `js_read_report` с `report_id`, `block: 0`, `offset: 0` и `delivery: "link"`. Этот маршрут требует исходный сеанс и профиль прав. После смены сеанса пользователь может открыть сохранившийся архив в исходной карточке, а агент может продолжить с сохранённого файла проекта.
- Для формата `native-result-json-v1` сложи `text` страниц в порядке курсоров. Разбери общий JSON **один раз**. Внутри находится исходный ответ MCP с текстом, изображениями и состоянием ошибки. Смещения в архиве измеряются в байтах, в старом текстовом режиме используй выданный курсор. Не подставляй длину строки.
- Если отчёт приложил `resource_link` с именем `native-structured-output.json`, данные целиком в JSON внутри ссылки. Ссылка `native-structured-output-reference.json` содержит `report_id`, `block` и `offset` для `js_read_report`.
- В `raw` у Python, PowerShell и Bun читай потоки из `structuredContent.stdout` и `structuredContent.stderr`. Короткий поток содержит `text` или `base64` в зависимости от `encoding`. Если в `structuredContent.streams` указаны байты, а сам поток отсутствует, дочитай его через `exec_output` по `structuredContent.job_id`. Строка «Запуск завершён» в `content` сообщает статус.
- Для точных байтов `stdout` и `stderr` завершённого запуска Python, PowerShell или Bun сначала проверь `original` в ссылке `native-job.json`. Если поле есть, потоки уже приложены в Base64. Если ссылка содержит только указатель, используй `exec_output` с `job_id`, `stream` и `offset: 0`.
- Длинные потоки Python, PowerShell и Bun, которые Native сохранил в архив в пределах квоты, доступны в исходном чате до 24 часов после завершения запуска. После истечения срока в карточке можно раскрыть сохранённое превью. Для хранения полной выдачи дольше сохрани её в файле проекта.
- Чтение по ссылке показывает до трёх строк фактического вывода. Если Code Mode собирает страницы внутри JavaScript, передай `preview: false`, если это поле есть в схеме инструмента: полная страница в ссылке остаётся прежней.
- В оркестрации разбери `resource_link`. Декодируй часть URI после первой запятой из Base64 в UTF-8 и разбери JSON. У отчёта читай `text`, сверяй `block` и `offset`, следуй `next_offset` до `null`, затем переходи к следующему блоку до `blocks`. У потока собирай байты из `base64`, сохраняя порядок, и сверь `bytes` и `sha256`.
- Для карточки достаточно содержательного превью. Если страница недоступна, перечитай авторитетный файл или используй сохранённые данные. Для длительного хранения сохрани результат в файле проекта.

## Собрать байты завершённого потока

В ячейке Code Mode доступен `Uint8Array.fromBase64`. У Node.js своя среда. В проверенном Code Mode нет `Buffer`, `TextDecoder` и `atob`. Ответ `exec_output` содержит ссылку с внешним JSON и внутренним полем `base64`. Обрабатывай обе части в ячейке. Вывод `text(result)` передаст модели целую ссылку, которую транспорт может обрезать.

Если у небольшого потока уже есть `stdout.text`, `stderr.text` или `base64`, используй его сразу. Для отсутствующего потока с квитанцией `streams[stream]` используй следующий пример. Он рассчитан на обычный объём, который можно собрать в памяти. Для большого файла считай выборку в среде Native рядом с источником.

```javascript
async function readStream(result, stream, title) {
  const sc = result.structuredContent
  const info = sc?.streams?.[stream]
  if (!info || !Number.isSafeInteger(info.bytes) || info.bytes < 0 ||
      !/^[0-9a-f]{64}$/.test(info.sha256)) throw Error("Нет квитанции потока")
  const data = new Uint8Array(info.bytes)
  const decode = s => Uint8Array.fromBase64(s, {lastChunkHandling: "strict"})
  let offset = 0
  while (offset < data.length) {
    const page = await tools.mcp__native_js__exec_output({
      job_id: sc.job_id, stream, title, offset, output_format: "raw", preview: false
    })
    if (page.isError) throw Error(page.content?.find(x => x.type === "text")?.text || "Ошибка чтения")
    const uri = page.content?.find(x => x.type === "resource_link" && x.name === stream)?.uri
    const prefix = "data:application/json;base64,"
    if (!uri?.startsWith(prefix)) throw Error("Нет ссылки на страницу")
    const part = JSON.parse(utf8(decode(uri.slice(prefix.length))))
    if (part.offset !== offset || part.bytes !== data.length || part.sha256 !== info.sha256)
      throw Error("Неверное смещение или другой поток")
    const bytes = decode(part.base64)
    const end = offset + bytes.length
    if (!bytes.length || end > data.length || part.next_offset !== (end === data.length ? null : end))
      throw Error("Обрыв или пропуск страницы")
    data.set(bytes, offset)
    offset = end
  }
  return data
}

function utf8(bytes) {
  return decodeURIComponent(bytes.toHex().replace(/../g, "%$&"))
}
```

Передай в `readStream` завершённый ответ Native или `exec_wait` в формате `raw`. Проверь отдельно `state`, `exit_code` и ошибки. `await readStream(result, "stderr", "Прочитать диагностику")` возвращает байты даже при ненулевом коде программы. Для корректного UTF-8 декодируй весь поток через `utf8(bytes)`. Для двоичных данных сохрани байты. Функция сверяет SHA-256 с квитанцией каждой страницы. Для независимого вычисления хеша используй исходные байты в Native.

## Переиспользовать прочитанное

До разбора сохрани нужные сериализуемые данные с ключом, привязанным к источнику и версии. Например, `store(key, {rows, version})`. При ошибке фильтра бери `load(key)` с проверкой версии. Если нужно найти запись, ищи ключ в указанном поле или во всей строке при отсутствии указания. Позицию и количество читай из заданных колонок найденной записи. Выводи через `text(...)` проверенные поля, объём, ошибки и ссылку на исходник.

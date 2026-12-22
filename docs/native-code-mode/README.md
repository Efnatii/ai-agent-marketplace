# Native и Code Mode для Windows

**Версия 1.0.8 запускает четыре среды из одного инструмента Native.** В Codex выберите навык «Inline запуск кода». Для проверки попросите сравнить два файла, параллельно прочитать независимые источники и передать найденную запись в следующий инструмент. За объединение вызовов отвечает штатный Code Mode клиента.

[Установка в Codex](../../plugins/native-code-mode/README.md) · [Архитектура](../../tests/native-code-mode/kit/docs/architecture.md) · [Испытания 1.0.8](../../tests/native-code-mode/kit/docs/release-1.0.8.md) · [Другие агенты](../../tests/native-code-mode/kit/docs/clients.md)

## Как установить

Нужны Windows x64, установленный Codex Desktop, Node.js 22+ с npm, Python 3.11+ с venv и pip, Bun, Windows PowerShell и PowerShell 7 с PSResourceGet. Если подключён `native-local` из ZIP, обновите его комплектом из следующего раздела. При первой установке из маркетплейса подключите каталог один раз.

```powershell
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin add native-code-mode@efnatii-ai-agent-marketplace
$profilePath = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$pluginRoot = Join-Path $profilePath 'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode/1.0.8'
python -I -B (Join-Path $pluginRoot 'prepare.py') --profile $profilePath
```

Если каталог уже есть, первую команду замените на `codex plugin marketplace upgrade efnatii-ai-agent-marketplace`. [Подробнее о подготовке сред и выборе версий](../../plugins/native-code-mode/README.md). Новый чат получает новую версию после подключения. Открытые сеансы могут сохранить уже загруженное ядро.

## Что видно в чате

- В 1.0.8 из панели Code Mode можно открыть два разных исходных изображения в просмотрщике Codex. Адрес и описание находятся под миниатюрой. В существующем сеансе до переподключения остаются его прежние панели и переменные.
- Во вкладке действия видны исходный код и один вывод. Если есть диагностические потоки или сведения о запусках, они доступны в дополнительных разделах.
- Цветная кнопка группы открывает связанную ячейку Code Mode, когда клиент сохранил связь. У старых строк доступен Report. Просмотр сохранённого ответа не повторяет работу программы.
- `raw` передаёт данные коду, `raw_view` показывает исходный текст пользователю. При длинном ответе можно читать нужные части и проверить исходные байты. [Форматы и полнота](../../tests/native-code-mode/kit/docs/data.md).
- В [руководстве](../../tests/native-code-mode/kit/docs/usage.md) есть примеры для Node.js, Python, PowerShell, Bun, сеансов, фоновых задач и файлов. Интеграция не устанавливает модифицированный клиент.

## Комплект для другого клиента или установки без каталога

Клонируйте репозиторий. В его корне выполните команды ниже. `assemble.py` проверяет каждую запись до записи в новый каталог. Для сборки используются только файлы репозитория. Сетевых запросов и изменений профиля на этом шаге нет.

```powershell
$kit = Join-Path $env:TEMP ('Native-' + [guid]::NewGuid().ToString('N'))
python -I -B .\tests\native-code-mode\assemble.py $kit
if ($LASTEXITCODE -ne 0) { throw 'Комплект не собран' }
Set-Location -LiteralPath $kit
python -I -B .\tests\check_release.py
```

Дальше выберите [обновление или откат в Codex](../../tests/native-code-mode/kit/docs/install.md) либо [собственный клиент MCP stdio](../../tests/native-code-mode/kit/docs/clients.md). Внешний клиент работает в выделенном профиле и требует установленного Windows-компонента Codex. Код примеров доступен на [Python](../../tests/native-code-mode/kit/examples/native_client.py) и [JavaScript](../../tests/native-code-mode/kit/examples/javascript/client.mjs). Отрисовка виджетов зависит от поддержки клиента.

## Что проверили

В 1.0.8 проверены [24 сценария и 96 вкладок](../../tests/native-code-mode/kit/evidence/ui-108.json), [97 прежних строк](../../tests/native-code-mode/kit/evidence/history-108.json), [два файла в просмотрщике](../../tests/native-code-mode/kit/evidence/desktop-images-108.json) и [смена версии с живыми сеансами](../../tests/native-code-mode/kit/evidence/live-views-108.json). На четырёх записях открытия содержимое держало высоту 383 пикселя в 800 кадрах. Проверки установщика и интерфейса отделены от измерений скорости 1.0.7.

В [отчёте по 83 условиям](verification-1.0.7.md) есть 22 сравнения и [580 наблюдений](../../tests/native-code-mode/measurements-1.0.7.json). В Codex App при чтении Э7/AUX за два обращения Python вместо 11 обращений PowerShell медианный выигрыш по парам составил 55,41%. В холодном CLI с сохранением всех 11 обращений Native в Code Mode занял на 30,05% больше времени, чем штатные команды. Для КНС в Desktop ускорение не подтверждено. Генерация ответа внешней моделью в замеры не входит.

Чтобы [повторить расчёт](verification-1.0.7.md#как-воспроизвести-расчёт), достаточно Python 3.11 или новее. [Проверка данных](../../tests/native-code-mode/check_invariants.py) обнаруживает пропуск хода, подмену результата, нестабильную высоту виджета и десять других нарушений.

[Проверки высоты](../../tests/native-code-mode/kit/evidence/stability-107.json) и [измерения в Codex Desktop](../../tests/native-code-mode/kit/evidence/ui-107.json) охватывают случай с пустыми строками в конце списка PowerShell. Четыре открытия дали 801 кадр без колебаний высоты после загрузки. Проверены 96 вкладок, 97 старых строк и отдельно 2 400 вариантов предпросмотра.

В [измерении 120 ходов App Server](../../tests/native-code-mode/kit/evidence/summary-bench-transport107.json) четыре независимых чтения и следующий запрос в одной ячейке дали парную медиану выигрыша 39,98% против последовательного контроля и 23,72% против прямого параллельного. Одиночная команда порог не прошла. Ответчик был локальным. Ускорение всей работы модели и интерфейса этим опытом не доказано.

[Условия приёмки](../../tests/native-code-mode/kit/docs/acceptance.md) содержат ограничения. В частности, одиночный отказ может отображаться штатной строкой клиента. В эксперименте MXC только для чтения файловый импорт PowerShell и Bun оказался ограничен. [Инструкции по воспроизведению](../../tests/native-code-mode/kit/docs/testing.md) описывают отдельный профиль и границы сравнений.

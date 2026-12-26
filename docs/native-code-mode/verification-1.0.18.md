# Как проверить Native и Code Mode 1.0.18

**Один расчёт можно повторить для другой части таблицы в том же подключении.** Штатный Code Mode собирает операции, а Native принимает именованные входы и проверяет версии. Для однократного запуска достаточно передать программу на нужном языке.

[Справочник по данным](../../tests/native-code-mode/kit/docs/data-reuse.md) · [Изменения и границы проверки](../../tests/native-code-mode/kit/docs/release-1.0.18.md) · [Архитектура](../../tests/native-code-mode/kit/docs/architecture.md) · [Практический пример](../../plugins/native-code-mode/skills/native-execution/references/parameters.md#отбор-данных-в-code-mode)

## Получить полный комплект

Из корня локальной копии маркетплейса в Windows выполните команды PowerShell. Сборщик создаст новую папку за пределами репозитория. Для чтения результатов доступ к модели и рабочему профилю не требуется.

```powershell
$kit = Join-Path $env:TEMP ('native-118-' + [guid]::NewGuid().ToString('N'))
python -I -B .\tests\native-code-mode\assemble.py $kit
if ($LASTEXITCODE -ne 0) { throw 'Проверка исходных файлов не пройдена' }
python -I -B "$kit\tests\check_release.py"
if ($LASTEXITCODE -ne 0) { throw 'Не совпали проверки сборки' }
python -I -B "$kit\verification\compare_118.py"
if ($LASTEXITCODE -ne 0) { throw 'Не совпали результаты сравнения' }
python -I -B "$kit\tools\report118.py"
```

В папке `docs` откройте [native-1.0.18.html](../../tests/native-code-mode/kit/docs/native-1.0.18.html) локально. В галерее есть 9 состояний при открытии, 65 переключений вкладок настоящего клиента и 18 проверок виджета в Chromium. Встроенные PNG проверяются по контрольным суммам. В списке 92 позиции, из них 80 разных изображений. Повторы позволяют сравнить возврат в тот же чат.

В комплекте 740 файлов с учётом описи. SHA-256 файла `SHA256SUMS.txt` равен `c3a7ca5bb1982bcd57e50a0ba65b276aac5dbdf5f353a11906a5ac218f8673a9`. [Подробная методика](../../tests/native-code-mode/kit/docs/testing.md).

## Что измерили

В 20 парах через stdio проверено по 14 операций в обеих версиях. Медиана времени при холодных ядрах снизилась с 3 953 до 2 589 мс, при прогретых с 2 059 до 511 мс. В каждом режиме по 10 пар. Медиана суммарного объёма запросов и ответов уменьшилась с 596 718 до 102 830 байт. Ограничения теста и доверительные интервалы приведены в [методике сравнения](../../tests/native-code-mode/kit/docs/benchmarks.md).

Сравнение охватывает этап вычислений. Запуск MCP, подготовка исходников, прогрев, задержки модели, стоимость токенов и отрисовка клиентом в сумму не входят. Ускорение старта самого MCP не подтверждено.

[Парные замеры](../../tests/native-code-mode/kit/evidence/paired-118.json) · [Итоги](../../tests/native-code-mode/kit/evidence/performance-118.json) · [Проверки приложений](../../tests/native-code-mode/kit/evidence/desktop-118.json) · [Проверка SDK и контрольных ходов](../../tests/native-code-mode/kit/evidence/functional-118.json).

# Проверка Native 1.0.25

**Состав Windows x64 включает 174 файла плагина и локальный каталог установки.** В самостоятельной поставке 1235 файлов, включая документацию, тесты, материалы предыдущих версий и контрольную опись. Версия движка `native-e7398049b418ace7`.

[Установка](../../plugins/native-code-mode/README.md) · [Как выбрать действие](../../tests/native-code-mode/kit/docs/release-1.0.25.md) · [Состав выпуска](../../tests/native-code-mode/kit/evidence/release-125.json)

## Как повторить

В корне репозитория с сохранёнными окончаниями строк выполните в PowerShell следующие команды. Для сборки нужна новая папка. Проверки используют Python 3.12 и современный Node.js.

```powershell
python -I -B -X utf8 tests/native-code-mode/assemble.py Native-1.0.25
Set-Location -LiteralPath Native-1.0.25
python -I -B -X utf8 tests/check_release.py --history
node --test tests/intent_123.mjs tests/intent_124.mjs tests/intent_125.mjs
node tests/intent_extra125.mjs
```

| Объект | SHA-256 |
|---|---|
| inventory.json | `f95a157df7ba82910dc8f3e3c94f94e61b03b55de1971afb3853ae0c2464a4cb` |
| SHA256SUMS.txt | `b5bdce33c7445f05131152b9a34e3543a8c96d30ba42fdcd7d0c034def0ee5f7` |
| Native-Code-Mode-1.0.25.zip | `05d2d3459e44df61d74142a7ad268078db12ec6a226d9ab0e0166626e9c57cf3` |

## Что проверено

- Установка в отдельном профиле, обновление с 1.0.24, повторная установка, откат и возврат. [Проверка на App Server](../../tests/native-code-mode/kit/evidence/marketplace-local125.json) охватила два сеанса и 26 обращений.
- Передача [22 инструкций](../../tests/native-code-mode/kit/evidence/injection-local125.json) и [реальные вызовы](../../tests/native-code-mode/kit/evidence/routes-local125.json) PowerShell, Python и редактора ячеек. Эти проверки используют локальные ответы клиента.
- [Подбор действий](../../tests/native-code-mode/kit/evidence/regression-125.json) прошёл 254 из 254 проверок и 30 проверок близких запросов. Прежний выпуск прошёл 214 и 17 соответственно. Первые 254 входят в 435 тестов Node.js. Отдельно выполнены 32 теста Python.
- [Проверки интерфейса](../../tests/native-code-mode/kit/evidence/viewport-125.json) включают 372 сочетания карточки, масштаба, темы и ширины. В 120 из них дополнительно измерены текстовые границы. Данные относятся к изолированному Chromium.
- [Выбор внешней моделью](../../tests/native-code-mode/kit/evidence/model-samples-125.json) отделён от подбора в справке. Сохранены и обрывы, и отрицательные результаты. [20 пар измерений](../../tests/native-code-mode/kit/evidence/time-help-125.json) относятся к локальной справке. Ускорение не подтверждено.

# Проверка Native 1.0.24

**Состав Windows x64 включает 174 файла плагина и локальный каталог установки.** В самостоятельной поставке 1198 файлов, включая документацию, тесты, материалы предыдущих версий и контрольную опись. Версия движка `native-70f511ae2c651ca1`.

[Установка](../../plugins/native-code-mode/README.md) · [Как выбрать действие](../../tests/native-code-mode/kit/docs/release-1.0.24.md) · [Состав выпуска](../../tests/native-code-mode/kit/evidence/release-124.json)

## Как повторить

В корне репозитория с сохранёнными окончаниями строк выполните в PowerShell следующие команды. Для сборки нужна новая папка. Проверки используют Python 3.12 и современный Node.js.

```powershell
python -I -B -X utf8 tests/native-code-mode/assemble.py Native-1.0.24
Set-Location -LiteralPath Native-1.0.24
python -I -B -X utf8 tests/check_release.py --history
node --test tests/intent_123.mjs tests/intent_124.mjs
```

| Объект | SHA-256 |
|---|---|
| inventory.json | `5f1f227f1e8d8fd02956ff7e0dfd54c3b5d19121d2f441c5398f0bc2294463c8` |
| SHA256SUMS.txt | `2c9857b9f426acc762c6f17709e0c991c0997457939eb38bf4606c66b36f0503` |
| Native-Code-Mode-1.0.24.zip | `0ca2dee16fa9ed116455a44915382a10bf96b2d0d008d8b5833befe6f0efe16c` |

## Что измерялось

- На одном наборе версия 1.0.23 прошла 117 проверок подсказок, версия 1.0.24 прошла 153 из 153. Эти проверки входят в [334 теста Node.js](../../tests/native-code-mode/kit/evidence/regression-124.json). Отдельно выполнены 32 теста Python.
- [App Server в отдельном профиле](../../tests/native-code-mode/kit/evidence/marketplace-local124.json) выполнил 26 обращений за два сеанса. [Проверка маршрутов](../../tests/native-code-mode/kit/evidence/routes-local124.json) включает 13 запросов и отдельную цепочку действий. Получены значения 42, 63, 42 для исходника, правки и повтора исходника. Вызовы поступали от локального обработчика. Оценка поведения внешней модели в эти числа не входит.
- [Все 22 команды](../../tests/native-code-mode/kit/evidence/injection-local124.json) проверены по входу, полученному от клиента. В контрольном запросе инструкции не добавлялись.
- [Масштабирование](../../tests/native-code-mode/kit/evidence/zoom-124.json) проверено на установленной версии плагина в отдельном Chromium. Виджет прошёл 360 состояний и 144 перехода. При 80% отмечены десять расхождений у рамки на один CSS-пиксель с положительным запасом до текста. Весь интерфейс Codex этим испытанием не охвачен.

[Прежняя серия измерений](verification-1.0.23.md) проведена для другой пары версий. Вывод об ускорении 1.0.24 на её основании не делается.

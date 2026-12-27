# Проверка Native 1.0.32

[Установка в Codex](../../plugins/native-code-mode/README.md) · [Результаты и примеры](../../tests/native-code-mode/kit/docs/release-1.0.32.md) · [Опись](../../tests/native-code-mode/kit/evidence/release-132.json)

В Windows x64 с Python 3.11 или новее перейдите в корень этой ревизии и укажите новый каталог. Проверка работает локально и не запускает установку библиотек.

```powershell
python -I -B tests/native-code-mode/assemble.py ./Native-1.0.32
python -I -B ./Native-1.0.32/tests/check_release.py --history
```

В комплекте 1591 файл, включая 176 файлов плагина. SHA-256 файла `SHA256SUMS.txt` равен `9e7a4f97f0dbc266e200074912ca6d47cf0c6db83d4a92a7d7522f033377511b`. Для `inventory.json` с описью плагина и локального маркетплейса значение равно `cfbc61c7f8c7dc365b49c55770d3cf19b457b9e96788722294ddc48f53c27459`.

## Что измеряли

- [Сквозной выбор](../../tests/native-code-mode/kit/evidence/methods-132.json) сравнивает запросы целиком. В четырёх расчётах с языком и четырёх без указания языка Native выбрал новые библиотеки и проверил результат в каждой среде.
- [Поиск и установка](../../tests/native-code-mode/kit/evidence/packages-132.json) охватывают 104 проверки. Для каждого из четырёх согласованных архивов менеджер вызывался ровно один раз. Подменённый архив проверка остановила до запуска.
- [Сценарные проверки](../../tests/native-code-mode/kit/evidence/agent-132.json) проверяют отдельные дочерние потоки App Server. [Решения внешней модели](../../tests/native-code-mode/kit/evidence/choices-131.json) сохранены для 1.0.31. [Сверка входов](../../tests/native-code-mode/kit/evidence/choices-132.json) подтверждает версии схемы и навыков.
- [Замер справки](../../tests/native-code-mode/kit/evidence/performance-132.json) содержит 20 пар по 45 запросов. Ускорение не доказано. Время интерфейса и модели в замер не входит.

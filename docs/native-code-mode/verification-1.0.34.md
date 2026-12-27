# Проверка Native 1.0.34

[Установка в Codex](../../plugins/native-code-mode/README.md) · [Что изменилось](../../tests/native-code-mode/kit/docs/release-1.0.34.md) · [Опись](../../tests/native-code-mode/kit/evidence/release-134.json) · [Версия 1.0.33](verification-1.0.33.md)

**Для проверки полученного комплекта** из корня этого коммита на Windows с Python 3.11 или новее выполните две команды. Используйте свободное имя каталога.

```powershell
python -I -B tests/native-code-mode/assemble.py ./Native-1.0.34
python -I -B ./Native-1.0.34/tests/check_release.py --history
```

Сборщик восстанавливает 1693 файла, включая 178 файлов плагина. SHA-256 для `SHA256SUMS.txt` равен `253de5a8d8d494d8cd27920f34a6eff106265c93cfeef7d80639f17e18ce0174`. У `inventory.json`, который содержит сведения о файлах плагина и локальном каталоге, SHA-256 равен `cade1b9960d74ed2b8b7989119717ffcf20816533ef4ec41b37092a3497b4084`.

- [Подбор](../../tests/native-code-mode/kit/evidence/selection-bench-134.json) дал 41 совпадение из 41 против 33 у предыдущей версии. В 20 парах порог ускорения не достигнут. Замер касается каталога в Node.
- [GPT-6.1 Terra](../../tests/native-code-mode/kit/evidence/selection-134.json) выбрала и установила в изолированных средах decimal.js, Papa Parse, ImportExcel и openpyxl. Обе версии решили четыре задачи. У 1.0.34 в основной серии одна промежуточная ошибка при импорте до установки против шести у предыдущей версии. Дополнительные варианты инструкций показаны отдельно.
- [Сценарии в Codex App](../../tests/native-code-mode/kit/evidence/visual-134.json) показывают эффект в штатной строке ошибки и работу вкладок ячейки, PowerShell, Python, Node и Bun. Снимки проверены в локальном окне при 125%. Публикуются размеры и контрольные суммы без локальных путей на кадрах.
- [Установка и откат](../../tests/native-code-mode/kit/evidence/regression-134.json), [команды](../../tests/native-code-mode/kit/evidence/commands-local134.json), [104 результата по пакетам и форматам](../../tests/native-code-mode/kit/evidence/packages-134.json), [новые инструменты](../../tests/native-code-mode/kit/evidence/methods-134.json) и [проверка трёх ролей](../../tests/native-code-mode/kit/evidence/agent-134.json) проверялись в разных сериях.

При обновлении запросите `version` через `op: "help"` именно у проверяемого подключения. Для воспроизведения проверки состояния архива вызовы модели не нужны.

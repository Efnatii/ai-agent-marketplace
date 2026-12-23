# Приёмка Native и Code Mode 1.0.10

**Проверьте содержимое текущей версии из чистой копии репозитория.** Сборка использует стандартную библиотеку Python 3.11 или новее. Папка назначения должна быть новой.

```powershell
python -I -B tests/native-code-mode/assemble.py ../native-1.0.10-check
python -I -B ../native-1.0.10-check/tests/check_release.py
python -I -B tests/native-code-mode/verify_measurements.py
python -I -B tests/native-code-mode/check_invariants.py
```

Первые две команды сверяют этот выпуск. Две последние воспроизводят отдельные серии 1.0.7 и проверяют обнаружение повреждённых данных. Установки, отправки запроса модели и сетевого доступа для них не требуется.

- Опись 1.0.10 содержит 83 файла плагина и запись каталога. SHA-256 описи равен `aa70807b9708bbeca1a19a9f9c3f4593c5fdda3e934eaf90fd05e9a3de4a87f5`.
- В комплекте 358 файлов. При сборке подтверждаются контрольные суммы ресурсов, документов, тестов и протоколов. [Набор проверок](../../tests/native-code-mode/kit/evidence/release-110.json).
- [Результаты на отдельных окнах Windows](../../tests/native-code-mode/kit/docs/release-1.0.10.md) включают отказ при первом вызове, который остаётся штатной строкой клиента. Каждая заявленная метрика привязана к своему измерению.
- [Запуск собственных тестов](../../tests/native-code-mode/kit/docs/testing.md) требует поддерживаемых сред Windows. Описание сеансов и передачи данных приведено в [справке навыка](../../plugins/native-code-mode/skills/native-execution/references/runtimes.md).

При использовании текущего каталога установите Native по [инструкции](../../plugins/native-code-mode/README.md). Не подключайте второй экземпляр Native к тому же профилю.

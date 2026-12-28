# Проверка Native 1.0.35

**Исправлен доступ к сохранённым таблицам из истории Code Mode.** Исходники приложения Codex не меняются.

## Самостоятельная проверка

Из корня репозитория восстановите комплект в новой папке. Сборщик проверит SHA-256 файлов перед копированием. Для программных проверок нужна поставка Node с поддержкой `node:sqlite`.

```powershell
python -I -B -X utf8 tests/native-code-mode/assemble.py native-135-proof
python -I -B -X utf8 native-135-proof/tests/check_release.py
node --test native-135-proof/tests/history-actions-135.mjs
```

Для проверки в интерфейсе откройте ячейку кнопкой `</>`, нажмите заголовок вызова с таблицей и перейдите к последней позиции. Пример для браузера, границы применимости и повторная проверка после обрыва описаны в [примечаниях к выпуску](../../tests/native-code-mode/kit/docs/release-1.0.35.md).

## Подтверждения

- [9 журналов и 55 вызовов](../../tests/native-code-mode/kit/evidence/history-135.json). На тех же входах предыдущее чтение давало 54 адреса. В новом доступна и запись о QF16.
- [92 состояния встроенного документа](../../tests/native-code-mode/kit/evidence/visual-135.json). Обычная и сохранённая выдача, второй фрагмент, повтор загрузки и сворачивание.
- [616 проверок на уровне модулей и переход между версиями](../../tests/native-code-mode/kit/evidence/regression-135.json). Отдельно проверены [сквозные операции App Server](../../tests/native-code-mode/kit/evidence/routes-local135.json) с локальным сценарием без обращений к поставщику модели.
- [Отдельная серия с агентом на версии 1.0.34](../../tests/native-code-mode/kit/evidence/terra-selection-134.json). Четыре задачи с новыми модулями и проверка через субагента. Версия и вид проверки указаны в каждом наборе результатов.
- [Микротест чтения истории](../../tests/native-code-mode/kit/evidence/history-bench-135.json). Подтверждения ускорения нет. В обеих версиях [счётчики чтения](../../tests/native-code-mode/kit/evidence/history-io-135.json) совпали.

Контрольная сумма файла `SHA256SUMS.txt` для 1736 файлов комплекта с самой описью — `cf3354f66cb1adf177dc0554fa24f10e7ae765dc26a119cd2defbc5e06c6a522`.

SHA-256 воспроизводимого архива `Native-Code-Mode-1.0.35.zip` — `7601b038f6fbc80bdbe392b29704c2139ee1e0c4f123fc742c8f6fb116ca5738`.

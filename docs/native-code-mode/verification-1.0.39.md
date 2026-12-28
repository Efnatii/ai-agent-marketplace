# Native 1.0.39 · проверка из маркетплейса

**Для проверки создайте отдельный комплект из той же ревизии, из которой устанавливаете Native.** Из корня репозитория выполните следующие команды. Папка назначения должна быть новой.

```powershell
python -B tests/native-code-mode/assemble.py ..\native-139
python -B ..\native-139\tests\check_release.py
python -B ..\native-139\tests\check_139.py
python -B ..\native-139\tests\measures_139.py
python -B ..\native-139\tests\repeat_139.py
```

| Что проверять | SHA-256 |
|---|---|
| Опись 2 031 файла `SHA256SUMS.txt` | `810de7cf734edc81c0d51985261c155edc81e1031beff5d0d2422180d58f3bfb` |
| Исполняемый состав `inventory.json` | `d1a318d8716d8fcb0ebe86573215e69c2bd587a9044159bd2a5ffaf9e8f4e479` |
| Связи результатов `evidence/release-139.json` | `c129539c69230991909e03f430e74cdd32bfa97f16e026a48e070cefeeebca36` |
| Отдельная поставка `Native-Code-Mode-1.0.39.zip` | `64e7a96778c4b87058fce28cb5a3e6c3e115165061ac4a17894b2805ae443521` |

Число файлов в распаковке с самой описью — 2 032. Команды проверяют контрольные суммы, воспроизводят расчёт статистики из сохранённых данных и проверяют условия испытаний. Для нового замера необходимо заново выполнить сценарии. [Методика и границы проверки](../../tests/native-code-mode/kit/docs/verification-139.md) · [Архитектура](../../tests/native-code-mode/kit/docs/architecture-139.md) · [Установка](../../plugins/native-code-mode/README.md).

После установки у нового подключения проверьте поле `version` в ответе Native на `op:"help"`. Сохранённая карточка или выбранная версия плагина в настройках не доказывают, что существующий процесс перезагрузился.

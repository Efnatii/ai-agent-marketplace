# Native 1.0.38 · воспроизведение

**Проверить выпуск можно из той же копии маркетплейса, из которой устанавливается плагин.** В корне репозитория соберите комплект в новую соседнюю папку вне репозитория.

```powershell
python -B tests/native-code-mode/assemble.py ..\native-138
python -B ..\native-138\tests\check_release.py
python -B ..\native-138\tests\check_138.py
python -B ..\native-138\tests\measures_138.py
```

| Объект | SHA-256 |
|---|---|
| Опись поставки `SHA256SUMS.txt` | `37b86539cde572638d5cd0a2d7cb4643727c7835b6690fb6c0f47449ef34fdcb` |
| Установочная опись `inventory.json` | `31543e481d0bc22e7dfc5372f907448ef52aca6cda235d91a90ab93e174eb197` |
| Воспроизводимый ZIP | `27a431ba5b8ba34b495d60e22762ad1a16febf9bd64778a86ad36d8a0f686769` |

В оригинальном комплекте 1 977 файла, из них 185 файлов плагина. Остальные нужны для установки, проверки и воспроизведения. Для получения архива используйте `python -B tools/package_release.py build ship138` из только что собранной папки. Перед повторной сборкой выбирайте новую папку.

### Какие результаты смотреть

- [Устройство и маршруты](../../tests/native-code-mode/kit/docs/architecture-138.md) · [Возможности](../../tests/native-code-mode/kit/docs/release-1.0.38.md) · [Методика](../../tests/native-code-mode/kit/docs/verification-138.md)
- [Сохранение и повторное редактирование скрипта](../../plugins/native-code-mode/skills/native-execution/references/edits.md)
- [Задержки и временные шкалы](../../tests/native-code-mode/kit/evidence/latency-138.json) · [Парные измерения](../../tests/native-code-mode/kit/evidence/benchmarks-138.json)
- [Отображение и точность копирования](../../tests/native-code-mode/kit/evidence/format-138.json) · [Архив и дочитывание](../../tests/native-code-mode/kit/evidence/archive-layout-138.json) · [Реальное окно](../../tests/native-code-mode/kit/evidence/desktop-live-138.json)

Ожидаемые итоги включают 727 программных тестов и 2400 комбинаций показа. Измерения инструментов отделены от генерации модели. По сравнению с 1.0.37 ускорились параллельные обращения к каталогу. Восемь последовательных обращений заняли на 10,30% больше времени. В КНС медиана операции выросла на 4,67%. При учёте запуска медиана выросла на 0,54%, p90 на 4,31%. Часть задержки вызова КОМПАС выходит за время локальной ветки. Универсальное ускорение не подтверждено.

После подключения вызовите `native_js.js` с `op:"help"` и кратким заголовком. Проверьте версию в самом ответе, особенно в продолженной беседе.

# Проверка Native 1.0.20

**Сборка для Windows x64 содержит 937 файлов с документацией и результатами.** Сам каталог устанавливает 124 файла плагина. Состав берётся из [описи](../../tests/native-code-mode/kit/inventory.json).

В корне репозитория выполните команды для новой папки. Восстановление проверяет каждый файл по SHA-256.

```powershell
python -I -B tests/native-code-mode/assemble.py .\Native-1.0.20
Set-Location .\Native-1.0.20
python -I -B tests/check_release.py --history
python -I -B verification/compare_120.py
```

[Методика и ограничения](../../tests/native-code-mode/kit/docs/release-1.0.20.md) описывают два разных замера. Для поиска семи библиотек выполнены [20 пар на App Server](../../tests/native-code-mode/kit/evidence/catalog-pairs-120.json). Проверка [локального архива](../../tests/native-code-mode/kit/evidence/paired-120.json) сохранила две неполные пары. [Повторы](../../tests/native-code-mode/kit/evidence/paired-recovery-120.json) хранятся отдельно. Платных запросов и внешних моделей в этих сравнениях нет.

В комплектации проверены десять навыков в новом чате, 96 запросов подбора, последовательность обновления и отката, повторный запуск после ошибки сохранения и два независимых SDK. Состав библиотек зависит от установленных наборов. Для практической проверки используйте [пример с четырьмя средами](../../tests/native-code-mode/kit/examples/prepare-bill.py).

SHA-256 файла SHA256SUMS.txt после восстановления — `861f72b3e7eed0cec01f5912eb4955e3ed4e467a76c963648e0a409d0ff1dbd9`.

SHA-256 файла Native-Code-Mode-1.0.20.zip — `537d8c341e6f3222d8fb69d7756d075be849d39b7d5785f813e144e2b75ebf71`.

# Google AI Search через ImageGen

Рецепт `google-ai-search-image` передаёт запрос локальному мосту Google AI Mode. Расширение открывает временную вкладку в выбранном сеансе Google, включает «Холст», возвращает сгенерированный файл и закрывает вкладку. Во встроенном браузере Codex временная вкладка открывается активной, если хост запрещает фоновое открытие.

### Установка и обновление

Для чистой установки понадобятся Git и uv. Скачайте [поправку для расширения](google-ai-mode-extension.patch), [программу запуска моста](run-google-image-relay.py) и [установщик задачи Windows](Install-GoogleImageRelayTask.ps1). Сохраните два файла запуска в одной постоянной папке и подставьте абсолютные пути в командах PowerShell.

```powershell
git clone https://github.com/timoncool/google-ai-mode-mcp.git
Set-Location google-ai-mode-mcp
git checkout --detach cc033fd4f5bb9f3862800ca06f0ee11eac529418
git apply --check "C:/Downloads/google-ai-mode-extension.patch"
git apply "C:/Downloads/google-ai-mode-extension.patch"
uv sync --locked --project server
$state = "C:/ImageGen-data/google-relay"
New-Item -ItemType Directory -Path $state -Force | Out-Null
& "C:/ImageGen-tools/Install-GoogleImageRelayTask.ps1" -Upstream (Resolve-Path server).Path -StateDir $state
```

Для обновления старой поправки проще применить новую к чистой копии закреплённой версии. Затем загрузите её папку `extension` в Chromium-браузере с открытым сеансом Google. Если вы обновили файлы в уже загруженной папке, нажмите «Перезагрузить» у расширения. Эти действия нужны при установке и обновлении расширения. Плагин Codex устанавливается отдельно и использует выбранный браузерный профиль.

Установщик запускает мост сразу и регистрирует его запуск при входе текущего пользователя Windows. Мост слушает только `127.0.0.1`. Для ручного запуска из терминала используйте `uv run --locked --project server python "C:/ImageGen-tools/run-google-image-relay.py" --upstream (Resolve-Path server).Path` при остановленной задаче.

Укажите `http://127.0.0.1:15551` в параметрах расширения. Если окно расширения показывает `Failed to fetch`, проверьте ответ моста без генерации. При недоступном порте запустите задачу `ImageGen Google AI Mode 15551 …` и проверьте `relay-15551.log` в выбранной папке состояния.

```powershell
Invoke-RestMethod http://127.0.0.1:15551/health
```

HTTP 200 означает, что мост запущен. При `extension_connected: false` проверьте, что выбранный браузер открыт и в настройках расширения указан этот адрес. Когда расширение подключится, поле станет `true`. После подключения достаточно одного запроса к `google-ai-search-image` с `brief` и `out`. Для первого вызова задайте абсолютный `workdir` рабочей папки чата, если инструмент ещё не сообщает о настроенной папке вывода. Уже открытый Codex может унаследовать старое окружение Windows. Явный `workdir` действует сразу.

Расширение продолжает захват в той же временной вкладке после навигации «Холста», отличает новые результаты от уже видимых изображений и повторяет загрузку файла при временном сбое. Готовый файл передаётся сразу после проверки. `canvas_image_not_found` и `canvas_image_fetch_failed` показывают, на каком этапе остановился захват. Сбой захвата может произойти после успешной генерации на стороне Google.

Код исходного расширения распространяется по лицензии MIT. [Лицензия](google-ai-mode-upstream-LICENSE.txt)

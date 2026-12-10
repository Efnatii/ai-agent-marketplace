# Efnatii AI Agent Marketplace

Публичный каталог плагинов для Codex.

## Подключение

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin marketplace list
```

Для обновления запустите `codex plugin marketplace upgrade efnatii-ai-agent-marketplace`.

## Антислоп

«Антислоп» помогает редактировать тексты и проверять смысл, данные и инженерные артефакты. Сборка `2.0.0-public.1` включает модули для точечной правки, переводов, протоколов, интерфейсов, таблиц и электрических схем. В комплекте есть карточки исследований и локальный поиск по библиографии.

```sh
codex plugin add anti-slop@efnatii-ai-agent-marketplace
```

В чате Codex вызовите `$anti-slop:anti-slop` и укажите текст или файл, нужное действие и детали, которые важно сохранить.

## Добавление плагина

Поместите пакет плагина в `plugins/<имя>/` и добавьте запись в `.agents/plugins/marketplace.json`. Укажите путь от корня репозитория, например `./plugins/<имя>`. [Формат каталога Codex](https://developers.openai.com/plugins/build/plugins#marketplace-metadata)

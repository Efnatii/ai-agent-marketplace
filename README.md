# Efnatii AI Agent Marketplace

Публичный каталог плагинов для Codex и Claude Code. Список плагинов пока пуст. Каталог можно подключить сейчас и обновить после первой публикации.

## Codex

```sh
codex plugin marketplace add Efnatii/ai-agent-marketplace
codex plugin marketplace list
```

Для обновления запустите `codex plugin marketplace upgrade efnatii-ai-agent-marketplace`.

## Claude Code

```sh
claude plugin marketplace add Efnatii/ai-agent-marketplace
claude plugin marketplace list
```

В открытой сессии Claude Code можно ввести `/plugin marketplace add Efnatii/ai-agent-marketplace`. Для обновления из терминала используйте `claude plugin marketplace update efnatii-ai-agent-marketplace`.

## Добавление плагина

Поместите пакет плагина в `plugins/<имя>/` и добавьте запись в каталог каждого клиента, который он поддерживает. Для плагинов этого репозитория оба каталога используют пути от его корня, например `./plugins/<имя>`.

- [Формат каталога Codex](https://developers.openai.com/plugins/build/plugins#marketplace-metadata) описывает записи в `.agents/plugins/marketplace.json`.
- [Формат каталога Claude Code](https://code.claude.com/docs/en/plugins/create-marketplace#add-plugin-entries) описывает записи в `.claude-plugin/marketplace.json`.

---
name: native-recipe
description: >-
  Повторяемый сценарий Code Mode или расчёт Native с именованными параметрами и контрольным примером.
---

# Сохранить рецепт

Вход Native — `native_js.js`. В Code Mode используй `tools.mcp__native_js__js`. В `title` укажи суть действия.

Поищи подходящие варианты через `op:"recipe.search", inputs:{query:"ведомость"}` в разрешённой области. Если условия меняются между двумя примерами, получи шаблон `recipe.parameters` с `before` и `after`. Проверь обе подстановки. Пример параметризации суммы столбца приведён ниже.

```json
{"op":"recipe.save","inputs":{"name":"pieces","steps":[{"id":"n","op":"sum","inputs":{"rows":{"$param":"items"},"field":"qty"}}],"tests":[{"params":{"items":[{"qty":2},{"qty":3}]},"expected":"5"}]}}
```

Для запуска передай `recipe.run` с `ref` и `params`. Вложенные зависимости указывай как словарь имени и хеша. После изменений используй `recipe.test` с `dependents:true`. Связи с MCP передаются как `binding` с явными функциями в `flow.recipe`. Отдельно проверь реальный MCP. Подробности есть в [справке](../native-execution/references/workbench.md).

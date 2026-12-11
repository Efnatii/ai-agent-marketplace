import assert from "node:assert/strict";
import { test } from "node:test";

const activeOnly = new Error("extension-created tabs must be active");
const scenario = {
  permission: false,
  failure: null,
  calls: [],
};
globalThis.chrome = {
  alarms: { create: () => {}, onAlarm: { addListener: () => {} } },
  runtime: {
    onStartup: { addListener: () => {} },
    onInstalled: { addListener: () => {} },
  },
  storage: {
    onChanged: { addListener: () => {} },
    local: { get: async key => {
      assert.equal(key, "allowActiveTab");
      return { allowActiveTab: scenario.permission };
    } },
  },
  tabs: { create: async ({ active }) => {
    scenario.calls.push(active);
    if (!active && scenario.failure) throw scenario.failure;
    return { id: 1, active };
  } },
};

const url = "https://www.google.com/search?q=Python";
const { openSearchTab } = await import("../plugins/google-search/extension/worker.mjs");

test("regular Chromium still uses an inactive tab", async () => {
  Object.assign(scenario, { permission: true, failure: null, calls: [] });
  assert.equal((await openSearchTab(url)).active, false);
  assert.deepEqual(scenario.calls, [false]);
});

test("an active-only browser retries only after opt-in", async () => {
  Object.assign(scenario, { permission: false, failure: activeOnly, calls: [] });
  await assert.rejects(() => openSearchTab(url), activeOnly);
  assert.deepEqual(scenario.calls, [false]);
  Object.assign(scenario, { permission: true, calls: [] });
  assert.equal((await openSearchTab(url)).active, true);
  assert.deepEqual(scenario.calls, [false, true]);
});

test("other tab creation failures cannot activate a tab", async () => {
  const failure = new Error("tab creation denied by browser policy");
  Object.assign(scenario, { permission: true, failure, calls: [] });
  await assert.rejects(() => openSearchTab(url), failure);
  assert.deepEqual(scenario.calls, [false]);
});

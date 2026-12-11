import assert from "node:assert/strict";
import { test } from "node:test";
import { bridgeJob } from "../plugins/google-search/bridge-contract.mjs";
import { parsePage } from "../plugins/google-search/direct.mjs";
import { localEndpoint } from "../plugins/google-search/bridge-contract.mjs";

const activeOnly = new Error("extension-created tabs must be active");
const scenario = {
  failure: null,
  calls: [],
};
globalThis.chrome = {
  alarms: { create: () => {}, onAlarm: { addListener: () => {} } },
  runtime: {
    onStartup: { addListener: () => {} },
    onInstalled: { addListener: () => {} },
    onMessage: { addListener: () => {} },
  },
  storage: {
    onChanged: { addListener: () => {} },
    local: { get: async () => { throw new Error("Background polling is outside these tab tests"); } },
  },
  tabs: { create: async ({ active }) => {
    scenario.calls.push(active);
    if (!active && scenario.failure) throw scenario.failure;
    return { id: 1, active };
  } },
};

const url = "https://www.google.com/search?q=Python";
const { openSearchTab, search } = await import("../plugins/google-search/extension/worker.mjs");
const { watchTabs } = await import("../plugins/google-search/extension/hidden-search.mjs");

test("regular Chromium still uses an inactive tab", async () => {
  Object.assign(scenario, { failure: null, calls: [] });
  assert.equal((await openSearchTab(url)).active, false);
  assert.deepEqual(scenario.calls, [false]);
});

test("strict hidden search reads results through an existing tab without creating one", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  const yandex = "https://yandex.ru/search/?text=Python";
  chrome.storage.local.get = async () => ({});
  const original = { id: 8, url: "https://yandex.ru/" };
  const listeners = new Set();
  chrome.tabs.query = async () => [original];
  chrome.tabs.onCreated = { addListener: listener => listeners.add(listener),
    removeListener: listener => listeners.delete(listener) };
  const calls = [];
  chrome.scripting = { async executeScript({ target, func, args }) {
    calls.push(func.name);
    assert.equal(target.tabId, original.id);
    if (func.name === "loadDocument") return [{ result: { html: "<html></html>", address: args[0] } }];
    return [{ result: { status: "ok", location: yandex, results: [{ url: "https://www.python.org/" }] } }];
  } };
  const actual = await search({ provider: "yandex-search", mode: "web", url: yandex, visibility: "hidden", limit: 1 });
  assert.deepEqual(actual, { status: "ok", visibility: "hidden", hidden_transport: "existing_tab",
    results: [{ url: "https://www.python.org/" }], tab_check: { created: 0, new_tabs: 0 } });
  assert.deepEqual(calls, ["loadDocument", "extractResults"]);
  assert.deepEqual(scenario.calls, []);
  assert.equal(listeners.size, 0);
  const transient = await watchTabs(async () => {
    for (const listener of listeners) listener({ id: 9 });
    return {};
  });
  assert.deepEqual(transient.tab_check, { created: 1, new_tabs: 0 });
});

test("automatic requests match ImageGen when active tabs are required", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  assert.equal((await openSearchTab(url)).active, true);
  assert.deepEqual(scenario.calls, [false, true]);
});

test("visible requests and automatic AI Mode open an active tab", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  assert.equal((await openSearchTab(url, "visible")).active, true);
  assert.equal((await openSearchTab(url, "auto", true)).active, true);
  assert.deepEqual(scenario.calls, [true, true]);
});

test("other tab creation failures cannot activate a tab", async () => {
  const failure = new Error("tab creation denied by browser policy");
  Object.assign(scenario, { failure, calls: [] });
  await assert.rejects(() => openSearchTab(url), failure);
  assert.deepEqual(scenario.calls, [false]);
});

test("the relay scopes visibility and account selection to valid search jobs", () => {
  const google = { provider: "google-search", mode: "web", url, limit: 2 };
  const yandex = { provider: "yandex-search", mode: "web", url: "https://yandex.ru/search/?text=Python", limit: 2 };
  assert.equal(bridgeJob({ ...google, visibility: "hidden", google_account: 2 }), true);
  assert.equal(bridgeJob({ ...google, visibility: "invisible" }), false);
  assert.equal(bridgeJob({ ...google, google_account: 12 }), false);
  assert.equal(bridgeJob({ ...yandex, visibility: "visible", google_account: 0 }), false);
  assert.equal(bridgeJob({ ...google, yandex_account: 1 }), false);
  assert.equal(bridgeJob({ ...yandex, yandex_account: 1 }), true);
  assert.equal(bridgeJob({ ...yandex, visibility: "direct" }), false);
});

test("Yandex ad redirects cannot occupy the organic result limit", () => {
  const page = '<div class="serp-item"><a href="https://yabs.yandex.ru/count/ad"><h2>Промо</h2></a></div>' +
    '<div class="serp-item"><a href="https://docs.python.org/"><h2>Документация</h2></a></div>';
  const result = parsePage("web", 1, page, "https://yandex.ru/search/?text=Python");
  assert.equal(result.results[0].url, "https://docs.python.org/");
});

test("settings only permit a loopback bridge and valid port", () => {
  assert.equal(localEndpoint("http://127.0.0.1:15552/"), "http://127.0.0.1:15552");
  for (const address of ["https://example.test", "http://127.0.0.1:65536", "http://127.0.0.1:3000/path"]) {
    assert.equal(localEndpoint(address), null);
  }
});

test("chat cannot send a prompt to a substituted origin or URL", () => {
  const job = { provider: "google-search", mode: "chat", url: "https://gemini.google.com/app", prompt: "test", limit: 1 };
  assert.equal(bridgeJob(job), true);
  assert.equal(bridgeJob({ ...job, url: "https://gemini.google.com/app?redirect=example.test" }), false);
  assert.equal(bridgeJob({ ...job, url: "https://alice.yandex.ru/" }), false);
  assert.equal(bridgeJob({ ...job, prompt: "" }), false);
});

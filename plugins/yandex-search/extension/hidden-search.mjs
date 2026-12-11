import { allowedPage } from "./bridge-contract.mjs";
import { extractResults } from "./serp-dom.mjs";

const searchHosts = ["https://www.google.com/*", "https://news.google.com/*", "https://yandex.ru/*",
  "https://www.yandex.ru/*", "https://yandex.com/*", "https://www.yandex.com/*", "https://ya.ru/*"];
let creating;

async function loadDocument(url) {
  const response = await fetch(url, { credentials: "include", signal: AbortSignal.timeout(8500) });
  if ([403, 429].includes(response.status)) return { status: "blocked", address: response.url };
  if (!response.ok) return { status: "unavailable", address: response.url };
  const reader = response.body?.getReader();
  if (!reader) return { status: "unavailable", address: response.url };
  const decoder = new TextDecoder();
  const parts = [];
  let bytes = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > 8_000_000) return { status: "layout_unrecognized", address: response.url };
      parts.push(decoder.decode(value, { stream: true }));
    }
    parts.push(decoder.decode());
    return { html: parts.join(""), address: response.url };
  } finally {
    await reader.cancel().catch(() => {});
  }
}

async function getTabs(patterns) {
  try { return await chrome.tabs.query(patterns ? { url: patterns } : {}); }
  catch { return undefined; }
}

async function getDocument(url) {
  const origin = new URL(url).origin;
  const [sameOrigin] = await getTabs(`${origin}/*`) ?? [];
  if (sameOrigin) {
    try {
      const [packet] = await chrome.scripting.executeScript({ target: { tabId: sameOrigin.id },
        func: loadDocument, args: [url] });
      if (packet?.result) return packet.result;
    } catch {}
  }
  try { return await loadDocument(url); }
  catch { return { status: "unavailable" }; }
}

async function ensureOffscreen() {
  if (typeof chrome.offscreen?.createDocument !== "function") return false;
  creating ??= (async () => {
    const url = chrome.runtime.getURL("offscreen.html");
    const contexts = await chrome.runtime.getContexts({ contextTypes: ["OFFSCREEN_DOCUMENT"], documentUrls: [url] });
    if (!contexts.length) await chrome.offscreen.createDocument({
      url: "offscreen.html",
      reasons: ["DOM_PARSER"],
      justification: "Read a search response without opening a browser tab",
    });
    return true;
  })().catch(() => false).finally(() => { creating = undefined; });
  return creating;
}

export async function searchWithoutTab(job, url) {
  const page = await getDocument(url);
  if (page.status) return { status: page.status, results: [] };
  if (!allowedPage(job.provider, page.address)) return { status: "unavailable", results: [] };
  const args = [job.mode, job.limit, page.html, page.address];
  if (await ensureOffscreen()) {
    try {
      const result = await chrome.runtime.sendMessage({ target: "search-offscreen", provider: job.provider,
        mode: job.mode, limit: job.limit, address: page.address, html: page.html });
      if (result) return { ...result, hidden_transport: "offscreen" };
    } catch {}
  }
  const [existing] = await getTabs(searchHosts) ?? [];
  if (existing) {
    try {
      const [packet] = await chrome.scripting.executeScript({
        target: { tabId: existing.id }, func: extractResults, args,
      });
      if (packet?.result) return { ...packet.result, hidden_transport: "existing_tab" };
    } catch {}
  }
  return { status: "hidden_parser_unavailable", results: [] };
}

export async function watchTabs(run) {
  const onCreated = chrome.tabs.onCreated;
  let created = 0;
  const count = () => { created++; };
  const observed = typeof onCreated?.addListener === "function";
  if (observed) onCreated.addListener(count);
  try {
    const before = await getTabs();
    const result = await run();
    const after = await getTabs();
    const oldIds = new Set(before?.map(tab => tab.id));
    const newTabs = before && after ? after.filter(tab => !oldIds.has(tab.id)).length : undefined;
    return { ...result, tab_check: {
      ...(observed ? { created } : {}), ...(newTabs === undefined ? {} : { new_tabs: newTabs }),
    } };
  } finally {
    if (observed) onCreated.removeListener(count);
  }
}

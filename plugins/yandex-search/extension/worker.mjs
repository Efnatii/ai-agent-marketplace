import { allowedPage, bridgeJob, defaultPort, protocolVersion } from "./bridge-contract.mjs";
import { isolatedPeer } from "./isolated-profile.mjs";
import { extractResults } from "./serp-dom.mjs";

const endpoint = `http://127.0.0.1:${defaultPort}`;
const watch = "search-bridge-poll";
let running = false;
let busy = false;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function post(path, value) {
  const response = await fetch(endpoint + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(value),
    signal: AbortSignal.timeout(2500),
    redirect: "error",
  });
  if (!response.ok) throw new Error("bridge_http");
  const result = await response.json();
  if (result.protocol !== protocolVersion) throw new Error("bridge_protocol");
  return result;
}

export async function openSearchTab(url) {
  try {
    return await chrome.tabs.create({ url, active: false });
  } catch (error) {
    if (!String(error?.message ?? error).includes("extension-created tabs must be active")) throw error;
    const { allowActiveTab } = await chrome.storage.local.get("allowActiveTab");
    if (allowActiveTab !== true) throw error;
    return chrome.tabs.create({ url, active: true });
  }
}

async function searchTab(job) {
  if (!bridgeJob(job)) return { status: "unavailable", results: [] };
  let tab;
  try {
    tab = await openSearchTab(job.url);
  } catch {
    return { status: "browser_tab_denied", results: [] };
  }
  try {
    const deadline = Date.now() + 23500;
    let view;
    while (Date.now() < deadline) {
      await sleep(450);
      let current;
      try { current = await chrome.tabs.get(tab.id); }
      catch { return { status: "unavailable", results: [] }; }
      if (!current.url || !allowedPage(job.provider, current.url)) continue;
      try {
        const [packet] = await chrome.scripting.executeScript({
          target: { tabId: tab.id }, func: extractResults, args: [job.mode, job.limit],
        });
        view = packet?.result;
      } catch {
        continue;
      }
      if (view?.status && allowedPage(job.provider, view.location) && view.status !== "loading") {
        const { location, ...result } = view;
        return result;
      }
    }
    return { status: view ? "layout_unrecognized" : "unavailable", results: [] };
  } finally {
    await chrome.tabs.remove(tab.id).catch(() => {});
  }
}

async function dispatch(peer, job) {
  busy = true;
  try {
    const result = await searchTab(job);
    await post("/extension/result", { peer, id: job.id, result });
  } finally {
    busy = false;
  }
}

async function poll() {
  if (running) return;
  running = true;
  try {
    const { peer: known } = await chrome.storage.local.get("peer");
    const peer = isolatedPeer ?? known ?? crypto.randomUUID();
    if (!isolatedPeer && !known) await chrome.storage.local.set({ peer });
    for (;;) {
      const { enabled } = await chrome.storage.local.get("enabled");
      if (enabled === false) {
        await post("/extension/disconnect", { peer }).catch(() => {});
        break;
      }
      try {
        const { job } = await post("/extension/poll", { peer, busy });
        if (job && !busy) void dispatch(peer, job).catch(() => {});
        await chrome.action.setBadgeText({ text: "ON" });
      } catch {
        await chrome.action.setBadgeText({ text: "" });
      }
      await sleep(1600);
    }
    await chrome.action.setBadgeText({ text: "" });
  } finally {
    running = false;
  }
}

function start() {
  void chrome.alarms.create(watch, { periodInMinutes: 0.5 });
  void poll().catch(() => {});
}
chrome.alarms.onAlarm.addListener(alarm => { if (alarm.name === watch) void poll().catch(() => {}); });
chrome.runtime.onStartup.addListener(start);
chrome.runtime.onInstalled.addListener(start);
chrome.storage.onChanged.addListener(changes => { if (changes.enabled?.newValue === true) start(); });
start();

import { allowedPage, bridgeJob, defaultPort, protocolVersion } from "./bridge-contract.mjs";
import { scanGoogleAccounts } from "./google-accounts.mjs";
import { extractResults } from "./serp-dom.mjs";

const endpoint = `http://127.0.0.1:${defaultPort}`;
const watch = "search-bridge-poll";
let running = false;
let busy = false;
let accountRefresh;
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

const activeOnly = error => String(error?.message ?? error).includes("extension-created tabs must be active");

export async function openSearchTab(url, visibility = "auto", preferVisible = false) {
  if (visibility === "visible" || (visibility === "auto" && preferVisible)) {
    return chrome.tabs.create({ url, active: true });
  }
  try {
    return await chrome.tabs.create({ url, active: false });
  } catch (error) {
    if (visibility === "hidden" || !activeOnly(error)) throw error;
    return chrome.tabs.create({ url, active: true });
  }
}

async function refreshGoogleAccounts(existingTabId) {
  let temporary;
  await chrome.storage.local.set({ googleRefreshStatus: "pending" });
  try {
    const [existing] = existingTabId === undefined
      ? await chrome.tabs.query({ url: "https://www.google.com/*" })
      : [{ id: existingTabId }];
    if (!existing) {
      temporary = await openSearchTab("https://www.google.com/", "auto");
      for (let attempt = 0; attempt < 20; attempt++) {
        const view = await chrome.tabs.get(temporary.id);
        if (view.status === "complete") break;
        await sleep(350);
      }
    }
    const googleAccounts = await scanGoogleAccounts((existing ?? temporary).id);
    if (!googleAccounts.length) {
      await chrome.storage.local.set({ googleRefreshStatus: "empty" });
      return;
    }
    const saved = await chrome.storage.local.get(["googleAccounts", "googleAccount"]);
    const oldSelection = saved.googleAccounts?.find(account => account.index === saved.googleAccount);
    const selected = googleAccounts.find(account => account.email === oldSelection?.email) ?? googleAccounts[0];
    await chrome.storage.local.set({ googleAccounts, googleAccount: selected.index, googleRefreshStatus: "ok" });
  } catch {
    await chrome.storage.local.set({ googleRefreshStatus: "failed" });
  } finally {
    if (temporary) await chrome.tabs.remove(temporary.id).catch(() => {});
  }
}

async function searchTab(job) {
  if (!bridgeJob(job)) return { status: "unavailable", results: [] };
  const url = new URL(job.url);
  let account;
  if (job.provider === "google-search") {
    const { googleAccounts = [], googleAccount } = await chrome.storage.local.get(["googleAccounts", "googleAccount"]);
    account = job.google_account ?? googleAccount;
    if (account !== undefined && !googleAccounts.some(profile => profile.index === account)) {
      return { status: "google_account_unavailable", results: [] };
    }
    if (account !== undefined) url.searchParams.set("authuser", String(account));
  }
  const visibility = job.visibility ?? "auto";
  let tab;
  try {
    tab = await openSearchTab(url.href, visibility, job.mode === "ai_mode");
  } catch (error) {
    const status = visibility === "hidden" && activeOnly(error) ? "background_tab_unsupported" : "browser_tab_denied";
    return { status, results: [] };
  }
  try {
    const deadline = Date.now() + (job.mode === "ai_mode" ? 43500 : 23500);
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
        return { ...result, visibility: tab.active ? "visible" : "hidden",
          ...(account === undefined ? {} : { google_account: account }) };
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
    const peer = known ?? crypto.randomUUID();
    if (!known) await chrome.storage.local.set({ peer });
    for (;;) {
      const { enabled, googleAccounts = [], googleAccount } =
        await chrome.storage.local.get(["enabled", "googleAccounts", "googleAccount"]);
      if (enabled === false) {
        await post("/extension/disconnect", { peer }).catch(() => {});
        break;
      }
      try {
        const { job } = await post("/extension/poll", { peer, busy: busy || Boolean(accountRefresh),
          extensionVersion: chrome.runtime.getManifest().version,
          googleAccounts: googleAccounts.map(account => account.index), googleAccount });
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
function beginAccountRefresh(existingTabId) {
  accountRefresh ??= refreshGoogleAccounts(existingTabId).finally(() => { accountRefresh = undefined; });
  return accountRefresh;
}

async function discoverFromOpenTab() {
  const { enabled, googleRefreshStatus } = await chrome.storage.local.get(["enabled", "googleRefreshStatus"]);
  if (googleRefreshStatus === "pending") await chrome.storage.local.set({ googleRefreshStatus: "failed" });
  if (enabled === false || (googleRefreshStatus && googleRefreshStatus !== "pending")) return;
  const [existing] = await chrome.tabs.query({ url: "https://www.google.com/*" });
  if (existing && !busy) await beginAccountRefresh(existing.id);
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message?.type !== "refresh-google-accounts" || sender.id !== chrome.runtime.id) return;
  if (busy) {
    reply({ accepted: false });
    return;
  }
  void beginAccountRefresh().catch(() => {});
  reply({ accepted: true });
});
start();
void discoverFromOpenTab().catch(() => {});

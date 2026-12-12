import { tabOperations, closeTemporary } from "./tab-operations.mjs";
import { runRendered, resolveOffers } from "./rendered.mjs?v=1.8.0";
import { allowedPage, bridgeJob, isAssistant, localEndpoint, protocolVersion } from "./bridge-contract.mjs";
import { readerVersion, refreshYandexAccounts } from "./yandex-accounts.mjs?v=1.8.0";
import { chatTarget, saveConversation } from "./assistant.mjs?v=1.8.0";
import { scanGoogleAccounts } from "./google-accounts.mjs?v=1.8.0";
import { searchWithoutTab, watchTabs, readPatentTab, needsThumbnails } from "./hidden-search.mjs?v=1.8.0";
import { extractResults } from "./serp-dom.mjs?v=1.8.0";

let endpoint = localEndpoint();
const watch = "search-bridge-poll";
let running = false;
let busy = false;
let accountRefresh;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function post(path, value, target = endpoint) {
  const response = await fetch(target + path, {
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

export async function openSearchTab(url, visibility = "auto", preferVisible = false, io = tabOperations()) {
  if (visibility === "visible" || (visibility === "auto" && preferVisible)) {
    return io.create({ url, active: true });
  }
  try {
    return await io.create({ url, active: false });
  } catch (error) {
    if (visibility === "hidden" || !activeOnly(error)) throw error;
    return io.create({ url, active: true });
  }
}

async function refreshGoogleAccounts(existingTabId) {
  const io = tabOperations();
  let temporary;
  await chrome.storage.local.set({ googleRefreshStatus: "pending" });
  try {
    const [existing] = existingTabId === undefined
      ? await io.query({ url: "https://www.google.com/*" })
      : [{ id: existingTabId }];
    if (!existing) temporary = await openSearchTab("https://www.google.com/", "auto", false, io);
    const tabId = (existing ?? temporary).id;
    // A created tab can be returned before it is registered, or temporarily
    // host the previous document. Retry only the readiness check, never the scan.
    let ready = false, retriedLoad = false;
    for (let attempt = 0; attempt < 20; attempt++) {
      io.check();
      if (attempt) await sleep(350);
      const view = await io.get(tabId).catch(() => undefined);
      if (!view?.url || view.status !== "complete" || !view.url.startsWith("https://www.google.com/")) continue;
      try {
        const check = await io.execute({target:{tabId},
          func: () => location.origin === "https://www.google.com" && document.readyState === "complete" && Boolean(document.body),
        });
        if (check?.[0]?.result === true) { ready = true; break; }
      } catch (error) {
        // A temporary tab can finish on a browser network error. Recover only
        // this initial navigation, before any probe and never on a user's tab.
        if (/showing error page/iu.test(error?.message ?? "")) {
          if (!temporary || retriedLoad || view.url !== "https://www.google.com/") throw error;
          retriedLoad = true;
          await io.update(tabId, { url: view.url });
        }
      }
    }
    if (!ready) throw new Error("google_page_unavailable");
    const googleAccounts = await io.run(() => scanGoogleAccounts(tabId));
    if (!Array.isArray(googleAccounts)) {
      await chrome.storage.local.set({ googleRefreshStatus: googleAccounts.status === "blocked" ? "blocked" : "failed" });
      return;
    }
    if (!googleAccounts.length) {
      await chrome.storage.local.set({ googleAccounts: [], googleAccount: null, googleRefreshStatus: "empty" });
      return;
    }
    const saved = await chrome.storage.local.get(["googleAccounts", "googleAccount"]);
    const oldSelection = saved.googleAccounts?.find(account => account.index === saved.googleAccount);
    const selected = googleAccounts.find(account => account.email === oldSelection?.email) ?? googleAccounts[0];
    await chrome.storage.local.set({ googleAccounts, googleAccount: selected.index, googleRefreshStatus: "ok" });
  } catch {
    await chrome.storage.local.set({ googleRefreshStatus: "failed" });
  } finally {
    await closeTemporary(temporary?.id);
  }
}

async function searchTab(job, url, visibility) {
  const io = tabOperations(isAssistant(job.mode) ? 53500 : job.mode === "news" ? 38000 : 29000);
  let tab;
  try {
    tab = await openSearchTab(url.href, visibility, isAssistant(job.mode), io);
  } catch {
    return { status: "browser_tab_denied", results: [] };
  }
  const actualVisibility = tab.active ? "visible" : "hidden";
  try {
    const wait = job.mode === "ai_mode" ? 11500 : ["news","chat","patents"].includes(job.mode) ? 9500 :
      job.mode === "shopping" ? 19500 : 23500;
    const deadline = Math.min(io.end, Date.now() + wait);
    let view, retriedLoad = false, firstTiles;
    while (Date.now() < deadline) {
      await sleep(450);
      let current;
      try { current = await io.get(tab.id); }
      catch {
        // No page interaction has happened yet. A host may register the tab late.
        if (Date.now() + 450 < deadline) continue;
        return { status: "unavailable", results: [], visibility: actualVisibility };
      }
      if (!current.url || !allowedPage(job.provider, current.url)) continue;
      if (current.status === "complete" && current.url === url.href && job.mode !== "chat" &&
          job.mode !== "ai_mode" && !retriedLoad && !view) {
        try {
          const [probe] = await io.execute({target:{tabId:tab.id},
            func:()=>Boolean(document.body)});
          if (!probe?.result) continue;
        } catch (error) {
          if (/showing error page/iu.test(error?.message ?? "")) {
            retriedLoad = true;
            await io.update(tab.id, {url:url.href});
          }
          continue;
        }
      }
      if (job.mode === "chat" || job.mode === "ai_mode") {
        if (new URL(current.url).origin !== url.origin) {
          return { status: "sign_in_required", results: [], visibility: actualVisibility };
        }
        if (current.status !== "complete") continue;
        // A temporary tab can complete on a browser network error. Only reload
        // before any action, on that specific error, and only at the intended URL.
        let ready;
        try {
          [ready] = await io.execute({target:{tabId:tab.id},
            func: () => document.readyState === "complete" && Boolean(document.body)});
        } catch (error) {
          if (!retriedLoad && current.url === url.href && /showing error page/iu.test(error?.message ?? "")) {
            retriedLoad = true;
            await io.update(tab.id, {url:url.href});
          }
          continue;
        }
        if (!ready?.result) continue;
        try {
          const execute = async (func,args) => (await io.execute({
            target:{tabId:tab.id}, func, args,
          }))[0]?.result;
          const answer = await runRendered(execute,job,url.href);
          return { ...answer, visibility: actualVisibility };
        } catch {
          // A send may already have occurred. Retrying here could duplicate a prompt.
          return { status: "unavailable", results: [], visibility: actualVisibility };
        }
      }
      try {
        const [packet] = await io.execute({
          target: { tabId: tab.id }, func: extractResults, args: [job.mode, job.limit],
        });
        view = packet?.result;
      } catch {
        continue;
      }
      if (view?.status && allowedPage(job.provider, view.location) && view.status !== "loading") {
        if (needsThumbnails(job, view)) {
          firstTiles ??= Date.now();
          if (Date.now() - firstTiles < 3200 && deadline - Date.now() > 600) continue;
        }
        if (job.mode === "shopping" && view.status === "ok" && view.results.some(row=>!row.url && row.merchant)) {
          const packet = await io.execute({target:{tabId:tab.id},func:resolveOffers,
            args:[view.results]}).catch(()=>[]);
          view.results = packet[0]?.result ?? view.results;
        }
        return { ...view, visibility: actualVisibility };
      }
    }
    if (job.mode === "patents" && view?.status === "loading" && actualVisibility === "visible" &&
        new URL(view.location).origin === url.origin) {
      return { ...await io.run(() => readPatentTab(tab.id, url, job.limit)), visibility: actualVisibility };
    }
    const status = view && job.mode === "ai_overview" ? "ai_answer_unavailable" :
      view ? "layout_unrecognized" : "unavailable";
    return { status, results: [], visibility: actualVisibility };
  } finally {
    await closeTemporary(tab?.id);
  }
}

async function searchNewsFeed(job, url, result) {
  if (!["loading", "layout_unrecognized", "unavailable", "hidden_parser_unavailable", "javascript_required", "hidden_render_unavailable"].includes(result.status)) {
    return result;
  }
  const locale = new Intl.Locale(url.searchParams.get("hl") || navigator.language || "en-US");
  const language = locale.language;
  const country = (url.searchParams.get("gl") || locale.maximize().region || "US").toUpperCase();
  const feed = new URL("https://news.google.com/rss/search");
  feed.search = new URLSearchParams({
    q: url.searchParams.get("q"), hl: `${language}-${country}`, gl: country, ceid: `${country}:${language}`,
  });
  const news = await searchWithoutTab(job, feed.href);
  if (news.status === "ok") return { ...news, visibility: result.visibility };
  return result;
}

export async function search(job) {
  if (!bridgeJob(job)) return { status: "unavailable", results: [] };
  if (job.mode === "refresh_accounts") {
    if (job.provider === "yandex-search" && job.account_visibility === "hidden") {
      return watchTabs(async () => {
        if (!await refreshYandexAccounts(job.yandex_account, undefined, true)) {
          return {status:"yandex_account_unavailable", visibility:"hidden", results:[], refresh_status:"switch_required"};
        }
        return { ...await accountResult(false), visibility:"hidden" };
      });
    }
    const google = job.provider === "google-search";
    if (google) await refreshGoogleAccounts();
    else if (!await refreshYandexAccounts(job.yandex_account)) {
      return {status:"yandex_account_unavailable", results:[], refresh_status:"switch_required"};
    }
    return accountResult(google);
  }
  let url = new URL(job.url);
  let account;
  let expectedProfile;
  let profileRows;
  if (job.provider === "google-search") {
    const { googleAccounts = [], googleAccount, googleRefreshStatus } =
      await chrome.storage.local.get(["googleAccounts", "googleAccount", "googleRefreshStatus"]);
    account = job.google_account ?? googleAccount ?? undefined;
    if (account !== undefined && ["blocked","failed","pending"].includes(googleRefreshStatus)) {
      return { status: googleRefreshStatus === "blocked" ? "blocked" : "google_account_unavailable", results: [] };
    }
    expectedProfile = googleAccounts.find(profile => profile.index === account)?.email?.toLowerCase();
    if (account !== undefined && !googleAccounts.some(profile => profile.index === account)) {
      return { status: "google_account_unavailable", results: [] };
    }
  } else {
    const { yandexAccounts = [], yandexAccount, yandexRefreshStatus } =
      await chrome.storage.local.get(["yandexAccounts", "yandexAccount", "yandexRefreshStatus"]);
    account = job.yandex_account ?? yandexAccount ?? undefined;
    profileRows = yandexAccounts;
    expectedProfile = yandexAccounts.find(profile => profile.index === account)?.login?.toLowerCase();
    if (account !== undefined) {
      if (!yandexAccounts.some(profile => profile.index === account)) {
        return { status: "yandex_account_unavailable", results: [] };
      }
      if (account !== yandexAccount || yandexRefreshStatus !== "ok") {
        return { status: "yandex_switch_required", results: [] };
      }
    }
  }
  if (job.mode === "chat" || job.mode === "ai_mode") {
    job = { ...job, expectedProfile };
    url = await chatTarget(job, account, expectedProfile);
    if (!url) return { status: "conversation_unavailable", results: [] };
  }
  if (job.provider === "google-search" && account !== undefined) url.searchParams.set("authuser", String(account));
  const preference = !job.visibility || job.visibility === "auto"
    ? (await chrome.storage.local.get("visibility")).visibility ?? "auto" : job.visibility;
  const interactive = isAssistant(job.mode) ||
    (job.provider === "google-search" && ["maps", "shopping", "lens"].includes(job.mode));
  const visibility = preference === "auto" ? (interactive ? "visible" : "hidden") : preference;
  if (visibility === "direct") return { status: "unavailable", results: [] };
  const run = async () => {
    let response = visibility === "hidden"
      ? { ...await searchWithoutTab(job, url.href), visibility }
      : await searchTab(job, url, visibility);
    if (job.mode === "news") response = await searchNewsFeed(job, url, response);
    const { location, ...result } = response;
    let { localProfile } = result;
    delete result.localProfile;
    if (profileRows && localProfile?.startsWith("@yapic:")) {
      const matching = profileRows.filter(row => row.avatar === localProfile.slice(7));
      localProfile = matching.length === 1 ? matching[0].login : undefined;
    }
    if (localProfile && expectedProfile) {
      if (localProfile !== expectedProfile) {
        return { status: job.provider === "google-search" ? "google_account_mismatch" : "yandex_switch_required",
          visibility: result.visibility, results: [] };
      }
      result.account_verified = true;
    }
    if (["chat","ai_mode"].includes(job.mode) && result.status === "ok" && location) {
      result.conversation_id = await saveConversation(job, account, location, expectedProfile);
    }
    if (result.status === "loading") result.status = "layout_unrecognized";
    const key = job.provider === "google-search" ? "google_account" : "yandex_account";
    return { ...result, ...(account === undefined ? {} : { [key]: account }) };
  };
  return visibility === "hidden" ? watchTabs(run) : run();
}

async function accountResult(google) {
  const prefix = google ? "google" : "yandex";
  const key = prefix + "RefreshStatus";
  const state = await chrome.storage.local.get([key, prefix + "Accounts", prefix + "Account"]);
  const accounts = (state[prefix + "Accounts"] ?? []).map(row => row.index);
  return { status: state[key] === "ok" ? "ok" : state[key] === "empty" ? "no_results" :
    state[key] === "blocked" ? "blocked" : "unavailable",
    results: [], accounts, current_account: state[prefix + "Account"], refresh_status: state[key] };
}

async function dispatch(peer, job, target) {
  busy = true;
  try {
    const result = await search(job).catch(() => ({ status: "unavailable", results: [] }));
    await post("/extension/result", { peer, id: job.id, result }, target);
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
      const { enabled, googleAccounts = [], googleAccount, googleRefreshStatus, yandexAccounts = [], yandexAccount, yandexRefreshStatus,
        endpoint: savedEndpoint, visibility = "auto" } = await chrome.storage.local.get([
          "enabled", "googleAccounts", "googleAccount", "googleRefreshStatus", "yandexAccounts", "yandexAccount", "yandexRefreshStatus",
          "endpoint", "visibility"]);
      const next = localEndpoint(savedEndpoint) ?? localEndpoint();
      if (next !== endpoint) {
        await post("/extension/disconnect", { peer }).catch(() => {});
        endpoint = next;
      }
      if (enabled === false) {
        await post("/extension/disconnect", { peer }).catch(() => {});
        break;
      }
      try {
        const { job } = await post("/extension/poll", { peer, busy: busy || Boolean(accountRefresh),
          extensionVersion: chrome.runtime.getManifest().version, readerVersion,
          googleAccounts: googleAccounts.map(account => account.index),
          googleAccount: googleRefreshStatus === "ok" ? googleAccount : undefined, visibility,
          yandexAccounts: yandexAccounts.map(account => account.index), yandexAccount, yandexRefreshStatus });
        if (job && !busy) void dispatch(peer, job, endpoint).catch(() => {});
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
  const { enabled, googleRefreshStatus, yandexRefreshStatus } = await chrome.storage.local.get(["enabled", "googleRefreshStatus", "yandexRefreshStatus"]);
  if (yandexRefreshStatus === "pending") await chrome.storage.local.set({ yandexRefreshStatus:"failed", yandexAccount:null });
  if (googleRefreshStatus === "pending") await chrome.storage.local.set({ googleRefreshStatus: "failed" });
  if (enabled === false || (googleRefreshStatus && googleRefreshStatus !== "pending")) return;
  const [existing] = await chrome.tabs.query({ url: "https://www.google.com/*" });
  if (existing && !busy) await beginAccountRefresh(existing.id);
}

function handlePopup(message, reply) {
  if (message?.type === "profile-reader-version") {
    reply({ readerVersion });
    return;
  }
  if (!["refresh-google-accounts", "refresh-yandex-accounts", "select-yandex-account"].includes(message?.type)) return;
  if (busy || accountRefresh) {
    reply({ accepted: false });
    return;
  }
  if (message.type === "refresh-google-accounts") void beginAccountRefresh().catch(() => {});
  else accountRefresh = chrome.storage.local.get("visibility").then(({visibility}) =>
    refreshYandexAccounts(message.index, undefined, visibility==="hidden")).finally(() => { accountRefresh = undefined; });
  reply({ accepted: true });
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (sender.id !== chrome.runtime.id || sender.url !== chrome.runtime.getURL("popup.html")) return;
  handlePopup(message, reply);
});
// Chromium can keep an obsolete serviceWorker.controller after an in-place
// upgrade. Only the matching worker listens on this extension-origin channel.
if (typeof ServiceWorkerGlobalScope !== "undefined" && typeof BroadcastChannel !== "undefined") {
  const channel = new BroadcastChannel("search-popup-" + readerVersion);
  channel.onmessage = async event => {
    if (event.origin !== location.origin || !event.data?.requestId || !event.data?.message) return;
    const { requestId, message } = event.data;
    const menus = await chrome.runtime.getContexts({ documentUrls: [chrome.runtime.getURL("popup.html")] });
    if (!menus.some(menu => ["POPUP", "TAB"].includes(menu.contextType))) return;
    handlePopup(message, reply => channel.postMessage({ requestId, reply }));
  };
}
start();
void discoverFromOpenTab().catch(() => {});

import { DOMParser as LocalParser } from "./vendor/linkedom.mjs";
import { allowedPage } from "./bridge-contract.mjs";
import { extractResults } from "./serp-dom.mjs?v=1.8.0";
import { runRendered } from "./rendered.mjs?v=1.8.0";
import { parsePatents, patentRequest } from "./patents.mjs";

const searchHosts = ["https://www.google.com/*", "https://news.google.com/*", "https://yandex.ru/*",
  "https://www.yandex.ru/*", "https://yandex.com/*", "https://www.yandex.com/*", "https://ya.ru/*"];
let creating;

async function loadDocument(url, fromResults = false) {
  if (fromResults && (location.origin !== "https://patents.google.com" || location.pathname !== "/" ||
      document.querySelector("form[action*='/captcha'], #captcha-form") ||
      /^sorry\.{3}/iu.test(document.title) || new URL(url).origin !== location.origin ||
      new URLSearchParams(new URL(url).searchParams.get("url")).get("q") !== new URL(location.href).searchParams.get("q"))) {
    return { status:"unavailable" };
  }
  const response = await fetch(url, { credentials: "include", signal: AbortSignal.timeout(8500),
    ...(fromResults ? {redirect:"error",mode:"same-origin"} : {}) });
  if ([403, 429].includes(response.status)) return { status: "blocked", address: response.url };
  if (response.status === 503 && /(^|\.)google\.com$/u.test(new URL(response.url).hostname) &&
      /text\/html/iu.test(response.headers.get("content-type") ?? "")) {
    const stream = response.body?.getReader();
    const chunk = await stream?.read();
    await stream?.cancel();
    const intro = new TextDecoder().decode(chunk?.value?.subarray(0, 4096));
    if (/<title>\s*Sorry\.{3}|unusual traffic|id=["']captcha-form/iu.test(intro)) {
      return { status: "blocked", address: response.url };
    }
  }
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

// Read the page's public result data inside the already open, visible Patents tab.
export async function readPatentTab(tabId, url, limit) {
  const request = patentRequest(url);
  try {
    const [packet] = await chrome.scripting.executeScript({target:{tabId},func:loadDocument,args:[request,true]});
    const data = packet?.result;
    if (!data || data.status) return {status:data?.status ?? "unavailable",results:[]};
    if (data.address !== request) return {status:"unavailable",results:[]};
    return parsePatents(data.html,limit,Number(url.searchParams.get("page") ?? 0));
  } catch { return {status:"unavailable",results:[]}; }
}

async function getTabs(patterns) {
  try { return await boundedRead(chrome.tabs.query(patterns ? { url: patterns } : {}), 1250); }
  catch { return undefined; }
}

async function getDocument(url) {
  const origin = new URL(url).origin;
  const [sameOrigin] = await getTabs(`${origin}/*`) ?? [];
  if (sameOrigin) {
    try {
      const [packet] = await boundedRead(chrome.scripting.executeScript({ target: { tabId: sameOrigin.id },
        func: loadDocument, args: [url] }),9000);
      if (packet?.result) return packet.result;
    } catch {}
  }
  try { return await loadDocument(url); }
  catch { return { status: "unavailable" }; }
}

async function ensureOffscreen() {
  if (typeof chrome.offscreen?.createDocument !== "function") return false;
  creating ??= (async () => {
    const path = "offscreen.html?v=" + chrome.runtime.getManifest().version;
    const url = chrome.runtime.getURL(path);
    const contexts = await chrome.runtime.getContexts({ contextTypes: ["OFFSCREEN_DOCUMENT"] });
    if (contexts.length && !contexts.some(c=>c.documentUrl === url)) await chrome.offscreen.closeDocument();
    if (!contexts.some(c=>c.documentUrl === url)) await chrome.offscreen.createDocument({
      url: path,
      reasons: ["DOM_PARSER", "IFRAME_SCRIPTING"],
      justification: "Read a search response without opening a browser tab",
    });
    return true;
  })().catch(() => false).finally(() => { creating = undefined; });
  return creating;
}

export function needsThumbnails(job, result) {
  return job.provider === "google-search" && job.mode === "images" && result?.status === "ok" &&
    result.results?.some(row => !row.image_url && !row.thumbnail_url);
}

// Browser pages can suspend their timers. Keep the deadline in the worker.
export async function boundedRead(task, timeout) {
  let timer;
  try {
    return await Promise.race([task, new Promise((_,reject)=>{
      timer = setTimeout(()=>reject(new Error("render_timeout")),timeout);
    })]);
  } finally { clearTimeout(timer); }
}

async function renderedSearch(job, url) {
  const unavailable = { status: "hidden_render_unavailable", results: [] };
  const [tab] = await getTabs(new URL(url).origin + "/*") ?? [];
  if (!tab) {
    if (!["chat", "ai_mode", "shopping"].includes(job.mode) || !await boundedRead(ensureOffscreen(), 2200).catch(() => false)) return unavailable;
    try {
      const result = await boundedRead(chrome.runtime.sendMessage({ target:"search-frame", job, address:url }),
        job.mode === "shopping" ? 20500 : 50500);
      return result?.status ? { ...result, hidden_transport:"offscreen_frame" } : unavailable;
    } catch { return unavailable; }
  }
  const key = "search-" + crypto.randomUUID();
  const deadline = Date.now() + (["chat","ai_mode","ai_overview"].includes(job.mode) ? 51500 : 18500);
  const execute = async (func, args, cleanup=false) => {
    const remaining = cleanup ? 1200 : deadline - Date.now();
    if (remaining <= 0) throw new Error("render_timeout");
    const [packet] = await boundedRead(chrome.scripting.executeScript({
      target:{tabId:tab.id}, func, args
    }),remaining);
    return packet?.result;
  };
  try {
    const loaded = await execute((address, id, shopping) => new Promise(resolve => {
      if (new URL(address).origin !== location.origin) return resolve(false);
      const frame = document.createElement("iframe");
      frame.id = id;
      frame.tabIndex = -1;
      frame.setAttribute("aria-hidden", "true");
      frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms");
      frame.style.cssText = "position:fixed;left:-5000px;top:0;width:1024px;height:768px;opacity:0;pointer-events:none";
      let poll;
      const finish = ready => {
        clearTimeout(timeout);
        clearInterval(poll);
        resolve(ready);
      };
      const timeout = setTimeout(() => finish(false), 8500);
      frame.onload = () => finish(Boolean(frame.contentDocument));
      frame.onerror = () => finish(false);
      // Product images may keep load pending after the offers have rendered.
      if (shopping) poll = setInterval(() => {
        const doc = frame.contentDocument;
        if (doc?.location.origin === location.origin && doc.location.pathname === "/search" &&
            doc.readyState !== "loading" && doc.querySelector("[data-pid][data-cid] .DzWaXc")) finish(true);
      }, 200);
      frame.src = address;
      document.body.append(frame);
    }), [url, key, job.mode === "shopping"]);
    if (!loaded) return unavailable;
    const result = await runRendered(execute,job,url,key);
    return { ...result, hidden_transport: "same_origin_frame" };
  } catch {
    return unavailable;
  } finally {
    await execute(id => document.getElementById(id)?.remove(), [key], true).catch(() => {});
  }
}

export async function searchWithoutTab(job, url) {
  if (job.mode === "chat" || job.mode === "ai_mode") return renderedSearch(job, url);
  if (job.provider === "google-search" && job.mode === "patents") {
    const data = await getDocument(patentRequest(url));
    if (data.status) return { status: data.status, results: [] };
    if (!allowedPage(job.provider, data.address)) return { status: "unavailable", results: [] };
    if (new URL(data.address).hostname === "accounts.google.com") return { status: "sign_in_required", results: [] };
    const pageIndex = Number(new URL(url).searchParams.get("page") ?? 0);
    return { ...parsePatents(data.html, job.limit, pageIndex), hidden_transport: "extension_fetch" };
  }
  const page = await getDocument(url);
  if (page.status) return { status: page.status, results: [] };
  if (!allowedPage(job.provider, page.address)) return { status: "unavailable", results: [] };
  const args = [job.mode, job.limit, page.html, page.address];
  const enrich = async (result, transport) => {
    if (job.mode === "shopping" && result?.status === "ok" && result.results?.some(row=>!row.url && row.merchant)) {
      const live = await renderedSearch(job, page.address);
      if (["blocked","sign_in_required","consent_required"].includes(live.status)) return live;
      if (live.status === "ok" && live.results.some(row=>row.url)) return live;
    }
    if (needsThumbnails(job, result)) {
      // Only a same-origin frame can resolve lazy previews without a new tab.
      // Keep each response intact so that a changing order never mixes cards.
      const live = await renderedSearch(job, page.address);
      if (["blocked","sign_in_required","consent_required"].includes(live.status)) return live;
      const count = view => view.results?.filter(row => row.thumbnail_url || row.image_url).length ?? 0;
      if (live.status === "ok" && count(live) > count(result)) return live;
    }
    return { ...result, hidden_transport:transport };
  };
  // Only retry parsing an already fetched document. Interactive jobs never
  // enter this loop. In particular a lost send acknowledgement is final.
  for (let attempt=0; attempt<2 && chrome.offscreen?.createDocument; attempt++) {
    try {
      if (!await boundedRead(ensureOffscreen(),3000)) throw new Error("parser_start");
      const result = await boundedRead(chrome.runtime.sendMessage({ target: "search-offscreen", provider: job.provider,
        mode: job.mode, limit: job.limit, address: page.address, html: page.html }),3500);
      if (job.mode === "ai_overview" && ["loading", "javascript_required"].includes(result?.status)) return renderedSearch(job, url);
      if (job.provider === "google-search" && (result?.status === "javascript_required" ||
          (["maps", "shopping", "lens"].includes(job.mode) && result?.status === "loading"))) {
        return renderedSearch(job, page.address);
      }
      if (result) return enrich(result, "offscreen");
    } catch { /* The parser may still be starting just after an upgrade. */ }
    if (!attempt) {
      await boundedRead(chrome.offscreen.closeDocument(),1300).catch(()=>{});
      await new Promise(resolve=>setTimeout(resolve,200));
    }
  }
  const [existing] = await getTabs(searchHosts) ?? [];
  if (existing) {
    try {
      const [packet] = await boundedRead(chrome.scripting.executeScript({
        target: { tabId: existing.id }, func: extractResults, args,
      }), 4000);
      if (packet?.result) return enrich(packet.result, "existing_tab");
    } catch {}
  }
  // No tab or offscreen reply after upgrade. Use the same non-executing
  // parser as direct mode, but keep the profile marker inside the worker.
  // Never fetch again or submit a chat prompt on this path.
  try {
    const mime = new URL(page.address).pathname === "/rss/search" ? "text/xml" : "text/html";
    const document = new LocalParser().parseFromString(page.html, mime);
    const result = extractResults(job.mode, job.limit, document, page.address);
    if (["loading","javascript_required"].includes(result.status) &&
        (job.mode === "ai_overview" || (job.provider === "google-search" &&
          (result.status === "javascript_required" || ["maps","shopping","lens"].includes(job.mode))))) {
      return renderedSearch(job, page.address);
    }
    return enrich(result, "extension_fetch");
  } catch {
    return { status: "hidden_parser_unavailable", results: [] };
  }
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

import { allowedPage, bridgeJob } from "./bridge-contract.mjs";
import { extractResults } from "./serp-dom.mjs?v=1.8.0";

// Use an extension-owned document when the user has no page from this
// origin. Respect the site's embedding policy. Never open a tab on failure.
function loadFrame(job, address, reply) {
  const unavailable = {status:"hidden_render_unavailable",results:[]};
  const url = new URL(address);
  const supported = job.mode === "chat" ? ["https://alice.yandex.ru","https://gemini.google.com"].includes(url.origin) :
    ["ai_mode","shopping"].includes(job.mode) && url.origin === "https://www.google.com" &&
      url.pathname === "/search" && url.searchParams.get("udm") === (job.mode === "shopping" ? "28" : "50");
  if (!supported || !bridgeJob(job) || url.origin !== new URL(job.url).origin || url.username || url.password) {
    reply(unavailable);
    return;
  }
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms");
  frame.width = "1280";
  frame.height = "900";
  let connected, done = false;
  const finish = result => {
    if (done) return;
    done = true;
    clearTimeout(timer);
    chrome.runtime.onConnect.removeListener(connect);
    frame.remove();
    reply(result);
  };
  const connect = port => {
    const sender = port.sender;
    if (connected || port.name !== "search-offscreen-child" || sender?.id !== chrome.runtime.id ||
        sender.tab || sender.origin !== url.origin || !sender.url || new URL(sender.url).pathname !== url.pathname) return;
    connected = true;
    clearTimeout(timer);
    timer = setTimeout(()=>finish(unavailable),job.mode === "shopping" ? 16000 : 44500);
    port.onDisconnect.addListener(()=>finish(unavailable));
    port.onMessage.addListener(result=>finish(result));
    port.postMessage({job,address});
  };
  let timer = setTimeout(()=>finish(unavailable),7500);
  chrome.runtime.onConnect.addListener(connect);
  frame.src = url.href;
  document.body.append(frame);
}

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message?.target === "search-frame" && sender.id === chrome.runtime.id && !sender.tab &&
      sender.url?.startsWith(chrome.runtime.getURL(""))) {
    loadFrame(message.job, message.address, reply);
    return true;
  }
  if (message?.target !== "search-offscreen" || sender.id !== chrome.runtime.id || sender.tab) return;
  const { provider, mode, limit, address, html } = message;
  if (!allowedPage(provider, address) || typeof html !== "string" || html.length > 8_000_000) return;
  try {
    reply(extractResults(mode, limit, html, address));
  } catch {
    reply({ status: "layout_unrecognized", results: [] });
  }
});

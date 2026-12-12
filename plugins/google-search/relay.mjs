import { randomUUID } from "node:crypto";
import { createServer } from "node:http";
import { bridgeJob, bridgeStatuses, defaultPort, extensionId, isAssistant, maxGoogleAccount, protocolVersion } from "./bridge-contract.mjs";

const port = Number(process.env.CODEX_SEARCH_PORT ?? defaultPort);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error("Invalid CODEX_SEARCH_PORT");

const extensionOrigin = "chrome-extension://" + extensionId;
const peers = new Map();
const jobs = new Map();
const maxJobs = 8;

function activePeers() {
  const now = Date.now();
  for (const [peer, data] of peers) if (now - data.seen > 12000) peers.delete(peer);
  return [...peers.keys()];
}

function send(response, status, value, cors = false) {
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    ...(cors ? { "Access-Control-Allow-Origin": extensionOrigin, "Vary": "Origin" } : {}),
  });
  response.end(JSON.stringify({ protocol: protocolVersion, ...value }));
}

async function body(request) {
  let bytes = 0;
  const chunks = [];
  for await (const chunk of request) {
    bytes += chunk.length;
    if (bytes > 512000) throw new Error("body_too_large");
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function finish(id, value) {
  const job = jobs.get(id);
  if (!job) return;
  jobs.delete(id);
  clearTimeout(job.timer);
  if (!job.response.destroyed) send(job.response, 200, value);
}

const server = createServer(async (request, response) => {
  const isExtension = request.headers.origin === extensionOrigin;
  const native = !request.headers.origin && !request.headers["sec-fetch-site"] &&
    !request.headers["sec-fetch-mode"] && request.headers["x-codex-search-client"] === String(protocolVersion);
  if (request.headers.host !== `127.0.0.1:${port}`) return send(response, 403, { status: "forbidden" });
  if (isExtension && request.method === "OPTIONS") {
    response.writeHead(204, { "Access-Control-Allow-Origin": extensionOrigin, "Vary": "Origin",
      "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type" });
    return response.end();
  }
  const popupHealth = isExtension && request.method === "POST" && request.url === "/extension/health";
  if (popupHealth || (request.method === "GET" && request.url === "/health" && (native || isExtension ||
      (!request.headers.origin && !request.headers["sec-fetch-mode"] && !request.headers["sec-fetch-site"])))) {
    const connected = activePeers();
    const info = connected.length === 1 ? peers.get(connected[0]) : {};
    return send(response, 200, {
      status: connected.length === 1 ? "ready" : connected.length ? "multiple_extensions" : "extension_disconnected",
      ai_mode_dialogue: true, extension_connected: connected.length === 1, connected_profiles: connected.length, port,
      extension_version: info.extensionVersion, google_accounts: info.googleAccounts, google_account: info.googleAccount,
      profile_reader_version: info.readerVersion,
      yandex_accounts: info.yandexAccounts, yandex_account: info.yandexAccount,
      default_visibility: info.visibility, yandex_refresh: info.yandexRefreshStatus,
    }, isExtension);
  }
  if (request.method !== "POST" || (!isExtension && !native)) {
    return send(response, 403, { status: "forbidden" });
  }
  try {
    if (native && request.url === "/search") {
      const input = await body(request);
      if (!bridgeJob(input)) return send(response, 400, { status: "invalid_arguments", results: [] });
      const connected = activePeers();
      if (connected.length !== 1) return send(response, 503, {
        status: connected.length ? "multiple_extensions" : "extension_disconnected", results: [],
      });
      if (jobs.size >= maxJobs) return send(response, 429, { status: "bridge_busy", results: [] });
      const id = randomUUID();
      const timeout = isAssistant(input.mode) ? 59000 : input.mode === "news" ? 45000 : 34000;
      const timer = setTimeout(() => finish(id, { status: "bridge_timeout", results: [] }), timeout);
      jobs.set(id, { input, peer: connected[0], claimed: false, response, timer });
      response.on("close", () => {
        if (jobs.has(id)) { clearTimeout(timer); jobs.delete(id); }
      });
      return;
    }
    if (isExtension && ["/extension/poll", "/extension/result", "/extension/disconnect"].includes(request.url)) {
      const input = await body(request);
      const peer = input?.peer;
      if (typeof peer !== "string" || !/^[0-9a-f-]{36}$/u.test(peer)) {
        return send(response, 400, { status: "invalid_peer" }, true);
      }
      if (request.url === "/extension/disconnect") {
        peers.delete(peer);
        for (const [id, job] of jobs) {
          if (job.peer === peer && !job.claimed) finish(id, { status: "extension_disconnected", results: [] });
        }
        return send(response, 200, { status: "accepted" }, true);
      }
      if (request.url === "/extension/poll") {
        const googleAccounts = Array.isArray(input.googleAccounts)
          ? [...new Set(input.googleAccounts.filter(n => Number.isInteger(n) && n >= 0 && n <= maxGoogleAccount))] : [];
        const yandexAccounts = Array.isArray(input.yandexAccounts)
          ? [...new Set(input.yandexAccounts.filter(n => Number.isInteger(n) && n >= 0 && n <= 9))] : [];
        peers.set(peer, { seen: Date.now(), googleAccounts, yandexAccounts,
          yandexAccount: yandexAccounts.includes(input.yandexAccount) ? input.yandexAccount : undefined,
          visibility: ["auto", "visible", "hidden", "direct"].includes(input.visibility) ? input.visibility : "auto",
          yandexRefreshStatus: ["pending", "ok", "empty", "failed", "switch_required", "blocked", "profile_page", "profile_ui"].includes(input.yandexRefreshStatus)
            ? input.yandexRefreshStatus : undefined,
          googleAccount: googleAccounts.includes(input.googleAccount) ? input.googleAccount : undefined,
          readerVersion: typeof input.readerVersion === "string" && /^\d+\.\d+\.\d+$/u.test(input.readerVersion)
            ? input.readerVersion : undefined,
          extensionVersion: typeof input.extensionVersion === "string" && /^\d+\.\d+\.\d+$/u.test(input.extensionVersion)
            ? input.extensionVersion : undefined });
        if (input.busy === true) return send(response, 200, { job: null }, true);
        const job = [...jobs].find(([, candidate]) => candidate.peer === peer && !candidate.claimed);
        if (!job) return send(response, 200, { job: null }, true);
        job[1].claimed = true;
        return send(response, 200, { job: { id: job[0], ...job[1].input } }, true);
      }
      const job = jobs.get(input.id);
      if (!job?.claimed || job.peer !== peer || !bridgeStatuses.includes(input.result?.status)) {
        return send(response, 409, { status: "unknown_job" }, true);
      }
      const { status, results, answer, visibility, google_account, hidden_transport, news_format, tab_check } = input.result;
      if (job.input.mode === "refresh_accounts") {
        const accounts = Array.isArray(input.result.accounts)
          ? input.result.accounts.filter(n => Number.isInteger(n) && n >= 0 && n <= 9) : [];
        const selected = input.result.current_account;
        const refresh = input.result.refresh_status;
        finish(input.id, { status, results: [], accounts, current_account: accounts.includes(selected) ? selected : null,
          ...(visibility==="hidden" && job.input.account_visibility==="hidden" && Number.isSafeInteger(tab_check?.created) &&
             Number.isSafeInteger(tab_check?.new_tabs) ? {visibility,tab_check:{created:tab_check.created,new_tabs:tab_check.new_tabs}} : {}),
          refresh_status: ["ok", "empty", "failed", "switch_required", "blocked", "profile_page", "profile_ui"].includes(refresh) ? refresh : "failed" });
        return send(response, 200, { status: "accepted" }, true);
      }
      const tabCounts = {};
      if (visibility === "hidden") {
        for (const key of ["created", "new_tabs"]) {
          if (Number.isSafeInteger(tab_check?.[key]) && tab_check[key] >= 0) tabCounts[key] = tab_check[key];
        }
      }
      finish(input.id, { status, results: Array.isArray(results) ? results.slice(0, job.input.limit) : [],
        ...(status === "ok" && ["web","ai_mode"].includes(job.input.mode) && input.result.account_verified === true
          ? { account_verified: true } : {}),
        ...(["visible", "hidden"].includes(visibility) ? { visibility } : {}),
        ...(["offscreen", "existing_tab", "same_origin_frame", "extension_fetch", "offscreen_frame"].includes(hidden_transport) ? { hidden_transport } : {}),
        ...(job.input.provider === "yandex-search" && Number.isInteger(input.result.yandex_account) &&
          input.result.yandex_account >= 0 && input.result.yandex_account <= 9
          ? { yandex_account: input.result.yandex_account } : {}),
        ...(["chat", "ai_mode"].includes(job.input.mode) && /^[a-f0-9-]{36}$/u.test(input.result.conversation_id ?? "")
          ? { conversation_id: input.result.conversation_id } : {}),
        ...(job.input.mode === "news" && news_format === "rss" ? { news_format } : {}),
        ...(Object.keys(tabCounts).length ? { tab_check: tabCounts } : {}),
        ...(job.input.provider === "google-search" && Number.isInteger(google_account) && google_account >= 0 && google_account <= maxGoogleAccount
          ? { google_account } : {}),
        ...(typeof answer === "string" ? { answer: answer.slice(0, 10000) } : {}) });
      return send(response, 200, { status: "accepted" }, true);
    }
    return send(response, 403, { status: "forbidden" }, isExtension);
  } catch {
    if (!response.destroyed && !response.headersSent) send(response, 400, { status: "invalid_body" }, isExtension);
  }
});

if (process.argv.includes("--on-demand")) {
  let lastActive = Date.now();
  const idle = setInterval(() => {
    if (activePeers().length || jobs.size) lastActive = Date.now();
    else if (Date.now() - lastActive >= 60_000) {
      clearInterval(idle);
      server.close();
    }
  }, 10_000);
  idle.unref();
}
server.listen(port, "127.0.0.1", () => console.log(`Search bridge ${protocolVersion} on 127.0.0.1:${port}`));

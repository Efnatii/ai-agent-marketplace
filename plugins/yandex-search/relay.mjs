import { randomUUID } from "node:crypto";
import { cp, mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { findBrowser, withBrowser } from "./browser.mjs";
import { bridgeJob, bridgeStatuses, defaultPort as port, extensionId, protocolVersion } from "./bridge-contract.mjs";

const extensionOrigin = "chrome-extension://" + extensionId;
const peers = new Map();
const jobs = new Map();
const maxJobs = 8;
const fallbackPeer = process.argv.includes("--isolated-browser") ? randomUUID() : null;

function activePeers() {
  const now = Date.now();
  for (const [peer, seen] of peers) if (now - seen > 12000) peers.delete(peer);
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
  if (request.method === "GET" && request.url === "/health" && (native || isExtension ||
      (!request.headers.origin && !request.headers["sec-fetch-mode"] && !request.headers["sec-fetch-site"]))) {
    const peers = activePeers().filter(peer => peer !== fallbackPeer).length;
    return send(response, 200, { status: peers === 1 ? "ready" : peers ? "multiple_extensions" : "extension_disconnected",
      extension_connected: peers === 1, connected_profiles: peers, port,
      ...(fallbackPeer ? { isolated_browser_ready: activePeers().includes(fallbackPeer) } : {}) }, isExtension);
  }
  if (request.method !== "POST" || (!isExtension && !native)) {
    return send(response, 403, { status: "forbidden" });
  }
  try {
    if (native && request.url === "/search") {
      const input = await body(request);
      if (!bridgeJob(input)) return send(response, 400, { status: "invalid_arguments", results: [] });
      const connected = activePeers().filter(peer => peer !== fallbackPeer);
      if (connected.length !== 1) return send(response, 503, {
        status: connected.length ? "multiple_extensions" : "extension_disconnected", results: [],
      });
      if (jobs.size >= maxJobs) return send(response, 429, { status: "bridge_busy", results: [] });
      const id = randomUUID();
      const timer = setTimeout(() => finish(id, { status: "bridge_timeout", results: [] }), 34000);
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
      if (request.url === "/extension/poll") peers.set(peer, Date.now());
      if (request.url === "/extension/poll") {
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
      const { status, results, answer } = input.result;
      if (status === "browser_tab_denied" && peer !== fallbackPeer && activePeers().includes(fallbackPeer)) {
        job.peer = fallbackPeer;
        job.claimed = false;
      } else {
        finish(input.id, { status, results: Array.isArray(results) ? results.slice(0, job.input.limit) : [],
          ...(typeof answer === "string" ? { answer: answer.slice(0, 10000) } : {}),
          ...(peer === fallbackPeer ? { browser_profile: "isolated" } : {}) });
      }
      return send(response, 200, { status: "accepted" }, true);
    }
    return send(response, 403, { status: "forbidden" }, isExtension);
  } catch {
    if (!response.destroyed && !response.headersSent) send(response, 400, { status: "invalid_body" }, isExtension);
  }
});

async function runIsolatedBrowser(peer) {
  const browser = await findBrowser();
  if (!browser) throw new Error("No Chromium browser found for isolated search");
  const temp = resolve(tmpdir());
  const directory = await mkdtemp(join(temp, "codex-search-extension-"));
  try {
    await cp(new URL("./extension/", import.meta.url), directory, { recursive: true });
    await writeFile(join(directory, "isolated-profile.mjs"), `export const isolatedPeer = ${JSON.stringify(peer)};\n`);
    await withBrowser(browser, (cdp, exited) => Promise.race([cdp.closed, exited]), directory);
  } finally {
    peers.delete(peer);
    if (dirname(directory) === temp) {
      await rm(directory, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }).catch(() => {});
    }
  }
}

server.listen(port, "127.0.0.1", () => {
  console.log(`Search bridge ${protocolVersion} on 127.0.0.1:${port}`);
  if (fallbackPeer) {
    void runIsolatedBrowser(fallbackPeer).catch(error => console.error("Isolated search browser:", error.message));
  }
});

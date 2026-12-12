import { request } from "node:http";
import { spawn } from "node:child_process";
import { setTimeout as wait } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { defaultPort, isAssistant, protocolVersion } from "./bridge-contract.mjs";
const port = Number(process.env.CODEX_SEARCH_PORT ?? defaultPort);

function call(path, body, timeout) {
  return new Promise((resolve, reject) => {
    const json = body === undefined ? null : JSON.stringify(body);
    const req = request({
      host: "127.0.0.1", port, path, method: json === null ? "GET" : "POST",
      headers: { "X-Codex-Search-Client": String(protocolVersion),
        ...(json === null ? {} : { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(json) }) },
      signal: AbortSignal.timeout(timeout),
    }, res => {
      let raw = "";
      res.setEncoding("utf8").on("data", chunk => {
        raw += chunk;
        if (raw.length > 512000) res.destroy(new Error("bridge_response_too_large"));
      }).on("error", reject).on("end", () => {
        try {
          const value = JSON.parse(raw);
          if (value.protocol !== protocolVersion) throw new Error("bridge_protocol");
          resolve(value);
        } catch (error) { reject(error); }
      });
    });
    req.on("error", reject);
    req.end(json ?? undefined);
  });
}

let starting;

async function startRelay() {
  const file = fileURLToPath(new URL("./relay.mjs", import.meta.url));
  const child = spawn(process.execPath, [file, "--on-demand"], {
    stdio: "ignore", detached: true, windowsHide: true,
  });
  let failed = false;
  child.once("error", () => { failed = true; });
  child.unref();
  // Both plugins share the same port. Another client can win the listen race.
  // Only retry readiness checks. Never replay a search or chat submission.
  let state;
  for (let attempt = 0; attempt < 18 && !failed; attempt++) {
    await wait(200);
    try {
      state = await call("/health", undefined, 900);
      if (state.status !== "extension_disconnected") return state;
    } catch (error) {
      if (error.code !== "ECONNREFUSED") throw error;
    }
  }
  return state ?? offline();
}

const offline = () => ({ status: "bridge_unavailable", extension_connected: false, port });

export async function bridgeHealth(start = false) {
  try {
    if (start && starting) return await starting;
    return await call("/health", undefined, 1800);
  } catch (error) {
    if (start && error.code === "ECONNREFUSED" && process.env.CODEX_SEARCH_PORT === undefined) {
      starting ??= startRelay().catch(offline).finally(() => { starting = undefined; });
      return starting;
    }
    return offline();
  }
}

export async function bridgeSearch(job) {
  try {
    const health = await bridgeHealth(true);
    if (health.status !== "ready") return { status: health.status, results: [] };
    const timeout = isAssistant(job.mode) ? 62000 : job.mode === "news" ? 48000 : 37000;
    const { protocol, ...result } = await call("/search", job, timeout);
    return result;
  } catch (error) {
    return { status: error.code === "ABORT_ERR" ? "bridge_timeout" : "bridge_unavailable", results: [] };
  }
}

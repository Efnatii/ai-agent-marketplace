import { request } from "node:http";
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

export async function bridgeHealth() {
  try {
    return await call("/health", undefined, 1800);
  } catch {
    return { status: "bridge_unavailable", extension_connected: false, port };
  }
}

export async function bridgeSearch(job) {
  try {
    const timeout = isAssistant(job.mode) ? 62000 : job.mode === "news" ? 48000 : 37000;
    const { protocol, ...result } = await call("/search", job, timeout);
    return result;
  } catch (error) {
    return { status: error.code === "ABORT_ERR" ? "bridge_timeout" : "bridge_unavailable", results: [] };
  }
}

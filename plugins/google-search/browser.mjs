import { spawn } from "node:child_process";
import { once } from "node:events";
import { access, mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { delimiter, join, parse } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

export async function findBrowser() {
  const windows = process.platform === "win32";
  const applications = windows ? ["msedge.exe", "chrome.exe", "chromium.exe"] :
    ["microsoft-edge", "google-chrome", "chromium", "chromium-browser"];
  const locations = (process.env.PATH ?? "").split(delimiter).filter(Boolean);
  const paths = [];
  if (process.env.CODEX_SEARCH_BROWSER) paths.push(process.env.CODEX_SEARCH_BROWSER);
  if (windows) {
    const system = parse(process.env.SystemRoot || "C:\\Windows").root;
    for (const root of [process.env["ProgramFiles(x86)"] || join(system, "Program Files (x86)"),
      process.env.ProgramFiles || join(system, "Program Files"), process.env.LOCALAPPDATA]) {
      if (root) paths.push(join(root, "Microsoft", "Edge", "Application", "msedge.exe"),
        join(root, "Google", "Chrome", "Application", "chrome.exe"));
    }
  }
  if (process.platform === "darwin") {
    paths.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
      "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
      "/Applications/Chromium.app/Contents/MacOS/Chromium");
  }
  paths.push(...locations.flatMap(directory => applications.map(name => join(directory, name))));
  for (const path of paths) {
    try {
      await access(path);
      return path;
    } catch {
      // Try the next installed browser.
    }
  }
  return null;
}

async function browserPage(profile, child) {
  const deadline = Date.now() + 10000;
  while (Date.now() < deadline && child.exitCode === null && child.pid) {
    try {
      const port = Number((await readFile(join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]);
      if (Number.isInteger(port) && port > 0 && port <= 65535) {
        const origin = `http://127.0.0.1:${port}`;
        const response = await fetch(origin + "/json/list", { signal: AbortSignal.timeout(1000) });
        const pages = await response.json();
        const address = pages.find(page => page.type === "page" && page.url === "about:blank")?.webSocketDebuggerUrl;
        if (typeof address === "string" && address.startsWith(`ws://127.0.0.1:${port}/devtools/page/`)) {
          return address;
        }
      }
    } catch {
      // Chromium may create DevToolsActivePort before the endpoint accepts connections.
    }
    await delay(120);
  }
  throw new Error("browser_start");
}

async function connect(address) {
  const socket = new WebSocket(address);
  socket.addEventListener("error", () => {});
  const pending = new Map();
  let serial = 0;
  socket.addEventListener("message", event => {
    const packet = JSON.parse(event.data);
    pending.get(packet.id)?.(packet);
  });
  try {
    await once(socket, "open", { signal: AbortSignal.timeout(4000) });
  } catch (error) {
    socket.close();
    throw error;
  }
  return {
    close: () => socket.close(),
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const id = ++serial;
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(new Error("browser_timeout"));
        }, 4000);
        pending.set(id, packet => {
          clearTimeout(timer);
          pending.delete(id);
          if (packet.error) reject(new Error("browser_protocol"));
          else resolve(packet.result);
        });
        try {
          socket.send(JSON.stringify({ id, method, params }));
        } catch (error) {
          clearTimeout(timer);
          pending.delete(id);
          reject(error);
        }
      });
    },
  };
}

export async function withBrowser(executable, run) {
  const profile = await mkdtemp(join(tmpdir(), "codex-public-search-"));
  const child = spawn(executable, [
    "--headless=new", "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0",
    `--user-data-dir=${profile}`, "--no-first-run", "--no-default-browser-check",
    "--disable-extensions", "--disable-background-networking", "about:blank",
  ], { stdio: "ignore", windowsHide: true });
  child.on("error", () => {});
  const exited = new Promise(resolve => child.once("close", resolve));
  let cdp;
  try {
    cdp = await connect(await browserPage(profile, child));
    return await run(cdp);
  } finally {
    if (cdp) {
      // A regular browser shutdown closes its subprocesses and releases the temporary profile.
      try { await cdp.send("Browser.close"); } catch {}
      cdp.close();
    }
    await Promise.race([exited, delay(1200)]);
    if (child.exitCode === null && child.pid) child.kill();
    await Promise.race([exited, delay(1200)]);
    await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }).catch(() => {});
  }
}

export async function scanPage(cdp, address, extractor, mode, limit, accepts) {
  const navigation = await cdp.send("Page.navigate", { url: address });
  if (navigation.errorText) return { status: "unavailable", results: [] };
  const expression = `(${extractor.toString()})(${JSON.stringify(mode)}, ${limit})`;
  const deadline = Date.now() + 13000;
  let last;
  while (Date.now() < deadline) {
    await delay(500);
    let response;
    try {
      response = await cdp.send("Runtime.evaluate", { expression, returnByValue: true });
    } catch {
      continue; // An intermediate redirect can destroy the current execution context.
    }
    last = response.result?.value;
    if (!last || !accepts(last.location)) continue;
    const { location, ...data } = last;
    if (data.status !== "loading") return data;
  }
  return { status: last && accepts(last.location) ? "layout_unrecognized" : "unavailable", results: [] };
}

export async function scanSavedPage(cdp, html, address, extractor, mode, limit) {
  await cdp.send("Network.enable");
  await cdp.send("Network.setBlockedURLs", { urls: ["*"] });
  const expression = `(${extractor.toString()})(${JSON.stringify(mode)}, ${limit}, new DOMParser()
    .parseFromString(${JSON.stringify(html)}, "text/html"), ${JSON.stringify(address)})`;
  const response = await cdp.send("Runtime.evaluate", { expression, returnByValue: true });
  const value = response.result?.value;
  if (!value) return { status: "layout_unrecognized", results: [] };
  const { location, status, ...data } = value;
  return { ...data, status: status === "loading" ? "layout_unrecognized" : status };
}

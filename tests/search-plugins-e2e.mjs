import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { findBrowser, withBrowser } from "../plugins/google-search/browser.mjs";
import { bridgeHealth } from "../plugins/google-search/bridge-client.mjs";
import { defaultPort } from "../plugins/google-search/bridge-contract.mjs";

const repo = fileURLToPath(new URL("../", import.meta.url));
const args = process.argv.slice(2);
const codex = args.find(arg => !arg.startsWith("--")) || "codex";
const strict = args.includes("--all-modes");
const savedPages = args.find(arg => arg.startsWith("--saved-pages="))?.slice("--saved-pages=".length);
const home = await mkdtemp(join(tmpdir(), "codex-search-e2e-"));
const env = { ...process.env, CODEX_HOME: home };
const marketplace = "efnatii-ai-agent-marketplace";
const ids = ["google-search", "yandex-search"];
const shared = ["browser.mjs", "serp-dom.mjs", "search-mcp.mjs", "bridge-client.mjs", "bridge-contract.mjs",
  "relay.mjs", "extension/manifest.json", "extension/worker.mjs", "extension/popup.html",
  "extension/popup.mjs", "extension/popup.css", "extension/icon.png", "extension/bridge-contract.mjs",
  "extension/serp-dom.mjs", "extension/google-accounts.mjs", "extension/hidden-search.mjs",
  "extension/offscreen.html", "extension/offscreen.mjs", "extension/yandex-accounts.mjs",
  "extension/assistant.mjs", "direct.mjs", "vendor/linkedom.mjs", "vendor/linkedom.LICENSE"];
const versions = new Map();
const packages = new Map();
let app;
let relay;
let relayClosed;
let stderr = "";

function cli(args) {
  return JSON.parse(execFileSync(codex, [...args, "--json"], { env, cwd: repo, timeout: 30000,
    windowsHide: true, encoding: "utf8" }));
}

function output(response) {
  assert.ok(response.structuredContent && response.content.some(item => item.type === "text"));
  return response.structuredContent;
}

async function waitForBridge(expected) {
  for (let attempt = 0; attempt < 30; attempt++) {
    const health = await bridgeHealth();
    if (health.status === expected) return health;
    await delay(350);
  }
  assert.fail(`Bridge did not reach ${expected}: ${JSON.stringify(await bridgeHealth())}`);
}

try {
  assert.equal(cli(["plugin", "marketplace", "add", repo]).marketplaceName, marketplace);
  for (const id of ids) {
    const installed = cli(["plugin", "add", `${id}@${marketplace}`]);
    const packagePath = join(repo, "plugins", id);
    const manifest = JSON.parse(await readFile(join(packagePath, ".codex-plugin/plugin.json"), "utf8"));
    assert.equal(installed.version, manifest.version);
    versions.set(id, manifest.version);
    packages.set(id, installed.installedPath);
    for (const path of [...shared, "server.mjs", ".mcp.json",
      ".codex-plugin/plugin.json", `skills/${id}/SKILL.md`, "assets/search.svg"]) {
      assert.deepEqual(await readFile(join(installed.installedPath, path)), await readFile(join(packagePath, path)));
    }
  }
  for (const asset of shared) {
    assert.deepEqual(await readFile(join(packages.get("google-search"), asset)),
      await readFile(join(packages.get("yandex-search"), asset)));
  }
  console.log("Installed both packages from the marketplace and checked installed bytes.");

  app = spawn(codex, ["app-server", "--listen", "stdio://"], { env, cwd: repo, windowsHide: true });
  app.stderr.on("data", bytes => { stderr = (stderr + bytes.toString()).slice(-8000); });
  let serial = 0;
  const pending = new Map();
  const reader = createInterface({ input: app.stdout });
  reader.on("line", line => {
    const packet = JSON.parse(line);
    if (pending.has(packet.id)) pending.get(packet.id)(packet);
  });
  function call(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++serial;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error(`Timed out: ${method}`));
      }, 65000);
      pending.set(id, packet => {
        clearTimeout(timer);
        pending.delete(id);
        if (packet.error) reject(new Error(`${method}: ${JSON.stringify(packet.error)}`));
        else resolve(packet.result);
      });
      app.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }
  await call("initialize", { clientInfo: { name: "marketplace-search-e2e", version: "1.1.1" },
    capabilities: { experimentalApi: true } });
  app.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "initialized" }) + "\n");
  for (const id of ids) {
    const { plugin } = await call("plugin/read", {
      marketplacePath: join(repo, ".agents", "plugins", "marketplace.json"), pluginName: id,
    });
    assert.equal(plugin.summary.enabled, true);
    assert.equal(plugin.skills.length, 1);
    assert.equal(plugin.mcpServers.length, 1);
    for (const field of ["logo", "composerIcon"]) {
      const icon = await readFile(plugin.summary.interface[field], "utf8");
      assert.match(icon, /<svg[\s>]/u);
      assert.equal(icon, await readFile(join(packages.get(id), "assets/search.svg"), "utf8"));
    }
    console.log(JSON.stringify({ id, card: plugin.summary.interface.displayName, icon: plugin.summary.interface.logo }));
  }
  const { thread } = await call("thread/start", { cwd: home, ephemeral: true, approvalPolicy: "never" });
  const inventory = await call("mcpServerStatus/list", { threadId: thread.id, limit: 50 });
  const resultServers = new Map(inventory.data.filter(server => server.pluginId?.endsWith(`@${marketplace}`))
    .map(server => [server.pluginId.split("@")[0], server]));
  const invoke = async (id, tool, args) => output(await call("mcpServer/tool/call", {
    threadId: thread.id, server: resultServers.get(id).name, tool, arguments: args,
  }));
  for (const id of ids) {
    assert.ok(resultServers.has(id), `Missing ${id}: ${JSON.stringify(inventory.data.map(server => server.name))}`);
  }
  assert.equal((await bridgeHealth()).status, "bridge_unavailable", `Test requires free port ${defaultPort}`);
  assert.equal((await invoke("google-search", "search", { query: "Python" })).status, "bridge_unavailable");
  const installedGoogle = packages.get("google-search");
  relay = spawn(process.execPath, [join(installedGoogle, "relay.mjs")], { windowsHide: true, stdio: "ignore" });
  relayClosed = once(relay, "close");
  await waitForBridge("extension_disconnected");
  assert.equal((await invoke("yandex-search", "search", { query: "Python" })).status, "extension_disconnected");
  const rejected = await fetch(`http://127.0.0.1:${defaultPort}/health`, {
    headers: { Origin: "https://example.com" },
  });
  assert.equal(rejected.status, 403);
  console.log("Verified bridge unavailable, extension disconnected, and foreign origin rejected.");
  for (const id of ids) {
    const server = resultServers.get(id);
    assert.deepEqual(Object.keys(server.tools).sort(),
      ["capabilities", "read_saved_page", "refresh_accounts", "search", "search_link", "suggest"]);
    assert.equal((await invoke(id, "refresh_accounts", {})).status, "extension_disconnected");
    assert.equal(server.serverInfo.version, versions.get(id));
    const config = await invoke(id, "capabilities", {});
    assert.equal(config.browser_available, false);
    const link = await invoke(id, "search_link", { query: "КЭАЗ A&B", page: 2, site: "keaz.ru", file_type: "pdf" });
    const url = new URL(link.search_url);
    const query = url.searchParams.get(id === "google-search" ? "q" : "text");
    assert.equal(query, `КЭАЗ A&B site:keaz.ru ${id === "google-search" ? "filetype" : "mime"}:pdf`);
    assert.equal(url.searchParams.get(id === "google-search" ? "start" : "p"), id === "google-search" ? "10" : "1");
    const linkModes = id === "google-search"
      ? ["maps", "shopping", "scholar", "patents", "lens"]
      : ["maps", "reverse_image"];
    for (const mode of linkModes) {
      const query = ["lens", "reverse_image"].includes(mode) ? "https://example.com/image.png" : "Python";
      const input = { mode, query };
      const manualLink = await invoke(id, "search_link", input);
      assert.equal(manualLink.status, "ok");
      assert.match(manualLink.search_url, /^https:\/\//u);
      assert.ok(config.search_modes.includes(mode));
      assert.equal((await invoke(id, "search", input)).status, "extension_disconnected");
    }
    assert.equal((await invoke(id, "search", { query: " ", limit: 0 })).status, "invalid_arguments");
    const invalidFile = await invoke(id, "read_saved_page", { query: "Python", html_path: "relative.html" });
    assert.equal(invalidFile.status, "saved_page_error");
    console.log(`Codex thread discovered ${id} and called all its tools.`);
  }
  if (savedPages) {
    const checks = [
      ["google-search", "web", "Python documentation", "google-web.html", "source_url"],
      ["yandex-search", "images", "логотип Python", "yandex-images.html", "image_url"],
    ];
    for (const [id, mode, query, filename, field] of checks) {
      const data = await invoke(id, "read_saved_page", { mode, query, html_path: join(savedPages, filename), limit: 2 });
      assert.equal(data.source, "saved_html");
      assert.equal(data.status, "ok", JSON.stringify(data));
      assert.equal(data.results.length, 2);
      assert.ok(data.results.every(item => /^https?:\/\//u.test(item[field])));
      if (id === "google-search") {
        assert.ok(data.results[0].source_url.startsWith("https://docs.python.org"));
        assert.equal(data.results[0].url, undefined);
      }
      console.log(JSON.stringify({ id, mode, source: data.source, count: data.results.length,
        first: data.results[0][field] }));
    }
    const blockedPage = await invoke("yandex-search", "read_saved_page", {
      query: "документация Python", html_path: join(savedPages, "yandex-captcha.html"),
    });
    assert.equal(blockedPage.status, "blocked");
    assert.deepEqual(blockedPage.results, []);
  }
  const checks = [
    ["google-search", { mode: "news", query: "NASA Artemis", language: "en", country: "us", limit: 2 }, "url", strict],
    ["yandex-search", { mode: "images", query: "логотип Python", limit: 2 }, "image_url", true],
    ["yandex-search", { mode: "videos", query: "Python учебник", limit: 2 }, "url", true],
    ["google-search", { mode: "web", query: "Python documentation", limit: 2 }, "url", strict],
    ["yandex-search", { mode: "web", query: "документация Python", limit: 2 }, "url", strict],
    ...(strict ? [
      ["google-search", { mode: "images", query: "Python logo", limit: 2 }, "thumbnail_url", true],
      ["google-search", { mode: "videos", query: "Python tutorial", limit: 2 }, "url", true],
      ["google-search", { mode: "ai_mode", query: "What is the Python language used for?", limit: 2 }, "url", true],
    ] : []),
  ];
  await withBrowser(await findBrowser(), async cdp => {
    await waitForBridge("ready");
    for (const id of ids) {
      assert.equal((await invoke(id, "capabilities", {})).bridge.extension_connected, true);
    }
    console.log("Both MCP servers report the installed extension connected.");
    const tabs = async () => (await cdp.send("Target.getTargets")).targetInfos.filter(target =>
      target.type === "page" && !target.url.startsWith("edge://sync-confirmation-dialog/"));
    const originalTabs = (await tabs()).map(target => target.targetId).sort();
    const blocked = [];
    for (const [id, input, field, required] of checks) {
      const value = await invoke(id, "search", input);
      console.log(JSON.stringify({ id, mode: input.mode, status: value.status, source: value.source,
        count: value.results?.length, first: value.results?.[0]?.[field] ?? value.results?.[0]?.source_url }));
      assert.equal(value.source, "browser_extension");
      assert.ok(!["bridge_unavailable", "extension_disconnected", "bridge_timeout"].includes(value.status));
      if (value.status === "ok") {
        assert.ok(value.results.length <= input.limit);
        if (input.mode === "ai_mode") assert.ok(value.answer);
        else assert.ok(value.results.some(item => /^https?:\/\//u.test(item[field] ?? item.source_url)));
      } else {
        assert.match(value.search_url, /^https:\/\//u);
        assert.equal(value.results.length, 0);
        if (required) blocked.push(`${id}/${input.mode}: ${value.status}`);
      }
    }
    let remainingTabs;
    for (let attempt = 0; attempt < 12; attempt++) {
      remainingTabs = await tabs();
      if (remainingTabs.length === originalTabs.length) break;
      await delay(250);
    }
    assert.deepEqual(remainingTabs.map(target => target.targetId).sort(), originalTabs,
      `Unexpected tabs after search: ${JSON.stringify(remainingTabs.map(target => target.url.split(/[?#]/u)[0]))}`);
    console.log("The extension closed all its search tabs.");
    assert.deepEqual(blocked, [], "Required live searches that returned no successful result");
  }, join(installedGoogle, "extension"));
} catch (error) {
  console.error(stderr);
  throw error;
} finally {
  if (relay) {
    relay.kill();
    await relayClosed;
  }
  if (app && app.exitCode === null) {
    const exited = once(app, "exit");
    app.stdin.end();
    await Promise.race([exited, delay(3000, undefined, { ref: false })]);
    if (app.exitCode === null) app.kill();
    await exited;
  }
  try {
    await rm(home, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  } catch (error) {
    if (error.code !== "EBUSY") throw error;
    console.warn(`Windows still holds the temporary test directory: ${home}`);
  }
}

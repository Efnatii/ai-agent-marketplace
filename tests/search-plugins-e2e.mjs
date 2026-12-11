import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { fileURLToPath } from "node:url";

const repo = fileURLToPath(new URL("../", import.meta.url));
const args = process.argv.slice(2);
const codex = args.find(arg => !arg.startsWith("--")) || "codex";
const strict = args.includes("--all-modes");
const savedPages = args.find(arg => arg.startsWith("--saved-pages="))?.slice("--saved-pages=".length);
const home = await mkdtemp(join(tmpdir(), "codex-search-e2e-"));
const env = { ...process.env, CODEX_HOME: home };
const marketplace = "efnatii-ai-agent-marketplace";
const ids = ["google-search", "yandex-search"];
let app;
let stderr = "";

function cli(args) {
  return JSON.parse(execFileSync(codex, [...args, "--json"], { env, cwd: repo, timeout: 30000,
    windowsHide: true, encoding: "utf8" }));
}

function output(response) {
  assert.ok(response.structuredContent && response.content.some(item => item.type === "text"));
  return response.structuredContent;
}

try {
  assert.equal(cli(["plugin", "marketplace", "add", repo]).marketplaceName, marketplace);
  for (const id of ids) {
    const installed = cli(["plugin", "add", `${id}@${marketplace}`]);
    assert.equal(installed.version, "1.0.0");
    const packagePath = join(repo, "plugins", id);
    for (const path of ["server.mjs", "browser.mjs", "serp-dom.mjs", "search-mcp.mjs", ".mcp.json",
      ".codex-plugin/plugin.json", `skills/${id}/SKILL.md`, "assets/search.svg",
      ...(id === "google-search" ? ["news.mjs"] : [])]) {
      assert.deepEqual(await readFile(join(installed.installedPath, path)), await readFile(join(packagePath, path)));
    }
  }
  for (const shared of ["browser.mjs", "serp-dom.mjs", "search-mcp.mjs"]) {
    assert.deepEqual(await readFile(join(repo, "plugins/google-search", shared)),
      await readFile(join(repo, "plugins/yandex-search", shared)));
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
      }, 45000);
      pending.set(id, packet => {
        clearTimeout(timer);
        pending.delete(id);
        if (packet.error) reject(new Error(`${method}: ${JSON.stringify(packet.error)}`));
        else resolve(packet.result);
      });
      app.stdin.write(JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n");
    });
  }
  await call("initialize", { clientInfo: { name: "marketplace-search-e2e", version: "1.0.0" },
    capabilities: { experimentalApi: true } });
  app.stdin.write(JSON.stringify({ jsonrpc: "2.0", method: "initialized" }) + "\n");
  const { thread } = await call("thread/start", { cwd: home, ephemeral: true, approvalPolicy: "never" });
  const inventory = await call("mcpServerStatus/list", { threadId: thread.id, limit: 50 });
  const resultServers = new Map(inventory.data.filter(server => server.pluginId?.endsWith(`@${marketplace}`))
    .map(server => [server.pluginId.split("@")[0], server]));
  const invoke = async (id, tool, args) => output(await call("mcpServer/tool/call", {
    threadId: thread.id, server: resultServers.get(id).name, tool, arguments: args,
  }));
  for (const id of ids) {
    assert.ok(resultServers.has(id), `Missing ${id}: ${JSON.stringify(inventory.data.map(server => server.name))}`);
    const server = resultServers.get(id);
    assert.deepEqual(Object.keys(server.tools).sort(), ["capabilities", "read_saved_page", "search", "search_link"]);
    assert.equal(server.serverInfo.version, "1.0.0");
    const config = await invoke(id, "capabilities", {});
    assert.equal(config.browser_available, true);
    const link = await invoke(id, "search_link", { query: "КЭАЗ A&B", page: 2, site: "keaz.ru", file_type: "pdf" });
    const url = new URL(link.search_url);
    const query = url.searchParams.get(id === "google-search" ? "q" : "text");
    assert.equal(query, `КЭАЗ A&B site:keaz.ru ${id === "google-search" ? "filetype" : "mime"}:pdf`);
    assert.equal(url.searchParams.get(id === "google-search" ? "start" : "p"), id === "google-search" ? "10" : "1");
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
    ["google-search", { mode: "news", query: "NASA Artemis", language: "en", country: "us", limit: 2 }, "url", true],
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
  const blocked = [];
  for (const [id, input, field, required] of checks) {
    const value = await invoke(id, "search", input);
    console.log(JSON.stringify({ id, mode: input.mode, status: value.status, count: value.results?.length,
      first: value.results?.[0]?.[field] }));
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
  assert.deepEqual(blocked, [], "Required live searches that returned no successful result");
} catch (error) {
  console.error(stderr);
  throw error;
} finally {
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

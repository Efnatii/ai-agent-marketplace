import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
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
const isolated = args.includes("--isolated-browser");
const catalogOnly = args.includes("--catalog-only");
const visibility = args.find(arg => arg.startsWith("--visibility="))?.slice(13) ?? "hidden";
assert.ok(["visible", "hidden", "direct"].includes(visibility));
assert.ok(!isolated || (!catalogOnly && !args.some(arg => arg.startsWith("--visibility="))));
const savedPages = args.find(arg => arg.startsWith("--saved-pages="))?.slice("--saved-pages=".length);
const home = await mkdtemp(join(tmpdir(), "codex-search-e2e-"));
const env = { ...process.env, CODEX_SEARCH_TEST_PROTOCOL:"1", CODEX_HOME: home };
const marketplace = "efnatii-ai-agent-marketplace";
const ids = ["google-search", "yandex-search"];
const shared = ["setup.mjs", "browser.mjs", "report.mjs", "serp-dom.mjs", "search-mcp.mjs", "bridge-client.mjs", "bridge-contract.mjs",
  "relay.mjs", "extension/manifest.json", "extension/background-1.8.0.mjs", "extension/worker.mjs", "extension/tab-operations.mjs", "extension/popup.html",
  "extension/popup.mjs", "extension/popup.css", "extension/icon.png", "extension/bridge-contract.mjs",
  "extension/serp-dom.mjs", "extension/google-accounts.mjs", "extension/hidden-search.mjs",
  "extension/offscreen.html", "extension/offscreen.mjs", "extension/yandex-accounts.mjs",
  "extension/id-client.js", "extension/id-widget.mjs", "extension/hidden-accounts.mjs",
  "extension/assistant.mjs", "extension/patents.mjs", "extension/rendered.mjs", "extension/frame-client.js", "direct.mjs",
  "extension/vendor/linkedom.mjs", "extension/vendor/linkedom.LICENSE", "documents.mjs"];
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
    for (const path of [...shared, ...(id === "google-search" ? ["ai-mode.mjs"] : []), "server.mjs", ".mcp.json",
      ".codex-plugin/plugin.json", "README.md", "files.sha256.json", `skills/${id}/SKILL.md`, "assets/search.svg"]) {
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
  // Only list and invoke MCP tools. No model turn is submitted.
  const { thread } = await call("thread/start", { cwd: home, ephemeral: true, approvalPolicy: "never",
    model: process.env.CODEX_SEARCH_TEST_MODEL ?? "gpt-6.1-terra" });
  const inventory = await call("mcpServerStatus/list", { threadId: thread.id, limit: 50 });
  const resultServers = new Map(inventory.data.filter(server => server.pluginId?.endsWith(`@${marketplace}`))
    .map(server => [server.pluginId.split("@")[0], server]));
  const invoke = async (id, tool, args) => output(await call("mcpServer/tool/call", {
    threadId: thread.id, server: resultServers.get(id).name, tool, arguments: {...args, output_format:"raw"},
  }));
  for (const id of ids) {
    assert.ok(resultServers.has(id), `Missing ${id}: ${JSON.stringify(inventory.data.map(server => server.name))}`);
  }
  const installedGoogle = packages.get("google-search");
  if (isolated) {
    assert.equal((await bridgeHealth()).status, "bridge_unavailable", "Isolated run requires free port " + defaultPort);
    assert.equal((await invoke("google-search", "search", { query: "Python" })).status, "bridge_unavailable");
    relay = spawn(process.execPath, [join(installedGoogle, "relay.mjs")], { windowsHide: true, stdio: "ignore" });
    relayClosed = once(relay, "close");
    await waitForBridge("extension_disconnected");
    assert.equal((await invoke("yandex-search", "search", { query: "Python" })).status, "extension_disconnected");
    const rejected = await fetch("http://127.0.0.1:" + defaultPort + "/health", {
      headers: { Origin: "https://example.com" },
    });
    assert.equal(rejected.status, 403);
  }
  const advertised = new Map();
  for (const id of ids) {
    const server = resultServers.get(id);
    assert.deepEqual(Object.keys(server.tools).sort(),
      ["capabilities", "read_saved_page", "refresh_accounts", "search", "search_link", "suggest"]);
    if (isolated) assert.equal((await invoke(id, "refresh_accounts", {})).status, "extension_disconnected");
    assert.equal(server.serverInfo.version, versions.get(id));
    const visibleReport = async (tool, args, isError=false) => {
      const reply = await call("mcpServer/tool/call", {
        threadId:thread.id,server:server.name,tool,arguments:args,
      });
      assert.equal(reply.structuredContent ?? undefined,undefined);
      assert.equal(reply.content.length,1);
      assert.equal(reply.content[0].type,"text");
      assert.equal(Boolean(reply.isError),isError);
      const report = reply.content[0].text;
      assert.doesNotMatch(report, /"status"\s*:|structuredContent|browser_extension|(?:\bhidden_render_unavailable\b)|"results"\s*:/u);
      return report;
    };
    const explanation = "Ограничиваю область поиска документацией проекта.";
    const display = await visibleReport("search_link", {query:"Python",site:"python.org",
      report_title:"Документация Python",comment:explanation});
    assert.ok(display.startsWith("Документация Python"));
    assert.equal(display.split(explanation).length,2);
    assert.ok(display.includes("Открыть поиск"));
    assert.ok(!decodeURIComponent(display).split("https://").at(-1).includes("Ограничиваю"));
    assert.match(await visibleReport("capabilities", {}),/Подключение/u);
    const setup = await visibleReport("capabilities", {setup:true});
    assert.ok(setup.includes("node setup.mjs --install") && setup.includes("node setup.mjs --connect"));
    assert.ok(setup.includes(id) && setup.includes(versions.get(id)));
    assert.match(await visibleReport("search",{query:"test",limit:0},true),/диапазон/u);
    assert.match(await visibleReport("read_saved_page",{query:"Python",html_path:"invalid"},true),/HTML/u);
    assert.match(await visibleReport("refresh_accounts",{mode:"web"},true),/параметр/u);
    assert.match(await visibleReport("suggest",{query:"",limit:0},true),/Недопустимое/u);
    if (id === "google-search") {
      for (const visibility of ["hidden","visible","direct"]) {
        assert.match(await visibleReport("search",{query:"Python",mode:"ai_mode",visibility,ai_mode_bridge:"imagegen"},true),
          /автоматическую/u);
      }
    }
    const config = await invoke(id, "capabilities", {});
    assert.equal(config.plugin_version, versions.get(id));
    assert.deepEqual(config.transports, ["visible", "hidden", "direct"]);
    assert.ok(config.filters.includes("image_color"));
    const google = id === "google-search";
    const linkFor = async args => {
      const value = await invoke(id, "search_link", { query: "Python", ...args });
      assert.equal(value.status, "ok", JSON.stringify(value));
      return new URL(value.search_url).searchParams;
    };
    const advanced = await linkFor({ any_of: ["manual", "tutorial"], after:"2024-01-01", before:"2024-05-01",
      ...(google ? { in_url: "guide" } : { url_prefix: "docs.python.org/3/" }) });
    const words = advanced.get(google ? "q" : "text");
    assert.ok(words.includes(google ? '("manual" OR "tutorial")' : '("manual" | "tutorial")'));
    assert.ok(words.includes(google ? 'inurl:"guide"' : "url:docs.python.org/3/*"));
    assert.ok(words.includes(google ? "after:2024-01-01 before:2024-05-01" : "date:20240102..20240430"));
    const media = await linkFor({ mode: "images", image_color: "blue", image_size: "large",
      ...(google ? {} : { image_orientation: "horizontal", file_type: "png" }) });
    if (google) {
      assert.equal(media.get("tbs"), "isz:l,ic:specific,isc:blue");
      assert.equal((await linkFor({ mode:"videos", video_duration:"long" })).get("tbs"), "dur:l");
      const p = await linkFor({ mode:"patents", page:2, inventor:"Angelo Mascarenhas", language:"en", country:"us" });
      assert.equal(p.get("page"), "1");
      assert.equal(p.get("num"), "20");
      assert.equal(p.get("inventor"), "Angelo Mascarenhas");
      assert.equal(p.get("language"), "ENGLISH");
      assert.equal(p.get("country"), "US");
      const paper=await linkFor({mode:"scholar",author:"A Vaswani",title:"sparse attention",year_from:2020,year_to:2021});
      assert.equal(paper.get("q"), 'Python "sparse attention" author:"A Vaswani"');
      assert.equal(paper.get("as_ylo"),"2020");
      assert.equal(paper.get("as_yhi"),"2021");
    } else {
      assert.deepEqual(["icolor", "isize", "iorient", "itype"].map(k=>media.get(k)), ["blue", "large", "horizontal", "png"]);
      assert.equal((await linkFor({ host:"docs.python.org" })).get("text"), "Python host:docs.python.org");
      for (const site of ["docs.python.org", "Docs.Python.ORG"]) {
        const url = await linkFor({ site, host:"docs.python.org" });
        assert.equal(url.get("text"), "Python host:docs.python.org");
      }
      assert.equal((await linkFor({ domain:"ru" })).get("text"), "Python domain:ru");
      const forms=await linkFor({required_words:["лес","река"],word_forms:["горы"]});
      assert.equal(forms.get("text"),"Python +лес +река !горы");
    }
    for (const args of [{any_of:["one"]}, {any_of:["a", 3]}, {any_of:["a", 'x"']},
      ...(google ? [{author:"Smith"},{mode:"scholar",year_from:2022,year_to:2021},{mode:"scholar",author:'x"'}] :
        [{mode:"videos",required_words:["лес"]},{required_words:["слово site:example.org"]},{word_forms:["!слово"]}]),
      { image_color:"blue" }, {mode:"videos", any_of:["a", "b"]},
      google ? { mode:"web", inventor:"x" } : { site:"python.org", host:"docs.python.org" }]) {
      assert.equal((await invoke(id, "search_link", { query:"test", ...args })).status, "invalid_arguments");
    }
    advertised.set(id, config);
    if (isolated) assert.equal(config.browser_available, false);
    if (!isolated && !catalogOnly && visibility !== "direct") {
      assert.equal(config.bridge.status, "ready", "Connect one browser profile first");
      assert.equal(config.bridge.connected_profiles, 1);
      const extension = JSON.parse(await readFile(join(installedGoogle, "extension/manifest.json"), "utf8"));
      assert.equal(config.bridge.extension_version, extension.version, "Reload the search extension first");
    }
    const link = await invoke(id, "search_link", { query: "КЭАЗ A&B", page: 2, site: "keaz.ru", file_type: "pdf" });
    const url = new URL(link.search_url);
    const query = url.searchParams.get(id === "google-search" ? "q" : "text");
    assert.equal(query, `КЭАЗ A&B site:keaz.ru ${id === "google-search" ? "filetype" : "mime"}:pdf`);
    assert.equal(url.searchParams.get(id === "google-search" ? "start" : "p"), id === "google-search" ? "10" : "1");
    const linkModes = config.link_modes;
    assert.deepEqual([...linkModes, "chat"].sort(), [...config.search_modes].sort());
    for (const mode of linkModes) {
      const query = ["lens", "reverse_image"].includes(mode) ? "https://example.com/image.png" : "Python";
      const input = { mode, query };
      const manualLink = await invoke(id, "search_link", input);
      assert.equal(manualLink.status, "ok");
      assert.match(manualLink.search_url, /^https:\/\//u);
      assert.ok(config.search_modes.includes(mode));
      if (isolated) assert.equal((await invoke(id, "search", input)).status, "extension_disconnected");
    }
    assert.equal((await invoke(id, "search", { query: " ", limit: 0 })).status, "invalid_arguments");
    const invalidFile = await invoke(id, "read_saved_page", { query: "Python", html_path: "relative.html" });
    assert.equal(invalidFile.status, "saved_page_error");
    console.log(id, "validated icon, tool list, version, link modes and input errors", linkModes.length);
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
  if (!catalogOnly && !isolated) {
    const failures = [];
    for (const [id, config] of advertised) {
      const modes = strict ? config.search_modes : id === "google-search"
        ? ["web", "images", "videos", "news", "ai_mode"] : ["web", "images", "videos"];
      const queries = {
        web: "Python documentation", videos: "Python tutorial", images: "Python logo",
        news: "NASA Artemis", shopping: "sneakers", maps: "Музей космонавтики Москва",
        scholar: "attention is all you need", patents: "solar cells",
        ai_mode: "Почему небо голубое?", ai_overview: "Почему небо голубое?",
        chat: "Запомни слово «камыш» для следующего вопроса. Сколько будет 12 плюс 7?",
        lens: "https://www.python.org/static/community_logos/python-logo.png",
        reverse_image: "https://www.python.org/static/community_logos/python-logo.png",
      };
      const route = result => result.source === (visibility === "direct" ? "direct" : "browser_extension") &&
        result.visibility === visibility && (visibility !== "hidden" ||
          (result.tab_check?.created === 0 && result.tab_check?.new_tabs === 0));
      for (const mode of modes) {
        assert.ok(queries[mode], "Missing test query for " + mode);
        const request = { mode, query: queries[mode], limit: 2, visibility,
          ...(mode === "news" ? { language: "en", country: "us" } : {}) };
        const result = await invoke(id, "search", request);
        const content = mode === "chat" ? Boolean(result.conversation_id && /\b19\b|девятнадцать/iu.test(result.answer)) :
          ["ai_overview", "ai_mode"].includes(mode) ? /рассе|рэлей|scattering/iu.test(result.answer) :
          result.results?.some(row => /^https?:\/\//u.test(row.url || row.source_url || row.image_url || row.thumbnail_url));
        let success = result.status === "ok" && content && route(result);
        if (success && mode === "chat") {
          const next = await invoke(id, "search", { ...request, query: "Какое слово я попросил запомнить?",
            conversation_id: result.conversation_id });
          success = next.status === "ok" && route(next) && next.conversation_id === result.conversation_id &&
            /камыш/iu.test(next.answer);
          console.log(JSON.stringify({ id, mode: "follow_up", visibility, success, status: next.status, tabs: next.tab_check }));
        }
        console.log(JSON.stringify({ id, mode, visibility, status: result.status, success: Boolean(success),
          count: result.results?.length, answerLength: result.answer?.length, tabs: result.tab_check }));
        if (!success) failures.push([id, mode, result.status]);
      }
    }
    assert.deepEqual(failures, [], "Live acceptance failed");
  }
  if (isolated) await withBrowser(await findBrowser(), async cdp => {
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
    assert.equal(dirname(resolve(home)), resolve(tmpdir()));
    assert.match(basename(home), /^codex-search-e2e-[a-z0-9]+$/iu);
    await rm(home, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  } catch (error) {
    if (error.code !== "EBUSY") throw error;
    console.warn(`Windows still holds the temporary test directory: ${home}`);
  }
}

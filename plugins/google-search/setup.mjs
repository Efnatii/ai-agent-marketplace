// Standalone setup. Intentionally uses only Node built-ins before validating the package.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { lstat, mkdir, mkdtemp, readFile, readdir, rename, rm, rmdir, writeFile } from "node:fs/promises";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const parent = join(process.env.CODEX_HOME || join(homedir(), ".codex"), "search-bridge");
const target = join(parent, "extension");
const receipt = "codex-search-install.json";
const digest = data => createHash("sha256").update(data).digest("hex");
const json = async path => JSON.parse(await readFile(path, "utf8"));
const inspect = async path => lstat(path).catch(e => { if (e.code !== "ENOENT") throw e; });
const requireOk = (ok, message) => { if (!ok) throw new Error(message); };
const versionKey = s => {
  requireOk(/^\d+\.\d+\.\d+$/.test(s), "Некорректная версия расширения.");
  return s.split(".").reduce((k, n) => k * 65536 + Number(n), 0);
};

async function packageFiles() {
  const sums = await json(join(root, "files.sha256.json")).catch(() => {
    throw new Error("Список файлов files.sha256.json отсутствует или повреждён. Переустановите плагин.");
  });
  for (const required of [".codex-plugin/plugin.json",".mcp.json","server.mjs","setup.mjs","relay.mjs",
      "extension/manifest.json","extension/worker.mjs","extension/vendor/linkedom.mjs"]) {
    requireOk(sums && Object.hasOwn(sums,required), "Неполный список файлов. Переустановите плагин.");
  }
  const contents = new Map();
  for (const [name, expected] of Object.entries(sums)) {
    requireOk(name.split("/").every(p => p !== "." && p !== ".." && /^[\w.-]+$/.test(p)), "Недопустимый путь в списке файлов.");
    const path = join(root, name);
    requireOk((await inspect(path))?.isFile(), "Нет файла " + name + ". Переустановите плагин.");
    const bytes = await readFile(path);
    const normalized = name.endsWith(".png") ? bytes : bytes.toString("utf8").replace(/\r\n/g, "\n");
    requireOk(digest(normalized) === expected, "Изменён файл " + name + ". Восстановите пакет из маркетплейса.");
    if (name.startsWith("extension/")) contents.set(name.slice(10), bytes);
  }
  const plugin = await json(join(root, ".codex-plugin", "plugin.json"));
  const manifest = JSON.parse(contents.get("manifest.json").toString("utf8"));
  const { extensionId, defaultPort, localEndpoint } = await import("./bridge-contract.mjs");
  const derived = digest(Buffer.from(manifest.key, "base64")).slice(0, 32)
    .replace(/./g, c => String.fromCharCode(97 + parseInt(c, 16)));
  requireOk(derived === extensionId, "Идентификаторы расширения и моста различаются.");
  const port = process.env.CODEX_SEARCH_PORT ?? String(defaultPort);
  requireOk(localEndpoint("http://127.0.0.1:" + port) && /^\d+$/.test(port), "Задайте CODEX_SEARCH_PORT от 1024 до 65535 или уберите переменную.");
  const packets = [
    {method:"initialize",params:{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"local-setup",version:"1"}}},
    {method:"tools/list"},
    {method:"tools/call",params:{name:"search_link",arguments:{query:"Python"}}}
  ].map((p,id) => JSON.stringify({jsonrpc:"2.0",id:id+1,...p}));
  const output = execFileSync(process.execPath, ["server.mjs"], { cwd:root, windowsHide:true, timeout:12000,
    encoding:"utf8", stdio:"pipe", input:packets.join("\n")+"\n" });
  const [hello, list, link] = output.trim().split("\n").map(line => JSON.parse(line).result);
  const names = list.tools.map(t => t.name);
  requireOk(hello.serverInfo.version === plugin.version && hello.serverInfo.name === plugin.name &&
    ["search","search_link","suggest","read_saved_page","refresh_accounts","capabilities"].every(n=>names.includes(n)) &&
    !link.isError && link.content.length === 1 && link.content[0].text.includes("https://"), "Проверка локальных команд не прошла.");
  console.log(plugin.interface.displayName + " " + plugin.version + " · Node.js " + process.versions.node);
  console.log("Проверены файлы пакета и запуск сервера. Команд — " + names.length + ". Ссылка на поиск сформирована без запроса к сайту.");
  console.log("В комплекте «Поисковый мост Codex» " + manifest.version + ". Адрес http://127.0.0.1:" + port);
  return {contents, manifest, extensionId};
}

async function verifyFolder(path, expected) {
  const entries = await readdir(path, {recursive:true,withFileTypes:true});
  const found = new Set();
  for (const e of entries) {
    const file = join(e.parentPath, e.name);
    const name = relative(path, file).split(sep).join("/");
    requireOk(e.isFile() || e.isDirectory(), "Обнаружена ссылка в папке расширения. Изменения отменены.");
    if (e.isDirectory() || name === receipt) continue;
    requireOk(Object.hasOwn(expected, name) && digest(await readFile(file)) === expected[name],
      "В папке обнаружен новый или изменённый файл " + name + ". Сохраните изменения отдельно.");
    found.add(name);
  }
  requireOk(found.size === Object.keys(expected).length, "Папка расширения неполна. Сохраните её отдельно перед повторной установкой.");
}

async function install({contents, manifest, extensionId}) {
  requireOk(isAbsolute(parent), "Укажите абсолютный путь в CODEX_HOME.");
  await mkdir(parent, {recursive:true});
  requireOk((await lstat(parent)).isDirectory(), "Папка моста не должна быть ссылкой.");
  const lock = join(parent,".install-lock");
  await mkdir(lock);
  try {
    const current = await inspect(target);
    if (current) {
      requireOk(current.isDirectory() && (await inspect(join(target,receipt)))?.isFile(),
        "По этому пути уже есть другая папка. Она оставлена без изменений.");
      const prior = await json(join(target, receipt));
      requireOk(prior.extensionId === extensionId && prior.files, "Неизвестная установка. Папка не изменена.");
      await verifyFolder(target, prior.files);
      requireOk(versionKey(manifest.version) >= versionKey(prior.version),
        "Уже установлена более новая версия моста. Обновите этот плагин.");
      if (manifest.version === prior.version) {
        requireOk(contents.size === Object.keys(prior.files).length, "Состав двух сборок одной версии различается.");
        for (const [name, bytes] of contents) {
          const old = await readFile(join(target,name));
          requireOk(old.equals(bytes) || (!name.endsWith(".png") &&
            old.toString().replace(/\r\n/g,"\n") === bytes.toString().replace(/\r\n/g,"\n")),
            "Сборки расширения одной версии различаются. Существующая папка сохранена.");
        }
        console.log("Эта версия уже установлена. Повторная копия не нужна.");
        return;
      }
    }
    const stage = await mkdtemp(join(parent,".stage-"));
    try {
      const files = {};
      for (const [name, bytes] of contents) {
        const path = join(stage,name);
        await mkdir(dirname(path),{recursive:true});
        await writeFile(path,bytes,{flag:"wx"});
        files[name] = digest(bytes);
      }
      await writeFile(join(stage,receipt),JSON.stringify({extensionId,version:manifest.version,files}),{flag:"wx"});
      await verifyFolder(stage,files);
      const backup = current && join(parent,"previous-"+Date.now());
      if (backup) await rename(target,backup);
      try { await rename(stage,target); }
      catch (e) { if (backup) await rename(backup,target); throw e; }
      if (backup) console.log("Предыдущая копия сохранена в " + backup);
    } finally { await rm(stage,{force:true,recursive:true}); }
  } finally { await rmdir(lock); }
}

async function connect({manifest}) {
  const {bridgeHealth} = await import("./bridge-client.mjs");
  const h = await bridgeHealth(true);
  requireOk(h.status!=="multiple_extensions", "Оставьте «Принимать запросы Codex» только в одном профиле.");
  requireOk(h.status!=="extension_disconnected", "Служба работает. Загрузите расширение и включите «Принимать запросы Codex» в одном профиле.");
  requireOk(h.status==="ready" && h.connected_profiles===1, process.env.CODEX_SEARCH_PORT ?
    "Проверьте порт и запустите node relay.mjs с тем же CODEX_SEARCH_PORT." :
    "Служба не ответила. Проверьте доступность локального порта и разрешение запускать Node.js.");
  requireOk(versionKey(h.extension_version) >= versionKey(manifest.version) && h.profile_reader_version===h.extension_version,
    "Обновите папку командой node setup.mjs --install и перезагрузите расширение в браузере.");
  console.log("Подключён один профиль. Расширение и модуль Яндекс ID " + h.extension_version + ".");
}

try {
  const [mode = "--check", ...rest] = process.argv.slice(2);
  requireOk(Number(process.versions.node.split(".")[0])>=24,"Установите Node.js 24 или новее.");
  requireOk(["--check","--install","--connect"].includes(mode) && !rest.length,
    "Используйте node setup.mjs с одним параметром --check, --install или --connect.");
  const pkg = await packageFiles();
  if (mode === "--install") {
    await install(pkg);
    console.log("Папка для загрузки в браузере\n"+target);
    console.log("Загрузите её как распакованное расширение или перезагрузите существующее из этой папки. Затем выполните node setup.mjs --connect.");
  } else if (mode === "--connect") await connect(pkg);
  else console.log("Локальная проверка пройдена. Для поиска с аккаунтом выполните node setup.mjs --install.");
} catch (error) {
  console.error("Настройка не завершена. "+(error.code==="EEXIST" ? "Проверьте, не идёт ли другая установка в этой папке." : error.message));
  process.exitCode = 1;
}

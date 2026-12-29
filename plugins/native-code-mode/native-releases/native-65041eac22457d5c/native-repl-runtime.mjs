// Resolve versioned files from the same desktop-owned launcher that Codex uses.
// No PATH search for the REPL or fallback to an unrelated executable.
import fs from 'node:fs/promises';
import { readdirSync, realpathSync } from 'node:fs';
import { execFile } from 'node:child_process';
import path from 'node:path';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';
import { nativeHelper } from './native-package-layout.mjs';

const windowsPackage = /^[a-z]:\\Program Files\\WindowsApps\\OpenAI\.Codex_[\d.]+_[a-z0-9]+__2p2nqsd0c76g0\\app\\resources(?=\\|$)/i;
const browserVersion = /(\\plugins\\cache\\openai-bundled\\browser\\)[\d.]+(\\scripts\\browser-service\.mjs)$/i;
const packageName = /\\(OpenAI\.Codex_[\d.]+_[a-z0-9]+__2p2nqsd0c76g0)$/i;
const run = promisify(execFile);
const packageLookup = fileURLToPath(new URL('./native-codex-package.exe', import.meta.url));

function section(source, name) {
  const lines = source.split(/\r?\n/);
  const header = `[${name}]`;
  const first = lines.findIndex(line => line.trim() === header);
  if (first < 0) return [];
  if (lines.some((line, i) => i > first && line.trim() === header)) throw new Error(`Duplicate ${name} section`);
  const end = lines.findIndex((line, i) => i > first && /^\s*\[/.test(line));
  return lines.slice(first + 1, end < 0 ? lines.length : end);
}

function desktopString(lines, key) {
  const entries = lines.map(line => /^\s*([a-z_][a-z_0-9]*)\s*=\s*(.*?)\s*$/i.exec(line)).filter(m => m?.[1] === key);
  if (!entries.length) return undefined;
  if (entries.length !== 1) throw new Error(`Duplicate desktop field ${key}`);
  const source = entries[0][2];
  const literal = /^'([^']*)'\s*(?:#.*)?$/.exec(source);
  if (literal) return literal[1];
  const basic = /^("(?:[^"\\]|\\.)*")\s*(?:#.*)?$/.exec(source);
  if (basic) return JSON.parse(basic[1]);
  throw new Error(`Unexpected desktop field ${key}`);
}

function stagedCodexPath(candidate, localAppData, layout) {
  if (!localAppData || !path.win32.isAbsolute(localAppData)
      || !candidate || !path.win32.isAbsolute(candidate)) return;
  const root = path.win32.join(localAppData, 'OpenAI', 'Codex').toLowerCase();
  const normalized = path.win32.normalize(candidate);
  if (normalized.toLowerCase().startsWith(root) && layout.test(normalized.slice(root.length))) return normalized;
}

async function registeredCodexResources(codexHome) {
  const resolver = nativeHelper(packageLookup, path.join(codexHome, 'packages', 'native'));
  const { stdout } = await run(resolver, [], {
    windowsHide: true, timeout: 2500, maxBuffer: 64 * 1024,
  });
  const location = stdout.trim();
  const name = packageName.exec(location)?.[1];
  const arch = process.arch === 'ia32' ? 'x86' : process.arch;
  const resources = path.win32.join(location, 'app', 'resources');
  if (!name?.toLowerCase().endsWith(`_${arch}__2p2nqsd0c76g0`)
      || windowsPackage.exec(resources)?.[0].toLowerCase() !== resources.toLowerCase()) {
    throw new Error('Native could not verify the installed Codex package location');
  }
  return resources;
}

function resourcesForRunningNode() {
  const executable = path.win32.normalize(process.execPath);
  const resources = windowsPackage.exec(executable)?.[0];
  if (resources && /^\\cua_node\\bin\\node\.exe$/i.test(executable.slice(resources.length))) {
    return resources;
  }
}

async function sameReplBuild(staged, packaged) {
  const stagedHandle = await fs.open(staged, 'r');
  let packagedHandle;
  try {
    packagedHandle = await fs.open(packaged, 'r');
    const [stagedFile, packagedFile] = await Promise.all([stagedHandle.stat(), packagedHandle.stat()]);
    if (!stagedFile.isFile() || !packagedFile.isFile() || stagedFile.size !== packagedFile.size) return false;

    // Compare the full images directly with bounded buffers on each connection.
    const stagedChunk = Buffer.alloc(1024 * 1024);
    const packagedChunk = Buffer.alloc(stagedChunk.length);
    for (;;) {
      const [actual, expected] = await Promise.all([
        readChunk(stagedHandle, stagedChunk), readChunk(packagedHandle, packagedChunk),
      ]);
      if (actual !== expected || !stagedChunk.subarray(0, actual).equals(packagedChunk.subarray(0, expected))) return false;
      if (actual < stagedChunk.length) return true;
    }
  } finally {
    await Promise.all([stagedHandle.close(), packagedHandle?.close()]);
  }
}

async function readChunk(file, buffer) {
  let offset = 0;
  while (offset < buffer.length) {
    const { bytesRead } = await file.read(buffer, offset, buffer.length - offset, null);
    if (!bytesRead) break;
    offset += bytesRead;
  }
  return offset;
}

export async function resolveNativeDesktop(codexHome, runtimeArg, inherited) {
  // Start Windows package discovery before the first file-system await.
  // Resolve exactly once per connection, never reuse a previous package.
  const registeredDesktop = runtimeArg === '--registered-desktop-runtime';
  const registered = registeredDesktop ? registeredCodexResources(codexHome) : undefined;
  registered?.catch(()=>{}); // Missing config still has its own diagnostic.
  const configuration = await fs.readFile(path.join(codexHome, 'config.toml'), 'utf8');
  const managed = section(configuration, 'mcp_servers.node_repl');
  const managedEnv = section(configuration, 'mcp_servers.node_repl.env');
  // The installed Desktop route can connect before Desktop writes its
  // managed REPL entry. Select the registered package for that startup only
  // when this bridge was registered to use the installed Desktop runtime.
  const explicitExecutable = registeredDesktop ? undefined : runtimeArg;
  const configuredCommand = explicitExecutable ?? desktopString(managed, 'command');
  const earlyResources = registeredDesktop && configuredCommand === undefined
    ? await registered : undefined;
  const command = configuredCommand
    ?? (earlyResources && path.win32.join(earlyResources, 'cua_node', 'bin', 'node_repl.exe'));
  if (!command || !path.win32.isAbsolute(command) || !/^node_repl\.exe$/i.test(path.win32.basename(command))) {
    throw new Error('The desktop-managed Node REPL must name an absolute node_repl.exe');
  }
  let nativeExecutable = path.win32.normalize(command);
  const stagedRepl = !explicitExecutable && stagedCodexPath(nativeExecutable, inherited.LOCALAPPDATA,
    /^\\runtimes\\cua_node\\[a-f0-9]{16}\\bin\\node_repl\.exe$/i);
  const stagedLauncher = stagedRepl && stagedCodexPath(desktopString(managedEnv, 'CODEX_CLI_PATH'),
    inherited.LOCALAPPDATA, /^\\bin\\[a-f0-9]{16}\\codex\.exe$/i);
  const packageRepl = root => path.win32.join(root, 'cua_node', 'bin', 'node_repl.exe');
  const hintedPackage = windowsPackage.exec(nativeExecutable)?.[0];
  const packageLayout = hintedPackage
    && nativeExecutable.toLowerCase() === packageRepl(hintedPackage).toLowerCase();
  if (registeredDesktop && (stagedRepl || (packageLayout && !earlyResources))) {
    // At upgrade the per-profile paths can still point to the previous build.
    // In registered mode the Windows package registration is authoritative.
    // Never open, hash, load, or execute a staged image in this mode. The REPL
    // and its launcher must both come from the same registered package below.
    const root = await registered;
    nativeExecutable = packageRepl(root);
  } else if (stagedRepl) {
    // The portable installer starts this server with Node from the signed
    // Desktop package. Check the managed REPL against that package first.
    // Installation or update can leave another managed build in the profile.
    let resources = resourcesForRunningNode();
    const resolveRepl = packageRepl;
    if (!resources || !await sameReplBuild(stagedRepl, resolveRepl(resources))) {
      resources = await registeredCodexResources(codexHome);
      if (!await sameReplBuild(stagedRepl, resolveRepl(resources))) {
        throw new Error('The staged Node REPL does not match the registered Codex build');
      }
    }
    if (stagedLauncher) {
      const [stagedCli, packagedCli] = await Promise.all([
        fs.stat(stagedLauncher), fs.stat(path.win32.join(resources, 'codex.exe')),
      ]);
      if (!stagedCli.isFile() || !packagedCli.isFile() || stagedCli.size !== packagedCli.size) {
        throw new Error('The staged launcher does not match the registered Codex build');
      }
    }
    nativeExecutable = resolveRepl(resources);
  }
  const match = windowsPackage.exec(nativeExecutable);
  if (!explicitExecutable && (!match || !/^\\cua_node\\bin\\node_repl\.exe$/i.test(nativeExecutable.slice(match[0].length)))) {
    throw new Error('The desktop-managed Node REPL is outside the expected Codex package layout');
  }
  if (!(await fs.stat(nativeExecutable)).isFile()) throw new Error('The desktop-managed Node REPL is missing');

  const environment = { ...inherited };
  if (match) {
    // Move existing runtime paths to the same location within the installed
    // package. Do not import a managed trust list or add new search directories.
    for (const key of ['NODE_REPL_NODE_PATH', 'NODE_REPL_NODE_MODULE_DIRS', 'NODE_REPL_TRUSTED_CODE_PATHS', 'CODEX_CLI_PATH']) {
      if (!environment[key]) continue;
      environment[key] = environment[key].split(';').map(item => {
        if (!item) return item;
        const normalized = path.win32.normalize(item);
        const old = windowsPackage.exec(normalized);
        if (!old || old[0].toLowerCase() === match[0].toLowerCase()) return item;
        return match[0] + normalized.slice(old[0].length);
      }).join(';');
    }
  }
  // Keep the kernel launcher paired with the managed Node REPL. Without
  // it, the stock REPL can start without enforcing the thread's permissions.
  if (match && nativeExecutable.toLowerCase() === path.win32.join(match[0], 'cua_node', 'bin', 'node_repl.exe').toLowerCase()) {
    const bundledLauncher = path.win32.join(match[0], 'codex.exe');
    const configuredLauncher = environment.CODEX_CLI_PATH;
    if ((configuredLauncher && (!path.win32.isAbsolute(configuredLauncher)
        || ![bundledLauncher, stagedLauncher].some(candidate => candidate
          && candidate.toLowerCase() === path.win32.normalize(configuredLauncher).toLowerCase())))
        || !(await fs.stat(bundledLauncher).catch(() => null))?.isFile()) {
      throw new Error('Native cannot start Node without a valid bundled Codex launcher (CODEX_CLI_PATH)');
    }
    environment.CODEX_CLI_PATH = bundledLauncher;
  }
  // Refresh only the already trusted browser service when its versioned path
  // names the same bundled service. Preserve every other trust entry.
  const managedBrowserServices = desktopString(managedEnv, 'NODE_REPL_TRUSTED_SERVICES');
  if (environment.NODE_REPL_TRUSTED_SERVICES && managedBrowserServices) {
    const existing = JSON.parse(environment.NODE_REPL_TRUSTED_SERVICES);
    const desktop = JSON.parse(managedBrowserServices);
    const versionless = value => typeof value === 'string' && browserVersion.test(path.win32.normalize(value))
      ? path.win32.normalize(value).replace(browserVersion, '$1*$2').toLowerCase() : null;
    if (existing.browser !== desktop.browser && versionless(existing.browser) && versionless(existing.browser) === versionless(desktop.browser)) {
      const currentBrowser = await fs.stat(desktop.browser).catch(() => null);
      if (currentBrowser?.isFile()) {
        environment.NODE_REPL_TRUSTED_SERVICES = JSON.stringify({ ...existing, browser: desktop.browser });
        const version = desktopString(managedEnv, 'BROWSER_USE_CODEX_APP_VERSION');
        if (/^\d+(?:\.\d+)+$/.test(version ?? '') && /^\d+(?:\.\d+)+$/.test(environment.BROWSER_USE_CODEX_APP_VERSION ?? '')) {
          environment.BROWSER_USE_CODEX_APP_VERSION = version;
        }
      }
    }
  }
  const desktopPipe = desktopString(managedEnv, 'SKY_CUA_NATIVE_PIPE_DIRECTORY');
  if (desktopPipe) {
    if (!/^\\\\\.\\pipe\\codex-computer-use-[a-f0-9-]+$/i.test(desktopPipe)) throw new Error('Invalid desktop-managed Computer Use pipe address');
    environment.SKY_CUA_NATIVE_PIPE_DIRECTORY = desktopPipe;
  }
  return { nativeExecutable, environment, desktopPipe };
}

// Node REPL allocates its kernel assets during the MCP handshake and writes
// them on the first execution. Give the host its own stable directory so
// session cleanup of the shared Windows temp tree cannot remove the assets.
export async function prepareNativeTemp(codexHome, inherited) {
  if (process.platform !== 'win32') return inherited;
  const home = await fs.realpath(codexHome);
  const root = path.join(home, 'code-mode', 'native-tmp');
  await fs.mkdir(root, {recursive: true});
  const resolved = await fs.realpath(root);
  if (resolved.toLowerCase() !== root.toLowerCase()) throw new Error('Native REPL temp root must not redirect');
  const environment = Object.fromEntries(Object.entries(inherited).filter(([name]) => !/^(temp|tmp|tmpdir)$/i.test(name)));
  for (const name of ['TEMP', 'TMP', 'TMPDIR']) environment[name] = resolved;
  return environment;
}

export async function isolateNodeKernelAssets(environment) {
  if (process.platform !== 'win32') return { environment };
  const base = environment.TEMP;
  const temp = await fs.mkdtemp(path.join(base, 'node-repl-'));
  let directory;
  let previous = new Set();

  function checkResolvedDirectory(folder, resolved) {
    if (resolved.toLowerCase() !== folder.toLowerCase()) {
      throw new Error('Node REPL asset directory must not redirect');
    }
  }

  async function checkDirectory(folder) {
    checkResolvedDirectory(folder, await fs.realpath(folder));
  }

  function remember() {
    if (directory) return;
    checkResolvedDirectory(temp, realpathSync(temp));
    const candidates = readdirSync(temp, { withFileTypes: true })
      .filter(entry => entry.isDirectory() && !previous.has(entry.name) && /^\.tmp[a-z0-9]{6}$/i.test(entry.name));
    if (candidates.length === 1) directory = path.join(temp, candidates[0].name);
  }

  async function restoreDirectory(folder) {
    try {
      await checkDirectory(folder);
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
      await fs.mkdir(folder).catch(error => {
        if (error.code !== 'EEXIST') throw error;
      });
      await checkDirectory(folder);
    }
  }

  return {
    environment: { ...environment, TEMP: temp, TMP: temp, TMPDIR: temp },
    remember,
    async nextProcess() {
      // A killed REPL can leave its private TempDir behind. Never attach a
      // replacement to that directory or remove files left by the old host.
      await checkDirectory(base);
      await restoreDirectory(temp);
      previous = new Set(await fs.readdir(temp));
      directory = undefined;
    },
    async ensure() {
      remember();
      if (!directory) return;
      try {
        await checkDirectory(directory);
      } catch (error) {
        if (error.code !== 'ENOENT') throw error;
        // The stock REPL retains its original TempDir name and rebuilds the
        // packaged files at kernel startup. Restore only that known directory.
        await checkDirectory(base);
        await restoreDirectory(temp);
        await restoreDirectory(directory);
      }
    },
    async release() {
      await fs.rmdir(temp).catch(error => {
        if (!['ENOENT', 'ENOTEMPTY', 'EBUSY'].includes(error.code)) throw error;
      });
    },
  };
}

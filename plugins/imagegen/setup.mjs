#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import { cp, mkdir, readFile, rename, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { home, state, settings, settingsFile, venv, python } from './setup/runtime.mjs';

const root = import.meta.dirname;
const win = process.platform === 'win32';
const systemPython = win ? 'python.exe' : 'python3';
const relay = path.join(state, 'google');
const profilePath = path.join(home, 'imagegen-connection.json');
const { values: flags } = parseArgs({ options: {
  check: { type: 'boolean' }, install: { type: 'boolean' }, google: { type: 'boolean' },
  'serve-google': { type: 'boolean' }, python: { type: 'string' }, profile: { type: 'string' },
  workdir: { type: 'string' }, 'ffmpeg-dir': { type: 'string' }, help: { type: 'boolean' },
}});

function probe(command, args) {
  return spawnSync(command, args, { windowsHide: true, timeout: 15000, stdio: 'ignore' }).status === 0;
}
function run(command, args) {
  const child = spawnSync(command, args, { stdio: 'inherit', windowsHide: true });
  if (child.error) throw child.error;
  if (child.status !== 0) throw new Error('Команда ' + command + ' завершилась с кодом ' + child.status);
}
function hasPython(bin) {
  return probe(bin, ['-I', '-c', 'import sys; sys.exit(sys.version_info < (3,11))']);
}
function hasRaster(bin) {
  return probe(bin, ['-B', '-X', 'utf8', '-c',
    'import tomllib,io; from PIL import Image; Image.new("RGB",(2,2)).save(io.BytesIO(),format="WEBP")']);
}
function hasGoogle(bin, folder = relay) {
  return existsSync(bin) && existsSync(path.join(folder, 'extension/manifest.json')) &&
    existsSync(path.join(folder,'run-google-image-relay.py')) &&
    probe(bin, ['-I', '-B', '-c', 'import sys; sys.path.insert(0,sys.argv[1]); import uvicorn,google_ai_scraper.app', path.join(folder,'server')]);
}
function hasMedia(dir) {
  return ['ffmpeg', 'ffprobe'].every(tool => probe(path.join(dir || '', tool + (win ? '.exe' : '')), ['-version']));
}
async function preparePython() {
  const marker = path.join(state, 'managed-venv');
  if (existsSync(venv) && !existsSync(marker)) throw new Error('Каталог занят другим окружением. Проверьте ' + venv);
  const useUv = !flags.python && probe('uv', ['--version']);
  if (!existsSync(python)) {
    const choices = flags.python ? [flags.python] : win ? ['python.exe', 'python3.exe'] : ['python3'];
    const base = !useUv && choices.find(bin => hasPython(bin) && probe(bin, ['-I', '-m', 'venv', '--help'])
      && probe(bin, ['-I', '-c', 'import ensurepip']));
    if (!useUv && !base) throw new Error('Установите uv или Python 3.11+ с venv и pip. Для своего Python задайте --python с абсолютным путём.');
    await writeFile(marker, 'ImageGen v1\n');
    if (useUv) run('uv', ['venv', '--python', '3.12', venv]);
    else run(base, ['-I', '-m', 'venv', venv]);
  }
  if (!hasPython(python)) throw new Error('Проверьте Python в ' + venv);
  const args = ['install', '--only-binary=:all:', '--require-hashes', '-r', path.join(root,'setup/core.txt')];
  if (flags.google) args.push('-r', path.join(root, 'setup/google.txt'));
  if (useUv) run('uv', ['pip', ...args, '--python', python]);
  else {
    if (!probe(python, ['-I','-m','pip','--version'])) run(python, ['-I','-m','ensurepip']);
    run(python, ['-I','-m','pip','--disable-pip-version-check', ...args]);
  }
  if (!hasRaster(python)) throw new Error('Проверка Python, Pillow и WebP не пройдена.');
}
async function prepareGoogle() {
  const source = path.join(root, 'google');
  const manifest = JSON.parse(await readFile(path.join(root, 'setup/google-files.json'), 'utf8'));
  for (const [file, expected] of Object.entries(manifest.files)) {
    const bytes = await readFile(path.join(source, file));
    const data = file.endsWith('.png') ? bytes : bytes.toString('utf8').replaceAll('\r\n', '\n');
    if (createHash('sha256').update(data).digest('hex') !== expected) throw new Error('Повреждён компонент Google ' + file);
  }
  if (existsSync(relay) && !existsSync(path.join(relay, '.imagegen-managed'))) {
    throw new Error('Папка Google уже занята. Проверьте ' + relay);
  }
  const updating = existsSync(relay);
  const files = [...Object.keys(manifest.files), 'run-google-image-relay.py', 'Install-GoogleImageRelayTask.ps1', 'TURNDOWN-LICENSE.txt'];
  const same = updating && (await Promise.all(files.map(async file => {
    const old = await readFile(path.join(relay,file)).catch(() => null);
    return old && old.equals(await readFile(path.join(source,file)));
  }))).every(Boolean);
  if (!hasGoogle(python, source)) throw new Error('Импорт моста Google не прошёл. Проверьте зависимости Python.');
  if (!same) {
    const stage = path.join(state, 'google-install-' + randomUUID());
    await cp(source, stage, { recursive: true, errorOnExist: true, force: false });
    await writeFile(path.join(stage, '.imagegen-managed'), manifest.extension);
    const previous = path.join(state, 'google-backup-' + randomUUID());
    if (updating) await rename(relay, previous);
    try { await rename(stage, relay); }
    catch (error) { if (updating) await rename(previous, relay); throw error; }
    if (updating) console.log('Предыдущие файлы Google сохранены в ' + previous);
  }
  console.log('Загрузите распакованное расширение из ' + path.join(relay, 'extension'));
  console.log('Запуск моста в терминале — node "' + path.join(root, 'setup.mjs') + '" --serve-google');
}
async function install() {
  for (const name of ['workdir','ffmpeg-dir','python']) {
    if (flags[name] !== undefined && !path.isAbsolute(flags[name])) throw new Error('--' + name + ' требует абсолютного пути.');
  }
  if (flags.profile !== undefined) {
    if (!['openai','opencodex','codex','cliproxyapi'].includes(flags.profile)) throw new Error('Выберите openai, opencodex, codex или cliproxyapi.');
    if (process.env.IMAGEGEN_CONFIG || existsSync(profilePath)) throw new Error('Сохранённое подключение оставлено без изменения. Повторите без --profile.');
  }
  const current = await settings();
  const workdir = flags.workdir || current.workdir || path.join(state, 'outputs');
  const ffmpeg = flags['ffmpeg-dir'] || current.ffmpeg;
  if (flags['ffmpeg-dir'] && !hasMedia(ffmpeg)) throw new Error('В указанной папке нужны работающие ffmpeg и ffprobe.');
  await mkdir(state, { recursive: true });
  await preparePython();
  await mkdir(workdir, { recursive: true });
  if (flags.google) await prepareGoogle();
  const temporary = settingsFile + '.' + randomUUID();
  await writeFile(temporary, JSON.stringify({ schema: 1, workdir, ffmpeg }, null, 2) + '\n', { flag:'wx' });
  await rename(temporary, settingsFile);
  if (flags.profile) await writeFile(profilePath, JSON.stringify({profile: flags.profile}, null, 2) + '\n', {flag:'wx'});
}
async function check() {
  const local = await settings();
  const override = process.env.IMAGEGEN_MCP_PYTHON || process.env.IMAGEGEN_PYTHON;
  const bin = override || (local.schema ? python : systemPython);
  const ready = (!override || path.isAbsolute(override)) && hasRaster(bin);
  const profile = process.env.IMAGEGEN_CONFIG || profilePath;
  const output = process.env.IMAGEGEN_MCP_WORKDIR || local.workdir;
  const configured = profile && existsSync(profile);
  console.log('Node.js ' + process.version + ' · ImageGen');
  console.log('Python 3.11+, Pillow, WebP — ' + (ready ? 'готово' : 'нужна настройка') + ' · ' + bin);
  if (override) console.log('Путь Python задан окружением и имеет приоритет над установкой ImageGen.');
  const validOutput = !output || (path.isAbsolute(output) && await stat(output).then(info => info.isDirectory(), () => false));
  console.log('Результаты — ' + (!validOutput ? 'проверьте папку ' + output : output || 'передавайте workdir при вызове'));
  console.log('curl — ' + (probe(win ? 'curl.exe' : 'curl', ['--version']) ? 'найден' : 'нужен для HTTP'));
  console.log('Медиа — ' + (hasMedia(process.env.IMAGEGEN_FFMPEG_DIR || local.ffmpeg) ? 'ffmpeg и ffprobe готовы' : 'для аудио и видео установите FFmpeg с ffprobe'));
  let valid = true;
  if (configured) {
    try {
      const doc = JSON.parse((await readFile(profile, 'utf8')).replace(/^\uFEFF/, ''));
      valid = !!doc && typeof doc === 'object' && !Array.isArray(doc) && (!doc.profile || ['openai','opencodex','codex','cliproxyapi','custom'].includes(doc.profile));
    } catch { valid = false; }
  } else if (process.env.IMAGEGEN_CONFIG) valid = false;
  console.log('Профиль — ' + (!valid ? 'проверьте JSON или путь ' + profile : configured ? 'найден, вход не проверялся' : 'можно выбрать при вызове'));
  const googleReady = existsSync(python) && hasGoogle(python);
  console.log('Мост Google — ' + (googleReady ? 'компоненты установлены' : 'дополнительно доступны через --install --google'));
  if (googleReady) {
    let status;
    try {
      const response = await fetch('http://127.0.0.1:15551/health', {redirect:'error', signal: AbortSignal.timeout(2500)});
      if (response.ok) status = await response.json();
    } catch {}
    const version = JSON.parse(await readFile(path.join(relay,'extension/manifest.json'),'utf8')).version;
    console.log('Google на 127.0.0.1:15551 — ' + (status?.status !== 'ok' ? 'мост не отвечает' :
      !status.extension_connected ? 'ожидается браузер' : status.imagegen_extension_revision !== version ? 'обновите расширение' : 'расширение подключено'));
  }
  if (!ready) console.log('Для установки выполните node "' + path.join(root, 'setup.mjs') + '" --install');
  if (!ready || !valid || !validOutput) process.exitCode = 1;
}
try {
  if (Number(process.versions.node.split('.')[0]) < 24) throw new Error('Для ImageGen нужен Node.js 24 или новее.');
  if (flags.help) console.log('node setup.mjs --check | --install [--google] [--profile openai|codex|opencodex|cliproxyapi] [--python PATH] [--ffmpeg-dir DIR] [--workdir DIR] | --serve-google');
  else if (flags['serve-google']) {
    if (Object.keys(flags).length !== 1 || !hasGoogle(python)) throw new Error('Сначала выполните node setup.mjs --install --google');
    run(python, ['-I', '-B', path.join(relay, 'run-google-image-relay.py'), '--upstream', path.join(relay, 'server')]);
  } else {
    if (flags.install && flags.check) throw new Error('Выберите --install или --check.');
    if (!flags.install && Object.keys(flags).some(key => key !== 'check')) throw new Error('Для изменения настроек добавьте --install.');
    if (flags.install) await install();
    await check();
  }
} catch (error) { console.error('ImageGen · ' + error.message); process.exitCode = 1; }

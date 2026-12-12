import { readFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import path from 'node:path';

export const home = process.env.CODEX_HOME || path.join(homedir(), '.codex');
if (!path.isAbsolute(home)) throw new Error('CODEX_HOME must be absolute.');
export const state = path.join(home, 'imagegen');
export const settingsFile = path.join(state, 'settings.json');
export const venv = path.join(state, 'venv');
export const python = path.join(venv, process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');

export async function settings() {
  let contents;
  try { contents = await readFile(settingsFile, 'utf8'); }
  catch (error) { if (error.code === 'ENOENT') return {}; throw error; }
  let config;
  try { config = JSON.parse(contents); } catch { throw new Error('Invalid settings file: ' + settingsFile); }
  if (config?.schema !== 1 || !path.isAbsolute(config.workdir || '') ||
      (config.ffmpeg && !path.isAbsolute(config.ffmpeg))) throw new Error('Check settings in ' + settingsFile);
  return config;
}

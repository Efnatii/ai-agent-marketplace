import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { maxCountedOmissions, renderObservedProcesses } from './native-process-launch-details.mjs';

const receiptLimit = 96 * 1024;
const systemConsole = path.win32.join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', 'conhost.exe').toLowerCase();

export async function preparePowerShellReceipt(directory) {
  const file = path.join(directory, 'powershell-processes');
  let handle;
  try {
    const empty = await fs.open(file, 'wx', 0o600);
    await empty.close();
    handle = await fs.open(file, 'r');
  } catch {
    await fs.unlink(file).catch(() => {});
    return;
  }
  const nonce = randomUUID();
  return {
    option: ['--process-receipt', file, nonce],
    async read() {
      try {
        const { size } = await handle.stat();
        if (size === 0 || size > receiptLimit) return;
        const buffer = Buffer.alloc(size);
        const { bytesRead } = await handle.read(buffer, 0, size, 0);
        if (bytesRead !== size) return;
        return formatReceipt(buffer.toString('utf8'), nonce);
      } catch {
        // The helper may be unable to report under the current permissions.
      }
    },
    async close() {
      await handle.close().catch(() => {});
      await fs.unlink(file).catch(() => {});
    },
  };
}

function formatReceipt(text, nonce) {
  const [version, count, ...lines] = text.trimEnd().split(/\r?\n/);
  const recordsActivity = version === 'native-windows-job-v2 ' + nonce;
  if ((!recordsActivity && version !== 'native-windows-job-v1 ' + nonce) ||
      !/^\d{1,10}$/.test(count) || lines.pop() !== 'end'
      || lines.length > 64 || lines.length > Number(count)) return;
  const records = [];
  for (const line of lines) {
    const match = /^(\+?)(\?|\d{1,10}) ([A-Za-z0-9+/]+={0,2})$/.exec(line);
    if (!match || (match[1] && !recordsActivity)) return;
    const [, activity, status, encodedPath] = match;
    const target = Buffer.from(encodedPath, 'base64').toString('utf8');
    if (!path.win32.isAbsolute(target) || target.length > 1024) return;
    if (path.win32.normalize(target).toLowerCase() === systemConsole) continue;
    const display = target.replace(/[\p{C}\u0060]/gu, '·');
    const executable = path.win32.basename(display).slice(0, 300);
    const exitCode = status === '?' ? null : Number(status);
    if (exitCode > 0xffffffff) return;
    records.push({
      executable, ...(display.length <= 300 && display !== executable && { target: display }),
      args: [], cwd: null, state: exitCode === null ? 'started' : 'exited', exitCode,
      activeBeforeClose: activity === '+',
    });
  }
  const omitted = Math.min(maxCountedOmissions, Number(count) - lines.length);
  if (!records.length && !omitted) return;
  const summary = renderObservedProcesses({ records, omitted }, { plain: true });
  return 'Дочерние процессы PowerShell\n' + summary +
    (records.length ? '\nАргументы и рабочая папка дочерних процессов недоступны.' : '');
}

import {createHash} from 'node:crypto';
import {constants} from 'node:fs';
import {open, realpath} from 'node:fs/promises';
import path from 'node:path';

const oidNamespace = Buffer.from('6ba7b8129dad11d180b400c04fd430c8', 'hex');
const maxArchiveBytes = 16 * 1024 * 1024;
const archiveStatuses = new Set(['complete', 'size_limit', 'queue_limit', 'interrupted']);
const unavailableArchiveErrors = new Set([
  'ENOENT', 'ENOTDIR', 'EISDIR', 'ELOOP', 'EACCES', 'EPERM', 'EBUSY', 'EIO',
]);
const decoder = new TextDecoder('utf-8', {fatal:true});

function uuidV5(namespace, name) {
  const bytes = createHash('sha1').update(namespace).update(name).digest().subarray(0, 16);
  bytes[6] = (bytes[6] & 15) | 80;
  bytes[8] = (bytes[8] & 63) | 128;
  return bytes;
}

const namespace = uuidV5(oidNamespace, 'codex.code_mode_output');

function outputArchiveName(thread, turn, call) {
  const hex = uuidV5(namespace, `${thread}:${Buffer.byteLength(turn)}:${turn}${call}`).toString('hex');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}.jsonl`;
}

function parseOutputArchive(bytes) {
  if (bytes.at(-1) !== 10) return;
  const lines = decoder.decode(bytes).split('\n');
  lines.pop();
  const {status} = JSON.parse(lines.pop());
  if (!archiveStatuses.has(status)) return;
  const blocks = [];
  for (const line of lines) {
    const {item, error} = JSON.parse(line);
    if (typeof error === 'string') blocks.push({type:'input_text', label:'Ошибка', text:error});
    else if (item?.type === 'input_text' && typeof item.text === 'string') {
      blocks.push({type:item.type, text:item.text});
    } else if (item?.type === 'input_image' && typeof item.image_url === 'string') {
      blocks.push({type:item.type, image_url:item.image_url});
    } else if (item?.type === 'input_audio' && typeof item.audio_url === 'string') {
      blocks.push({type:item.type, audio_url:item.audio_url});
    }
    else return;
  }
  return {status, blocks};
}

let cached;
async function readArchiveAt(directory, basename) {
  const name = path.join(directory, basename);
  let file;
  try {
    if (await realpath(directory) !== directory || await realpath(name) !== name) return;
    file = await open(name, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0));
    const before = await file.stat({bigint:true});
    if (!before.isFile() || before.nlink !== 1n ||
        before.size < 1n || before.size > BigInt(maxArchiveBytes)) return;
    const key = `${name}:${before.dev}:${before.ino}:${before.size}:${before.mtimeNs}:${before.ctimeNs}`;
    if (key === cached?.key) return cached.archive;
    const bytes = Buffer.alloc(Number(before.size));
    let offset = 0;
    while (offset < bytes.length) {
      const {bytesRead} = await file.read(bytes, offset, bytes.length - offset, offset);
      if (bytesRead === 0) return;
      offset += bytesRead;
    }
    const after = await file.stat({bigint:true});
    if (before.size !== after.size || before.mtimeNs !== after.mtimeNs ||
        before.ctimeNs !== after.ctimeNs || after.nlink !== 1n || await realpath(name) !== name) return;
    const archive = parseOutputArchive(bytes);
    if (archive) cached = {key, archive};
    return archive;
  } catch (error) {
    if (unavailableArchiveErrors.has(error.code) ||
        error instanceof SyntaxError || error instanceof TypeError) return;
    throw error;
  } finally {
    await file?.close();
  }
}

// Only a confirmed chat, turn, and call from the journal reach this function.
// Keep one decoded archive for back/forward paging, and revalidate each open.
export async function readCellOutputArchive(home, thread, turn, call) {
  const root = await realpath(home);
  const directory = path.join(root, 'code-mode-output');
  const basename = outputArchiveName(thread, turn, call);
  const shortened = await readArchiveAt(path.join(directory, 'shortened'), basename);
  if (shortened?.status === 'complete') return shortened;
  // Both locations use the same chat, turn, and call identity.
  const original = await readArchiveAt(directory, basename);
  return original?.status === 'complete' ? original : shortened ?? original;
}

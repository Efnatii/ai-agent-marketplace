// A retained output is a bounded, encrypted copy of a completed result.
// The public handle is useful only with the original App Server authority.
import { createCipheriv, createDecipheriv, createHash, randomBytes } from 'node:crypto';
import { lstatSync, mkdirSync, realpathSync } from 'node:fs';
import path from 'node:path';

const HOUR = 3_600_000;
const JOB_STATUS_LIFETIME = 24 * HOUR;
export const PAGED_ARCHIVE_LIFETIME = 24 * HOUR;
export const JOB_ARCHIVE_LIFETIME = PAGED_ARCHIVE_LIFETIME;
const archiveLifetime = store => store === 'archive' ? PAGED_ARCHIVE_LIFETIME : HOUR;
const JOB_STATUS_LIMIT = 8192;
const JOB_STATUS_BYTES = 2048;
const JOB_LAUNCH_LIMIT = 512;
const JOB_LAUNCH_BYTES = 48 * 1024;
const compactJobRecords = {
  'job-status': {table:'job_status', maxCount:JOB_STATUS_LIMIT, maxBytes:JOB_STATUS_BYTES},
  'job-launches': {table:'job_launches', maxCount:JOB_LAUNCH_LIMIT, maxBytes:JOB_LAUNCH_BYTES},
};
const LIMIT = 32 * 1024 * 1024;
const QUOTA = 64 * 1024 * 1024;
// Charge a minimum logical footprint to bound metadata and B-tree growth.
// A 2 KiB receipt should not cost the same as a 1 MiB archive entry. The
// The normal quota, expiry, wire format and pre-existing grants are unchanged.
const MIN_OUTPUT_CHARGE = 8192;
const MAX_FULL_SLOTS = 64;
// Last-resort admission only. An idle job can surrender its process slot
// without losing an issued identifier when both ordinary stores are full.
// The SQLite file still has its original 96 MiB hard limit.
const ADMISSION_RESERVE = 2*1024*1024;
const WAVE_WINDOW = 24*HOUR;
export const ARCHIVE_MAX_BYTES = 64 * 1024 * 1024;
export const JOB_OUTPUT_PAGE = 32 * 1024;
export const COOPERATIVE_LIMIT=8*1024*1024;
export const JOB_ARCHIVE_READ_BYTES = 512 * 1024;
const ARCHIVE_PAGE = 4 * 1024 * 1024;
const REPORT_ORIGINAL_PAGE = 16 * 1024;
const recentRawLimit = 16;
const storage = {
  sources: {file:'retained-code-v1.sqlite', diskMiB:40},
  output: {file:'retained-output-v1.sqlite', diskMiB:96},
  jobStatus: {file:'retained-job-status-v1.sqlite', diskMiB:48},
  archive: {file:'retained-archive-v1.sqlite', diskMiB:160, quota:128 * 1024 * 1024},
  history: {file:'retained-history-v1.sqlite', diskMiB:40, quota:32 * 1024 * 1024, recordLimit:16},
  report: {file:'retained-report-original-v1.sqlite', diskMiB:8, quota:4 * 1024 * 1024},
  // Keep legacy rows readable during upgrades. Only the latest view per
  // scope is tracked, with a separate 4 MiB budget for expiring snapshots.
  wave: {file:'retained-view-wave-v1.sqlite', diskMiB:16, quota:4 * 1024 * 1024},
};
const NONCE_BYTES = 12;
const TAG_BYTES = 16;
const HEADER = NONCE_BYTES + TAG_BYTES;
const reportId = /^report-[0-9a-f]{32}$/;
const jobId = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function credentials(kind, scope, id) {
  if (typeof scope !== 'string' || !/^[0-9a-f]{64}$/.test(scope) ||
      typeof id !== 'string' || !((kind === 'report' || kind === 'archive' || kind === 'archive-card' || kind === 'view-wave') ? reportId.test(id) : (kind === 'job' || kind === 'job-archive' || kind === 'job-card' || Object.hasOwn(compactJobRecords, kind)) && jobId.test(id))) return;
  const digest = tag => createHash('sha256').update('codex-native-retained-v1\0' + tag + '\0' + kind + '\0' + scope + '\0' + id);
  return { name:digest('index').digest('hex'), key:digest('cipher').digest() };
}

const archivePageAuth = (auth, offset) => ({name:auth.name + ':' + offset, key:auth.key});
const cardGrantOffset = -1;
const rawViewOffset = -2;
const rawViewBytes = 56 * 1024;
const archiveScopeIndex = scope => createHash('sha256')
  .update('codex-native-archive-scope-v1\0' + scope).digest('hex');
function cardCredentials(thread, key, id, kind = 'archive-card') {
  if (typeof thread !== 'string' || !/^[a-f0-9-]{36}$/i.test(thread) ||
      typeof key !== 'string' || !/^[a-f0-9]{48}$/.test(key)) return;
  const scope = createHash('sha256').update(thread + '\0' + key).digest('hex');
  return credentials(kind, scope, id);
}

function waveCredentials(scope, key) {
  if (!/^[a-f0-9]{32}$/.test(scope ?? '') || !/^[a-f0-9]{48}$/.test(key ?? '')) return;
  return credentials('view-wave', createHash('sha256').update(scope + '\0' + key).digest('hex'), 'report-' + scope);
}
// Offset zero contains the job receipt. Each stream has its own byte range.
const jobArchiveOffset = (stream, offset) => offset + (stream === 'stderr' ? ARCHIVE_MAX_BYTES : 0) + 1;

function associated(auth, expires) {
  return Buffer.from(auth.name + '\0' + expires);
}

function pack(auth, expires, metadata, blocks) {
  if (!blocks.every(Buffer.isBuffer)) return;
  const meta = Buffer.from(JSON.stringify({ metadata, sizes:blocks.map(b => b.length) }), 'utf8');
  const total = HEADER + 4 + meta.length + blocks.reduce((sum,b) => sum + b.length, 0);
  if (total > LIMIT) return;
  const size = Buffer.alloc(4);
  size.writeUInt32BE(meta.length);
  const nonce = randomBytes(NONCE_BYTES);
  const cipher = createCipheriv('aes-256-gcm', auth.key, nonce);
  cipher.setAAD(associated(auth, expires));
  const encrypted = [size, meta, ...blocks].map(b => cipher.update(b));
  const tail = cipher.final();
  return Buffer.concat([nonce, cipher.getAuthTag(), ...encrypted, tail], total);
}

function unpack(auth, expires, bytes) {
  if (!bytes || bytes.length < HEADER + 4 || bytes.length > LIMIT) return;
  const envelope = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const cipher = createDecipheriv('aes-256-gcm', auth.key, envelope.subarray(0, NONCE_BYTES));
  cipher.setAuthTag(envelope.subarray(NONCE_BYTES, HEADER));
  cipher.setAAD(associated(auth, expires));
  const contents = Buffer.concat([cipher.update(envelope.subarray(HEADER)), cipher.final()]);
  const end = 4 + contents.readUInt32BE();
  if (end > contents.length) return;
  const { metadata, sizes } = JSON.parse(contents.toString('utf8', 4, end));
  if (!metadata || !Array.isArray(sizes)) return;
  let offset = end;
  const blocks = [];
  for (const length of sizes) {
    if (!Number.isSafeInteger(length) || length < 0 || length > contents.length - offset) return;
    blocks.push(contents.subarray(offset, offset += length));
  }
  if (offset === contents.length) return { metadata, blocks, expires };
}

function stat(file, options) {
  try { return lstatSync(file, options); }
  catch(e) { if (e.code !== 'ENOENT') throw e; }
}

export function retainedOutput(root, clock = Date.now, {reuseMs = 0} = {}) {
  const dir = path.resolve(root);
  // A short burst of jobs shares at most one idle, unlocked handle per store.
  // Never share results, transactions or SQLite statements between owners.
  const idle = new Map();
  let closed = false;
  function identity(file) {
    const s = stat(file, {bigint:true});
    if (s?.isFile() && s.nlink === 1n && s.ino !== 0n)
      return [s.dev, s.ino, s.birthtimeNs].join('/');
  }
  function discard(db) { try { db?.close(); } catch {} }
  function evict(store) {
    const item = idle.get(store);
    if (!item) return;
    idle.delete(store);
    clearTimeout(item.timer);
    discard(item.db);
  }
  function close() {
    closed = true;
    for (const store of idle.keys()) evict(store);
  }

  const normalize = value => process.platform === 'win32' ? path.normalize(value).toLowerCase() : path.normalize(value);
  function using(create, callback, store = 'output', busyStores, beginArchive = false) {
    const {file: name, diskMiB} = storage[store];
    const file = path.join(dir, name);
    let db;
    const parked = idle.get(store);
    if (parked) {
      idle.delete(store);
      clearTimeout(parked.timer);
      db = parked.db;
    }
    try {
      if (create && !parked) mkdirSync(dir, { recursive:true, mode:0o700 });
      if (!stat(dir)?.isDirectory() || normalize(realpathSync(dir)) !== normalize(dir)) return;
      const current = stat(file);
      if (current ? (!current.isFile() || current.nlink !== 1) : !create) return;
      for (const suffix of ['-journal','-wal','-shm']) {
        const side = stat(file + suffix);
        if (side && (!side.isFile() || side.nlink !== 1)) return;
      }
      const sqlite = process.getBuiltinModule('node:sqlite');
      if (!sqlite?.DatabaseSync) return;
      // Recheck path, link count, auxiliary files and identity on every use.
      // A replacement never inherits the old file's initialized flag.
      const canReuse = !closed && reuseMs > 0;
      const existing = canReuse && current ? identity(file) : undefined;
      if (db && (!existing || parked.id !== existing || db.isTransaction !== false)) {
        discard(db);
        db = undefined;
      }
      // SQLite also opens files such as <name>-journal, which can exceed MAX_PATH.
      const warm = !!db;
      db ??= new sqlite.DatabaseSync(path.toNamespacedPath(file), { allowExtension:false });
      const id = canReuse ? (existing ?? identity(file)) : undefined;
      // Recheck the lock for each record, but wait only once per database
      // in this reservation. A constraint or a full record is not a lock.
      const busy = !!busyStores?.has(store);
      if (!warm || busy !== parked.busy) {
        db.exec(busy ? 'PRAGMA busy_timeout=0; PRAGMA trusted_schema=OFF;'
                     : 'PRAGMA busy_timeout=200; PRAGMA trusted_schema=OFF;');
      }
      const ready = warm && parked.ready;
      // A fresh store used to commit each table before the first payload.
      // Keep schema and pages in the same transaction. On any setup error
      // discard() closes the connection and rolls back unfinished work.
      if (beginArchive) db.exec('BEGIN IMMEDIATE;');
      if (create && !ready) {
        const pageSize = db.prepare('PRAGMA page_size').get().page_size;
        db.exec('PRAGMA max_page_count=' + Math.ceil(diskMiB * 1024 * 1024 / pageSize) + ';');
        if (store === 'sources') {
          db.exec('CREATE TABLE IF NOT EXISTS source_versions (seq INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, name TEXT NOT NULL UNIQUE, branch TEXT NOT NULL, expires INTEGER NOT NULL, info BLOB NOT NULL, body BLOB NOT NULL);' +
            'CREATE INDEX IF NOT EXISTS source_scope ON source_versions(scope,seq);' +
            'CREATE INDEX IF NOT EXISTS source_branch ON source_versions(scope,branch,seq);' +
            'CREATE INDEX IF NOT EXISTS source_expiry ON source_versions(expires);');
        } else if (store === 'wave') {
          db.exec('CREATE TABLE IF NOT EXISTS latest_waves (scope TEXT PRIMARY KEY, rank REAL NOT NULL, body BLOB NOT NULL) WITHOUT ROWID;' +
            'CREATE TABLE IF NOT EXISTS wave_leases (scope TEXT PRIMARY KEY, rank REAL NOT NULL, expires INTEGER NOT NULL) WITHOUT ROWID;' +
            'CREATE INDEX IF NOT EXISTS wave_expiry ON wave_leases(expires);');
        } else if (store === 'jobStatus') {
          db.exec(`
            CREATE TABLE IF NOT EXISTS job_status (name TEXT PRIMARY KEY, expires INTEGER NOT NULL, body BLOB NOT NULL) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS job_status_expiry ON job_status(expires);
            CREATE TABLE IF NOT EXISTS job_launches (name TEXT PRIMARY KEY, expires INTEGER NOT NULL, body BLOB NOT NULL) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS job_launches_expiry ON job_launches(expires);
          `);
        } else db.exec(store !== 'output' ? `
          CREATE TABLE IF NOT EXISTS archive_pages (name TEXT NOT NULL, offset INTEGER NOT NULL, expires INTEGER NOT NULL, body BLOB NOT NULL, PRIMARY KEY (name,offset)) WITHOUT ROWID;
          CREATE TABLE IF NOT EXISTS archive_raw (scope_index TEXT NOT NULL, report_id TEXT NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY (scope_index,report_id)) WITHOUT ROWID;
        ` : 'CREATE TABLE IF NOT EXISTS outputs (name TEXT PRIMARY KEY, expires INTEGER NOT NULL, body BLOB NOT NULL) WITHOUT ROWID;');
      }
      const result = callback(db);
      if (id && !closed && db.isTransaction === false && !idle.has(store)) {
        const timer = setTimeout(() => evict(store), reuseMs);
        timer.unref?.();
        // On a first write ROLLBACK also discards the newly created tables.
        // Cache their existence only if that write committed successfully.
        const initialized = ready || (create && (!beginArchive || result === true));
        idle.set(store,{id,db,timer,busy,ready:initialized});
        db = undefined;
      }
      return result;
    } catch (error) {
      const code = error?.errcode & 0xff; // SQLite primary result code
      if (code === 5 || code === 6) busyStores?.add(store); // BUSY or LOCKED
      // A locked or unavailable backing store must never suppress the live result.
    } finally {
      discard(db);
    }
  }

  // This cache contains only totals, not payloads. Its key is the open SQLite
  // connection, never a file name, user, thread or card. Check it *inside*
  // BEGIN IMMEDIATE so a second writer cannot change the quota underneath us.
  const usageByConnection = new WeakMap();
  function outputUsage(db, now) {
    const version=db.prepare('PRAGMA main.data_version').get()?.data_version;
    let changes=db.prepare('SELECT total_changes() AS n').get().n;
    const saved=usageByConnection.get(db);
    if(saved && Number.isSafeInteger(version) && saved.version===version &&
       saved.changes===changes && now<saved.until)return saved;
    usageByConnection.delete(db);
    const inspect=db.prepare(`
      SELECT count(*) AS count, coalesce(sum(length(body)),0) AS size,
        coalesce(sum(max(length(body),?)),0) AS charge, min(expires) AS until
      FROM outputs`);
    let row=inspect.get(MIN_OUTPUT_CHARGE);
    if(row.until!==null && row.until<=now){
      db.prepare('DELETE FROM outputs WHERE expires <= ?').run(now);
      row=inspect.get(MIN_OUTPUT_CHARGE);
      changes=db.prepare('SELECT total_changes() AS n').get().n;
    }
    return {...row,version,changes,until:row.until??Infinity};
  }
  function archiveUsage(db, now) {
    const version = db.prepare('PRAGMA main.data_version').get()?.data_version;
    let changes = db.prepare('SELECT total_changes() AS n').get().n;
    const saved = usageByConnection.get(db);
    // data_version changes on other connections' commits. total_changes also
    // catches local extra writes (including triggers). Expiry needs no writer.
    if (saved && Number.isSafeInteger(version) && saved.version === version &&
        saved.changes === changes && now < saved.until) return saved;
    usageByConnection.delete(db);
    const inspect = db.prepare(`
      SELECT count(*) FILTER (WHERE offset=0) AS records, coalesce(sum(length(body)),0) AS bytes,
        min(expires) AS pagesUntil, (SELECT min(expires) FROM archive_raw) AS rawUntil
      FROM archive_pages`);
    let row = inspect.get();
    const earliest = row => Math.min(row.pagesUntil ?? Infinity, row.rawUntil ?? Infinity);
    if (earliest(row) <= now) {
      db.prepare('DELETE FROM archive_pages WHERE expires <= ?').run(now);
      db.prepare('DELETE FROM archive_raw WHERE expires <= ?').run(now);
      row = inspect.get();
      // Deletion may also fire triggers. Rebase on the resulting state.
      changes = db.prepare('SELECT total_changes() AS n').get().n;
    }
    return {version,changes,bytes:row.bytes,records:row.records,until:earliest(row)};
  }

  function* encoded(auth, expires, pages) {
    for (const [offset, meta, blocks, owner = auth] of pages) {
      yield [owner.name,offset,pack(archivePageAuth(owner,offset),expires,meta,blocks)];
    }
  }
  function writeArchive(auth, expires, now, minimumBytes, pages, rawIndex, store = 'archive', busyStores, prepared) {
    const {quota, recordLimit = Infinity} = storage[store];
    return using(true, db => {
      try {
        const used = archiveUsage(db, now);
        if (used.records >= recordLimit || used.bytes + minimumBytes > quota) {
          db.exec('COMMIT;');
          usageByConnection.set(db,used);
          return false;
        }
        const insert = db.prepare('INSERT INTO archive_pages(name,offset,expires,body) VALUES (?,?,?,?)');
        let space = quota - used.bytes;
        let written = 0, records = used.records;
        for (const [name, offset, body] of prepared ?? encoded(auth,expires,pages)) {
          if (!body || body.length > space) {
            db.exec('ROLLBACK;');
            return false;
          }
          insert.run(name, offset, expires, body);
          space -= body.length;
          written++;
          if (offset === 0) records++;
        }
        if (rawIndex) db.prepare('INSERT INTO archive_raw VALUES (?,?,?)').run(...rawIndex,expires);
        db.exec('COMMIT;');
        usageByConnection.set(db,{version:used.version,changes:used.changes + written + (rawIndex ? 1 : 0),
          records,bytes:quota - space,until:Math.min(expires,used.until)});
        return true;
      } catch (error) {
        db.exec('ROLLBACK;');
        throw error;
      }
    }, store, busyStores, true) === true;
  }

  function readArchivePage(auth, offset, now, maxBytes = ARCHIVE_PAGE + 4096, store = 'archive', containing = false) {
    return using(false, db => {
      const position = containing ? 'offset BETWEEN 0 AND ?' : 'offset=?';
      const row = db.prepare(`SELECT offset,expires,body FROM archive_pages WHERE name=? AND ${position} AND expires>? AND expires<=? AND length(body)<=? ORDER BY offset DESC LIMIT 1`)
        .get(auth.name,offset,now,now+archiveLifetime(store),maxBytes);
      return row && unpack(archivePageAuth(auth,row.offset),row.expires,row.body);
    }, store);
  }

  function readLegacyArchive(auth, expires, store, {total, sha256, textFormat}) {
    if (!Number.isSafeInteger(total) || total < 1 || total > ARCHIVE_MAX_BYTES ||
        !/^[a-f0-9]{64}$/.test(sha256) || textFormat !== 'native-result-json-v1' || expires <= clock()) return;
    return using(false, db => {
      const rows = db.prepare(`SELECT offset,body FROM archive_pages
        WHERE name=? AND offset>=0 AND offset<? AND expires=? AND length(body)<=? ORDER BY offset`);
      const bytes = Buffer.allocUnsafe(total);
      const offsets = [];
      const hash = createHash('sha256');
      let through = 0;
      for (const row of rows.iterate(auth.name, total, expires, ARCHIVE_PAGE + 4096)) {
        if (row.offset !== through) return;
        const page = unpack(archivePageAuth(auth, row.offset), expires, row.body);
        if (page?.blocks.length !== 1) return;
        const [part] = page.blocks;
        const end = through + part.length;
        const meta = page.metadata;
        if (!part.length || end > total || meta.offset !== through || meta.total !== total ||
            meta.sha256 !== sha256 || meta.textFormat !== textFormat ||
            meta.next_offset !== (end < total ? end : null)) return;
        offsets.push(through);
        hash.update(part);
        part.copy(bytes, through);
        through = end;
      }
      if (through === total && expires > clock() && hash.digest('hex') === sha256) return {bytes, offsets};
    }, store);
  }

  function getArchive(scope, id, offset, expires, store = 'archive', windowBytes, describe) {
    const auth = credentials('archive', scope, id);
    if (!auth || !Number.isSafeInteger(offset) || offset < 0 || offset >= ARCHIVE_MAX_BYTES) return;
    const page = readArchivePage(auth, offset, clock(), undefined, store, windowBytes !== undefined);
    if (!page || page.blocks.length !== 1 || (expires !== undefined && page.expires !== expires)) return;
    const {metadata: {textSpans, ...metadata}} = page;
    const bytes = page.blocks[0];
    const start = offset - metadata.offset;
    if (!Number.isSafeInteger(start) || start < 0 || start >= bytes.length || (bytes[start] & 0xc0) === 0x80) return;
    let end = Math.min(bytes.length, start + (windowBytes ?? bytes.length));
    while (end < bytes.length && (bytes[end] & 0xc0) === 0x80) end--;
    const next = end < bytes.length ? metadata.offset + end : metadata.next_offset;
    const complete = metadata.offset === 0 && metadata.next_offset === null;
    const legacy = describe && !textSpans && !complete && {
      key: `${store}/${auth.name}/${page.expires}/${metadata.sha256}`,
      read: () => readLegacyArchive(auth, page.expires, store, metadata),
    };
    return {...metadata, offset, next_offset:next,
      ...(start > 0 && {part:undefined, preview:undefined}),
      ...(describe && {previewAt: limit => describe({bytes, spans:textSpans, pageOffset:metadata.offset,
        offset, end:Math.min(limit, next ?? metadata.total),
        complete, legacy,
        preview:start === 0 ? metadata.preview : undefined})}),
      text:bytes.subarray(start,end).toString('utf8')};
  }

  function writeJobRecord(kind, scope, id, expires, metadata, busyStores) {
    const auth = credentials(kind, scope, id);
    const now = clock();
    if (!auth || !Number.isSafeInteger(expires) || expires <= now || expires > now + JOB_STATUS_LIFETIME) return false;
    const {table, maxBytes, maxCount} = compactJobRecords[kind];
    const body = pack(auth, expires, metadata, []);
    if (!body || body.length > maxBytes) return false;
    return using(true, db => {
      db.exec('BEGIN IMMEDIATE;');
      try {
        db.prepare(`DELETE FROM ${table} WHERE expires <= ?`).run(now);
        const saved = db.prepare(`
          INSERT INTO ${table}
          SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM ${table} WHERE name=?) OR (SELECT count(*) FROM ${table}) < ?
          ON CONFLICT(name) DO UPDATE SET expires=excluded.expires, body=excluded.body
        `).run(auth.name,expires,body,auth.name,maxCount).changes === 1;
        db.exec('COMMIT;');
        return saved;
      } catch (error) {
        db.exec('ROLLBACK;');
        throw error;
      }
    }, 'jobStatus', busyStores) === true;
  }

  function readJobRecord(kind, scope, id, legacy = false) {
    const auth = credentials(kind, scope, id);
    if (!auth) return;
    const {table, maxBytes} = compactJobRecords[kind];
    const now = clock();
    const read = db => {
      const row = db.prepare(`SELECT expires,body FROM ${table} WHERE name=? AND expires>? AND expires<=? AND length(body)<=?`)
        .get(auth.name,now,now+JOB_STATUS_LIFETIME,maxBytes);
      return row && unpack(auth,row.expires,row.body)?.metadata;
    };
    return using(false, read, 'jobStatus') ?? (legacy ? using(false, read) : undefined);
  }

  // The 2,048-record cap is independent of the byte cap. SQLite can count
  // a narrow index without reading either encrypted BLOB. In this transaction
  // all source BLOBs fit inside the database's non-free pages. If even that
  // upper bound is below the limit, there is no need to scan every BLOB.
  // No connection-local counter, schema change or cross-process coordination.
  function trimSources(db,maximum) {
    const rows=db.prepare('SELECT count(*) AS n FROM source_versions').get().n;
    if(rows>2048)
      db.prepare('DELETE FROM source_versions WHERE seq IN (SELECT seq FROM source_versions ORDER BY seq LIMIT ?)').run(rows-2048);
    const size=db.prepare('PRAGMA main.page_size').get().page_size;
    const pages=db.prepare('PRAGMA main.page_count').get().page_count;
    const free=db.prepare('PRAGMA main.freelist_count').get().freelist_count;
    const bound=(pages-free)*size;
    if(Number.isSafeInteger(bound)&&bound>0&&bound<=maximum)return;
    const used=db.prepare('SELECT sum(length(body)+length(info)) AS bytes FROM source_versions').get();
    if(used.bytes>maximum)
      db.prepare('DELETE FROM source_versions WHERE seq IN (SELECT seq FROM (SELECT seq,sum(length(body)+length(info)) OVER (ORDER BY seq DESC) AS size FROM source_versions) WHERE size>?)').run(maximum);
  }

  // Keep revision history independent from report, media and job quotas. No
  // caller-supplied path or plain source, title or session id enters the index.
  function sourceTransaction(scope, writing, task) {
    if (typeof scope !== 'string' || !/^[a-f0-9]{64}$/.test(scope)) return;
    const digest = (purpose, key) => createHash('sha256')
      .update('codex-native-sources-v1\0' + scope + '\0' + purpose + '\0' + key).digest('hex');
    const owner = digest('scope','');
    const auth = (name,field) => ({name, key:Buffer.from(digest(field,name),'hex')});
    const ttl = 7 * 24 * HOUR;
    const maximum = 24 * 1024 * 1024;
    let failure;
    const reply = using(true, db => {
      if (writing) db.exec('BEGIN IMMEDIATE');
      else db.exec('BEGIN');
      const now = clock();
      const until = now + ttl;
      const decode = (row,field) => {
        const decoded = unpack(auth(row.name,field),row.expires,row[field]);
        if (!decoded) throw Error('Не удалось прочитать версию исходника.');
        return decoded.metadata;
      };
      const api = {
        get(ref) {
          const row = db.prepare('SELECT name,expires,body FROM source_versions WHERE scope=? AND name=? AND expires>? AND expires<=?')
            .get(owner,digest('name',ref),now,until);
          if (row) return decode(row,'body');
        },
        list(branch,limit,before=Number.MAX_SAFE_INTEGER) {
          const filter = branch ? ' AND branch=?' : '';
          const rows = db.prepare('SELECT seq,name,expires,info FROM source_versions WHERE scope=? AND expires>? AND expires<=? AND seq<?' + filter + ' ORDER BY seq DESC LIMIT ?')
            .all(owner,now,until,before,...(branch ? [digest('branch',branch)] : []),limit);
          return rows.map(row => ({...decode(row,'info'),cursor:row.seq}));
        },
        put(info,version) {
          if (!writing) throw Error('Ожидалось чтение исходного кода.');
          const name = digest('name',info.ref);
          const body = pack(auth(name,'body'),until,version,[]);
          const summary = pack(auth(name,'info'),until,info,[]);
          if (!body || !summary || body.length > 2*1024*1024) throw Error('Исходник превышает предел истории Native.');
          db.prepare('DELETE FROM source_versions WHERE expires<=?').run(now);
          db.prepare('INSERT INTO source_versions(scope,name,branch,expires,info,body) VALUES(?,?,?,?,?,?)')
            .run(owner,name,digest('branch',version.branchId??info.branch),until,summary,body);
          db.prepare('DELETE FROM source_versions WHERE seq IN (SELECT seq FROM source_versions WHERE scope=? ORDER BY seq DESC LIMIT -1 OFFSET 256)').run(owner);
          // Cap storage across chats as well. Trim only the source cache.
          trimSources(db,maximum);
        },
      };
      let value;
      try { value = task(api); }
      catch (error) {
        if (error?.name === 'NativeSourceError') failure = error;
        throw error;
      }
      db.exec('COMMIT');
      return value;
    }, 'sources');
    if (failure) throw failure;
    return reply;
  }

  return {
    close,
    sourceTransaction,
    putArchive(scope, id, expires, bytes, title, preview, viewer, rawView, pagePreview, pageTextSpans) {
      const auth = credentials('archive', scope, id);
      const now = clock();
      const {source,language,launch,callId,historyOnly,original:reportOriginal} = rawView ?? {};
      const store = reportOriginal ? 'report' : historyOnly ? 'history' : 'archive';
      if (!auth || !Buffer.isBuffer(bytes) || !bytes.length || bytes.length > ARCHIVE_MAX_BYTES ||
          !Number.isSafeInteger(expires) || expires <= now || expires > now + archiveLifetime(store)) return false;
      const sha256 = createHash('sha256').update(bytes).digest('hex');
      const total = bytes.length;
      const excerpt = typeof preview === 'string' && preview && Buffer.byteLength(preview) <= 2048 ? preview : null;
      const viewerAuth = cardCredentials(viewer?.thread, viewer?.key, id);
      const sourceView = {source,language,launch,
        ...(typeof callId === 'string' && callId.length > 0 && callId.length <= 128 && {callId})};
      const hasSource = viewerAuth && typeof source === 'string' &&
        Buffer.byteLength(JSON.stringify(sourceView)) <= rawViewBytes;
      const view = viewerAuth ? {receipt:{report_id:id,bytes:total,sha256,title,expires}, key:viewer.key, createdAt:now,
        ...(hasSource && sourceView)} : undefined;
      // Optional history copies cannot consume the capacity reserved for paged results and jobs.
      if (historyOnly && !hasSource && !(reportOriginal && viewerAuth)) return false;
      // Leave room for JSON escaping and base64 when Code Mode reads a report page.
      const pageBytes = reportOriginal ? REPORT_ORIGINAL_PAGE : ARCHIVE_PAGE;
      function* pages() {
        let part = 0;
        for (let start = 0; start < total;) {
          let end = Math.min(total, start + pageBytes);
          while (end < total && (bytes[end] & 0xc0) === 0x80) end--;
          const pageExcerpt = (start === 0 && excerpt) || pagePreview?.(start, end, part + 1);
          const textSpans = pageTextSpans?.(start, end);
          yield [start, {
            textFormat: 'native-result-json-v1', title: String(title).slice(0,100),
            sha256, total, part: ++part, offset: start, next_offset: end < total ? end : null,
            ...(pageExcerpt ? {preview:pageExcerpt} : {}),
            ...(textSpans && {textSpans}),
            ...(reportOriginal && {reportOriginal:true})
          }, [bytes.subarray(start,end)]];
          start = end;
        }
        if (viewerAuth) yield [cardGrantOffset, {scope}, [], viewerAuth];
        if (view) yield [rawViewOffset, view, []];
      }
      const rawIndex = hasSource && [archiveScopeIndex(scope), id];
      return writeArchive(auth, expires, now, total + 8192, pages(), rawIndex, store) ? {bytes:total, sha256} : false;
    },

    getArchive(scope, id, offset, windowBytes = ARCHIVE_PAGE, describe) {
      const regular = getArchive(scope, id, offset, undefined, 'archive', windowBytes, describe);
      if (regular) return regular;
      const report = getArchive(scope, id, offset, undefined, 'report', windowBytes, describe);
      if (report) return report;
      const history = getArchive(scope, id, offset, undefined, 'history', windowBytes, describe);
      if (history?.reportOriginal === true) return history;
    },
    getArchiveGrant(scope, id) {
      const auth = credentials('archive', scope, id);
      if (!auth) return;
      const now = clock();
      for (const store of ['archive','report','history']) {
        const saved = readArchivePage(auth, rawViewOffset, now, rawViewBytes + 1024, store);
        const {key, receipt} = saved?.metadata ?? {};
        if (typeof key === 'string' && receipt?.report_id === id && receipt.expires === saved.expires) {
          return {report_id:id,key,expires:saved.expires};
        }
      }
    },
    getArchiveForCard(thread, key, id, offset) {
      const auth = cardCredentials(thread, key, id);
      if (!auth) return;
      const now = clock();
      for (const store of ['archive','history','report']) {
        const grant = readArchivePage(auth, cardGrantOffset, now, undefined, store);
        if (grant?.blocks.length !== 0) continue;
        const scope = grant.metadata.scope;
        const page = getArchive(scope, id, offset, grant.expires, store);
        if (!page || offset !== 0) return page;
        const bodyAuth = credentials('archive',scope,id);
        const saved = bodyAuth && readArchivePage(bodyAuth, rawViewOffset, now, rawViewBytes + 1024, store);
        if (saved?.expires !== grant.expires || typeof saved.metadata?.source !== 'string') return page;
        const {source,language,launch} = saved.metadata;
        return {...page, view:{source,language,launch}};
      }
    },
    recentRaw(scope, callIds) {
      if (typeof scope !== 'string' || !/^[a-f0-9]{64}$/.test(scope) || callIds?.size === 0) return [];
      const now = clock();
      const index = archiveScopeIndex(scope);
      const recent = store => using(false, db => {
        const list = db.prepare('SELECT report_id,expires FROM archive_raw WHERE scope_index=? AND expires>? AND expires<=? ORDER BY expires DESC,report_id DESC LIMIT ?')
          .iterate(index,now,now+archiveLifetime(store),callIds ? -1 : recentRawLimit);
        const select = db.prepare('SELECT expires,body FROM archive_pages WHERE name=? AND offset=? AND expires=? AND length(body)<=?');
        const remaining = callIds && new Set(callIds);
        const matches = [];
        for (const {report_id:id,expires} of list) {
          const auth = credentials('archive',scope,id);
          const row = auth && select.get(auth.name,rawViewOffset,expires,rawViewBytes+1024);
          const saved = row && unpack(archivePageAuth(auth,rawViewOffset),expires,row.body);
          if (!saved || (remaining && !remaining.delete(saved.metadata.callId))) continue;
          const {receipt,key,callId,createdAt = expires - HOUR} = saved.metadata;
          matches.push({createdAt,...receipt,key,...(callIds && {callId})});
          if (remaining?.size === 0) break;
        }
        return matches;
      },store) ?? [];
      const archives = [...recent('archive'), ...recent('history')]
        .sort((a,b) => b.createdAt - a.createdAt || b.report_id.localeCompare(a.report_id));
      return (callIds ? archives : archives.slice(0,recentRawLimit)).map(({createdAt,...receipt}) => receipt);
    },
    putViewWave(scope, key, rank, batch, previousRevision) {
      const auth = waveCredentials(scope, key);
      if (!auth || !Number.isFinite(rank) || rank <= 0 || Buffer.byteLength(JSON.stringify(batch)) > 48 * 1024) return false;
      const index = archiveScopeIndex(scope);
      const body = pack(auth, rank, batch, []);
      return using(true, db => {
        db.exec('BEGIN IMMEDIATE;');
        try {
          // Original clients did not record expiry. Do not erase or charge
          // their old rows to the live window. A refresh adopts just that
          // scope. Compare rank as a pre-upgrade writer may still be present.
          const now=clock();
          const usage=()=>db.prepare('SELECT coalesce(sum(max(1024,length(w.body))),0) AS bytes FROM wave_leases AS l JOIN latest_waves AS w ON w.scope=l.scope AND w.rank=l.rank WHERE w.scope<>?').get(index).bytes;
          let bytes=usage();
          const charge=body?Math.max(1024,body.length):0;
          if(body && bytes+charge>storage.wave.quota){
            db.prepare('DELETE FROM latest_waves WHERE (scope,rank) IN (SELECT scope,rank FROM wave_leases WHERE expires<=? AND scope<>?)').run(now,index);
            db.prepare('DELETE FROM wave_leases WHERE expires<=? AND scope<>?').run(now,index);
            bytes=usage();
          }
          let saved = false;
          if (body && bytes + charge <= storage.wave.quota) {
            if (Number.isSafeInteger(previousRevision)) {
              // Only the same authenticated wave can replace its current revision at equal rank.
              const prior = db.prepare('SELECT body FROM latest_waves WHERE scope=? AND rank=?').get(index,rank);
              if (prior && batch.revision > previousRevision && unpack(auth,rank,prior.body)?.metadata.revision === previousRevision) {
                saved = db.prepare('UPDATE latest_waves SET body=? WHERE scope=? AND rank=?').run(body,index,rank).changes === 1;
              }
            } else {
              saved = db.prepare('INSERT INTO latest_waves VALUES (?,?,?) ON CONFLICT(scope) DO UPDATE SET rank=excluded.rank, body=excluded.body WHERE excluded.rank>latest_waves.rank')
                .run(index,rank,body).changes === 1;
            }
          }
          if(saved)db.prepare('INSERT OR REPLACE INTO wave_leases(scope,rank,expires) VALUES(?,?,?)').run(index,rank,now+WAVE_WINDOW);
          db.exec('COMMIT;');
          return saved;
        } catch (error) {
          db.exec('ROLLBACK;');
          throw error;
        }
      }, 'wave') === true;
    },
    getViewWave(scope, key) {
      const auth = waveCredentials(scope, key);
      return auth && using(false, db => {
        const saved = db.prepare('SELECT rank,body FROM latest_waves WHERE scope=? AND length(body)<=?')
          .get(archiveScopeIndex(scope),50 * 1024);
        return saved && unpack(auth,saved.rank,saved.body)?.metadata;
      }, 'wave');
    },
    putJobArchive(scope, id, expires, metadata, blocks, busyStores) {
      const auth = credentials('job-archive', scope, id);
      const now = clock();
      if (!auth || !Number.isSafeInteger(expires) || expires <= now || expires > now + JOB_ARCHIVE_LIFETIME) return false;
      const [stdout, stderr] = blocks;
      const size = stdout.length + stderr.length;
      if (size > ARCHIVE_MAX_BYTES) return false;
      function* pages() {
        yield [0, metadata, []];
        for (const [stream, buffer] of [['stdout', stdout], ['stderr', stderr]]) {
          for (let offset = 0; offset < buffer.length; offset += JOB_OUTPUT_PAGE) {
            yield [jobArchiveOffset(stream, offset), {}, [buffer.subarray(offset, offset + JOB_OUTPUT_PAGE)]];
          }
        }
      }
      return writeArchive(auth, expires, now, size, pages(), undefined, 'archive', busyStores);
    },
    putJobPages(scope, id, expires, metadata, parts, busyStores, cooperative=false) {
      const auth = credentials('job-archive',scope,id), now=clock();
      if (!auth || !Number.isSafeInteger(expires) || expires<=now || expires>now+JOB_ARCHIVE_LIFETIME) return false;
      const sizes = [metadata?.streams?.stdout?.bytes, metadata?.streams?.stderr?.bytes];
      if (!sizes.every(n=>Number.isSafeInteger(n)&&n>=0) || sizes[0]+sizes[1]>ARCHIVE_MAX_BYTES) return false;
      function* pages() {
        yield [0,metadata,[]];
        const pos={stdout:0,stderr:0};
        for (const [stream,offset,block] of parts) {
          if (!Object.hasOwn(pos,stream) || offset!==pos[stream] || !Buffer.isBuffer(block) ||
              !block.length || block.length!==Math.min(JOB_OUTPUT_PAGE, metadata.streams[stream].bytes-offset))
            throw Error('Invalid stream fragment');
          pos[stream]+=block.length;
          yield [jobArchiveOffset(stream,offset),{},[block]];
        }
        if (pos.stdout!==sizes[0] || pos.stderr!==sizes[1]) throw Error('Stream incomplete');
      }
      if(cooperative && sizes[0]+sizes[1] < COOPERATIVE_LIMIT) {
        // Only ciphertext crosses an event-loop boundary. No SQL transaction
        // or cursor stays open while unrelated calls can run.
        return (async()=>{
          const ready=[];
          let bytes=0;
          for(const entry of encoded(auth,expires,pages())) {
            if(!entry[2])return false;
            ready.push(entry);
            bytes+=entry[2].length;
            if(bytes>=512*1024) {
              await new Promise(resolve=>setImmediate(resolve));
              bytes=0;
            }
          }
          const at=clock();
          return at<expires && writeArchive(auth,expires,at,sizes[0]+sizes[1],null,undefined,'archive',busyStores,ready);
        })();
      }
      return writeArchive(auth,expires,now,sizes[0]+sizes[1],pages(),undefined,'archive',busyStores);
    },
    getJobArchive(scope, id) {
      const auth = credentials('job-archive', scope, id);
      return auth && readArchivePage(auth, 0, clock());
    },
    readJobArchiveRange(scope, id, stream, position, target, expires) {
      const auth = credentials('job-archive', scope, id);
      const now = clock();
      if (!auth || (stream !== 'stdout' && stream !== 'stderr') || !Number.isSafeInteger(position) ||
          position < 0 || position >= ARCHIVE_MAX_BYTES || !Buffer.isBuffer(target) || !target.length ||
          !Number.isSafeInteger(expires) || expires <= now || expires > now + JOB_ARCHIVE_LIFETIME) return 0;
      const length = Math.min(target.length, JOB_ARCHIVE_READ_BYTES, ARCHIVE_MAX_BYTES - position);
      const end = position + length;
      return using(false, db => {
        const select = db.prepare('SELECT body FROM archive_pages WHERE name=? AND offset=? AND expires=? AND length(body)<=?');
        for (let cursor = position; cursor < end;) {
          const relative = cursor % JOB_OUTPUT_PAGE;
          const offset = jobArchiveOffset(stream, cursor - relative);
          const size = Math.min(end - cursor, JOB_OUTPUT_PAGE - relative);
          const row = select.get(auth.name, offset, expires, JOB_OUTPUT_PAGE + 4096);
          const page = row && unpack(archivePageAuth(auth, offset), expires, row.body);
          const block = page?.blocks[0];
          if (page?.blocks.length !== 1 || block.length < relative + size) return 0;
          block.copy(target, cursor - position, relative, relative + size);
          cursor += size;
        }
        return length;
      }, 'archive') ?? 0;
    },
    putJobCard(thread, key, id, scope, expires) {
      const auth = cardCredentials(thread, key, id, 'job-card');
      const now = clock();
      if (!auth || !Number.isSafeInteger(expires) || expires <= now || expires > now + JOB_ARCHIVE_LIFETIME) return false;
      return writeArchive(auth, expires, now, 256, [[cardGrantOffset, {scope}, []]]);
    },
    getJobCard(thread, key, id) {
      const auth = cardCredentials(thread, key, id, 'job-card');
      const grant = auth && readArchivePage(auth, cardGrantOffset, clock(), 1024);
      if (grant?.blocks.length === 0) return grant.metadata.scope;
    },
    putJobStatus(scope, id, metadata, busyStores) {
      return writeJobRecord('job-status', scope, id, clock() + JOB_STATUS_LIFETIME, metadata, busyStores);
    },
    getJobStatus(scope, id) {
      return readJobRecord('job-status', scope, id, true);
    },
    putJobLaunches(scope, id, expires, launches) {
      return writeJobRecord('job-launches', scope, id, expires, {launches});
    },
    getJobLaunches(scope, id) {
      return readJobRecord('job-launches', scope, id)?.launches;
    },
    put(kind, scope, id, expires, metadata, blocks = [], options = {}) {
      const auth = credentials(kind, scope, id);
      const now = clock();
      if (!auth || !Number.isSafeInteger(expires) || expires <= now || expires > now + HOUR) return false;
      try {
        const bytes = pack(auth, expires, metadata, blocks);
        if (!bytes) return false;
        return using(true, db => {
          db.exec('BEGIN IMMEDIATE;');
          try {
            const used = outputUsage(db, now);
            // New results cannot evict still valid results of a different chat.
            const stopMarker = metadata?.record === 'pending-job-v1' && metadata.state === 'stopping';
            const marker = options.replacePending && kind === 'job' &&
              (blocks.length === 2 || (blocks.length === 0 && (metadata?.record === 'terminal-job-v1' || stopMarker))) &&
              db.prepare('SELECT expires,body FROM outputs WHERE name=? AND length(body)<=2048').get(auth.name);
            const old = marker && unpack(auth, marker.expires, marker.body);
            const replace = old?.metadata?.record === 'pending-job-v1' && old.blocks.length === 0 &&
              (!stopMarker || old.metadata.state === 'running');
            const size=used.size-(replace?marker.body.length:0)+bytes.length;
            const charge=used.charge-(replace?Math.max(MIN_OUTPUT_CHARGE,marker.body.length):0)+Math.max(MIN_OUTPUT_CHARGE,bytes.length);
            // Always allow a previously valid writer up to the old 64 slots.
            // Pending markers may be finalised without claiming another slot.
            const extra=options.forAdmission===true && kind==='job' && blocks.length===2 && bytes.length<=64*1024
              ? ADMISSION_RESERVE : 0;
            const fits=replace || used.count<MAX_FULL_SLOTS || charge<=QUOTA+extra;
            const stored = fits && size<=QUOTA+extra &&
              (replace
                ? db.prepare('UPDATE outputs SET expires=?,body=? WHERE name=?').run(expires,bytes,auth.name)
                : db.prepare('INSERT OR IGNORE INTO outputs(name,expires,body) VALUES(?,?,?)').run(auth.name,expires,bytes)).changes === 1;
            db.exec('COMMIT;');
            usageByConnection.set(db,stored?{
              version:used.version,changes:used.changes+1,size,charge,
              count:used.count+(replace?0:1),until:Math.min(used.until,expires)
            }:used);
            return stored;
          } catch (error) {
            db.exec('ROLLBACK;');
            throw error;
          }
        }, 'output', options.busyStores) === true;
      } catch { return false; }
    },
    get(kind, scope, id, maxBytes = LIMIT) {
      const auth = credentials(kind, scope, id);
      const now = clock();
      if (!auth) return;
      return using(false, db => {
        const saved = db.prepare('SELECT expires,body FROM outputs WHERE name=? AND expires>? AND expires<=? AND length(body)<=?')
          .get(auth.name,now,now+HOUR,Math.min(maxBytes, LIMIT));
        return saved && unpack(auth,saved.expires,saved.body);
      });
    }
  };
}

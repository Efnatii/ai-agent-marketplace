import {createHash, randomBytes} from 'node:crypto';
import {revisionKey,prepareRevision,revisionReport,rangeTicket} from './native-source-edits.mjs';
import {isCodeModeItemId, requestCodeModeParent} from './native-code-mode-parent.mjs';
import {addReadingTitle, isNativeJobStart, readingGroupTitle, readNativeJobReceipt} from './native-code-mode-chat-records.mjs';
import {nativePageExcerpt, recordedNativePage} from './native-code-mode-native-pages.mjs';
import {argumentView, argumentViewKey, codeBlock, codeFromRawRevision, descriptiveTitle, executionViewScope, historyResultBytes, latestViewUri, mediaBlock, rawViewUri, reportDataReference} from './native-raw-view.mjs';
import {previewLiteralText, stderrTailPreview} from './native-repl-card-budget.mjs';

const executionNames = new Set(['js', 'python', 'powershell', 'bun', 'exec_wait', 'exec_job']);
const pageNames = new Set(['exec_output', 'js_read_report']);
const pendingJobStates = new Set(['running', 'stopping']);
const newestBatchKey = 'native-execution/latest-batch';
// The tab bar keeps the same five most recent Code Mode groups.
const batchGroupLimit = 5;
const companionLimit = 32 * 1024;
const visiblePageLimit = 64 * 1024;
// The live App Server event has a separate cap from the saved history item.
const liveResultBytes = 1024 * 1024;
const livePreviewKey = 'native-execution/live-preview';
const settledScopeLimit = 8;
const settledMemberLimit = 128;
const failureHistoryLimit = 32;
const failureHistoryBytes = 256 * 1024;
const savedWaitBytes = 46 * 1024;
const waveResultKey = 'native-execution/view-wave';
const readTimeout = 12000;
const failureWaitWindows = [24000, 48000];

function waitUpdateScope(scope) {
  return createHash('sha256').update('codex-native-wait-updates-v1\0' + scope).digest('hex').slice(0, 32);
}

function numberNeedsLiteral(value, context) {
  return typeof value === 'number' && JSON.stringify(value) !== context.source;
}

function exactNumber(_key, value, context) {
  return numberNeedsLiteral(value, context) ? JSON.rawJSON(context.source) : value;
}

function hasLiteralJsonNumbers(text) {
  if (typeof text !== 'string' || !/^[\x20\t\r\n]*[\[{]/u.test(text)) return false;
  let needsLiteralDisplay = false;
  try {
    JSON.parse(text, (_key, value, context) => {
      if (numberNeedsLiteral(value, context)) needsLiteralDisplay = true;
      return value;
    });
  } catch {
    return false;
  }
  return needsLiteralDisplay;
}

function previewStream(value, limit, failure = false) {
  if (!value?.text) return;
  let text = value.text.slice(0, limit).replace(/[\uD800-\uDBFF]$/, '');
  if (failure && value.language !== 'base64' && text.length < value.text.length) {
    const ending = stderrTailPreview(value.text, 240);
    if (ending && !text.includes(ending)) {
      text = previewLiteralText(value.text, 150, 1).text.trimEnd() + '\n…\n' + ending;
    }
  }
  return {text, language:value.language, partial:value.partial || text.length < value.text.length};
}

function storedStream(value, language) {
  if (value?.encoding === 'utf8') return {text:value.text, language};
  if (value?.encoding === 'base64') return {text:value.base64, language:'base64'};
}

function companionPreview(result, input, available, callId, resultId = callId) {
  const prefix = (source, limit) => source?.slice(0, limit).replace(/[\uD800-\uDBFF]$/, '');
  const meta = result._meta ?? {};
  const report = meta['native-execution/readable-report'];
  const raw = meta['native-execution/raw'];
  const original = meta['native-execution/output'];
  const firstText = result.content.find(block => block.type === 'text' && block.text)?.text;
  const inlineRaw = input.output_format === 'raw' || input.output_format === 'data';
  const grant = meta['native-execution/archive'];
  let visibleText = firstText;
  if (!inlineRaw && (meta['native-execution/report'] || grant?.report || input.output_format === 'raw_view')) {
    const fence = /^(\x60{3,})[a-z0-9][a-z0-9_+-]{0,23}\n/.exec(firstText ?? '');
    if (fence) {
      const separator = '\n' + fence[1] + '\n\n';
      const end = firstText.indexOf(separator, fence[0].length - 1);
      visibleText = end === -1
        ? result.content.filter(block => block.type === 'text').slice(1).map(block => block.text).join('\n\n')
        : firstText.slice(end + separator.length);
    }
  }
  const output = original?.text || report?.text ||
    (raw?.job ? raw.preview?.stdout || raw.preview?.stderr : inlineRaw ? firstText : raw?.preview?.output) || visibleText;
  const summary = prefix(output, 700);
  const source = prefix(input.code, 350);
  const sourceClipped = source !== undefined && source.length < input.code.length;
  const snapshot = {
    partial:true,
    ...(resultId && {result_id:resultId}),
    input:{...input, code:source, output_format:'raw',
      ...(sourceClipped && {source_clipped:true, source_id:callId}),
      result_language:input.result_language ?? original?.language ?? raw?.language ?? grant?.language},
    result:{content:summary ? [{type:'text', text:summary}] : [], isError:result.isError},
  };
  const size = () => Buffer.byteLength(JSON.stringify(snapshot));
  function keepMeta(key, value, content = snapshot.result.content) {
    if (value === undefined) return false;
    const previousContent = snapshot.result.content;
    const fields = snapshot.result._meta ?? {};
    snapshot.result._meta = fields;
    snapshot.result.content = content;
    fields[key] = value;
    if (size() <= available) return true;
    snapshot.result.content = previousContent;
    delete fields[key];
    if (!Object.keys(fields).length) delete snapshot.result._meta;
    return false;
  }
  if (meta[revisionKey]) {
    const rev=meta[revisionKey];
    // A clipped companion may omit the raw envelope. Preserve its own code
    // if it fits, otherwise use the original scoped revision grant.
    const code = codeFromRawRevision(rev,raw);
    const saved = code === undefined ? rev : {...rev,from_raw:undefined,code};
    if (!keepMeta(revisionKey,saved) && rev.key) {
      keepMeta(revisionKey,{ref:rev.ref,version:rev.version,key:rev.key,language:rev.language,
        start:rev.start,end:rev.end,readOnly:rev.readOnly,lazy:true});
    }
  }

  const jobArchive = meta['native-execution/job-archive'];
  keepMeta('native-execution/job-archive', jobArchive);
  for(const k of ['native-execution/session-timing','native-execution/workbench'])keepMeta(k,meta[k]);
  if (result._meta?.['native-execution/recovery'])
    keepMeta('native-execution/recovery', result._meta['native-execution/recovery']);
  const job = meta['native-execution/job-output'];
  if (job?.sourceText) keepMeta('native-execution/job-output', job);
  const link = grant && result.content.find(block =>
    block.type === 'resource_link' && block.name === 'native-js-report-reference.json');
  if (link) {
    const {report:_report, ...archive} = grant;
    if (!keepMeta('native-execution/archive', archive, [...snapshot.result.content, link])) {
      keepMeta('native-execution/archive', archive, [link]);
    }
  }

  // Give each compacted tab a bounded diagnostic preview, even when the full
  // streams live in different stores or the job has no stream reference.
  const stdout = result.structuredContent?.stdout;
  const stderr = result.structuredContent?.stderr;
  const err = original?.stderr ?? raw?.preview?.stderrReport ?? storedStream(stderr) ??
    {text:raw?.preview?.stderr, partial:true};
  const status = original?.status ?? raw?.status;
  if (err.text || status || jobArchive || link) {
    const language = snapshot.input.result_language;
    const out = original ?? storedStream(stdout, language) ??
      (raw?.job ? {text:raw.preview?.stdout, language, partial:true} : {text:output, language});
    const excerpt = previewStream({...out, language:out.language ?? language}, 700);
    keepMeta('native-execution/output', {...excerpt, stderr:previewStream(err, 450, result.isError === true), status},
      snapshot.result.content.filter(block => block.type !== 'text'));
  }
  keepMeta('native-execution/file-command',meta['native-execution/file-command']);
  keepMeta(argumentViewKey,meta[argumentViewKey]);
  for (const key of ['native-execution/launch', 'native-execution/file-changes']) {
    const value = meta[key];
    if (typeof value === 'string' && value) keepMeta(key, value);
  }

  let remaining = available - size();
  for (const block of result.content) {
    const payloadLength = block?.data?.length ?? block?.resource?.blob?.length ?? block?.uri?.length;
    const supported = (payloadLength <= remaining && mediaBlock(block)) || reportDataReference(block);
    if (!supported) continue;
    const bytes = Buffer.byteLength(JSON.stringify(block)) + 1;
    if (bytes > remaining) continue;
    snapshot.result.content.push(block);
    remaining -= bytes;
  }
  return snapshot;
}

function groupedReading(member) {
  return member.groupedPage && member.state !== 'error';
}

function resultTitle(member, result) {
  const title = result._meta?.['native-execution/title'];
  if (typeof title === 'string') return title;
  if (member.input.title || !member.isPage || member.state !== 'error') return member.input.title;
  return member.input.language === 'exec_output' ? 'Прочитать исходный вывод' : 'Прочитать исходный отчёт';
}

// Keep the caller's literal RAW payload intact. The UI needs only the filtered
// launch receipt. Never duplicate process argv in wave snapshots or wait events.
function widgetResult(result) {
  const data=result?.structuredContent;
  if (!data || typeof data.job_id!=='string' || !Array.isArray(data.args)) return result;
  const {args,...summary}=data;
  return {...result,structuredContent:summary};
}

function remember(wave, member, result, previewOnly = false) {
  result=widgetResult(result);
  const group = wave.groups.get(member.parent);
  if (!group) return;
  const meta = result._meta ?? {};
  member.title = resultTitle(member, result);
  const grouped = groupedReading(member);
  const page = grouped && meta['native-execution/page'];
  if (grouped && !page) return;
  if (member.snapshot) {
    wave.companionBytes -= member.snapshotBytes;
    group.companionBytes -= member.snapshotBytes;
    delete member.snapshot;
    delete member.snapshotBytes;
  }
  const available = companionLimit - wave.companionBytes;
  const savedResult = member.recordedSettlement?.id;
  let pair = page ? {result:{content:result.content.filter(block =>
    block.type === 'resource_link' || (page.inlineText && block.type === 'text')),
    _meta:{'native-execution/page':page, 'native-execution/archive':meta['native-execution/archive']}}}
    : previewOnly ? companionPreview(result, member.input, available, member.callId, savedResult) : {result, input:{...member.input}};
  if (pair.input && !previewOnly && (meta['native-execution/report'] || meta['native-execution/raw'] ||
      meta['native-execution/job-output']?.source)) {
    // The final LF inside a Markdown fence may be a separator, not part of the command.
    // Keep only its original JS string length when dropping the duplicate source.
    if (typeof pair.input.code === 'string') pair.input.code_units = pair.input.code.length;
    delete pair.input.code;
  }
  let size = Buffer.byteLength(JSON.stringify(pair));
  if (size > available && (page || !previewOnly)) {
    pair = page ? {result:{content:[],_meta:{'native-execution/page':{...page, previewOnly:true},
      'native-execution/archive':meta['native-execution/archive']}}}
      : companionPreview(result, member.input, available, member.callId, savedResult);
    size = Buffer.byteLength(JSON.stringify(pair));
  }
  if (size <= available) {
    member.snapshot = pair;
    member.snapshotBytes = size;
    wave.companionBytes += size;
    group.companionBytes += size;
  }
}

function readPreview(item, result) {
  const range = recordedNativePage({...item, result}, 'completed')?.range;
  if (!range) return;
  const inlineText = item.tool === 'js_read_report' && !(result.content ?? []).some(block =>
    block.type === 'resource_link' && block.name === 'native-js-report-page.json');
  return {...nativePageExcerpt(range), previewOnly:true, ...(inlineText && {inlineText})};
}

export const latestWaveTool = {
  name:'native_view_wave', description:'Read completed branches and selected tabs in the Native view.',
  annotations:{readOnlyHint:true, openWorldHint:false},
  _meta:{ui:{visibility:['app']}},
  inputSchema:{type:'object',required:['key'],additionalProperties:false,properties:{
    key:{type:'string',pattern:'^[a-f0-9]{48}$'},
    revision:{type:'boolean'},
    source_ref:{type:'string',maxLength:64},
    start:{type:'integer',minimum:1},
    end:{type:'integer',minimum:1},
    after:{type:'integer',minimum:0},
    companionDeltas:{type:'boolean'},
    part:{type:'integer',minimum:0},
    failureAfter:{type:'integer',minimum:0},
    failureWaitMs:{type:'integer',enum:failureWaitWindows},
  }},
};

export function latestExecutionViews(retained, issueCellGrant, sessionOwner, widgets = () => true, firstNotice) {
  const sourceKeys = new Map();
  function sourceKey(scope,source) {
    const key=source.revision[rangeTicket];
    if (!key) return;
    const {ref,start,end}=source.revision;
    sourceKeys.set(key,{scope,owner:source.scope,ref,start,end});
    while (sourceKeys.size>256) sourceKeys.delete(sourceKeys.keys().next().value);
    return key;
  }
  const scopes = new Map();
  const settled = new Map();
  const pending = new Map();
  const visible = new Map();
  // Keep at most one compact wire snapshot per recent scope on a failed write.
  // No WebView, worker, open descriptor or timer is kept alive here.
  const volatileViews = new Map();
  const failureWatches = new Map();

  function wakeFailureReaders(watch) {
    for (const wait of watch.waits.values()) wait.resolve();
    watch.waits.clear();
  }

  function finishFailureWatch(scope) {
    const watch = failureWatches.get(scope);
    if (watch) wakeFailureReaders(watch);
    failureWatches.delete(scope);
  }

  function recordBranchUpdate(wave, member, result, {settledJob = false, groupedPage = false} = {}) {
    const group = wave.groups.get(member.parent);
    const watch = failureWatches.get(wave.scope);
    if (!group || !watch || (member.rank < watch.rank && member.parent !== watch.parent &&
        !(settledJob && wave.id === watch.waveId))) return;
    const firstAttempt = member.callId && group.members.find(entry => entry.callId === member.callId);
    const observation = member.waitJobId && readNativeJobReceipt(result);
    const terminalWait = settledJob || (observation && observation.job_id === member.waitJobId &&
      observation.state !== 'unknown' && !pendingJobStates.has(observation.state));
    // A dependent call can start once the wave has no active members. Its
    // widget is already in the transcript. Persist the new result on that
    // exact cell, even when a wait has been recorded and flushed earlier.
    const continuation = member.parent && member.parent === watch.parent && wave.id === watch.waveId &&
      !wave.holder && !settledJob && !groupedPage;
    const resultId = member.recordedSettlement?.id ?? member.callId;
    const full = {input:member.input, result:widgetResult(result)};
    let call;
    if (groupedPage) {
      const meta = result._meta;
      const preview = {result:{content:result.content.filter(block => block.type === 'resource_link'),
        _meta:{'native-execution/page':{...meta['native-execution/page'], previewOnly:true},
          'native-execution/archive':meta['native-execution/archive']}}};
      call = Buffer.byteLength(JSON.stringify(preview)) <= visiblePageLimit ? preview : member.snapshot;
    }
    if (!call) {
      call = Buffer.byteLength(JSON.stringify(full)) <= companionLimit
        ? full : companionPreview(result, member.input, companionLimit, member.callId, resultId);
    }
    appendWatchEvent(watch, {
      rank:member.rank, waveId:wave.id,
      part:firstAttempt?.sequence ?? member.sequence, groupStart:group.start,
      parent:member.parent, title:groupedPage ? readingGroupTitle(group) : member.title ?? member.input.title, ...call,
      ...(settledJob && {settledJob:true, version:member.resultVersion}),
      ...(continuation && !result.isError && {latestSaved:true}),
      ...(groupedPage && {groupedPage:true}),
      ...(resultId && {result_id:resultId}),
    });
    // A terminal retry may arrive after its sibling has already delivered the widget.
    // The in-memory update is lost on reconnect unless we also record the final revision.
    const retried = firstAttempt && firstAttempt !== member && firstAttempt.state === 'error';
    // A failed tool result has no window of its own in hosts that reject
    // isError resources. Retain it on the last successful window in this
    // exact thread, including errors from the following Code Mode cell.
    if (result.isError || continuation || ((terminalWait || retried || groupedPage) &&
        member.parent === watch.parent && wave.id === watch.waveId)) {
      watch.waitRevision = watch.failures.at(-1).event.revision;
    }
    if (watch.viewKey && watch.waveId === wave.id && member.parent === watch.parent && retried && !result.isError) {
      // The guardian can allow a retry after the first snapshot was already saved.
      setImmediate(() => restoreRetriedTab(wave.scope, watch, firstAttempt.sequence, member, call));
    }
  }

  function restoreRetriedTab(scope, watch, part, member, call) {
    const saved = retained?.getViewWave(scope, watch.viewKey);
    const index = saved?.parts?.indexOf(part) ?? -1;
    if (index < 0 || saved.current === index || saved.states?.[index] !== 'error') return;
    const states = [...saved.states];
    states[index] = 'report';
    const companions = saved.companions.filter(peer => peer.index !== index);
    const batch = {...saved, revision:saved.revision + 1, states,
      companions:[...companions, {...call, index, version:member.sequence}]};
    const save = () => retained.putViewWave(scope, watch.viewKey, watch.rank, batch, saved.revision);
    if (save()) return;
    // Keep a link to the authenticated journal entry when the snapshot has no room for its body.
    batch.companions = companions;
    batch.recordedResults = {...saved.recordedResults, [index]:member.callId};
    batch.recordedStarts = {...saved.recordedStarts, [index]:Math.floor(watch.rank)};
    save();
  }

  function appendWatchEvent(watch, update) {
    const event = {revision:(watch.failures.at(-1)?.event.revision ?? 0) + 1, ...update};
    const bytes = Buffer.byteLength(JSON.stringify(event));
    watch.failures.push({event, bytes});
    watch.bytes += bytes;
    while (watch.failures.length > failureHistoryLimit ||
        (watch.bytes > failureHistoryBytes && watch.failures.length > 1)) {
      watch.bytes -= watch.failures.shift().bytes;
    }
    wakeFailureReaders(watch);
  }

  async function readFailure(scope, key, after, timeout) {
    const watch = failureWatches.get(scope);
    if (!watch || watch.key !== key) {
      const saved = retained?.getViewWave(waitUpdateScope(scope), key)?.waitUpdates ??
        retained?.getViewWave(scope, key)?.waitUpdates;
      if (!(saved?.failure.revision > after)) return {closed:true};
      return {...saved, previousFailures:saved.previousFailures?.filter(event => event.revision > after)};
    }
    if ((watch.failures.at(-1)?.event.revision ?? 0) <= after) {
      let wait = watch.waits.get(timeout);
      if (!wait) {
        wait = Promise.withResolvers();
        watch.waits.set(timeout, wait);
        const timer = setTimeout(wait.resolve, timeout);
        timer.unref();
        void wait.promise.then(() => {
          clearTimeout(timer);
          if (watch.waits.get(timeout) === wait) watch.waits.delete(timeout);
        });
      }
      await wait.promise;
    }
    if (failureWatches.get(scope) !== watch) return {closed:true};
    const failure = watch.failures.at(-1)?.event;
    if (!failure || failure.revision <= after) return {};
    const previousFailures = watch.failures.slice(0,-1).map(entry => entry.event).filter(event => event.revision > after);
    return {failure, retainedFrom:watch.failures[0].event.revision, ...(previousFailures.length && {previousFailures})};
  }

  function retainWaitUpdates(wave) {
    const watch = failureWatches.get(wave.scope);
    if (!retained || !watch ||
        !(watch.waitRevision > (watch.savedWaitRevision ?? 0))) return;
    const entries = watch.failures.filter(({event}) => event.result?.isError ||
      (event.waveId === watch.waveId && event.parent === watch.parent));
    if (!entries.length) return;
    const bytes = entries.reduce((sum, entry) => sum + entry.bytes, 0);
    const limit = Math.floor(savedWaitBytes / entries.length);
    const updates = entries.map(({event, bytes:entryBytes}) => {
      // Reopen the cell's own reading tab. Its pages already live in the
      // authenticated journal, so do not store another copy of their bytes.
      if (event.groupedPage) {
        const {input, result, ...routing} = event;
        return {...routing, recordedOnly:true, result:{content:[]}};
      }
      if (bytes <= savedWaitBytes || entryBytes <= limit || !event.result || !event.input) return event;
      const {input, result, ...routing} = event;
      const budget = limit - Buffer.byteLength(JSON.stringify(routing));
      const compact = {...routing, ...companionPreview(result, input, budget, input.source_id ?? event.result_id, event.result_id)};
      if (Buffer.byteLength(JSON.stringify(compact)) <= limit || !event.result_id) return compact;
      // The authenticated journal supplies the original code and response.
      return {...routing, recordedOnly:true, result:{content:[], isError:result.isError}};
    });
    const failure = updates.pop();
    const waitUpdates = {failure, retainedFrom:updates[0]?.revision ?? failure.revision,
      ...(updates.length && {previousFailures:updates})};
    const saved = retained.putViewWave(waitUpdateScope(wave.scope), watch.key, watch.rank,
      {revision:failure.revision, waitUpdates}, watch.savedWaitRevision);
    if (saved) watch.savedWaitRevision = failure.revision;
  }

  function retainSettled(wave) {
    const groups = new Map();
    let remaining = settledMemberLimit;
    let companionBytes = 0;
    const snapshotBudget = companionLimit * 3 / 4;
    // Prefer recent results, and reserve room for peers in the next cell.
    for (const [parent, group] of [...wave.groups].reverse()) {
      if (remaining === 0) break;
      const holder = wave.holder?.parent === parent ? wave.holder : undefined;
      const page = holder?.groupedPage ? holder : group.members.find(member => groupedReading(member) && member.snapshot)
        ?? group.members.find(member => groupedReading(member) && member.hasResult);
      // A later Code Mode call can wait for a job started by a direct tool call.
      const entries = group.members.filter(member =>
        !member.jobObservation && (parent || member.reportedJobId || member.state === 'error') &&
        (!groupedReading(member) || member === page)).slice(-remaining);
      if (!entries.length) continue;
      const saved = {start:group.start, members:[], retained:true, executionShown:group.executionShown, pageShown:group.pageShown,
        readingTitle:group.readingTitle, readingJob:group.readingJob, sourceCaption:group.sourceCaption,
        stdout:group.stdout, stderr:group.stderr, otherRead:group.otherRead, companionBytes:0};
      for (const entry of [...entries].reverse()) {
        const title = entry.title ?? entry.input.title;
        const member = {...entry, title:typeof title === 'string' ? title.slice(0, 512) : undefined, input:{}};
        if (member.pageRequest) member.pageRequest = true;
        if (entry === holder && !member.settledJob && !member.snapshot && wave.holderResult && companionBytes < snapshotBudget) {
          member.input = entry.input;
          const holderGroup = {companionBytes:0};
          remember({groups:new Map([[parent, holderGroup]]), companionBytes}, member, wave.holderResult);
          member.input = {};
        }
        if (companionBytes + (member.snapshotBytes ?? 0) > snapshotBudget) {
          delete member.snapshot;
          delete member.snapshotBytes;
        }
        saved.companionBytes += member.snapshotBytes ?? 0;
        companionBytes += member.snapshotBytes ?? 0;
        saved.members.unshift(member);
      }
      remaining -= entries.length;
      groups.set(parent, saved);
    }
    if (!groups.size) return;
    const next = {
      scope:wave.scope, id:wave.id, nextSequence:wave.nextSequence, revision:wave.revision, tabKey:wave.tabKey,
      groups:new Map([...groups].reverse()), seenParents:new Set(groups.keys()), active:0, companionBytes,
    };
    settled.delete(wave.scope);
    settled.set(wave.scope, next);
    if (settled.size > settledScopeLimit) settled.delete(settled.keys().next().value);
  }

  function batchOf(wave, holder, companionAfter) {
    const tabs = [];
    const stateRank = entry => entry.hasResult ? 2 : entry.state === 'pending' ? 1 : 0;
    for (const group of wave.groups.values()) {
      const byCall = new Map();
      let pages;
      for (const entry of group.members) {
        if (entry.jobObservation) continue;
        if (groupedReading(entry)) {
          if (!pages) {
            pages = {entry, sequence:entry.sequence, rank:entry.rank, title:readingGroupTitle(group)};
            tabs.push(pages);
          } else if (entry === holder || (pages.entry !== holder && !pages.entry.snapshot &&
              (entry.snapshot || stateRank(entry) > stateRank(pages.entry)))) {
            pages.entry = entry;
          }
          continue;
        }
        const tab = byCall.get(entry.callId);
        if (!tab) {
          const first = {entry, sequence:entry.sequence, rank:entry.rank};
          tabs.push(first);
          if (entry.callId) byCall.set(entry.callId, first);
        } else if (entry === holder || (tab.entry !== holder && stateRank(entry) >= stateRank(tab.entry))) {
          // An MCP transport retry occupies the same tab from pending through completion.
          tab.entry = entry;
        }
      }
    }
    tabs.sort((a, b) => a.sequence - b.sequence);
    const members = tabs.map(tab => tab.entry);
    const groups = new Map();
    for (const [index, entry] of members.entries()) {
      const group = groups.get(entry.parent) ?? {id:entry.parent, startedAt:Math.floor(tabs[index].rank), indices:[]};
      group.indices.push(index);
      groups.set(entry.parent, group);
    }
    const titles = tabs.map(({entry, title}) => title ?? entry.title ?? entry.input.title ?? '');
    for (const {indices} of groups.values()) {
      const counts = new Map();
      for (const index of indices) {
        const title = titles[index];
        counts.set(title, (counts.get(title) ?? 0) + 1);
      }
      // A fallback describes the runtime. Use the position in this cell to distinguish repeated fallbacks.
      for (const [position, index] of indices.entries()) {
        const title = titles[index];
        if (title && !members[index].hasDescription && counts.get(title) > 1) {
          titles[index] = (position + 1) + ' · ' + title;
        }
      }
    }
    const recordedResults = {};
    const recordedStarts = {};
    const deferredParts = {};
    for (const [index, entry] of members.entries()) {
      if (entry === holder || !entry.hasResult || !entry.callId || groupedReading(entry)) continue;
      const deferred = entry.state !== 'error' && entry.parent !== holder.parent && wave.groups.get(entry.parent)?.retained &&
        entry.snapshot && !entry.snapshot.partial && isCodeModeItemId(entry.callId);
      if (deferred) deferredParts[index] = entry.resultVersion ?? entry.sequence;
      const saved = entry.recordedSettlement;
      if (!entry.snapshot || deferred) recordedResults[index] = saved?.id ?? entry.callId;
      if (!entry.snapshot || deferred || entry.snapshot.partial) recordedStarts[index] = Math.floor(saved?.rank ?? entry.rank);
    }
    const tabKey = Object.keys(deferredParts).length ? wave.tabKey ??= randomBytes(24).toString('hex') : undefined;
    const launches = tabs.flatMap(({entry, sequence}) => entry.launchUpdate ? [[sequence, entry.launchUpdate]] : []);
    return {
      waveId:wave.id,
      revision:wave.revision,
      firstGroupStart:wave.groups.values().next().value?.start,
      current:members.indexOf(holder),
      currentVersion:holder.sequence,
      ...(holder.parent && {tracksContinuations:true}),
      parts:tabs.map(tab => tab.sequence),
      ...(launches.length && {launches:Object.fromEntries(launches)}),
      titles,
      states:members.map(entry => entry.state),
      ...(Object.keys(recordedResults).length > 0 && {recordedResults}),
      ...(Object.keys(recordedStarts).length > 0 && {recordedStarts}),
      ...(tabKey && {tabKey, deferredParts}),
      pageGroups:members.flatMap((entry,index) => groupedReading(entry) ? [index] : []),
      ...(groups.size > 1 || !groups.has(holder.parent)
        ? {cellGroups:[...groups.values()].filter(group => group.id)} : {}),
      ...(companionAfter !== undefined && {companionDelta:true}),
      companions:members.flatMap((entry, index) =>
         entry.snapshot && (entry !== holder || entry.settledJob) && deferredParts[index] === undefined &&
          (companionAfter === undefined || entry.finishedRevision > companionAfter)
          ? [{index, version:entry.resultVersion ?? entry.sequence, ...entry.snapshot,
            ...(entry.settledJob && {settledJob:true})}] : []),
    };
  }

  const handles = message => message.method === 'tools/call' && (message.params?.name === latestWaveTool.name ||
    (message.params?.name === 'js' && Object.hasOwn(message.params.arguments ?? {}, 'show_error')));

  // Some hosts show an error row but never mount its UI resource. Read the
  // settled result of this exact cell. Do not rewrite the failed MCP reply,
  // replay the program, create a synthetic execution or keep a second cache.
  function showFirstFailure(message, scope) {
    const {arguments:args, _meta} = message.params;
    const refuse = text => ({content:[{type:'text',text}], isError:true});
    if (args?.show_error !== true || Object.keys(args).some(k=>k!=='title' && k!=='show_error') ||
        (args.title !== undefined && (typeof args.title !== 'string' || args.title.length>80))) {
      return refuse('Для чтения ошибки укажите только title и show_error со значением true.');
    }
    const wave = settled.get(scope);
    const parent = requestCodeModeParent(_meta);
    const group = wave?.groups.get(parent);
    const member = group?.members.at(-1);
    const unavailable = () => refuse('Нет сохранённой ошибки завершённой ячейки в этом сеансе.');
    if (!scope || !member || !member.owner || member.state !== 'error' || !member.snapshot?.result?.isError ||
        scopes.has(scope) || member.sequence !== wave.nextSequence-1) return unavailable();
    try {
      if (member.owner !== sessionOwner?.(_meta)) return unavailable();
    } catch { return unavailable(); }
    for (const previous of wave.groups.values()) {
      if (previous.members.some(entry => entry.owner !== member.owner)) return unavailable();
    }
    // An existing observer may belong to an earlier successful cell, now
    // outside the viewport. Only an explicit read for a different, newer,
    // all-failed cell may replace it. A mixed result already owns its view.
    const watch = failureWatches.get(scope);
    if (watch && (!parent || watch.parent === parent || watch.rank > member.rank ||
        group.executionShown || group.pageShown || group.members.some(entry => entry.state !== 'error'))) {
      return {content:[{type:'text',text:'Ошибка уже передана в панель Native.'}]};
    }
    const {result, input} = member.snapshot;
    const meta = {'native-execution/title':member.title || 'Ошибка Native',
      'native-execution/is-error':true, 'native-execution/failed-input':input,
      ...(parent && {'native-execution/code-mode-parent':parent})};
    const receipt = {content:[{type:'text',text:'Открыта сохранённая ошибка Native. Код повторно не запускался.'}]};
    const packet = publish(wave,member,{result:receipt},meta,result,historyResultBytes,result);
    if (!packet) return unavailable();
    retainSettled(wave);
    return JSON.parse(packet.toString('utf8'),exactNumber).result;
  }

  async function read(message) {
    const {arguments:args, _meta} = message.params;
    const scope = executionViewScope(_meta);
    if (message.params.name === 'js') return showFirstFailure(message,scope);
    const {key, after, companionDeltas, failureAfter, failureWaitMs, part} = args ?? {};
    const unavailable = {content:[{type:'text',text:'Остальные результаты доступны в строках вызовов.'}], isError:true};
    if (!scope || typeof key !== 'string' || !/^[a-f0-9]{48}$/.test(key)) return unavailable;
    if (args.revision===true) {
      const grant=sourceKeys.get(key);
      if ((grant && grant.scope!==scope) ||
          Object.keys(args).some(k=>!['key','revision','source_ref','start','end'].includes(k))) return unavailable;
      try {
        const hasProfile=!!(_meta?.['codex/sandbox-state'] || _meta?.['codex/sandbox-state-meta']);
        const owner=hasProfile && sessionOwner ? sessionOwner(_meta) : grant?.owner;
        if (!owner || (grant && owner!==grant.owner)) return unavailable;
        const ref=args.source_ref??grant?.ref, start=args.start??grant?.start, end=args.end??grant?.end;
        const edit={action:'show',ref,...(start!==undefined && {start}),...(end!==undefined && {end})};
        const {revision}=prepareRevision(retained,owner,{edit});
        if (revision[rangeTicket]!==key) return unavailable;
        return {content:[],_meta:{[revisionKey]:revision}};
      } catch { return unavailable; }
    }
    if (args.source_ref!==undefined || args.start!==undefined || args.end!==undefined) return unavailable;
    if (part !== undefined) {
      if (!Number.isSafeInteger(part) || part < 0 || after !== undefined || failureAfter !== undefined) return unavailable;
      const wave = scopes.get(scope) ?? settled.get(scope);
      if (wave?.tabKey !== key) return unavailable;
      for (const group of wave.groups.values()) {
        if (!group.retained) continue;
        const entry = group.members.find(member => !member.jobObservation &&
          (member.resultVersion ?? member.sequence) === part);
        if (entry?.snapshot && !entry.snapshot.partial && isCodeModeItemId(entry.callId) && !groupedReading(entry)) {
          return {content:[],_meta:{[waveResultKey]:{companion:{version:part,...entry.snapshot,
            ...(entry.settledJob && {settledJob:true})}}}};
        }
      }
      return unavailable;
    }
    if (Number.isSafeInteger(failureAfter) && failureAfter >= 0) {
      const timeout = failureWaitWindows.includes(failureWaitMs) ? failureWaitMs : readTimeout;
      const snapshot = await readFailure(scope, key, failureAfter, timeout);
      return {content:[],_meta:{[waveResultKey]:snapshot}};
    }
    const view = visible.get(key);
    let snapshot;
    if (view) {
      const {wave} = view;
      if (wave.scope !== scope) return unavailable;
      const incremental = Number.isSafeInteger(after) && after >= 0;
      if (!view.final && (!incremental || after >= wave.revision)) {
        const notified = incremental ? wave.changed.promise : view.completed.promise;
        let timer;
        try {
          await Promise.race([notified, new Promise(resolve => {
            timer = setTimeout(resolve, readTimeout);
            timer.unref();
          })]);
        } finally {
          clearTimeout(timer);
        }
      }
      const companionAfter = incremental && companionDeltas === true && after <= wave.revision
        ? after : undefined;
      if (view.final) {
        snapshot = view === wave.view && companionAfter !== undefined
          ? batchOf(wave, wave.holder, companionAfter) : view.final;
      } else {
        snapshot = {
          ...(incremental && wave.revision > after && batchOf(wave, wave.holder, companionAfter)), running:true,
        };
      }
    } else {
      snapshot = retained?.getViewWave(scope, key);
      if (!snapshot) {
        const parked = volatileViews.get(scope);
        if (parked?.key === key && parked.until > Date.now()) snapshot = parked.value;
      }
    }
    return snapshot ? {content:[],_meta:{[waveResultKey]:snapshot}} : unavailable;
  }

  function addMember(wave, member) {
    const {parent, sequence} = member;
    if (!wave.seenParents.has(parent)) {
      wave.seenParents.add(parent);
      wave.groups.set(parent, {start:sequence, members:[], companionBytes:0});
      const directGroupCount = wave.groups.has(undefined) ? 1 : 0;
      if (wave.groups.size > batchGroupLimit + directGroupCount) {
        const [oldParent, oldGroup] = [...wave.groups].find(([groupParent]) => groupParent !== undefined);
        wave.groups.delete(oldParent);
        wave.companionBytes -= oldGroup.companionBytes;
      }
    }
    const group = wave.groups.get(parent);
    if (!group) return;
    group.members.push(member);
    if (member.groupedPage) addReadingTitle(group, member.pageRequest);
  }

  function begin(message, order, source) {
    const {name, arguments:args, _meta:meta} = message.params ?? {};
    const parent = requestCodeModeParent(meta);
    const isPage = pageNames.has(name);
    const groupedPage = !!parent && isPage;
    if (!order || message.method !== 'tools/call' || !(executionNames.has(name) || isPage) ||
        ![undefined, 'report', 'raw_view', 'raw', 'data'].includes(args?.output_format) ||
        (typeof message.id !== 'number' && typeof message.id !== 'string')) return;
    const [scope, rank] = order;
    // Headless clients still get source versions, safe content and full tool
    // data. They have no display in which to mount siblings or observe a wave.
    if (!widgets() && args?.output_format !== 'raw_view') {
      const savedInput=source?.explicit && source.raw && source.revision?.action==='save' &&
        typeof args.code==='string' && args.code.length>=1024 ? args.code : undefined;
      pending.set(message.id,{headless:true, member:{scope,source,savedInput}});
      return;
    }
    // A standalone Native run and a Code Mode cell share the same history.
    // Reuse it even while the standalone run is the only one in flight.
    const compatible = settled.get(scope);
    const current = scopes.get(scope) ?? compatible;
    const jobAction = name === 'exec_job' ? args?.action : undefined;
    const waitsForJob = (name === 'exec_wait' && !Array.isArray(args?.job_ids)) || jobAction === 'wait' || jobAction === 'status';
    const cancelsJob = jobAction === 'cancel';
    const tracksJob = (waitsForJob || cancelsJob) && args?.output_format !== 'raw_view';
    const namedWait = tracksJob && waitsForJob && !!descriptiveTitle(args?.title);
    const automaticWait = tracksJob && waitsForJob && !namedWait;
    let jobObservation;
    if (tracksJob && current && typeof args?.job_id === 'string') {
      const matchesJob = entry => entry.backgroundJobId === args.job_id;
      jobObservation = current.groups.get(parent)?.members.findLast(matchesJob);
      if (!jobObservation) {
        for (const [previousParent, previousGroup] of [...current.groups].reverse()) {
          if (previousParent === parent) continue;
          jobObservation = previousGroup.members.findLast(matchesJob);
          if (jobObservation) break;
        }
      }
    }
    // A terminal wait from another cell belongs to that cell as well as to
    // the original launch. Same-cell polling continues to update the launch.
    const crossCellWait = automaticWait && parent && jobObservation && parent !== jobObservation.parent &&
      (name === 'exec_wait' || jobAction === 'wait') && args?.wait_ms !== 0;
    // Cancel is an explicit action. Keep its own receipt even if it also settles the launch.
    const showWaitResult = namedWait || crossCellWait || cancelsJob;
    if (compatible) settled.delete(scope);
    const wave = current ?? {scope, id:rank, groups:new Map(), seenParents:new Set(), nextSequence:0,
      active:0, companionBytes:0, revision:0};
    scopes.set(scope, wave);
    const input = {title:args?.title, code:args?.code, script_path:args?.script_path, language:args?.language ?? name,
      source_type:args?.source_type, result_language:args?.result_language, output_format:args?.output_format};
    // Capture only the public invocation, before retaining or clipping the code.
    const shownArgs = !isPage && argumentView(args);
    const member = {input, rank, parent, isPage, groupedPage,source,
      ...(shownArgs && {shownArgs}),
      jobStart:isNativeJobStart({server:'native_js', tool:name, arguments:args}),
      backgroundRead:isPage && args?.output_format !== 'raw_view' &&
        (args?.preview === false || (args?.output_format === 'raw' && args?.preview !== true)),
      sequence:wave.nextSequence++, hasDescription:groupedPage || !!descriptiveTitle(input.title),
      ...(isPage && {pageRequest:{server:'native_js', tool:name, arguments:args}}),
      ...(automaticWait && {automaticWait:true}),
      ...(cancelsJob && {cancelsJob:true}),
      ...(showWaitResult && {showWaitResult:true}),
      ...(waitsForJob && typeof args?.job_id === 'string' && {waitJobId:args.job_id}),
      ...(jobObservation && {jobObservation}),
      archiveToken:parent && (!jobObservation || showWaitResult) ? issueCellGrant?.(meta) : undefined,
      state:'pending', callId:parent ? meta.callId : undefined};
    if (sessionOwner) {
      // Bind the read to the effective permission profile, not just the chat.
      try { member.owner = sessionOwner(meta); } catch { /* no permission for a later read */ }
    }
    if (!jobObservation && !member.automaticWait) addMember(wave, member);
    wave.active++;
    wave.revision++;
    change(wave);
    pending.set(message.id, {wave, member});
    return shownArgs;
  }

  function change(wave) {
    if (!wave.changed) return;
    wave.changed.resolve();
    wave.changed = Promise.withResolvers();
  }

  function canAnchor(wave, member, page) {
    const group = wave.groups.get(member.parent);
    if (!group) return false;
    // A read-only Code Mode cell still needs one host. Suppressing text in
    // the MCP result does not suppress the cell's verified page in the UI.
    // Direct background reads and unverified pages cannot take ownership.
    if (member.backgroundRead && !(member.groupedPage && page)) return false;
    const previous = wave.holder;
    if (member.groupedPage && (group.executionShown || group.pageShown)) return false;
    // A read-only tab can be published before its Code Mode cell starts a
    // dependent execution. The completed execution takes ownership of the view.
    if (previous?.pageRequest && !member.pageRequest && previous.parent === member.parent) return true;
    return !previous || ((member.parent === undefined || member.parent !== previous.parent) &&
      member.rank > previous.rank);
  }

  function publish(wave, member, reply, meta, snapshot, byteLimit, preview) {
    const previous = wave.holder;
    const previousWatch = failureWatches.get(wave.scope);
    const isNewest = !previousWatch || previousWatch.rank <= member.rank;
    const failureKey = isNewest ? randomBytes(24).toString('hex') : undefined;
    let key = wave.active ? randomBytes(24).toString('hex') : undefined;
    const widgetMeta = {
      ...meta,
      ui:{...meta.ui, resourceUri:latestViewUri},
      'native-execution/view-rank':member.rank,
      ...(previous?.pageRequest && previous.rank === member.rank && !member.pageRequest &&
          previous.parent === member.parent && {'native-execution/replaces-page':true}),
      ...(member.archiveToken && {'native-execution/cell-archive-token':member.archiveToken}),
      ...(failureKey && {'native-execution/failure-watch':failureKey}),
      'openai/widgetSessionId':'native-latest-' + wave.scope,
      'openai/ui':{...meta['openai/ui'], preferredModelDisplayMode:'inline'},
      ...(preview && {[livePreviewKey]:preview}),
    };
    const resultWire = () => Buffer.from(JSON.stringify({...reply, result:{...reply.result, _meta:widgetMeta}}) + '\n');
    function encode(batch) {
      if (member.parent || member.reportedJobId || batch.titles.length > 1 || key) {
        widgetMeta[newestBatchKey] = {...batch, ...(key && {key, companionDeltas:true})};
      }
      let encoded = resultWire();
      // Optional argument rows must never displace the widget or a source grant.
      if (encoded.length > byteLimit && widgetMeta[argumentViewKey] && !batch.companions.length) {
        delete widgetMeta[argumentViewKey];
        encoded = resultWire();
      }
      if (encoded.length > byteLimit && batch.companions.length) {
        // The widget has none of these results yet. Start its read before the
        // first revision so completed tabs arrive even while other calls run.
        key ??= randomBytes(24).toString('hex');
        widgetMeta[newestBatchKey] = {...batch, key, revision:0, companionDeltas:true, companions:[]};
        encoded = resultWire();
        if (encoded.length > byteLimit && widgetMeta[argumentViewKey]) {
          delete widgetMeta[argumentViewKey];
          encoded = resultWire();
        }
      }
      return encoded;
    }
    let encoded = encode(batchOf(wave, member));
    if (encoded.length > byteLimit) return;
    if (previous && !previous.settledJob) {
      remember(wave, previous, wave.holderResult);
      if (previous.snapshot) {
        const initialKey = key;
        const updated = encode(batchOf(wave, member));
        if (updated.length <= byteLimit) encoded = updated;
        else key = initialKey;
      }
    }
    if (wave.view) {
      // Let an outstanding read finish with the primary result it already has.
      const oldView = wave.view;
      oldView.final = batchOf(wave, previous);
      oldView.completed.resolve();
      visible.delete(oldView.key);
    }
    if (failureKey) {
      finishFailureWatch(wave.scope);
      failureWatches.set(wave.scope, {
        key:failureKey, rank:member.rank, parent:member.parent, waveId:wave.id,
        viewKey:key,
        page:member.isPage, waits:new Map(), failures:[], bytes:0,
      });
      if (failureWatches.size > settledScopeLimit) finishFailureWatch(failureWatches.keys().next().value);
    }
    volatileViews.delete(wave.scope);
    wave.holder = member;
    wave.holderResult = widgetResult(snapshot);
    // A pending or failed execution cannot host a successful sibling's page.
    const group = wave.groups.get(member.parent);
    if (group && !member.isPage) group.executionShown = true;
    for (const group of wave.groups.values()) {
      if (group.members.some(entry => entry.groupedPage && entry.state === 'report')) group.pageShown = true;
    }
    wave.view = undefined;
    if (key) {
      wave.changed ??= Promise.withResolvers();
      wave.view = {key, wave, completed:Promise.withResolvers()};
      visible.set(key, wave.view);
    }
    // Never trade output, arguments or a grant for an optional first-run hint.
    if (firstNotice && isNewest && encoded.length + 96 <= byteLimit) {
      const state = firstNotice();
      if (state) {
        widgetMeta['native-execution/agents'] = state;
        const withNotice = resultWire();
        if (withNotice.length <= byteLimit) encoded = withNotice;
      }
    }
    return encoded;
  }

  function anchorLargeRaw(wave, member, result, wire) {
    const preview = companionPreview(result, member.input, companionLimit).result;
    if (!preview._meta?.['native-execution/archive']) return;
    const reply = JSON.parse(wire.toString('utf8'), exactNumber);
    const meta = reply.result._meta ?? {};
    if (meta.ui?.resourceUri) return;
    member.title = result._meta?.['native-execution/title'] ?? member.input.title;
    if (member.title) preview._meta['native-execution/title'] = member.title;
    return publish(wave, member, reply, {...meta, ...(member.title && {'native-execution/title':member.title})},
      preview, liveResultBytes, preview);
  }

  function settleJob(wave, origin, result, revision, version, observation) {
    if (!wave.groups.has(origin.parent)) return;
    // The launch record only contains its running receipt. The validated
    // terminal observation provides the journal cursor after a reconnect.
    if (!origin.recordedSettlement && isCodeModeItemId(observation?.callId)) {
      origin.recordedSettlement = {id:observation.callId, rank:observation.rank};
    }
    if (origin.settledJob) return;
    const meta = {...result._meta};
    if (meta.ui?.resourceUri) {
      meta.ui = {...meta.ui};
      delete meta.ui.resourceUri;
    }
    const title = origin.title ?? origin.input.title;
    if (title) meta['native-execution/title'] = title;
    const snapshot = {...result, _meta:meta};
    const oldInput = origin.input;
    const startSnapshot = origin === wave.holder ? wave.holderResult : origin.snapshot?.result;
    if (startSnapshot?._meta?.[revisionKey]) meta[revisionKey]=startSnapshot._meta[revisionKey];
    const launchArgs = startSnapshot?._meta?.[argumentViewKey] ?? origin.shownArgs;
    if (launchArgs) meta[argumentViewKey]=launchArgs;
    delete origin.shownArgs;
    // A retained group discards its original input after archiving the tab.
    origin.input = {...origin.snapshot?.input, ...oldInput};
    if (!meta['native-execution/raw'] && !origin.input.code) {
      const source = startSnapshot?._meta?.['native-execution/raw']?.source;
      if (source) meta['native-execution/raw'] = {source, job:true};
    }
    origin.state = result.isError === true ? 'error' : 'report';
    origin.settledJob = true;
    origin.finishedRevision = revision;
    origin.resultVersion = version;
    try {
      remember(wave, origin, snapshot);
      recordBranchUpdate(wave, origin, snapshot, {settledJob:true});
    } finally {
      origin.input = oldInput;
    }
  }

  function backgroundObserver(id) {
    const candidate = pending.get(id);
    if (!candidate || candidate.headless) return;
    const {wave:started, member} = candidate;
    const {scope, id:waveId} = started;
    const {parent, sequence, rank} = member;
    function receivingTab(jobId) {
      const watch = failureWatches.get(scope);
      if (member.reportedJobId !== jobId || watch?.waveId !== waveId) return;
      const wave = scopes.get(scope) ?? settled.get(scope);
      if (wave?.id !== waveId) return;
      const group = wave.groups.get(parent);
      const origin = group?.members.find(entry => entry.sequence === sequence && entry.rank === rank);
      if (origin) return {wave, group, origin, watch};
    }
    return {
      async complete(jobId, readResult) {
        const initial = receivingTab(jobId);
        if (member.backgroundJobId !== jobId || !initial || initial.origin.settledJob) return;
        const result = await readResult();
        const target = receivingTab(jobId);
        const job = readNativeJobReceipt(result);
        if (!target || target.origin.settledJob || job?.job_id !== jobId ||
            job.state === 'unknown' || pendingJobStates.has(job.state)) return;
        const {wave, origin} = target;
        settleJob(wave, origin, result, ++wave.revision, wave.nextSequence++);
        if (!wave.active) retainWaitUpdates(wave);
        change(wave);
      },
      launches(jobId, launch) {
        const target = receivingTab(jobId);
        if (!target || target.origin.launchUpdate === launch) return;
        const {wave, group, origin, watch} = target;
        origin.launchUpdate = launch;
        // A child process exit changes only the launch details of this tab.
        appendWatchEvent(watch, {rank, waveId, part:origin.sequence, groupStart:group.start, launch});
        ++wave.revision;
        change(wave);
      },
    };
  }

  function finish(id, wire, resultForPreview, archiveReport) {
    const candidate = pending.get(id);
    const wave = candidate?.wave;
    if (candidate?.headless) pending.delete(id);
    else if (candidate) {
      pending.delete(id);
      const {member} = candidate;
      member.state = wire ? 'error' : 'cancelled';
      wave.active--;
      member.finishedRevision = ++wave.revision;
      if (!wave.active) scopes.delete(wave.scope);
    }
    function readJobReply(member, result) {
      if (!Array.isArray(result?.content)) return false;
      const origin = member.jobObservation;
      if (!origin && !member.jobStart && !member.automaticWait) return false;
      const job = readNativeJobReceipt(result);
      if (!origin) {
        // A pending observation needs no tab. A terminal receipt can itself
        // represent the execution when its original tab has been evicted.
        if (member.automaticWait) {
          if (pendingJobStates.has(job?.state) && result.isError !== true) return true;
          addMember(wave, member);
        }
        if (pendingJobStates.has(job?.state) && result.isError !== true) member.backgroundJobId = job.job_id;
        if (member.backgroundJobId || member.automaticWait || member.input.language === 'powershell') {
          member.reportedJobId = job?.job_id;
        }
        return false;
      }
      if (job?.job_id !== origin.backgroundJobId || job.state === 'unknown') {
        // A foreign or expired receipt must never inherit the launch arguments.
        delete member.jobObservation;
        addMember(wave, member);
        return false;
      }
      if (member.showWaitResult) member.shownArgs=origin.shownArgs ?? origin.snapshot?.result?._meta?.[argumentViewKey];
      if (pendingJobStates.has(job.state)) {
        // A zero-wait cancellation acknowledges the request before the process has stopped.
        if (!member.showWaitResult) return true;
      } else {
        settleJob(wave, origin, result, member.finishedRevision, member.sequence, member);
      }
      if (!member.showWaitResult) return true;
      delete member.jobObservation;
      member.reportedJobId = job.job_id;
      addMember(wave, member);
      return false;
    }
    function rememberRpcError(member, error) {
      if (!member) return;
      const needsTab = member.jobObservation || member.automaticWait;
      delete member.jobObservation;
      if (typeof error?.message !== 'string') return;
      if (needsTab) addMember(wave, member);
      // Keep the protocol error intact for the caller. The widget needs its own branch preview.
      const snapshot = {isError:true, content:[{type:'text', text:error.message}],
        ...(member.shownArgs && {_meta:{[argumentViewKey]:member.shownArgs}})};
      member.state = 'error';
      member.title ??= resultTitle(member, snapshot);
      member.hasResult = true;
      remember(wave, member, snapshot);
      recordBranchUpdate(wave, member, snapshot);
    }
    function decorateSource(reply,member,original) {
      const source=member?.source;
      if (!source) return;
      const result=reply.result;
      if (source.warning) {
        (result._meta??={})['native-execution/source-warning']=source.warning;
        return;
      }
      if (!source.revision) return;
      const {ref,version,lines,language,action,code,hunks,parent,start,end}=source.revision;
      const summary={ref,version,lines,language,action,parent,...(source.revision.engine && {engine:source.revision.engine}),...(start&&{start,end})};
      // Code Mode cannot see _meta. A failed inline call needs an editable
      // reference immediately. Keep successful, unnamed raw responses intact.
      if (source.raw && (source.explicit || result.isError===true)) {
        const data=result.structuredContent;
        if (!data || typeof data==='object' && !Array.isArray(data) && !Object.hasOwn(data,'source_revision')) {
          result.structuredContent={...data,source_revision:{ref,version,lines}};
        }
      }
      const meta=result._meta??={};
      // A headless client already owns the submitted program. For a named
      // save or rerun send the immutable reference instead of a second copy
      // in widget-only metadata. Never modify output, diffs or a read request.
      if (candidate?.headless && source.explicit && source.raw && !source.control &&
          (action==='save' || action==='rerun')) {
        const program=action==='save' ? member.savedInput : code;
        if (typeof program==='string' && program.length>=1024) {
          const raw=meta['native-execution/raw'];
          if (raw?.source===codeBlock(program,language)) delete raw.source;
          meta[revisionKey]={...summary,reload:'edit.show'};
          return;
        }
      }
      if (typeof code==='string') {
        const key=member.sourceKey??=sourceKey(wave?.scope ?? member.scope,source);
        const record={...summary,key,hunks,units:code.length,...(source.readOnly && {readOnly:true})};
        const first=result.content[0]?.text;
        const compact=!source.control && meta['native-execution/report']===true &&
          revisionReport(first,source.revision);
        if (compact) result.content[0]={...result.content[0],text:compact};
        const expected=codeBlock(code,language);
        const fenced=!source.raw && typeof first==='string' && (first===expected || first.startsWith(expected+'\n\n'));
        if (source.raw && !source.readOnly && meta['native-execution/raw']?.source===expected) {
          record.from_raw=true;
        } else if (!fenced || compact) record.code=code;
        const bytes=Buffer.byteLength(JSON.stringify(record));
        const replyBytes=compact ? Buffer.byteLength(JSON.stringify(reply)) : original.length;
        meta[revisionKey]=bytes+replyBytes+4096<historyResultBytes
          ? record : {...summary,key,lazy:true,...(source.readOnly && {readOnly:true})};
      } else {
        meta[revisionKey]=summary;
      }
    }
    function present(wire, resultForPreview, archiveReport) {
      if (!wire) {
        if (candidate) delete candidate.member.jobObservation;
        return wire;
      }
      const member = candidate?.member;
      if (candidate?.headless) {
        if (wire.length > historyResultBytes) return wire;
        const reply = JSON.parse(wire.toString('utf8'), exactNumber);
        if (!Array.isArray(reply.result?.content)) return wire;
        if (member.source) decorateSource(reply,member,wire);
        const meta = reply.result._meta;
        if (meta) {
          delete meta['native-execution/view-order'];
          delete meta['openai/widgetSessionId'];
          if (meta.ui?.resourceUri === rawViewUri) delete meta.ui.resourceUri;
        }
        const encoded = Buffer.from(JSON.stringify(reply)+'\n');
        return encoded.length <= historyResultBytes ? encoded : wire;
      }
      // An oversized page loses its top-level widget metadata in Codex history.
      // Leave that response intact without taking the widget slot from a compact sibling.
      if (wire.length > historyResultBytes) {
        const mayAnchor = member && !member.isPage && canAnchor(wave, member) && wire.length < liveResultBytes &&
          ['raw', 'data'].includes(member.input.output_format) && resultForPreview?._meta?.['native-execution/archive'];
        if (member && (mayAnchor || wave.holder || wave.active || member.parent || failureWatches.has(wave.scope))) {
          const {result, error} = resultForPreview ? {result:resultForPreview} : JSON.parse(wire.toString('utf8'));
          if (readJobReply(member, result)) return wire;
          if (Array.isArray(result?.content)) {
            if (member.shownArgs) (result._meta??={})[argumentViewKey]=member.shownArgs;
            member.state = result.isError === true ? 'error' : 'report';
            member.hasResult = true;
            if (mayAnchor && !result.isError) {
              const anchored = anchorLargeRaw(wave, member, result, wire);
              if (anchored) return anchored;
            }
            remember(wave, member, result, true);
            const owner = failureWatches.get(wave.scope);
            if (result.isError === true || (member.showWaitResult && member.reportedJobId) ||
                (!wave.holder && member.parent && member.parent === owner?.parent &&
                 wave.id === owner.waveId && !groupedReading(member))) {
              recordBranchUpdate(wave, member, result);
            }
          } else {
            rememberRpcError(member, error);
          }
        }
        return wire;
      }
      if (!candidate && !wire.includes(rawViewUri)) return wire;
      const reply = JSON.parse(wire.toString('utf8'), exactNumber);
      const {result} = reply;
      if (!Array.isArray(result?.content)) {
        rememberRpcError(member, reply.error);
        return wire;
      }
      if (member && readJobReply(member, result)) return wire;
      if (member?.source) {
        decorateSource(reply,member,wire);
        // Prefer the original result over pushing a borderline response
        // beyond the host's history limit for an optional receipt.
        if (wire.length+1200>historyResultBytes && Buffer.byteLength(JSON.stringify(reply))+1>historyResultBytes) {
          reply.result=JSON.parse(wire.toString('utf8'),exactNumber).result;
          delete member.source;
          return present(wire,resultForPreview,archiveReport);
        }
      }
      const [onlyBlock] = result.content;
      const literalText = candidate?.member.input.output_format === 'raw' && !result.isError &&
        result.content.length === 1 && onlyBlock?.type === 'text' && onlyBlock.annotations === undefined &&
        hasLiteralJsonNumbers(onlyBlock.text);
      // The ordinary MCP card parses unannotated JSON through Number before showing it.
      // Empty MCP annotations keep the text literal without adding anything to its display.
      // Codex drops empty annotations and reparses bare JSON through Number.
      // Both audiences can still read the original text.
      if (literalText) onlyBlock.annotations = {audience: ['assistant', 'user']};
      const failed = result.isError === true;
      if (candidate) {
        candidate.member.state = failed ? 'error' : 'report';
        candidate.member.hasResult = true;
      }
      const oldMeta = result._meta ?? {};
      const resource = oldMeta.ui?.resourceUri;
      if (resource && resource !== rawViewUri) return wire;
      const meta = {...oldMeta};
      if (member?.shownArgs) meta[argumentViewKey]=member.shownArgs;
      delete meta['native-execution/view-order'];
      delete meta['openai/widgetSessionId'];
      const structured = result.structuredContent;
      const jobStatus = typeof structured?.job_id === 'string' && typeof structured.state === 'string'
        && Object.hasOwn(structured,'exit_code');
      if (candidate && !meta['native-execution/output'] && structured != null && !jobStatus
          && !result.content.some(block => block.type === 'text' && block.text?.trim())) {
        let hasExactNumber = false;
        const text = JSON.stringify(structured, (_key, value) => {
          hasExactNumber ||= JSON.isRawJSON(value);
          return value;
        });
        // The app parses structuredContent as JavaScript numbers before opening the widget.
        if (hasExactNumber) meta['native-execution/output'] = {text, language:'json'};
      }
      if (resource) {
        meta.ui = {...meta.ui};
        delete meta.ui.resourceUri;
      }
      if (member?.pageRequest && !failed && !meta['native-execution/page'] &&
          (!member.groupedPage || !wave.groups.get(member.parent)?.pageShown)) {
        const preview = readPreview(member.pageRequest, result);
        if (preview) meta['native-execution/page'] = preview;
      }
      const snapshot = {...result, _meta:meta};
      const ordinary = () => {
        if (!resource && !literalText && !member?.source && !member?.shownArgs && !meta['native-execution/show-error']) return wire;
        const encoded = Buffer.from(JSON.stringify({...reply, result:snapshot}) + '\n');
        return resource || encoded.length <= historyResultBytes ? encoded : wire;
      };
      if (!candidate) return ordinary();
      member.title = resultTitle(member, snapshot);
      if (member.groupedPage && !failed && member.pageRequest?.arguments?.job_id) {
        const group = wave.groups.get(member.parent);
        if (group?.readingJob === member.pageRequest.arguments.job_id) group.sourceCaption = member.title;
      }
      const watch = failureWatches.get(wave.scope);
      const sameCell = member.parent && watch?.parent === member.parent && watch.waveId === wave.id;
      const resumeView = sameCell && !wave.holder && !(watch.page && !member.isPage);
      const retriesFailedTab = sameCell && member.callId && wave.groups.get(member.parent)?.members.some(entry =>
        entry !== member && entry.callId === member.callId && entry.state === 'error');
      // The client may keep the first widget when this cell resumes after an idle gap.
      if (failed || resumeView || !canAnchor(wave, member, meta['native-execution/page'])) {
        remember(wave, member, snapshot);
        const group = wave.groups.get(member.parent);
        // A failed MCP reply cannot mount an app. Only the last outstanding
        // response of an unrepresented, fully failed cell may invite a read.
        // The read rechecks scope, owner, order and the stored failure.
        if (failed && !wave.active && member.parent && member.owner && !sameCell &&
            !group?.executionShown && !group?.pageShown && group?.members.length &&
            group.members.at(-1).sequence === wave.nextSequence-1 &&
            group.members.every(row => row.owner===member.owner && row.state==='error') &&
            group.members.at(-1).snapshot?.result?.isError) {
          meta['native-execution/show-error']=true;
          // Code Mode may deliberately omit the app-only _meta field. Reflect
          // just this capability bit to the RAW consumer, without a key, path
          // or data. Preserve the error, streams and every pre-existing field.
          if (member.input.output_format==='raw' && (!structured ||
              typeof structured==='object' && !Array.isArray(structured) && !Object.hasOwn(structured,'native_view'))) {
            snapshot.structuredContent={...structured,native_view:{show_error:true}};
          }
        }
        if (sameCell && group && !group.pageShown &&
            groupedReading(member) && meta['native-execution/page']) {
          // preview:false affects the text given to Code Mode, not the
          // verified reading tab attached to this cell's existing widget.
          group.pageShown = true;
          recordBranchUpdate(wave, member, snapshot, {groupedPage:true});
        } else if (failed || (member.showWaitResult && member.reportedJobId) ||
            ((resumeView || retriesFailedTab) && !groupedReading(member))) {
          recordBranchUpdate(wave, member, snapshot);
        }
        return ordinary();
      }

      const encoded = publish(wave, member, reply, meta, snapshot, historyResultBytes);
      if (encoded) return encoded;
      // Archive a Report only when its actual widget metadata pushes it over the history limit.
      const archived = archiveReport?.();
      if (archived && archived.length < wire.length) return present(archived);
      remember(wave, member, snapshot);
      return ordinary();
    }
    try {
      return present(wire, resultForPreview, archiveReport);
    } catch {
      return wire;
    } finally {
      // The grant stores only a scoped reference. The source and the previous
      // rows are no longer needed by the live wave once its snapshot exists.
      if (candidate) {
        delete candidate.member.source;
        if (!candidate.member.backgroundJobId) delete candidate.member.shownArgs;
      }
      if (wave) change(wave);
      const view = wave?.view;
      if (view && !wave.active) {
        const {holder} = wave;
        view.final = batchOf(wave, holder);
        view.completed.resolve();
        setImmediate(() => {
          try {
            if (retained && !retained.putViewWave(wave.scope, view.key, holder.rank, view.final) &&
                failureWatches.get(wave.scope)?.viewKey === view.key) {
              // A renderer can ask immediately after settlement while the
              // profile DB is busy. Keep only the bounded wire snapshot.
              const bytes = Buffer.byteLength(JSON.stringify(view.final));
              if (bytes <= 48*1024) {
                volatileViews.set(wave.scope,{key:view.key,value:view.final,until:Date.now()+60*60*1000});
                if(volatileViews.size>settledScopeLimit)volatileViews.delete(volatileViews.keys().next().value);
              }
            }
          } finally {
            visible.delete(view.key);
          }
        });
      }
      if (wave && !wave.active) {
        retainWaitUpdates(wave);
        retainSettled(wave);
      }
    }
  }

  // Park the same logical tab while the host collects a Node input response.
  // The new JSON-RPC id must not create another member or finish the wave.
  function move(from,to) {
    const active=pending.get(from);
    if (!active) return;
    pending.delete(from);
    pending.set(to,active);
  }
  return {begin, finish, move, backgroundObserver, handles, read};
}

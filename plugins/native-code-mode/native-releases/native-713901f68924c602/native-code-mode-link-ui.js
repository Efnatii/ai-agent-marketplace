async function readViewCell(args, signal, archiveToken) {
  if (archiveToken) args = {...args, archive_token:archiveToken};
  const meta = await callViewTool('native_code_mode_cell', args,
    'Codex не открыл ячейку.', 'Codex не ответил на запрос ячейки.', signal);
  return meta?.['native-execution/code-mode-cell'];
}

const codeModeCellRefreshers = new WeakMap();
const journalRetryDelays = [0, 1000, 2000, 4000, 8000];

function renderRecordedVolume(element, label, volume) {
  element.hidden = !volume;
  const fields = [];
  if (volume?.textBlocks) fields.push('текст ' + volume.textBytes.toLocaleString('ru-RU') + ' Б');
  if (volume?.images) fields.push('изображения ' + volume.images);
  if (volume?.audio) fields.push('аудио ' + volume.audio);
  if (volume?.resources) fields.push('ресурсы ' + volume.resources);
  if (volume?.other) fields.push('прочие блоки ' + volume.other);
  if (volume?.structured) fields.push('структурированные данные');
  element.textContent = volume ? label + ' · ' + (fields.join(' · ') || 'пусто') : '';
}

function recordedOmissionNotice(page) {
  if (page.hostOmittedChars) {
    return 'Неполный ответ · в журнале Codex пропущено ' +
      page.hostOmittedChars.toLocaleString('ru-RU') + ' симв.';
  }
  if (page.recordedOmission) return 'Исходная страница ответа недоступна.';
}

function archivedMediaPanel(part, source, readResult) {
  const image = part.mediaType === 'image';
  const mime = image ? imageMime : /^audio\/(?:mpeg|mp3|wav|x-wav|ogg|opus|webm|aac|mp4|flac)$/;
  const detail = document.createElement('details');
  detail.className = 'recorded-read-result';
  const summary = document.createElement('summary');
  summary.textContent = image ? 'Открыть изображение' : 'Открыть аудио';
  const body = document.createElement('div');
  detail.append(summary, body);
  let pending;
  function clear() {
    pending?.abort();
    pending = undefined;
    disconnectRecordedMedia(body);
    body.replaceChildren();
  }
  codeModeCellReaders.set(detail, clear);
  detail.addEventListener('toggle', async () => {
    if (!detail.open || !detail.isConnected) {
      clear();
      return;
    }
    if (pending) return;
    const controller = new AbortController();
    pending = controller;
    const status = document.createElement('div');
    status.setAttribute('role', 'status');
    status.textContent = 'Загружаю вложение…';
    body.replaceChildren(status);
    try {
      if ((!image && part.mediaType !== 'audio') || !mime.test(part.mimeType) ||
          !Number.isSafeInteger(part.length) || part.length <= 0 || part.length > 16 * 1024 * 1024 ||
          !Number.isSafeInteger(part.block) || part.block < 0) throw Error('Неверное описание вложения.');
      const chunks = [];
      let consumed = 0;
      while (consumed < part.length) {
        const page = await readResult({
          block:part.block, offset:consumed + 1, ...(source !== undefined && {source}),
        }, controller.signal);
        if (controller.signal.aborted || !detail.open || !detail.isConnected) return;
        const chunk = page?.parts?.[0];
        if (page?.source !== source || page.parts?.length !== 1 || chunk?.type !== 'archive_media_chunk' ||
            typeof chunk.data !== 'string' || !imageData.test(chunk.data) || chunk.data.length % 4 !== 0) {
          throw Error('Получена неверная часть вложения.');
        }
        consumed += chunk.data.length;
        if (consumed > part.length || (consumed < part.length &&
            (chunk.data.endsWith('=') || page.next?.block !== part.block || page.next.offset !== consumed + 1)) ||
            (consumed === part.length && page.next)) throw Error('Вложение сохранилось не полностью.');
        chunks.push(chunk.data);
      }
      body.replaceChildren(recordedMedia({type:part.mediaType, fileUri:part.fileUri,
        src:'data:' + part.mimeType + ';base64,' + chunks.join('')}));
    } catch (error) {
      if (!controller.signal.aborted && detail.open) status.textContent = error.message;
    } finally {
      if (pending === controller) pending = undefined;
    }
  });
  return detail;
}

// Keep the machine receipt in the original result. In a restored Native tab
// its three fields already identify the version shown over the source.
// Never match arbitrary program JSON, other MCP providers or a partial page.
function isRecordedVersionReceipt(part, revision) {
  if (!revision || typeof revision.ref !== 'string' || !Number.isSafeInteger(revision.version) ||
      !Number.isSafeInteger(revision.lines) || part?.type !== 'text' || part.label !== 'Данные' ||
      typeof part.text !== 'string' || part.text.length > 1024) return false;
  try {
    const data = JSON.parse(part.text);
    const row = data?.source_revision;
    return !!row && Object.keys(data).length === 1 && Object.keys(row).length === 3 &&
      row.ref === revision.ref && row.version === revision.version && row.lines === revision.lines;
  } catch {return false;}
}

function renderRecordedRawJob(presentation, parts, failed, panel, extras) {
  if (!presentation?.rawJob || parts.length !== 2 || parts[0].type !== 'text' || parts[0].label ||
      parts[1].type !== 'text' || parts[1].label !== 'Данные') return false;
  let structuredContent;
  try { structuredContent = JSON.parse(parts[1].text); } catch { return false; }
  if (typeof structuredContent?.job_id !== 'string') return false;
  const {language, status, preview} = presentation.rawJob;
  const result = {isError:failed === true, structuredContent, _meta:{
    ...(presentation.jobArchive && {[jobArchiveKey]:presentation.jobArchive}),
    ...(preview && {'native-execution/raw':{preview}}),
  }};
  const notice = parts[0].text;
  const output = inlineJobOutput(result, language, notice);
  renderOutput({...output, status:status ?? (notice === 'Запуск завершён.' ? '' : notice)},
    result, noOutputLabel(result), panel, extras);
  return true;
}

// A 32 KiB stream page has two Base64 layers. Its verified resource and
// the server's display excerpt can straddle two transport messages. Keep
// the cursor on the actual page. Never modify the MCP reply or its receipt.
async function joinRecordedPreview(page, readResult, signal) {
  const next=page?.next;
  if(signal.aborted || page?.state!=='available' || page.settledJob || page.failed ||
      page.parts?.length!==1 || page.parts[0]?.type!=='text' || page.parts[0].pagePreview!==true ||
      next?.block!==1 || next.offset!==0 || !Number.isSafeInteger(page.position))return page;
  const pointer={block:1,offset:0,...(page.source && {source:page.source})};
  let rest;
  // On stale history, retain the exact excerpt and the original navigation.
  try { rest=await readResult(pointer,signal,false); } catch {return page;}
  if(signal.aborted || rest?.state!=='available'||rest.position!==page.position||rest.source!==page.source||
      rest.next!=null || rest.failed || rest.settledJob || rest.parts?.length!==1 ||
      rest.parts[0]?.type!=='native_page_reference'||rest.parts[0].incomplete||
      typeof rest.parts[0].src!=='string'||rest.parts[0].src.length>65536)return page;
  let receipt;
  try{receipt=decodeSavedPage(rest.parts[0]);}catch{return page;}
  if(!receipt || (typeof receipt.base64!=='string' && typeof receipt.text!=='string'))return page;
  const combined={...page,parts:[page.parts[0],rest.parts[0]]};
  delete combined.next;
  return combined;
}

// Only a deliberate disclosure of a large, recorded table needs more
// than one response. Never push those bytes into the conversation.
async function loadSavedTable(page, ref, readResult, signal) {
  if (!Number.isSafeInteger(ref.block) || ref.block < 1 || !Number.isSafeInteger(ref.size) ||
      ref.size < 1 || ref.size > 128 * 1024 || !/^[0-9a-f]{64}$/.test(ref.sha)) throw Error('Неверная ссылка на таблицу.');
  const bytes = new Uint8Array(ref.size);
  for (let offset = 0; offset < bytes.length;) {
    signal.throwIfAborted();
    const part = await readResult({block:ref.block, offset}, signal, false);
    const piece = part?.savedChunk;
    if (part?.state !== 'available' || part.position !== page.position || piece?.offset !== offset ||
        piece.block !== ref.block || piece.size !== ref.size || piece.sha !== ref.sha ||
        typeof piece.payload !== 'string' || piece.payload.length > 49152) throw Error('Части таблицы не совпадают.');
    const text = atob(piece.payload);
    if (text.length !== Math.min(bytes.length-offset, 36*1024)) throw Error('Часть таблицы неполная.');
    for (let i=0;i<text.length;i++) bytes[offset+i]=text.charCodeAt(i);
    offset += text.length;
  }
  if (globalThis.crypto?.subtle) {
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    if ([...digest].map(b=>b.toString(16).padStart(2,'0')).join('') !== ref.sha) throw Error('Таблица изменилась.');
  }
  const v = JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
  if (!['table','sql'].includes(v.kind) || v.key || !Array.isArray(v.data?.rows)) throw Error('Нет строк таблицы.');
  return v;
}

function appendRecordedRead(container, label, readResult, enclosingDetails, {
  sourceItemId, volumeLabel, inline = false, onPageOutput, pageDisclosure = false, renderFallback,
} = {}) {
  const pane = document.createElement('div');
  pane.className = 'recorded-read-result';
  const detail = inline ? undefined : appendDetails(label, undefined, container);
  const input = sourceItemId && document.createElement('div');
  if (input) (detail ?? pane).append(input);
  const disclosure = detail && archiveDisclosure(detail, detail.firstElementChild, label, textFoldLimits.output.height,
    pageDisclosure);
  const volume = volumeLabel && document.createElement('div');
  const volumeFields = pageDisclosure && volume ? document.createElement('div') : pane;
  if (volume) {
    volume.hidden = true;
    volumeFields.append(volume);
  }
  let journalVolume;
  const content = document.createElement('div');
  const readStatus = document.createElement('div');
  readStatus.setAttribute('role', 'status');
  readStatus.hidden = true;
  const navigation = document.createElement('div');
  navigation.className = 'code-mode-actions';
  navigation.hidden = true;
  const pageLabel = document.createElement('span');
  const cursors = [{block:0, offset:0}];
  const omissions = new Set();
  let pageNumber = 0;
  let hasPage = false;
  let failedPage;
  let attempt;
  let sourceLoaded = false;

  const button = (label, selectPage) => {
    const control = document.createElement('button');
    control.type = 'button';
    control.className = 'code-mode-control';
    control.textContent = label;
    control.addEventListener('click', () => void show(selectPage()));
    return control;
  };
  const previous = button('Назад', () => pageNumber - 1);
  const next = button('Дальше', () => pageNumber + 1);
  const retry = button('Повторить чтение', () => failedPage);
  navigation.append(previous, pageLabel, next, retry);
  pane.append(content, readStatus, navigation);
  const volumeDetails = volumeFields !== pane && appendDetails('Дополнительно', volumeFields, pane);
  if (volumeDetails) {
    volumeDetails.className = 'call-detail-group';
    volumeDetails.hidden = true;
  }

  function showReadStatus(message) {
    readStatus.textContent = message;
    readStatus.hidden = !message;
  }

  const stopRead = () => {
    attempt?.abort();
    attempt = undefined;
    disclosure?.stop();
    onPageOutput?.();
  };
  codeModeCellReaders.set(pane, stopRead);
  const clear = () => {
    stopRead();
    disconnectViewOutput(content);
    content.replaceChildren();
    pane.remove();
    showReadStatus('');
    navigation.hidden = true;
    hasPage = false;
    failedPage = undefined;
  };
  async function show(number) {
    const cursor = cursors[number];
    if (!cursor || attempt) return;
    const controller = new AbortController();
    attempt = controller;
    previous.disabled = next.disabled = retry.disabled = true;
    showReadStatus('Читаю результат…');
    if (!pane.isConnected) disclosure?.show(pane);
    try {
      const includeSource = Boolean(sourceItemId) && !sourceLoaded;
      const received = await readResult(cursor, controller.signal, includeSource);
      const page = number===0 && (pageDisclosure || received?.parts?.[0]?.pagePreview)
        ? await joinRecordedPreview(received,readResult,controller.signal) : received;
      if (controller.signal.aborted || !pane.isConnected || (detail && !detail.open)) return;
      if (renderFallback && includeSource && (!page?.recordedSource || page.state !== 'available' || !Array.isArray(page.parts))) {
        throw Error('Полный результат недоступен. Показана сохранённая часть.');
      }
      if (includeSource && page?.recordedSource) {
        appendRecordedSource(input, page.recordedSource, sourceItemId);
        sourceLoaded = true;
      }
      if (page?.state !== 'available' || !Array.isArray(page.parts)) {
        throw Error('Результат отсутствует в журнале.');
      }
      const settled = page.settledJob;
      const following = settled ? undefined : page.next;
      if (following != null && (!Number.isSafeInteger(following.block) ||
          !Number.isSafeInteger(following.offset) || following.offset < 0 || following.block < cursor.block ||
          (following.block === cursor.block && following.offset <= cursor.offset))) {
        throw Error('Неверная граница следующей части.');
      }
      const body = document.createDocumentFragment();
      if (page.archiveUnavailable) omissions.add('Исходный вывод ячейки недоступен.');
      if (page.archiveStatus === 'size_limit') omissions.add('Архив ограничен по размеру.');
      if (page.archiveStatus === 'queue_limit') omissions.add('Часть вывода не вошла в очередь архива.');
      if (page.archiveStatus === 'interrupted') omissions.add('Выполнение прервано. Архив содержит сохранённую часть.');
      const missing = !settled && recordedOmissionNotice(page);
      if (missing) omissions.add(missing);
      if (!settled && page.textOverLimit) omissions.add('Текст превышает записанный лимит передачи модели.');
      if (!settled && omissions.size) {
        const status = document.createElement('div');
        status.setAttribute('role', 'status');
        status.textContent = [...omissions].join(' ');
        body.append(status);
      }
      const presentation = settled?.presentation ?? page.presentation;
      let table = presentation?.savedView;
      let tableIssue = false;
      if (!number && !settled && !page.failed && presentation?.savedViewRef) {
        try { table = await loadSavedTable(page, presentation.savedViewRef, readResult, controller.signal); }
        catch { tableIssue = true; }
        if (controller.signal.aborted || !pane.isConnected || (detail && !detail.open)) return;
      }
      let parts = settled ? [] : page.parts;
      const versionReceipt = inline && sourceLoaded && !following && !number &&
        parts.find(part => isRecordedVersionReceipt(part, page.recordedSource?.revision));
      if (versionReceipt) {
        parts = parts.filter(part => part !== versionReceipt);
        if (!parts.length) parts = [{type:'text', text:''}];
      }
      // An empty RAW text block is a successful zero-byte result. Keep the
      // archived bytes untouched and never obscure adjacent media with a label.
      if (inline && !settled && !following && !number && !presentation?.jobOutput &&
          parts.length && parts.every(p => p.type === 'text' && !p.label && p.text === '')) {
        parts = [{type:'text', text:noOutputLabel({isError:page.failed === true})}];
      }
      const savedPage = parts.find(part => part.type === 'native_page_reference' && part.src);
      const pagePreview = savedPage && parts.find(part => part.type === 'text' && part.pagePreview);
      const extras = (presentation || versionReceipt) && document.createElement('div');
      if (versionReceipt) appendTextDetail('Версия исходника',
        () => outputPanel(versionReceipt.text, 'Версия исходника', 'json', false, 'detail'), extras);
      const metadata = presentation?.jobArchive && {[jobArchiveKey]:presentation.jobArchive};
      let renderedPage;
      if (settled) renderOutput(presentation.jobOutput, {isError:settled.failed, _meta:metadata}, '', body, extras);
      if (renderRecordedRawJob(presentation, parts, page.failed, body, extras)) parts = [];
      for (const part of parts) {
        if (presentation?.jobOutput && part.type === 'text' && !part.label) {
          renderOutput(presentation.jobOutput, {isError:page.failed === true, _meta:metadata}, part.text, body, extras);
        } else if (presentation?.jobOutput && part.type === 'text' && part.label === 'Ссылка на ресурс' &&
            part.text.startsWith('native-job.json\n')) {
          const [name, uri] = part.text.split('\n', 2);
          const receipt = {type:'resource_link', name, uri, mimeType:'application/json'};
          if (isReceipt(receipt)) appendAttachments([receipt], false, undefined, undefined, undefined, body, extras);
          else body.append(archiveText(part.text, part.label));
        } else if (part.type === 'native_page_reference' || part.type === 'native_report_reference') {
          const reference = savedReferencePanel(part, part === savedPage ? pagePreview?.text : undefined,
            pageDisclosure && part === savedPage);
          if (onPageOutput && part === savedPage && reference.querySelector('pre')) renderedPage = part.src;
          body.append(reference);
        } else if (part.type === 'image' || part.type === 'audio') {
          body.append(recordedMedia(part));
        } else if (part.type === 'archive_media') {
          body.append(archivedMediaPanel(part, page.source, readResult));
        } else if (part.type === 'text' && part !== pagePreview) {
          const heading = part.label ?? (page.failed === true ? 'Ошибка' : 'Вывод');
          const figure = archiveText(part.text, heading, undefined, {partial:Boolean(page.next)});
          figure.toggleAttribute('data-failed', page.failed === true ||
            (page.source === 'archive' && part.label === 'Ошибка'));
          body.append(inline ? foldOutput(figure) : figure);
          const link = part.fileUri && imageFileLink(part.fileUri);
          if (link) body.append(link);
        } else if (part.type === 'unavailable') {
          body.append(Object.assign(document.createElement('div'), {textContent:'Блок недоступен в журнале.'}));
        }
      }
      if (!settled && page.failed && !page.parts.some(part => part.type === 'text')) {
        const message = page.parts.length ? 'Вызов завершился с ошибкой.' : 'Вызов завершился с ошибкой без вывода.';
        body.prepend(failedOutputNotice(message));
      }
      const emptyOutput = page.parts.length === 0 && !body.childElementCount && !following && !settled && !page.failed;
      // Reuse the standard table only when a person opens a saved call. The
      // receipt stays available as a single disclosure beneath the table.
      if (!settled && !page.failed && !number && table && typeof nativeLabUI === 'object') {
        const figure = nativeLabUI.render(table);
        const receipt = document.createElement('div');
        receipt.append(body);
        body.append(figure);
        if (receipt.childNodes.length) appendDetails('Вызов и квитанция', receipt, extras);
      }
      if (extras) appendInvocationDetails(presentation ?? {}, body, extras);
      disconnectViewOutput(content);
      content.replaceChildren(body);
      onPageOutput?.(renderedPage);
      if (volume && (number === 0 || settled)) {
        renderRecordedVolume(volume, page.source === 'archive' ? 'Исходный вывод ячейки' : volumeLabel,
          settled ? undefined : page.recordedVolume);
        if (!settled && page.journalVolume) {
          if (!journalVolume) {
            journalVolume = document.createElement('div');
            volume.after(journalVolume);
          }
          renderRecordedVolume(journalVolume, 'Ответ для модели в журнале', page.journalVolume);
        } else if (journalVolume) {
          journalVolume.remove();
          journalVolume = undefined;
        }
        if (volumeDetails) volumeDetails.hidden = volume.hidden && !journalVolume;
      }
      showReadStatus(tableIssue ? 'Не удалось прочитать таблицу целиком. Сохранённый ответ доступен.' : emptyOutput
        ? (presentation?.fileChanges ? 'Файлы изменены. Текстового вывода нет.' : 'Вызов завершён без вывода.')
        : '');
      pageNumber = number;
      if (page.source) cursors[number] = {...cursor, source:page.source};
      cursors.length = number + 1;
      if (following) cursors.push(following);
      hasPage = true;
      failedPage = tableIssue ? number : undefined;
      previous.hidden = number === 0;
      next.hidden = !following;
      retry.hidden = !tableIssue;
      navigation.hidden = previous.hidden && next.hidden && retry.hidden;
      pageLabel.hidden = previous.hidden && next.hidden;
      const last = page.source === 'archive' ? ' · последняя в архиве' : ' · последняя в журнале';
      pageLabel.textContent = 'Часть ' + (number + 1) +
        (!following && number > 0 && !settled ? last : '');
    } catch (error) {
      if (controller.signal.aborted || !pane.isConnected || (detail && !detail.open)) return;
      showReadStatus(error.message);
      failedPage = number;
      if (!hasPage) {
        if (renderFallback && !sourceLoaded && !content.childElementCount) renderFallback(content);
        previous.hidden = next.hidden = pageLabel.hidden = true;
      }
      retry.hidden = navigation.hidden = false;
    } finally {
      if (attempt === controller) {
        attempt = undefined;
        previous.disabled = next.disabled = retry.disabled = false;
      }
    }
  }
  if (inline) {
    container.append(pane);
    void show(0);
    return pane;
  }
  detail.addEventListener('toggle', () => {
    if (detail.isConnected && detail.open && (!enclosingDetails || enclosingDetails.open)) {
      void show(pageNumber);
    } else {
      clear();
      if (input) {
        disconnectViewOutput(input);
        input.replaceChildren();
        sourceLoaded = false;
      }
    }
  });
  return detail;
}

async function readFullNativeSource(itemId, language, signal, initial) {
  const chunks = initial ? [initial.code] : [];
  let invocation = initial?.invocation;
  let offset = initial?.nextOffset ?? 0;
  do {
    const args = {item_id:itemId, native_source:true, ...(invocation !== undefined && {invocation, offset})};
    const meta = await callViewTool('native_code_mode_cell', args,
      'Исходник вызова недоступен.', 'Codex не ответил на запрос исходника.', signal);
    const page = meta?.['native-execution/code-mode-cell'];
    if (typeof page?.source !== 'string' || !Number.isSafeInteger(page.invocation) ||
        (invocation !== undefined && page.invocation !== invocation) ||
        (page.offset !== undefined && (page.source.length === 0 || page.offset !== offset + page.source.length))) {
      throw Error('Codex вернул неполную страницу исходника.');
    }
    chunks.push(page.source);
    invocation = page.invocation;
    offset = page.offset;
  } while (offset !== undefined);
  return initial?.revision ? revisionPanel(chunks.join(''), 'Код', language, initial.revision)
    : archiveText(chunks.join(''), 'Код', language);
}

function appendRecordedSource(panel, recordedSource, itemId) {
  const {code, script, language, nextOffset, command, revision, fileCommand, argumentView} = recordedSource;
  const argsPanel = invocationPanel(argumentView);
  if (argsPanel) panel.append(argsPanel);
  const caption = language === 'text' && fileCommand && !revision?.version
    ? commandCaption({fileCommand,argumentView}, code) : 'Код';
  if (typeof code === 'string') {
    if (nextOffset === undefined) {
      panel.prepend(foldCode(code, caption, language,undefined,false,revision));
      return;
    }
    const preview = sourcePanel(code, caption, language, true);
    const source = foldOutput(preview, undefined, textFoldLimits.code.height);
    offerFullOutput(source, signal => readFullNativeSource(itemId, language, signal, recordedSource));
    panel.prepend(source);
  } else if (revision?.lazy && revision.key) {
    const controller = new AbortController();
    revisionViews.get(panel)?.abort();
    revisionViews.set(panel,controller);
    resolveRevision(revision,controller.signal).then(view=>{
      if (controller.signal.aborted || !panel.isConnected) return;
      panel.prepend(foldCode(view.code,'Код',view.language,undefined,false,view));
    }).catch(()=>{
      if (!controller.signal.aborted && panel.isConnected)
        panel.prepend('Эта версия исходника недоступна. Сохранённый результат показан без изменений.');
    });
  } else if (typeof script === 'string') {
    panel.prepend((command ? codePanel({type:'text',text:command}, 'Код', true,
      {fileCommand, language, script_path:script,argumentView}) : undefined) ??
      outputPanel(script, 'Файл', 'text', false, 'detail'));
  }
}

function appendNativeResult(panel, itemId, startedAt, showSource, readPage, renderFallback) {
  let invocation;
  return appendRecordedRead(panel, showSource ? 'Код и результат' : 'Полный результат', async (cursor, signal, includeSource) => {
    const read = includeSource ? {...cursor, include_source:true} : cursor;
    const location = invocation !== undefined ? {invocation} :
      Number.isSafeInteger(startedAt) && startedAt > 0 ? {started_at:startedAt} : {};
    const page = await readPage({item_id:itemId, native_source:true, read_native_result:read, ...location}, signal);
    const value = page?.result;
    if (value?.state === 'available' && Number.isSafeInteger(value.position)) invocation = value.position;
    return page?.recordedSource ? {...value, recordedSource:page.recordedSource} : value;
  }, undefined, {sourceItemId:showSource ? itemId : undefined, inline:showSource, renderFallback});
}

// Rename an existing tab only. A caption cannot create a group, a cursor or a link.
// The cell has to be complete and every read must have a unique consecutive suffix.
function numberedPageCaption(calls) {
  if (!calls || calls.before != null || calls.journalPending || calls.background || calls.unconfirmed ||
      calls.pendingJobs || !Array.isArray(calls.entries)) return;
  const entries = calls.entries.filter(entry => entry.tool === 'native_js/js_read_report' ||
    entry.tool === 'native_js/exec_output' || entry.operation === 'exec_output');
  if (entries.length < 2) return;
  let base;
  const parts = new Set();
  for (const entry of entries) {
    if (entry.status !== 'completed' || !entry.pageExcerpt?.range) return;
    const match = /^(.+?) · часть ([1-9]\d*)$/iu.exec(entry.title);
    if (!match || (base !== undefined && base !== match[1])) return;
    base = match[1];
    const number = Number(match[2]);
    if (number > entries.length || parts.has(number)) return;
    parts.add(number);
  }
  const count = parts.size;
  const word = count % 100 >= 11 && count % 100 <= 14 ? 'частей' :
    count % 10 === 1 ? 'часть' : count % 10 >= 2 && count % 10 <= 4 ? 'части' : 'частей';
  return base + ' · ' + count + ' ' + word;
}

function appendCodeModeCell(itemId, container, readPage = readViewCell, startedAt, inline = false, pagesOnly = false,
  activePage) {
  if (typeof itemId !== 'string' || !/^[a-z\d_-]{1,128}$/iu.test(itemId)) return;

  const body = document.createElement('div');
  body.className = 'code-mode-cell';
  const code = document.createElement('div');
  const archives = document.createElement('div');
  const outcome = document.createElement('div');
  outcome.className = 'code-mode-outcome';
  outcome.hidden = true;
  const list = document.createElement('ul');
  list.hidden = true;
  const visibleCopies = new Set();
  const recordedItems = new Map();
  const pagedItems = new Set();
  const starts = new WeakMap();
  const positions = new WeakMap();
  const status = document.createElement('div');
  status.setAttribute('role', 'status');
  status.hidden = true;
  const actions = document.createElement('div');
  actions.className = 'code-mode-actions';

  let cell, sourceOffset, callsBefore, firstCallsBefore, overlap, details, activeRead, outputPosition;
  let source = '', loaded = false;
  let closedSourceExpanded;
  let awaitingOutcome = true, refreshRequested = false;
  let journalPending = false, watchJobs = false, journalAttempts = 0, journalTimer, lastCalls, lastArchives;
  let retryJournalRead, journalReadFailures = 0;
  const button = (label, click) => {
    const control = document.createElement('button');
    control.type = 'button';
    control.className = 'code-mode-control';
    control.textContent = label;
    control.hidden = true;
    control.addEventListener('click', click);
    return control;
  };
  const moreCode = button('Дальше по коду', () => load({offset:sourceOffset}));
  const moreCalls = button('Более ранние вызовы', () => load({before:callsBefore}));
  const refresh = button('Обновить вызовы', () => {
    journalAttempts = 0;
    journalReadFailures = 0;
    void load();
  });
  refresh.textContent = '↻';
  refresh.classList.add('code-mode-refresh');
  refresh.title = 'Обновить вызовы';
  refresh.setAttribute('aria-label', refresh.title);
  actions.append(moreCode, moreCalls, refresh);
  body.append(code, archives, list, outcome, status, actions);

  function showCopy(owner, visible) {
    if (visible) visibleCopies.add(owner);
    else visibleCopies.delete(owner);
    activePage.element.hidden = visibleCopies.size > 0;
  }

  const statuses = {completed:'выполнен', failed:'ошибка', declined:'отклонён',
    interrupted:'прерван', inProgress:'выполняется', unknown:'статус неизвестен'};
  const jobs = {running:'задача передана в фон', stopping:'запрошена остановка', completed:'задача завершена',
    failed:'ошибка задачи', error:'ошибка задачи', cancelled:'задача отменена',
    timeout:'таймаут задачи', no_matches:'совпадений нет', unknown:'итог задачи неизвестен'};
  const jobRelations = {wait:'ожидание запуска', waitRetry:'повтор ожидания',
    read:'вывод запуска', readAfterWait:'вывод после ожидания'};

  function showStatus(text) {
    status.textContent = text;
    status.hidden = !text;
  }

  function interval(start, end) {
    const signed = ms => ms < 0 ? String(ms) : '+' + ms;
    return signed(start) + '…' + signed(end) + ' мс';
  }

  function showArchives(records) {
    const signature = JSON.stringify(records);
    if (signature === lastArchives) return;
    lastArchives = signature;
    disconnectViewOutput(archives);
    archives.replaceChildren();
    for (const archive of records) {
      if (!Array.isArray(archive.positions) || archive.positions.length === 0 ||
          archive.positions.some(position => !Number.isSafeInteger(position) || position <= cell)) continue;
      const receipt = {bytes:archive.total, sha256:archive.sha256};
      const caption = 'Полный вывод из истории' + (records.length > 1 ? ' · ' + archive.number : '');
      archivePanel(receipt, undefined, {container:archives, caption,
        onOutputVisibility:activePage && (visible => {
          showCopy(archive, visible && activePage.matches(receipt));
        }),
        readSaved:async signal => {
        let index = 0;
        const {output} = await readArchiveBytes({}, receipt, signal, async (_args, offset) => {
          const position = archive.positions[index];
          if (position === undefined) throw Error('В журнале осталась только часть вывода.');
          const page = await readPage({item_id:itemId, cell, read_result:{position, block:0, offset:0}}, signal);
          const result = page?.result;
          if (page?.cell !== cell || result?.state !== 'available' || result.position !== position) {
            throw Error('Не удалось открыть эту страницу из истории.');
          }
          const saved = decodeSavedPage(result.parts?.find(part => part.type === 'native_page_reference'));
          if (saved.format !== 'native-result-json-v1' || saved.block !== 0 || saved.blocks !== 1 ||
              saved.offset !== offset) throw Error('Получена неверная страница из истории.');
          index++;
          return saved;
        });
        return {text:decoder.decode(output)};
      }});
    }
  }

  function showOutcome(position) {
    if (position === outputPosition) return;
    disconnectViewOutput(outcome);
    outcome.replaceChildren();
    outputPosition = Number.isSafeInteger(position) && position > cell ? position : undefined;
    outcome.hidden = outputPosition === undefined;
    if (outcome.hidden) return;
    let failed = false;
    appendRecordedRead(outcome, 'Результат ячейки', async (cursor, signal) => {
      const page = await readPage({item_id:itemId, cell, cell_output:{position, ...cursor}}, signal);
      const result = page?.result;
      if (page?.cell !== cell || result?.position !== position || result.state !== 'available' ||
          !Array.isArray(result.parts)) throw Error('Не удалось открыть результат этой ячейки.');
      if (result.execution) {
        failed = result.execution.state === 'failed' || result.execution.state === 'terminated';
      }
      const header = result.executionHeader === true;
      return {...result, failed, parts:header ? result.parts.slice(1) : result.parts};
    }, details, {volumeLabel:'Вывод ячейки в журнале'});
  }

  function showCalls(calls, followingPage) {
    if (!followingPage) {
      if (Array.isArray(calls.archives)) showArchives(calls.archives);
      if (!pagesOnly) showOutcome(calls.resultPosition);
      overlap = Number.isSafeInteger(calls.overlapStartMs) && calls.overlapMs > 0
        ? {start:calls.overlapStartMs, end:calls.overlapStartMs + calls.overlapMs} : undefined;
    }
    const entries = pagesOnly ? calls.entries.filter(entry =>
      entry.tool === 'native_js/js_read_report' || entry.tool === 'native_js/exec_output' ||
      entry.operation === 'exec_output') : calls.entries;
    const items = new Set(entries.map(entry => {
      const position = entry.invocation;
      const hasRead = Number.isSafeInteger(position);
      const item = (hasRead && recordedItems.get(position)) || document.createElement('li');
      if (hasRead) positions.set(item, position);
      const tool = document.createElement('code');
      tool.textContent = entry.operation ? entry.tool + ' · ' + entry.operation : entry.tool;
      const state = jobs[entry.jobState] ?? statuses[entry.status] ?? statuses.unknown;
      const callTime = Number.isSafeInteger(entry.durationMs) ? ' · ' +
        (entry.jobState ? 'ответ за ' : '') + entry.durationMs + ' мс' : '';
      const jobTime = Number.isSafeInteger(entry.jobElapsedMs) ? ' · задача ' + entry.jobElapsedMs + ' мс' : '';
      const exitCode = Number.isSafeInteger(entry.exit) ? ' · код ' + entry.exit : '';
      if (entry.title && !hasRead) item.append(entry.title + ' · ');
      const trace = document.createDocumentFragment();
      const failed = (entry.outcome ?? entry.status) === 'failed';
      const range = entry.pageExcerpt?.range ?? (Number.isSafeInteger(entry.pageOffset)
        ? 'с позиции ' + entry.pageOffset : undefined);
      item.toggleAttribute('data-failed', failed && !hasRead);
      trace.append(tool, ' · ' + state + jobTime + callTime);
      if (range) trace.append(' · ' + range);
      if (exitCode) trace.append(exitCode);
      const relation = Object.hasOwn(jobRelations, entry.jobRelation) ? ' · ' + jobRelations[entry.jobRelation] : '';
      if (relation && !pagesOnly) trace.append(relation);
      const start = entry.startedAfterMs;
      if (Number.isSafeInteger(start)) starts.set(item, start);
      else starts.delete(item);
      let parallel = false;
      if (Number.isSafeInteger(start) && Number.isSafeInteger(entry.durationMs)) {
        const end = start + entry.durationMs;
        trace.append(' · ' + interval(start, end));
        if (overlap && start <= overlap.start && end >= overlap.end) {
          parallel = true;
          const marker = document.createElement('strong');
          marker.textContent = ' · параллельно';
          trace.append(marker);
        }
      }
      if (hasRead) {
        let disclosure = item.firstElementChild;
        if (!disclosure) {
          disclosure = appendRecordedRead(item, entry.title ?? entry.tool, async (cursor, signal) => {
            const page = await readPage({item_id:itemId, cell, read_result:{position, ...cursor}}, signal);
            if (page?.cell !== cell || (page.result?.state === 'available' && page.result.position !== position)) {
              throw Error('Получен результат другого вызова.');
            }
            return page.result;
          }, details, {volumeLabel:'Ответ MCP в журнале', pageDisclosure:pagesOnly,
            onPageOutput:activePage?.uri ? uri => showCopy(item, uri === activePage.uri) : undefined});
          recordedItems.set(position, item);
        }
        const summary = disclosure.firstElementChild;
        const wait = entry.jobRelation === 'wait' || entry.jobRelation === 'waitRetry' ||
          entry.tool === 'native_js/exec_wait' || entry.operation === 'exec_wait';
        const ready = wait && entry.alreadySettled && entry.jobState === 'completed' && !failed;
        const action = ready ? 'получен готовый результат' : state;
        // The lifetime of a job is not the time spent waiting for its reply.
        // Retain both measurements in the tooltip.
        const elapsed = wait ? callTime : jobTime && entry.jobState === 'completed'
          ? ' за ' + entry.jobElapsedMs + ' мс' : jobTime || callTime;
        const described=entry.title ?? entry.tool;
        const repeatedStatus=described.toLocaleLowerCase('ru').replace(/[.!]$/u,'')===action.toLocaleLowerCase('ru');
        const caption = described + (repeatedStatus ? '' : ' · '+action) + elapsed + exitCode +
          (range ? ' · ' + range : '') + (pagesOnly ? '' :
            (ready || wait && /^дожд/iu.test(described) ? '' : relation) + (parallel ? ' · параллельно' : ''));
        let excerpt = summary.querySelector('.recorded-page-excerpt');
        if (summary.firstChild.data !== caption) summary.firstChild.data = caption;
        const preview = !activePage && entry.pageExcerpt?.excerpt;
        if (preview && !excerpt) {
          excerpt = document.createElement('span');
          excerpt.className = 'recorded-page-excerpt';
          summary.append(excerpt);
        }
        if (preview) {
          if (excerpt.textContent !== preview) excerpt.textContent = preview;
        } else excerpt?.remove();
        summary.title = trace.textContent;
        summary.toggleAttribute('data-failed', failed);
      } else item.append(trace);
      return item;
    }));
    if (followingPage) {
      for (const item of items) pagedItems.add(item);
      callsBefore = calls.before;
    } else {
      if (firstCallsBefore !== calls.before) {
        firstCallsBefore = callsBefore = calls.before;
        pagedItems.clear();
      }
      for (const item of pagedItems) items.add(item);
      // Keep any expanded result even if new calls pushed it off the latest page.
      for (const [position, item] of recordedItems) {
        if (items.has(item)) continue;
        if (item.firstElementChild.open) items.add(item);
        else recordedItems.delete(position);
      }
      for (const item of [...list.children]) {
        if (items.has(item)) continue;
        disconnectViewOutput(item);
        item.remove();
      }
    }
    // The journal is scanned backwards. Order the visible calls by dispatch
    // time across pages, without replacing expanded results or their readers.
    const ordered = followingPage ? [...new Set([...list.children, ...items])] : [...items];
    if (pagesOnly && ordered.every(item => positions.has(item))) {
      ordered.sort((a, b) => positions.get(a) - positions.get(b));
    } else if (ordered.every(item => starts.has(item))) {
      ordered.sort((a, b) => starts.get(a) - starts.get(b) ||
        (positions.has(a) && positions.has(b) ? positions.get(a) - positions.get(b) : 0));
    }
    let next = null;
    for (const item of ordered.reverse()) {
      if (item.parentElement !== list || item.nextElementSibling !== next) list.insertBefore(item, next);
      next = item;
    }
    list.hidden = list.children.length === 0;
    if(!pagesOnly&&typeof nativeLabUI==='object')nativeLabUI.attachChart(list,entries,followingPage);
    moreCalls.hidden = callsBefore === undefined;
    if (followingPage) return;
    awaitingOutcome = calls.pendingJobs > 0 || calls.state !== 'unlinked' && !calls.turnEnd &&
      (calls.state !== 'available' || calls.background || calls.unconfirmed ||
        calls.entries.some(entry => entry.status === 'inProgress'));
    refresh.hidden = !awaitingOutcome;
    const messages = [];
    if (calls.turnEnd === 'aborted') messages.push('Ход прерван. Результат ячейки не записан.');
    else if (calls.turnEnd === 'completed') messages.push('Ход завершён. Результат ячейки не записан.');
    else if (calls.state === 'missing') messages.push('Итога ячейки пока нет в журнале.');
    else if (calls.state === 'unlinked') messages.push('Codex не сохранил связь ячейки с ходом.');
    else if (calls.unconfirmed) messages.push('Итог выполнения ячейки неизвестен.');
    else if (calls.background) messages.push('Ячейка ушла в фон.');
    else if (!list.children.length) messages.push(pagesOnly ? 'Чтения пока не найдены в журнале ячейки.' : 'Подтверждённых дочерних вызовов нет.');
    if (!pagesOnly && calls.serviceReadLimit) {
      messages.push('Сводка охватывает часть цепочек страниц. Ответы доступны в списке вызовов.');
    }
    if (!pagesOnly && calls.outputTokensBeforeTruncation !== undefined) {
      messages.push('До ограничения ответа для модели было около ' +
        calls.outputTokensBeforeTruncation.toLocaleString('ru-RU') + ' токенов сохранённого текста.');
    }
    if (!pagesOnly && calls.recordedSessionOutputLoss) {
      const {textBytes, textItems, images, audio} = calls.recordedSessionOutputLoss;
      const omitted = [];
      if (textBytes) omitted.push(textBytes.toLocaleString('ru-RU') + ' Б текста');
      if (textItems) omitted.push('текстовые блоки ' + textItems);
      if (images) omitted.push('изображения ' + images);
      if (audio) omitted.push('аудио ' + audio);
      if (omitted.length) messages.push('Потери при сборке ячейки · ' + omitted.join(' · ') + '.');
    }
    if (!pagesOnly && calls.overlapMs > 0) {
      const multipleWindows = calls.overlapWindows > 1;
      if (multipleWindows) messages.push('Интервалы перекрытия: ' + calls.overlapWindows + ' · всего ' + calls.overlapTotalMs + ' мс.');
      else if (calls.overlapTotalMs > calls.overlapMs) messages.push('Перекрытие · всего ' + calls.overlapTotalMs + ' мс.');
      const when = overlap ? ' (' + interval(overlap.start, overlap.end) + ')' : '';
      const label = calls.overlapTotalMs > calls.overlapMs ? 'Пик · одновременно ' : 'Одновременно ';
      messages.push('Вызовы MCP · ' + label + (calls.overlapCount ?? 2) + ' · ' + calls.overlapMs + ' мс' + when + '.');
    } else if (!pagesOnly && calls.serial && !awaitingOutcome) {
      messages.push('Вызовы MCP шли последовательно.');
    }
    if (!pagesOnly) {
      for (const run of calls.backgroundOverlap ?? []) {
        const label = run.kind === 'mixed' ? 'Процессы и языковые сеансы' :
          run.kind === 'session' ? 'Языковые сеансы после отправки кода' : 'Процессы запуска в sandbox';
        const names = run.calls.map(call => call.title ?? call.tool);
        if (run.count > names.length) names.push('ещё ' + (run.count - names.length));
        messages.push(label + ' · одновременно ' + run.count + ' · ' + run.ms + ' мс · ' + names.join(' / ') + '.');
      }
    }
    if (!pagesOnly && items.size && calls.entries.some(entry => Number.isSafeInteger(entry.startedAfterMs))) {
      messages.push('Интервалы отсчитаны от запуска ячейки.');
    }
    showStatus(messages.join(' '));
  }

  function finishRead(controller) {
    if (activeRead !== controller) return;
    activeRead = undefined;
    for (const control of actions.children) control.disabled = false;
  }

  function stopRead() {
    clearTimeout(journalTimer);
    journalTimer = undefined;
    const controller = activeRead;
    if (!controller) return;
    controller.abort();
    finishRead(controller);
  }
  codeModeCellReaders.set(body, stopRead);

  function canRefresh() {
    return awaitingOutcome && !activeRead && body.isConnected && (!details || details.open);
  }

  function refreshIfReady() {
    if (!canRefresh()) return;
    if (refreshRequested) {
      void load(journalPending || watchJobs ? {wait_for_result:true} : {});
      return;
    }
    if (journalTimer !== undefined) return;
    const retryJournal = journalPending && journalAttempts < journalRetryDelays.length;
    if (!retryJournalRead && !retryJournal && !watchJobs) return;
    const delay = retryJournalRead ? journalRetryDelays[journalReadFailures]
      : retryJournal ? journalRetryDelays[journalAttempts] : 450;
    journalTimer = setTimeout(() => {
      journalTimer = undefined;
      if (!canRefresh()) return;
      if (retryJournalRead) {
        journalReadFailures++;
        void load(retryJournalRead);
        return;
      }
      if (retryJournal) journalAttempts++;
      void load({wait_for_result:true});
    }, delay);
  }

  async function load(args = {}) {
    if (activeRead) return;
    clearTimeout(journalTimer);
    journalTimer = undefined;
    const readingCurrentCalls = args.before === undefined && args.offset === undefined;
    if (readingCurrentCalls) {
      refreshRequested = false;
      retryJournalRead = undefined;
    }
    const controller = new AbortController();
    activeRead = controller;
    for (const control of actions.children) control.disabled = true;
    if (!loaded) showStatus('Открываю ячейку…');
    try {
      const position = cell !== undefined ? {cell}
        : Number.isSafeInteger(startedAt) && startedAt >= 0 ? {started_at:startedAt} : {};
      const page = await readPage({item_id:itemId, ...position, ...args,
        ...(pagesOnly && args.before === undefined && {saved_archives:true})}, controller.signal);
      if (controller.signal.aborted || !body.isConnected || (details && !details.open)) return;
      if (!Number.isSafeInteger(page?.cell) || (cell !== undefined && cell !== page.cell)) {
        throw Error('Не удалось прочитать ячейку из истории.');
      }
      cell = page.cell;
      if (!pagesOnly && typeof page.source === 'string' && (!loaded || args.offset !== undefined)) {
        source += page.source;
        foldCode(source, 'Код ячейки', 'javascript', code);
        sourceOffset = page.offset;
        moreCode.hidden = sourceOffset === undefined;
        if (!loaded && page.sessionContext?.thread) {
          const {role, thread, parent, session, cwd} = page.sessionContext;
          const label = role === 'subagent' ? 'Субагент' : role === 'primary' ? 'Основной чат' : 'Чат';
          const value = document.createElement('div');
          value.textContent = [label + ' · ' + thread, parent && 'Родитель · ' + parent,
            session && 'Сеанс Codex · ' + session, cwd && 'Папка чата · ' + cwd].filter(Boolean).join('\n');
          const context = appendDetails('Сеанс Codex', value, body);
          context.className = 'session-context';
          code.after(context);
        }
      }
      if (page.calls) {
        if (args.before !== undefined) showCalls(page.calls, true);
        else {
          journalPending = page.calls.journalPending === true;
          watchJobs = page.calls.watchJobs === true;
          const signature = JSON.stringify(page.calls);
          if (signature !== lastCalls) {
            showCalls(page.calls, false);
            lastCalls = signature;
          }
        }
      }
      loaded = true;
      if (readingCurrentCalls) journalReadFailures = 0;
    } catch (error) {
      if (controller.signal.aborted || !body.isConnected || (details && !details.open)) return;
      if (readingCurrentCalls) {
        if (awaitingOutcome && error?.cause?.retryable === true && journalReadFailures < journalRetryDelays.length) {
          retryJournalRead = args;
          return;
        }
        journalPending = false;
        watchJobs = false;
        lastCalls = undefined;
      }
      showStatus(error.message);
      refresh.hidden = false;
    } finally {
      finishRead(controller);
      if (!controller.signal.aborted) refreshIfReady();
    }
  }

  body.addEventListener('toggle', refreshIfReady, true);
  function registerRefresh(view) {
    codeModeCellRefreshers.set(view, () => {
      journalAttempts = 0;
      refreshRequested = true;
      refreshIfReady();
    });
    return view;
  }
  if (inline) {
    container.append(body);
    void load();
    return registerRefresh(body);
  }
  details = appendDetails(pagesOnly ? 'Вызовы чтения' : 'Ячейка Code Mode', body, container);
  details.addEventListener('toggle', () => {
    if (details.open) {
      journalReadFailures = 0;
      if (closedSourceExpanded !== undefined) {
        foldCode(source, 'Код ячейки', 'javascript', code, closedSourceExpanded);
        closedSourceExpanded = undefined;
      }
      if (!loaded) void load();
      else if (awaitingOutcome) {
        journalAttempts = 0;
        refreshRequested = true;
        refreshIfReady();
      }
      return;
    }
    stopRead();
    const sourceToggle = code.querySelector('.output-disclosure');
    if (sourceToggle) {
      closedSourceExpanded = sourceToggle.getAttribute('aria-expanded') === 'true';
      disconnectViewOutput(code);
      code.replaceChildren();
    }
    for (const disclosure of body.querySelectorAll('li > details[open], .archive-read[open], .code-mode-outcome > details[open]')) {
      disclosure.open = false;
    }
  });
  return registerRefresh(details);
}

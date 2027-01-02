const archiveKey = 'native-execution/archive';
const archivePageKey = 'native-execution/archive-page';
const jobArchiveKey = 'native-execution/job-archive';
const archiveMaxBytes = 64 * 1024 * 1024;
const archiveReadConcurrency = 3;
const maxJobArchiveRange = 512 * 1024;
const archiveTextPage = 24 * 1024;
// The full archive is loaded on demand and rendered a page at a time.
const archiveFormatLimit = 2 * 1024 * 1024;
const archiveXmlLayoutLimit = 2 * archiveFormatLimit;
const archiveReaders = new WeakMap();
const archiveTextReaders = new WeakMap();
const archiveTextViews = new WeakMap();
const recordedMediaViews = new WeakMap();
const archiveMediaPreviews = new WeakMap();
const archiveImageLoaders = new WeakMap();
const archiveExpiredMessage = 'Срок хранения полного вывода истёк.';
let viewRequestId = 0;

async function callViewTool(name, args, unavailable, timeoutMessage, signal, timeoutMs = 20000) {
  if (!measureVisibleOutput) await waitForOutputVisibility(signal);
  try {
    return await new Promise((resolve, reject) => {
      signal?.throwIfAborted();
      const id = 'native-view-' + ++viewRequestId;
      const finish = (callback, value) => {
        clearTimeout(timer);
        window.removeEventListener('message', receive);
        signal?.removeEventListener('abort', abort);
        callback(value);
      };
      const abort = () => finish(reject, signal.reason);
      const receive = ({source, data}) => {
        if (source !== host || data?.jsonrpc !== '2.0' || data.id !== id) return;
        const result = data.result;
        if (data.error || result?.isError) {
          const code = data.error?.code;
          const retryable = code === -32603 || (code >= -32099 && code <= -32000);
          finish(reject, Error(result?.content?.[0]?.text ?? unavailable, {cause:{retryable,code}}));
          return;
        }
        finish(resolve, result?._meta);
      };
      const timer = setTimeout(() => finish(reject, Error(timeoutMessage, {cause:{retryable:true}})), timeoutMs);
      window.addEventListener('message', receive);
      signal?.addEventListener('abort', abort, {once:true});
      send({method:'tools/call',id,params:{name,arguments:args}});
    });
  } finally {
    // Hold a received page until the view is visible, without repeating the request.
    if (!measureVisibleOutput && !signal?.aborted) await waitForOutputVisibility(signal);
  }
}

function decodeSavedPage(block) {
  const prefix = 'data:application/json;base64,';
  if (!block?.src?.startsWith(prefix)) throw Error('В журнале нет целой страницы вывода.');
  return JSON.parse(decoder.decode(base64Bytes(block.src.slice(prefix.length))));
}

function savedStreamValue(page) {
  const value = streamValue(page);
  if (value?.language !== 'base64' || page.utf8 ||
      !Number.isSafeInteger(page.offset) || page.offset < 0) return value;
  // Older receipts have only the exact bytes. Decode the complete characters within the page.
  try {
    const bytes = base64Bytes(page.base64);
    let start = 0;
    if (page.offset > 0) while (start < 3 && (bytes[start] & 0xc0) === 0x80) start++;
    const text = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true})
      .decode(bytes.subarray(start), {stream:Number.isSafeInteger(page.next_offset)});
    if (text && !text.includes('\0')) return {text, incompleteBoundary:true};
  } catch { /* Invalid UTF-8 inside the page. */ }
  return value;
}

function savedPageText(text, label, language, insideDisclosure = false) {
  const {chars, height} = textFoldLimits.output;
  if (text.length <= chars) {
    return insideDisclosure ? archiveText(text, label, language) : outputPanel(text, label, language);
  }
  const prefix = textPrefix(text, chars);
  const preview = layoutOutput(prefix, language, {partial:true, limit:chars});
  const panel = literalPanel(preview.text, label, preview.language, 0, preview.jsonRanges, preview.ansiRuns);
  const fold = foldOutput(panel, undefined, height);
  offerFullOutput(fold, () => archiveText(text, label, language));
  return fold;
}

function savedReferencePanel(block, preview, insideDisclosure = false) {
  const notice = message => Object.assign(document.createElement('div'), {textContent:message});
  if (block.incomplete) {
    return notice('Полная страница не сохранилась в истории. Исходный вывод можно открыть в карточке запуска, пока доступен архив.');
  }
  if (block.type === 'native_report_reference') {
    try {
      const text = decoder.decode(base64Bytes(block.src.slice(block.src.indexOf(',') + 1)));
      return savedPageText(text, 'Данные', 'json');
    } catch {
      // Preserve the recorded address if the saved bytes cannot be decoded.
    }
  }
  if (block.type === 'native_page_reference') {
    try {
      const page = decodeSavedPage(block);
      if (page.format === 'native-result-json-v1' && typeof page.text === 'string') {
        // A byte range of the MCP envelope can start inside a JSON escape.
        // Only the separately recorded excerpt contains decoded program output.
        const panel = document.createElement('div');
        const separator = preview?.indexOf('\n\n') ?? -1;
        if (separator >= 0) panel.append(savedPageText(preview.slice(separator + 2), 'Превью вывода'));
        archiveTextDetail('Фрагмент исходного ответа MCP',
          () => archiveText(page.text, 'JSON архива', 'text'), panel);
        return panel;
      }
      if (typeof page.text === 'string') return savedPageText(page.text, 'Исходный вывод', undefined, insideDisclosure);
      if (typeof page.base64 === 'string') {
        const value = savedStreamValue(page);
        if (value.language === 'base64') return savedPageText(page.base64, 'Двоичный вывод · Base64', 'text');
        const text = savedPageText(value.text, 'Исходный вывод', undefined, insideDisclosure);
        if (!value.incompleteBoundary) return text;
        const panel = document.createElement('div');
        panel.append(text, notice('Часть символа на границе сохранена в исходных байтах.'));
        archiveTextDetail('Байты страницы · Base64', () => archiveText(page.base64, 'Base64', 'text'), panel);
        return panel;
      }
    } catch { /* The saved page is incomplete or unreadable. */ }
    return notice('В истории нет читаемой копии этой страницы.');
  }
  return literalPanel(block.src, 'Ссылка на данные', 'text');
}

// Reserve the intrinsic image box before assigning src. The browser may
// decode a data URI several frames after reporting the initial body height.
// Read a bounded header only. Unknown formats still use the browser decoder.
function thumbnailDimensions(src) {
  if (typeof src !== 'string') return;
  const head = /^data:image\/(png|gif|webp);base64,([A-Za-z0-9+/]{16,44})/.exec(src.slice(0, 72));
  if (!head) return;
  try {
    const bytes = base64Bytes(head[2].slice(0, head[2].length & ~3));
    const data = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const tag = offset => data.getUint32(offset);
    let w, h;
    if (head[1] === 'png' && tag(0) === 0x89504e47 && tag(4) === 0x0d0a1a0a &&
        tag(8) === 13 && tag(12) === 0x49484452) {
      w = tag(16); h = tag(20);
    } else if (head[1] === 'gif' && tag(0) === 0x47494638 && [0x3761,0x3961].includes(data.getUint16(4))) {
      w = data.getUint16(6, true); h = data.getUint16(8, true);
    } else if (head[1] === 'webp' && tag(0) === 0x52494646 && tag(8) === 0x57454250) {
      if (tag(12) === 0x56503858 && !(bytes[20] & 8)) {
        w = (data.getUint32(24, true) & 0xffffff) + 1;
        h = (data.getUint32(26, true) >>> 8) + 1;
      } else if (tag(12) === 0x5650384c && bytes[20] === 0x2f) {
        const bits = data.getUint32(21, true);
        w = (bits & 0x3fff) + 1; h = ((bits >>> 14) & 0x3fff) + 1;
      } else if (tag(12) === 0x56503820 && bytes[23] === 0x9d && data.getUint16(24) === 0x012a) {
        w = data.getUint16(26, true) & 0x3fff; h = data.getUint16(28, true) & 0x3fff;
      }
    }
    if (w && h && w <= 65535 && h <= 65535) return [w, h];
  } catch { /* An incomplete header cannot determine layout. */ }
}

function recordedMedia(block, visible = true) {
  const isAudio = block.type === 'audio';
  const panel = isAudio ? document.createElement('audio')
    : imagePreview('Изображение из результата', block.fileUri);
  const element = isAudio ? panel : panel.querySelector('img');
  if (isAudio) {
    element.controls = true;
    element.preload = 'none';
    element.style.maxWidth = '100%';
    element.setAttribute('aria-label', 'Аудио из результата');
  } else {
    const dimensions = thumbnailDimensions(block.src);
    if (dimensions) {
      [element.width, element.height] = dimensions;
      element.style.height = 'auto';
    }
    if (!visible) element.loading = 'lazy';
  }
  const media = {
    src:block.src,
    detach() {
      if (!element.hasAttribute('src')) return;
      if (isAudio) element.pause();
      element.removeAttribute('src');
      if (isAudio) element.load();
    },
    restore() {
      if (!element.hasAttribute('src')) element.src = block.src;
    },
  };
  if (visible) media.restore();
  recordedMediaViews.set(panel, media);
  return panel;
}

function mediaSource(block) {
  if (embeddedImage(block)) {
    const {mimeType, blob} = block.resource;
    return imageData.test(blob) ? 'data:' + mimeType + ';base64,' + blob : undefined;
  }
  const mime = block.type === 'image' ? imageMime : block.type === 'audio' ? audioMime : undefined;
  if (!mime?.test(block.mimeType) || typeof block.data !== 'string' || !imageData.test(block.data)) return;
  return 'data:' + block.mimeType + ';base64,' + block.data;
}

function presentImageGroup(thumbnail) {
  const thumbnails = [...(thumbnail.parentElement?.children ?? [])]
    .filter(element => element.matches('.image-preview') && recordedMediaViews.has(element));
  if (thumbnails.length < 2) return false;
  let index = thumbnails.indexOf(thumbnail);
  if (index < 0) return false;
  const dialog = document.createElement('dialog');
  dialog.className = 'image-group-dialog';
  dialog.setAttribute('aria-label', 'Изображения из результата');
  const image = document.createElement('img');
  const count = document.createElement('span');
  count.setAttribute('aria-live', 'polite');
  const controls = document.createElement('div');
  controls.className = 'image-group-controls';

  function button(label, character, activate) {
    const control = document.createElement('button');
    control.type = 'button';
    control.setAttribute('aria-label', label);
    control.title = label;
    control.textContent = character;
    control.addEventListener('click', activate);
    return control;
  }
  function show() {
    image.src = recordedMediaViews.get(thumbnails[index]).src;
    image.alt = thumbnails[index].querySelector('img')?.alt ?? '';
    count.textContent = (index + 1) + ' / ' + thumbnails.length;
    previous.disabled = index === 0;
    next.disabled = index === thumbnails.length - 1;
  }
  function move(step) {
    const target = index + step;
    if (target < 0 || target >= thumbnails.length) return;
    index = target;
    show();
  }
  const previous = button('Предыдущее изображение', '‹', () => move(-1));
  const next = button('Следующее изображение', '›', () => move(1));
  const close = button('Закрыть просмотр', '×', () => dialog.close());
  controls.append(previous, count, next, close);
  dialog.append(image, controls);
  dialog.addEventListener('keydown', event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    move(event.key === 'ArrowLeft' ? -1 : 1);
  });
  dialog.addEventListener('close', () => {
    image.removeAttribute('src');
    dialog.remove();
    if (thumbnail.isConnected && !document.hidden && document.hasFocus()) thumbnail.focus({preventScroll:true});
  }, {once:true});
  thumbnail.parentElement.append(dialog);
  show();
  dialog.showModal();
  return true;
}


function openImageFile(button, path, failed) {
  if (!path || !hostOpensFiles) return false;
  if (button.disabled) return true;
  const id = 'native-open-image-' + ++viewRequestId;
  button.disabled = true;
  const finish = error => {
    clearTimeout(timer);
    window.removeEventListener('message', receive);
    button.disabled = false;
    if (error && button.isConnected) failed(error);
  };
  const receive = ({source, data}) => {
    if (source !== host || data?.jsonrpc !== '2.0' || data.id !== id) return;
    finish(data.error || !('result' in data) ? ' Не удалось открыть файл в Codex.' : '');
  };
  const timer = setTimeout(() => finish(' Codex не подтвердил открытие файла.'), 5000);
  window.addEventListener('message', receive);
  send({id, method:'openai/files/open', params:{path}});
  return true;
}

function imageFileLink(uri, label, description) {
  const path = localImagePath(uri);
  if (!path) return;
  const row = document.createElement('div');
  const name = document.createElement('span');
  name.className = 'image-file-fallback';
  name.textContent = path;
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'image-file-action';
  button.textContent = label || path.split('\\').at(-1);
  button.setAttribute('aria-label','Открыть в Codex · ' + button.textContent);
  button.title = description ? description + '\n' + path : path;
  const status = document.createElement('span');
  status.setAttribute('role','status');
  row.append(name, button, status);
  button.addEventListener('click', () => {
    status.textContent = '';
    openImageFile(button, path, error => { status.textContent = error; });
  });
  return row;
}

function disconnectRecordedMedia(container) {
  for (const dialog of container.querySelectorAll('.image-group-dialog[open]')) dialog.close();
  for (const panel of container.querySelectorAll('.image-preview, audio')) {
    recordedMediaViews.get(panel)?.detach();
  }
}

async function archivePage(args, offset, signal) {
  const meta = await callViewTool('native_view_archive', {...args,offset},
    'Codex не открыл архив.', 'Codex не ответил на запрос архива.', signal);
  return meta?.[archivePageKey];
}

async function readArchiveBytes(args, receipt, signal, fetchPage = archivePage) {
  signal.throwIfAborted();
  const {bytes,sha256} = receipt;
  if (!Number.isSafeInteger(bytes) || bytes <= 0 || bytes > archiveMaxBytes || !/^[a-f0-9]{64}$/.test(sha256)) {
    throw Error('Неверные сведения об архиве.');
  }
  const encoder = new TextEncoder();
  const read = async (offset, readSignal = signal) => {
    let page;
    try {
      page = await fetchPage(args, offset, readSignal);
    } catch (error) {
      readSignal.throwIfAborted();
      // Retry one transient host error at the same offset. Leave a timed-out
      // read to the user so an unresponsive host cannot double the wait.
      if (!error.cause?.retryable || !Number.isInteger(error.cause.code)) throw error;
      page = await fetchPage(args, offset, readSignal);
    }
    readSignal.throwIfAborted();
    if (!page || page.report_id !== args.report_id || page.job_id !== args.job_id || page.stream !== args.stream ||
        page.offset !== offset || page.total !== bytes || page.sha256 !== sha256) throw Error('Получена неверная страница архива.');
    const next = page.next_offset;
    const end = next ?? bytes;
    if (!Number.isSafeInteger(end) || end <= offset || end > bytes || (next !== null && end === bytes)) {
      throw Error('Получена неверная граница страницы.');
    }
    const chunk = args.stream && typeof page.base64 === 'string'
      ? base64Bytes(page.base64)
      : typeof page.text === 'string' && encoder.encode(page.text);
    if (!chunk || chunk.length !== end - offset) throw Error('Получена неполная страница архива.');
    return {chunk, next, view:page.view, range:page.range_bytes};
  };
  const first = await read(0);
  const {view, range} = first;
  const output = first.next === null ? first.chunk : new Uint8Array(bytes);
  if (first.next !== null) output.set(first.chunk);
  if (args.stream && Number.isSafeInteger(range) && range === first.next && range <= maxJobArchiveRange) {
    // Job streams explicitly advertise fixed byte ranges. Retained Node
    // reports and older peers keep their original, sequential cursor path.
    const pending = new AbortController();
    const readSignal = AbortSignal.any([signal, pending.signal]);
    try {
      for (let start = range; start < bytes; start += range * archiveReadConcurrency) {
        const reads = [];
        for (let offset = start; offset < Math.min(bytes, start + range * archiveReadConcurrency); offset += range) {
          reads.push(read(offset, readSignal).then(({chunk, next}) => {
            const end = Math.min(offset + range, bytes);
            if (next !== (end === bytes ? null : end)) throw Error('Получена неверная граница страницы.');
            output.set(chunk, offset);
          }));
        }
        await Promise.all(reads);
      }
    } finally {
      pending.abort();
    }
  } else {
    for (let offset = first.next; offset !== null;) {
      const {chunk, next} = await read(offset);
      output.set(chunk, offset);
      offset = next;
    }
  }
  if (globalThis.crypto?.subtle) {
    const digest = await crypto.subtle.digest('SHA-256', output);
    signal.throwIfAborted();
    const actual = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2,'0')).join('');
    if (actual !== sha256) throw Error('Контрольная сумма архива не совпала.');
  }
  return {output,view};
}

function archiveExpired(grant, receipt) {
  return grant?.report_id === receipt.report_id && Number.isSafeInteger(grant.expires) && grant.expires <= Date.now();
}

async function readArchive(grant, receipt, signal) {
  if (archiveExpired(grant, receipt)) throw Error(archiveExpiredMessage);
  const {output,view} = await readArchiveBytes({report_id:receipt.report_id, key:grant.key}, receipt, signal);
  return {text:decoder.decode(output),view};
}

function loadArchiveImages(receipt, grant, gallery, panel, emptyOutput) {
  if (host === window || !gallery || archiveExpired(grant, receipt) ||
      grant?.report_id !== receipt.report_id || !/^[a-f0-9]{48}$/.test(grant?.key)) return false;
  const controller = new AbortController();
  const {signal} = controller;
  const status = document.createElement('span');
  status.className = 'muted';
  status.setAttribute('role','status');
  status.textContent = 'Загружаю изображения…';
  gallery.append(status);
  if (!gallery.parentNode) panel.append(gallery);
  archiveImageLoaders.set(gallery, controller);
  if (receipt.image_only && emptyOutput) {
    outputFolds.get(emptyOutput)?.disconnect();
    emptyOutput.remove();
  }
  void (async () => {
    try {
      const {text} = await readArchive(grant, receipt, signal);
      signal.throwIfAborted();
      const result = JSON.parse(text);
      const images = result.content.filter(block => block.type === 'image' && mediaSource(block));
      if (images.length !== receipt.image_count) throw Error('Сохранились не все изображения.');
      // Older receipts did not say whether the empty text was a placeholder.
      if (!result.isError && result.structuredContent === undefined &&
          result.content.every(block => images.includes(block) || (block.type === 'text' && !block.text.trim()))) {
        outputFolds.get(emptyOutput)?.disconnect();
        emptyOutput?.remove();
      }
      disconnectRecordedMedia(gallery);
      const fileUri = panelImageUri(panel, images.length);
      gallery.replaceChildren(...images.map(block => {
        const thumbnail = recordedMedia({type:'image', src:mediaSource(block), fileUri}, false);
        recordedMediaViews.get(thumbnail).restore();
        return thumbnail;
      }));
    } catch (error) {
      if (!signal.aborted) {
        status.textContent = 'Не удалось загрузить изображения. ' + error.message;
        archivePanel(receipt, grant, {container:panel, caption:'Изображения из результата'});
      }
    } finally {
      archiveImageLoaders.delete(gallery);
    }
  })();
  return true;
}

function jobArchive(result) {
  const grant = result._meta?.[jobArchiveKey];
  if (host !== window && /^[a-f0-9-]{36}$/i.test(grant?.job_id) && /^[a-f0-9]{48}$/.test(grant?.key)) {
    const savedCell = result._meta['native-execution/code-mode-parent'] ?? grant.savedCell;
    return typeof savedCell === 'string' && /^[a-z\d_-]{1,128}$/iu.test(savedCell)
      ? {...grant, savedCell} : grant;
  }
}

function jobArchiveExpired(grant) {
  return Number.isSafeInteger(grant?.expires) && grant.expires <= Date.now();
}

function encodeBytes(bytes) {
  const chunks = [];
  const size = 24 * 1024; // Each nonfinal chunk is a multiple of three bytes.
  for (let offset = 0; offset < bytes.length; offset += size) {
    chunks.push(btoa(String.fromCharCode(...bytes.subarray(offset, offset + size))));
  }
  return chunks.join('');
}

// Saved page links in this same chat are separate from the temporary store.
// Never pass an expired key, renew its lifetime or re-execute the job.
async function savedJobBytes({savedCell:item_id, job_id}, stream, receipt, signal) {
  if (!item_id) throw Error(archiveExpiredMessage);
  const index = await readViewCell({item_id, saved_archives:true}, signal);
  const cell = index?.cell;
  const entry = index?.calls?.savedStreams?.find(s => s.job_id === job_id && s.stream === stream &&
    s.total === receipt.bytes && s.sha256 === receipt.sha256);
  if (!Number.isSafeInteger(cell) || !Array.isArray(entry?.positions) || !entry.positions.length ||
      entry.positions.some(n => !Number.isSafeInteger(n) || n <= cell)) {
    throw Error('Срок хранения истёк. В этой ячейке нет всех проверенных страниц ' + stream + '.');
  }
  let i = 0;
  return readArchiveBytes({job_id, stream}, receipt, signal, async (_args, offset, readSignal) => {
    const position = entry.positions[i];
    if (position === undefined) throw Error('В журнале осталась только часть вывода.');
    const page = await readViewCell({item_id, cell, read_result:{position, block:0, offset:0}}, readSignal);
    if (page?.cell !== cell || page.result?.position !== position || page.result.state !== 'available') {
      throw Error('Не удалось открыть сохранённую страницу ' + stream + '.');
    }
    const saved = decodeSavedPage(page.result.parts?.find(part => part.type === 'native_page_reference'));
    if (saved.offset !== offset || saved.bytes !== receipt.bytes ||
        (saved.next_offset === null) !== (i === entry.positions.length - 1)) {
      throw Error('Неверные границы сохранённого вывода.');
    }
    i++;
    return {job_id, stream, total:saved.bytes, offset, next_offset:saved.next_offset,
      sha256:saved.sha256, base64:saved.base64};
  });
}

async function readJobStream(grant, stream, label, language, signal) {
  const receipt = grant.streams[stream];
  const {output} = jobArchiveExpired(grant)
    ? await savedJobBytes(grant, stream, receipt, signal)
    : await readArchiveBytes({job_id:grant.job_id,key:grant.key,stream}, receipt, signal);
  let value;
  try { value = decoder.decode(output); } catch { /* Binary output is shown in base64. */ }
  if (value === undefined || value.includes('\0')) {
    value = encodeBytes(output);
    language = 'base64';
  }
  const body = document.createElement('div');
  body.className = 'archive-body';
  body.append(archiveText(value,label,language));
  return body;
}

// Lay out complete code once, then paginate on original row boundaries.
// A literal, comment or indentation level can span a transport page.
function archiveCodePages(raw, label, language, view = layoutSource(raw, language)) {
  if (!view.rows) return;
  const lines = text => text.match(/[^\r\n]*(?:\r\n|[\r\n])|[^\r\n]+$/gu) ?? [];
  const input = lines(raw);
  const display = lines(view.text);
  if (view.rows.length !== display.length) return;
  const pages = [];
  let start = 0, shown = 0, row = 0, length = 0;
  function emit(end, stop) {
    pages.push({raw:input.slice(start, end).join(''), text:display.slice(shown, stop).join('')});
    start = end;
    shown = stop;
    length = 0;
  }
  for (let i = 0; i < input.length; i++) {
    const first = row;
    let size = 0;
    while (view.rows[row] === i + 1) size += display[row++].length;
    if (first === row || size > archiveTextPage) return;
    if (length && length + size > archiveTextPage) emit(i, first);
    length += size;
  }
  if (row !== display.length) return;
  emit(input.length, row);
  return archivePages(label, language, index => ({
    ...pages[index], next:index + 1 < pages.length ? index + 1 : null,
  }), 0, pages.length);
}

function archiveText(text, label, language, {partial = false} = {}) {
  if (label === 'Код' && !partial && text.length > archiveTextPage && text.length <= 49152) {
    const formatted = archiveCodePages(text, label, language);
    if (formatted) return formatted;
  }
  let jsonRanges = [];
  let readAnsiRuns;
  let formatRecordsByPage = false;
  if (label !== 'Код') {
    const hint = typeof language === 'string' ? language.toLowerCase() : '';
    if (text.length > archiveTextPage && (!hint || hint === 'auto' || hint === 'json')) {
      const documentView = archiveJson(text, label, hint, partial);
      if (documentView) return documentView;
    }
    // XML indentation can exceed the parser's source budget. Only the open
    // page is highlighted, so allow extra layout text for archived XML.
    const layout = layoutOutput(text, language, {
      limit:archiveFormatLimit, xmlLayoutLimit:archiveXmlLayoutLimit, partial,
      terminalPageSize:text.length > archiveTextPage ? archiveTextPage : 0,
    });
    if (layout.sourceText!==undefined) {
      if (layout.text.length<=archiveTextPage)
        return archiveLiteralPanel(layout.sourceText,label,layout.language,[],undefined,layout.text);
      const pages=archiveCodePages(layout.sourceText,label,layout.language,{text:layout.text,rows:layout.sourceRows});
      if (pages) return pages;
    }
    text = layout.text;
    language = layout.language;
    jsonRanges = layout.jsonRanges ?? [];
    readAnsiRuns = layout.readAnsiRuns ?? ((start, end) => sliceTerminalRuns(layout.ansiRuns, start, end));
    formatRecordsByPage = text.length > archiveFormatLimit &&
      (hint === 'jsonl' || hint === 'ndjson' ||
        (language === 'text' && (!hint || hint === 'auto')));
  }
  if (text.length <= archiveTextPage) {
    return archiveLiteralPanel(text, label, language, jsonRanges, readAnsiRuns?.(0, text.length));
  }
  const pages = [];
  let firstRange = 0;
  let lastRange = 0;
  for (let start = 0; start < text.length;) {
    let end = Math.min(start + archiveTextPage, text.length);
    const lineEnd = start + text.slice(start, end).lastIndexOf('\n') + 1;
    if (end < text.length && lineEnd > start + archiveTextPage / 2) end = lineEnd;
    else if (/[\uDC00-\uDFFF]/.test(text.charAt(end))) end--;
    while (jsonRanges[firstRange]?.[1] <= start) firstRange++;
    while (jsonRanges[lastRange]?.[0] < end) lastRange++;
    pages.push({start, end, firstRange, lastRange});
    start = end;
  }
  return archivePages(label, language ?? 'text', index => {
    const {start, end, firstRange, lastRange} = pages[index];
    const page = formatRecordsByPage ? archivePageRecords(text, start, end, partial) : undefined;
    return {
      ...(page ?? {
        text:text.slice(start,end),
        jsonRanges:jsonRanges.slice(firstRange,lastRange)
          .map(([from,to]) => [Math.max(from,start) - start, Math.min(to,end) - start]),
        ansiRuns:readAnsiRuns?.(start, end),
      }),
      next:index + 1 < pages.length ? index + 1 : null,
    };
  }, 0, pages.length);
}

function archivePageRecords(text, start, end, partial) {
  const page = text.slice(start, end);
  // Keep pieces of an oversized line literal. Inspect only complete records
  // on the current page and leave room for any unformatted text around them.
  const startsInLine = start > 0 && text[start - 1] !== '\n';
  const from = startsInLine ? page.indexOf('\n') + 1 : 0;
  if (startsInLine && from === 0) return;
  const to = (end === text.length && !partial) || text[end - 1] === '\n'
    ? page.length : page.lastIndexOf('\n') + 1;
  if (from >= to) return;
  const limit = archiveTextPage - (page.length - (to - from));
  const source = page.slice(from, to);
  const formatted = source.includes('\n')
    ? jsonRecordLayout(source, {limit,previewChars:limit})
    : outputLanguage(source) === 'json' ? {text:formatJsonLayout(source, limit), language:'json'} : undefined;
  if (!formatted) return;
  if (from === 0 && to === page.length) return formatted;
  const records = formatted.jsonRanges ?? [[0, formatted.text.length]];
  return {
    text:page.slice(0, from) + formatted.text + page.slice(to),
    language:'text',
    jsonRanges:records.map(([first,last]) => [first + from,last + from]),
  };
}

function archiveJson(text, label, hint, partial) {
  const source = partial ? text.trimStart() : text.trim();
  if (hint !== 'json' && source[0] !== '{' && source[0] !== '[') return;
  if (partial) {
    if (source.length > archiveFormatLimit || !canCompleteJsonPrefix(source)) return;
  } else {
    try { JSON.parse(text); } catch { return; }
  }
  const first = jsonLayoutPage(source, archiveTextPage);
  if (!first.next) return archiveLiteralPanel(first.text, label, 'json');
  return archivePages(label, 'json', cursor => cursor ? jsonLayoutPage(source,archiveTextPage,cursor) : first, null);
}

function jsonPreviewLayout(text, limit) {
  const marker = text.endsWith('…') ? '…' : '';
  const source = text.slice(0, text.length - marker.length).trimStart();
  if (!canCompleteJsonPrefix(source)) return;
  const formatted = jsonLayoutPage(source, limit - marker.length);
  return formatted.next ? undefined : formatted.text + marker;
}

function canCompleteJsonPrefix(source) {
  if (source[0] !== '{' && source[0] !== '[') return;
  const tokens = /"(?:[^"\\]|\\[\s\S])*(?:"|(\\?)$)|[{}\[\],:]|[^ \t\r\n"{}\[\],:]+/g;
  const closers = [];
  let last;
  for (const match of source.matchAll(tokens)) {
    const token = match[0];
    if (token === '{' || token === '[') closers.push(token === '{' ? '}' : ']');
    if ((token === '}' || token === ']') && closers.pop() !== token) return;
    last = match;
  }
  if (!closers.length) return;

  // Validate a possible completion, then lay out only the visible characters.
  const endings = ['', 'null', '"":null', ':null', '0'];
  if (last[1] !== undefined) {
    const unicode = /(?:^|[^\\])(?:\\\\)*\\u([0-9a-fA-F]{0,3})$/.exec(last[0]);
    const padding = last[1] || (unicode ? '0'.repeat(4 - unicode[1].length) : '');
    endings.push(padding + '"', padding + '":null');
  }
  const literal = ['true','false','null'].find(word => word.startsWith(last[0]));
  if (literal) endings.push(literal.slice(last[0].length));
  const closing = closers.reverse().join('');
  for (const ending of endings) {
    try { JSON.parse(source + ending + closing); }
    catch { continue; }
    return true;
  }
}

function jsonLayoutPage(source, limit, cursor = {}) {
  // The archive validates the document once. Keep the end of the current token
  // in the cursor so later pages do not rescan a long field or change its text.
  const tokens = /["{}\[\],:]|[^ \t\r\n"{}\[\],:]+/g;
  const pieces = [];
  let {offset = 0, tokenEnd = 0, depth = 0, previous = ''} = cursor;
  const start = offset;
  const stringEnd = previous === '"' && offset < tokenEnd ? tokenEnd : 0;
  let size = 0;
  while (offset < source.length && size < limit) {
    if (offset >= tokenEnd) {
      tokens.lastIndex = offset;
      const match = tokens.exec(source);
      if (!match) {
        offset = source.length;
        break;
      }
      const token = match[0];
      const closing = token === '}' || token === ']';
      const afterOpening = previous === '{' || previous === '[';
      const indent = closing ? depth - 1 : depth;
      const prefix = previous === ':' ? ' '
        : previous === ',' || (closing ? !afterOpening : afterOpening) ? '\n' + '    '.repeat(Math.min(indent,64)) : '';
      if (size && size + prefix.length >= limit) break;
      if (prefix) pieces.push(prefix);
      size += prefix.length;
      depth = indent + Number(token === '{' || token === '[');
      previous = token.length === 1 ? token : '';
      offset = match.index;
      tokenEnd = offset + token.length;
      if (token === '"') {
        tokenEnd = source.length;
        for (let quote = source.indexOf('"',offset + 1); quote !== -1; quote = source.indexOf('"',quote + 1)) {
          let before = quote - 1;
          while (source[before] === '\\') before--;
          if ((quote - before) % 2 === 1) {
            tokenEnd = quote + 1;
            break;
          }
        }
      }
    }
    let end = Math.min(tokenEnd,offset + limit - size);
    if (end < tokenEnd && /[\uDC00-\uDFFF]/.test(source.charAt(end))) end--;
    if (end <= offset) break;
    pieces.push(source.slice(offset,end));
    size += end - offset;
    offset = end;
  }
  return {text:pieces.join(''), next:offset < source.length ? {offset,tokenEnd,depth,previous} : null,
    ...(stringEnd && {continuedString:Math.min(offset,stringEnd) - start})};
}

function archiveLiteralPanel(text, label, language, jsonRanges, ansiRuns, formatted) {
  const render = () => label === 'Код'||formatted!==undefined ? sourcePanel(text, label, language, false, formatted)
    : literalPanel(text, label, language, 0, jsonRanges, ansiRuns);
  const figure = render();
  archiveTextViews.set(figure, {
    detach() {
      const block = figure.querySelector(':scope > pre');
      block?.replaceChildren();
      block?.remove();
    },
    restore() { if (figure.childElementCount === 1) figure.append(render().lastElementChild); },
  });
  return figure;
}

function syncArchivePreview(archive, expanded) {
  const preview = archiveMediaPreviews.get(archive);
  if (!preview) return;
  const copies = new Map();
  if (expanded) {
    for (const child of archive.children) {
      const media = recordedMediaViews.get(child);
      if (media) copies.set(media.src, (copies.get(media.src) ?? 0) + 1);
    }
  }
  let hasVisibleMedia = false;
  for (const child of preview.children) {
    const media = recordedMediaViews.get(child);
    const count = copies.get(media.src) ?? 0;
    child.hidden = count > 0;
    if (count) {
      copies.set(media.src, count - 1);
      media.detach();
    } else {
      hasVisibleMedia = true;
      media.restore();
    }
  }
  preview.hidden = !hasVisibleMedia;
}

function setArchiveContentVisible(output, visible, syncPreview = true) {
  if (!output) return;
  if (visible && syncPreview) syncArchivePreview(output, true);
  const update = panel => {
    const view = archiveTextViews.get(panel) ?? recordedMediaViews.get(panel);
    if (visible) view?.restore();
    else view?.detach();
  };
  update(output);
  if (output.classList.contains('archive-body')) {
    for (const child of output.children) update(child);
  }
  if (!visible && syncPreview) syncArchivePreview(output, false);
}

function archivePages(label, language, read, start, total) {
  const navigation = document.createElement('div');
  navigation.className = 'archive-pages';
  navigation.setAttribute('role', 'group');
  navigation.setAttribute('aria-label', 'Страницы вывода');
  const back = document.createElement('button');
  const next = document.createElement('button');
  const status = document.createElement('span');
  back.type = next.type = 'button';
  back.textContent = 'Назад';
  next.textContent = 'Далее';
  navigation.append(back, status, next);
  const positions = [start];
  let index = 0;
  let figure, title;
  const draw = () => {
    const page = read(positions[index]);
    back.disabled = index === 0;
    next.disabled = page.next === null;
    if (next.disabled) total = index + 1;
    else positions[index+1] = page.next;
    status.textContent = total ? (index + 1) + ' / ' + total : String(index + 1);
    const panel = page.raw !== undefined
      ? sourcePanel(page.raw, label, page.language ?? language, false, page.text)
      : literalPanel(page.text, label, page.language ?? language, page.continuedString, page.jsonRanges, page.ansiRuns);
    if (figure) {
      title.textContent = panel.firstElementChild.textContent;
      const block = figure.querySelector(':scope > pre');
      if (block) block.replaceWith(panel.lastElementChild);
      else figure.append(panel.lastElementChild);
      return;
    }
    figure = panel;
    const caption = figure.firstElementChild;
    title = document.createElement('span');
    title.textContent = caption.textContent;
    caption.className = 'archive-page-caption';
    caption.replaceChildren(title, navigation);
  };
  back.addEventListener('click', () => { if (index > 0) { index--; draw(); } });
  next.addEventListener('click', () => { if (!next.disabled) { index++; draw(); } });
  draw();
  archiveTextViews.set(figure, {
    detach() {
      const block = figure.querySelector(':scope > pre');
      block?.replaceChildren();
      block?.remove();
    },
    restore() { if (figure.childElementCount === 1) draw(); },
  });
  return figure;
}

function archiveOutput(text, view, includeRaw = true, mediaPreview) {
  let result = JSON.parse(text);
  if (!result || !Array.isArray(result.content)) throw Error('Архив не содержит блоки MCP.');
  const failed = toolFailed(result);
  let exactNumbers = false;
  function exactResult() {
    // Visible text and media are already strings. Preserve numeric spellings
    // only when a structured section is opened.
    if (!exactNumbers) {
      result = JSON.parse(text, (_key, value, context) => {
        if (typeof value === 'number' && context && JSON.rawJSON && JSON.stringify(value) !== context.source) {
          return JSON.rawJSON(context.source);
        }
        return value;
      });
      exactNumbers = true;
    }
    return result;
  }
  const body = document.createElement('div');
  body.className = 'archive-body';
  if (mediaPreview) archiveMediaPreviews.set(body, mediaPreview);
  if (typeof view?.source === 'string') body.append(archiveText(view.source, 'Код', 'javascript'));
  if (typeof view?.launch === 'string' && view.launch) {
    appendTextDetail('Запуски', () => outputPanel(view.launch, 'Запуски', 'text', false, 'detail'), body);
  }
  for (const [index, block] of result.content.entries()) {
    if (block?.type === 'text' && typeof block.text === 'string') {
      const output = archiveText(block.text, failed ? 'Ошибка' : 'Вывод', view?.language);
      output.toggleAttribute('data-failed', failed);
      body.append(output);
    } else {
      const src = block && mediaSource(block);
      if (src) body.append(recordedMedia({type:embeddedImage(block) ? 'image' : block.type, src,
        fileUri:embeddedImage(block) ? block.resource.uri : undefined}, false));
      else archiveTextDetail('Блок MCP',
          () => archiveText(JSON.stringify(exactResult().content[index]), 'Данные', 'json'), body);
      if (isImageFileLink(block)) {
        const link = imageFileLink(block.uri, block.name, block.description);
        if (link) body.append(link);
      }
    }
  }
  if (result.structuredContent !== undefined) {
    archiveTextDetail('Структурированные данные',
      () => archiveText(JSON.stringify(exactResult().structuredContent), 'Данные', 'json'), body);
  }
  if (includeRaw) archiveTextDetail('Исходный ответ MCP', () => archiveText(text, 'JSON', 'json'), body);
  return body;
}

function archiveDisclosure(details, summary, caption, limit, boundToOutput = false) {
  const viewport = document.createElement('div');
  viewport.className = 'output-fold-preview';
  const body = document.createElement('div');
  body.id = 'native-output-' + ++outputViewId;
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'output-disclosure';
  close.hidden = true;
  close.title = 'Свернуть · ' + caption;
  close.setAttribute('aria-label', close.title);
  close.setAttribute('aria-controls', body.id);
  close.setAttribute('aria-expanded', 'true');
  close.addEventListener('mousedown', event => {
    if (event.button === 0) event.preventDefault();
  });
  close.addEventListener('click', () => {
    const keyboard = document.activeElement === close;
    details.open = false;
    if (keyboard && !document.hidden && document.hasFocus()) summary.focus({preventScroll:true});
  });
  viewport.append(close, body);
  details.append(viewport);
  let resize;
  let stopFollowing;
  function stopFollowingScroll() {
    stopFollowing?.();
    stopFollowing = undefined;
    close.hidden = true;
  }
  function updateClose([{contentRect}]) {
    if (!details.isConnected || !details.open || contentRect.height <= limit) {
      stopFollowingScroll();
      return;
    }
    const firstBlock = body.querySelector('pre');
    // A field with its own folding viewport controls its own height. Opening
    // sibling details must not put a second button across the entire record.
    if (firstBlock && firstBlock.closest('.output-fold-preview') !== viewport) {
      stopFollowingScroll();
      return;
    }
    if (firstBlock) {
      const field = firstBlock.getBoundingClientRect();
      const frame = viewport.getBoundingClientRect();
      viewport.style.setProperty('--output-block-top', Math.max(0, field.top - frame.top) + 'px');
      if (boundToOutput) close.style.insetBlockEnd = Math.max(1, frame.bottom - field.bottom + 1) + 'px';
    } else {
      viewport.style.removeProperty('--output-block-top');
      if (boundToOutput) close.style.removeProperty('inset-block-end');
    }
    close.hidden = false;
    stopFollowing ??= followVisibleOutput(viewport, close);
  }
  function show(output) {
    body.replaceChildren(output);
    resize ??= new ResizeObserver(updateClose);
    resize.observe(body);
  }
  function stop() {
    resize?.disconnect();
    stopFollowingScroll();
  }
  return {body,show,stop};
}

function archiveTextDetail(label, render, container) {
  const details = appendDetails(label, undefined, container);
  details.className = 'text-detail archive-text-detail';
  const {body,show,stop} = archiveDisclosure(details, details.firstElementChild, label, textFoldLimits.detail.height);
  let content;
  function clear() {
    stop();
    setArchiveContentVisible(content, false);
    body.replaceChildren();
  }
  archiveTextReaders.set(details, () => {
    details.open = false;
    clear();
  });
  details.addEventListener('toggle', () => {
    if (details.open && details.isConnected) {
      content ??= render();
      setArchiveContentVisible(content, true);
      show(content);
    } else clear();
  });
}

function closeArchiveTextDetails(container) {
  for (const field of container.querySelectorAll('.archive-text-detail[open]')) {
    archiveTextReaders.get(field)?.();
  }
}

function archivePanel(receipt, grant, {container = root, caption = 'Полный вывод', includeSource = false,
  readSaved, mediaPreview, onOutputVisibility} = {}) {
  const title = caption + ' · ' + new Intl.NumberFormat('ru-RU').format(receipt.bytes) + ' байт';
  const valid = receipt.bytes <= archiveMaxBytes && /^[a-f0-9]{64}$/.test(receipt.sha256) &&
    (readSaved || (grant?.report_id === receipt.report_id && /^[a-f0-9]{48}$/.test(grant?.key)));
  if (!valid || host === window) {
    const identifier = document.createElement('code');
    identifier.textContent = receipt.report_id;
    appendDetails(title, identifier, container);
    return;
  }
  const details = appendDetails(title, undefined, container);
  details.className = 'archive-read';
  const disclosure = archiveDisclosure(details, details.firstElementChild, caption, textFoldLimits.output.height);
  const {body,show} = disclosure;
  body.setAttribute('aria-live','polite');
  let read;
  let output;
  function stop(restorePreview = false) {
    read?.abort();
    read = undefined;
    disclosure.stop();
    closeArchiveTextDetails(body);
    setArchiveContentVisible(output, false, restorePreview);
    onOutputVisibility?.(false);
  }
  archiveReaders.set(details, stop);
  details.addEventListener('toggle', async () => {
    if (!details.isConnected) return;
    if (!details.open) {
      stop(true);
      body.replaceChildren();
      return;
    }
    if (output) {
      setArchiveContentVisible(output, true);
      show(output);
      onOutputVisibility?.(true);
      return;
    }
    if (read) return;
    body.textContent = 'Читаю архив…';
    const controller = new AbortController();
    read = controller;
    try {
      const {text,view} = await (readSaved ? readSaved(controller.signal) : readArchive(grant, receipt, controller.signal));
      if (controller.signal.aborted || !details.open) return;
      const presentation = includeSource ? view : view && {language:view.language};
      output = archiveOutput(text, presentation, includeSource, mediaPreview);
      setArchiveContentVisible(output, true);
      show(output);
      onOutputVisibility?.(true);
    } catch (error) {
      if (!controller.signal.aborted && details.open) body.textContent = error.message;
    } finally {
      if (read === controller) read = undefined;
    }
  });
}

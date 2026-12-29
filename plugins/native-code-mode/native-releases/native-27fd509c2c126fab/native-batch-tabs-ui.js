const batchTabViews = new WeakMap();
const batchGroupLimit = 5;
const batchGroupColors = [
  'light-dark(#5b43aa, #b9a4f8)', 'light-dark(#166e57, #75d2b7)',
  'light-dark(#195e9d, #89beef)', 'light-dark(#936011, #edb966)',
  'light-dark(#a03966, #efa0c4)',
];

function batchGroups(result, batch) {
  const parent = result._meta?.['native-execution/code-mode-parent'];
  const groups = new Map();
  const cells = new Map();
  for (const cell of batch.cellGroups ?? []) {
    for (const index of cell.indices) cells.set(index, cell);
  }
  const rank = result._meta?.['native-execution/view-order']?.[1] ?? result._meta?.['native-execution/view-rank'];
  const soleCell = parent && !Array.isArray(batch.cellGroups) && {id:parent, startedAt:Math.floor(rank)};
  const pageGroups = new Set(batch.pageGroups);
  for (const [index, title] of batch.titles.entries()) {
    const cell = cells.get(index) ?? (soleCell || undefined);
    const key = cell ? 'cell:' + cell.id : 'native';
    if (!groups.has(key)) groups.set(key, {key, cell, tabs:[]});
    groups.get(key).tabs.push({
      key:'call:' + (batch.parts?.[index] ?? index), index, label:title || 'Вызов ' + (index + 1),
      direct:!cell,
      startedAt:batch.recordedStarts?.[index] ?? cell?.startedAt,
      ...(pageGroups.has(index) && cell && {pages:cell}),
      failed:batch.states?.[index] === 'error',
    });
  }
  return [...groups.values()];
}

function createBatchTabs(container) {
  const bar = document.createElement('div');
  bar.className = 'batch-bar';
  bar.setAttribute('role', 'tablist');
  bar.setAttribute('aria-label', 'Вызовы Native');
  const panel = document.createElement('section');
  panel.className = 'batch-panel';
  panel.id = 'native-batch-panel';
  panel.setAttribute('role', 'tabpanel');
  panel.tabIndex = 0;
  const saved = document.createElement('div');
  saved.className = 'saved-call-note';
  saved.hidden = true;
  container.append(bar, panel, saved);

  const closed = new Set();
  const evicted = new Set();
  const colors = new Map();
  const cellPages = new Map();
  const groupNodes = new Map();
  const chips = new Map();
  let active, layout, painted, groups, companions;
  let tabRead, selectedSnapshot;
  // Only keep small, completed, explicitly opened responses in this tab strip.
  // A new capability, retry, eviction, close or teardown invalidates them.
  // No DOM, media or live snapshots survive a switch.
  const openedTabs = new Map();
  function keepOpened(entry,snapshot) {
    const {call,key,part}=snapshot;
    if (!entry || !call || call.partial || !key || call.version!==part ||
        call.result?._meta?.['native-execution/live-preview'] ||
        call.result?.content?.some(block=>block.type!=='text') ||
        ['running','stopping'].includes(call.result?.structuredContent?.state)) return;
    if (JSON.stringify(call).length>24576) return;
    openedTabs.delete(entry.key);
    if (openedTabs.size>=4) openedTabs.delete(openedTabs.keys().next().value);
    openedTabs.set(entry.key,{key,part,call,failed:entry.failed});
  }
  let entries = new Map();
  let controls = new Map();
  let nextTabId = 0;
  let result, input, batch;
  let selectionPinned = false;
  const savedLengths = new Map();
  let lengthRead;

  // Only a manually selected legacy tab may need a journal lookup. A length
  // response never carries code/output or opens any other tab or WebView.
  async function restoreCodeBoundary() {
    const section = panel.firstElementChild;
    const code = codeFoldSources.get(section);
    const data = painted?.source;
    const id = data?.structuredContent?.job_id;
    const input = painted?.input;
    if (!selectionPinned || painted?.key !== active || !code?.text.endsWith('\n') ||
        typeof input?.code === 'string' || input?.script_path || Number.isSafeInteger(input?.code_units) ||
        !data?._meta?.['native-execution/raw']?.job ||
        typeof id !== 'string' || !/^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(id)) return;
    if (!savedLengths.has(id)) {
      if (lengthRead?.id === id) return;
      lengthRead?.controller.abort();
      const controller = new AbortController();
      lengthRead = {id, controller};
      try {
        const info = await readAuthorizedCell({item_id:'native_job_' + id, native_source:true}, controller.signal);
        if (controller.signal.aborted || !Number.isSafeInteger(info?.sourceUnits)) return;
        if (savedLengths.size >= 32) savedLengths.delete(savedLengths.keys().next().value);
        savedLengths.set(id, info.sourceUnits);
      } catch {
        return;
      } finally {
        if (lengthRead?.controller === controller) lengthRead = undefined;
      }
    }
    if (section !== panel.firstElementChild || !outputFolds.has(section) || codeFoldSources.get(section) !== code ||
        painted?.source !== data || code.text.length !== savedLengths.get(id) + 1) return;
    foldCode(code.text.slice(0, -1), 'Код', code.language, panel);
  }

  function tabScrollDistance(button) {
    const bounds = bar.getBoundingClientRect();
    const tab = (button.closest('.batch-chip') ?? button).getBoundingClientRect();
    if (tab.left < bounds.left) return tab.left - bounds.left;
    return Math.max(0, tab.right - bounds.right);
  }

  function revealTab(button) {
    const distance = tabScrollDistance(button);
    if (Math.abs(distance) > 0.5) bar.scrollBy(distance, 0);
  }

  function focusTab(key) {
    const button = controls.get(key);
    if (!button) return;
    if (!document.hidden && document.hasFocus()) button.focus({preventScroll:true});
    revealTab(button);
  }

  function choose(key, focus = false) {
    if (key !== active && lengthRead) {
      lengthRead.controller.abort();
      lengthRead = undefined;
    }
    active = key;
    selectionPinned = true;
    paint();
    void restoreCodeBoundary();
    if (focus) focusTab(active);
  }

  function close(key) {
    const tabs = [...entries.values()].filter(entry => !entry.cell);
    const index = tabs.findIndex(entry => entry.key === key);
    const neighbor = tabs[index + 1]?.key ?? tabs[index - 1]?.key;
    closed.add(key);
    openedTabs.delete(key);
    if (active === key) active = neighbor;
    refresh();
    focusTab(active);
  }

  function tabButton(key, className) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.id = 'native-tab-' + nextTabId++;
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-controls', panel.id);
    button.dataset.tab = key;
    button.addEventListener('click', () => choose(key));
    return button;
  }

  function labelTab(button, entry, label) {
    if (button.title === entry.label) return;
    button.setAttribute('aria-label', entry.label);
    button.title = entry.label;
    button.textContent = label;
  }

  function updateChildren(parent, nodes) {
    const remaining = new Set(nodes);
    for (const child of [...parent.children]) {
      if (!remaining.has(child)) child.remove();
    }
    let cursor = parent.firstChild;
    for (const node of nodes) {
      if (cursor === node) cursor = cursor.nextSibling;
      else parent.insertBefore(node, cursor);
    }
  }

  function createGroup(group) {
    const node = document.createElement('div');
    node.className = 'batch-group';
    node.setAttribute('role', 'presentation');
    let code;
    if (group.cell) {
      code = tabButton(group.key, 'batch-group-code');
      node.dataset.cell = group.cell.id;
      node.style.setProperty('--group-color', colors.get(group.key));
      node.addEventListener('click', event => {
        if (event.target === node) choose(group.key, true);
      });
    }
    return {node, code};
  }

  function createChip(key) {
    const node = document.createElement('div');
    node.className = 'batch-chip';
    node.setAttribute('role', 'presentation');
    const tab = tabButton(key, 'batch-tab');
    const dismiss = document.createElement('button');
    dismiss.type = 'button';
    dismiss.className = 'batch-close';
    dismiss.tabIndex = -1;
    dismiss.textContent = '×';
    dismiss.addEventListener('click', () => close(key));
    node.append(tab, dismiss);
    return {node, tab, dismiss};
  }

  function updateBar() {
    const focused = document.activeElement;
    const focusedKey = bar.contains(focused) && focused.dataset.tab;
    const liveGroups = new Set();
    controls = new Map();
    const nodes = groups.map(group => {
      liveGroups.add(group.key);
      if (!groupNodes.has(group.key)) groupNodes.set(group.key, createGroup(group));
      const {node, code} = groupNodes.get(group.key);
      const children = [];
      if (code) {
        children.push(code);
        labelTab(code, entries.get(group.key), '</>');
        controls.set(group.key, code);
      }
      for (const entry of group.tabs) {
        if (!chips.has(entry.key)) chips.set(entry.key, createChip(entry.key));
        const chip = chips.get(entry.key);
        chip.node.toggleAttribute('data-failed', entry.failed);
        if (chip.tab.title !== entry.label) {
          labelTab(chip.tab, entry, entry.label);
          chip.dismiss.title = 'Закрыть вкладку «' + entry.label + '»';
          chip.dismiss.setAttribute('aria-label', chip.dismiss.title);
        }
        children.push(chip.node);
        controls.set(entry.key, chip.tab);
      }
      updateChildren(node, children);
      return node;
    });
    updateChildren(bar, nodes);
    for (const key of groupNodes.keys()) {
      if (!liveGroups.has(key)) groupNodes.delete(key);
    }
    for (const key of chips.keys()) {
      if (!entries.has(key)) chips.delete(key);
    }
    if (focusedKey && focused !== document.activeElement) {
      focusTab(controls.has(focusedKey) ? focusedKey : active);
    }
  }

  function readAuthorizedCell(args, signal) {
    return readViewCell(args, signal, result._meta?.['native-execution/cell-archive-token']);
  }

  // Frozen batches can predate the job caption. Use only a complete page
  // already opened by the reader. A mixed group keeps its collective name.
  function restorePageLabel(group) {
    if (!group?.cell) return false;
    const tab = group.tabs.find(t => t.pages?.id === group.cell.id);
    if (!tab) return false;
    const calls = (cellPages.get(group.key) ?? cellPages.get(tab.key))?.calls;
    const caption = numberedPageCaption(calls);
    if (caption && caption !== tab.label) {
      tab.label = caption;
      return true;
    }
    if (!['Дочитать stdout', 'Дочитать stderr'].includes(tab.label)) return false;
    if (!calls || calls.before != null || calls.journalPending || calls.entries.length !== 1) return false;
    const [entry] = calls.entries;
    if (entry.status !== 'completed' || !entry.pageExcerpt?.range ||
        !(entry.tool === 'native_js/exec_output' || entry.operation === 'exec_output')) return false;
    const prefix = tab.label === 'Дочитать stdout' ? 'Вывод · ' : 'stderr · ';
    if (!entry.title?.startsWith(prefix) || entry.title.length <= prefix.length) return false;
    tab.label = entry.title;
    return true;
  }

  async function readCellPage(key, args, signal) {
    const overview = args.offset === undefined && args.before === undefined && args.read_result === undefined;
    if (overview && args.cell === undefined && cellPages.has(key)) return cellPages.get(key);

    // The selected panel owns pending reads. Only completed pages outlive it.
    const page = await readAuthorizedCell(args, signal);
    signal.throwIfAborted();
    if (!overview) return page;
    const calls = page?.calls;
    const settled = Number.isSafeInteger(page?.cell) && calls?.state === 'available' &&
      !calls.background && !calls.unconfirmed && !calls.pendingJobs && Array.isArray(calls.entries) &&
      calls.entries.length > 0 && calls.entries.every(entry =>
        ['completed', 'failed', 'declined', 'interrupted'].includes(entry.status) &&
        entry.jobState !== 'running' && entry.jobState !== 'stopping');
    if (settled) {
      const selected = entries.get(key);
      const owner = selected?.cell ?? selected?.pages;
      if (owner && owner.id === args.item_id) {
        cellPages.set(key, page);
        const group = groups.find(g => g.cell?.id === owner.id);
        if (restorePageLabel(group)) {
          entries.get(group.key).label = 'Код Code Mode · ' + group.tabs[0].label;
          updateBar();
          layout = undefined;
        }
      }
    }
    return page;
  }

  function stopTabRead() {
    tabRead?.controller.abort();
    tabRead = undefined;
  }

  async function readSelectedTab(key, part, recordedId) {
    const controller = new AbortController();
    const request = {key, part, controller};
    tabRead = request;
    const read = () => callViewTool('native_view_wave', {key, part}, 'Результат вкладки недоступен.',
      'Native не ответил.', controller.signal);
    let meta;
    try {
      meta = await read();
    } catch (error) {
      if (tabRead !== request) return;
      // The journal can restore an archived result immediately.
      if (!recordedId && error?.cause?.retryable) {
        await new Promise(resolve => setTimeout(resolve, 350));
        if (tabRead !== request) return;
        meta = await read().catch(() => undefined);
      }
    }
    if (tabRead !== request) return;
    tabRead = undefined;
    const call = meta?.['native-execution/view-wave']?.companion;
    selectedSnapshot = {key, part, call:call?.version === part ? call : undefined};
    keepOpened(entries.get(active),selectedSnapshot);
    paint();
  }

  // A closed watch means only that this view no longer follows the launch.
  // It cannot tell us whether any particular runtime still owns a variable.
  function showHistoryState() {
    const selected = entries.get(active);
    const show = !!selected && !selected.cell && !selected.pages && closedWatches.has(result);
    if (show && !saved.textContent) saved.textContent = 'Сохранённый вывод. Переменные доступны только в живом сеансе.';
    saved.hidden = !show;
  }

  function paint() {
    const selected = entries.get(active);
    showHistoryState();
    const launch = batch.launches?.[batch.parts?.[selected?.index]];
    const selectionChanged = painted?.key !== active;
    for (const [key, control] of controls) {
      const isActive = key === active;
      if (control.getAttribute('aria-selected') !== String(isActive)) {
        control.setAttribute('aria-selected', String(isActive));
        control.tabIndex = isActive ? 0 : -1;
      }
    }
    bar.hidden = panel.hidden = !selected;
    if (selected) {
      const button = controls.get(active);
      if (panel.getAttribute('aria-labelledby') !== button.id) panel.setAttribute('aria-labelledby', button.id);
      if (selectionChanged) revealTab(button);
    } else panel.removeAttribute('aria-labelledby');

    const primary = selected?.index === batch.current;
    const current = primary && !companions.get(selected?.index)?.settledJob;
    const part = batch.deferredParts?.[selected?.index];
    const tabKey = batch.tabKey;
    if (tabRead && (tabRead.key !== tabKey || tabRead.part !== part)) stopTabRead();
    if (selectedSnapshot && (selectedSnapshot.key !== tabKey || selectedSnapshot.part !== part)) {
      selectedSnapshot = undefined;
    }
    const cached=openedTabs.get(active);
    if (!selectedSnapshot && !current && cached && cached.key===tabKey && cached.part===part && cached.failed===selected?.failed) {
      selectedSnapshot=cached;
      openedTabs.delete(active);
      openedTabs.set(active,cached);
    }
    if (!selectedSnapshot && !current && Number.isSafeInteger(part) && tabKey &&
        painted?.key === active && (!painted.tabKey || painted.tabKey===tabKey) && painted.version === part && painted.source &&
        painted.failed === selected?.failed && !painted.partial && !painted.usesInput &&
        !painted.source._meta?.['native-execution/live-preview']) {
      selectedSnapshot = {key:tabKey, part, call:{version:part, result:painted.source, input:painted.input}};
    }
    const call = companions.get(selected?.index) ?? selectedSnapshot?.call;
    const deferred = !call && !current && Number.isSafeInteger(part) && tabKey && !selectedSnapshot;
    const state = selected?.cell ? 'cell' : current ? 'current' : call ? 'result'
      : deferred ? 'deferred' : batch.states?.[selected?.index];
    // A previous group can disappear and shift the index of an unchanged companion.
    const source = current ? result : call?.result;
    const sourceInput = current ? input : call?.input;
    const partial = call?.partial;
    const savedOutput = call?.result?._meta?.['native-execution/output'];
    const failed = selected?.failed;
    const version = current ? batch.currentVersion : call?.version;
    // Older standalone calls have no Code Mode child ID. Resolve only the
    // selected missing or clipped tab through its original journal coordinates.
    const sequence = batch.parts?.[selected?.index];
    const directKey = selected?.direct && !current && (!call || partial) &&
      Number.isFinite(batch.waveId) && batch.waveId > 0 && Number.isSafeInteger(sequence) && sequence >= 0
      ? 'native_tab_' + String(batch.waveId).replace('.', '_') + '-' + sequence : undefined;
    const recordedId = call?.result_id ?? batch.recordedResults?.[selected?.index] ?? directKey;
    const startedAt = selected?.startedAt ?? (directKey && Math.floor(batch.waveId));
    const parent = selected?.cell ?? selected?.pages;
    const pendingNative = parent && (parent.indices
      ? parent.indices.some(index => batch.states?.[index] === 'pending')
      : batch.states?.includes('pending'));
    if (painted && painted.key === active && painted.state === state && painted.source === source && painted.failed === failed &&
        painted.partial === partial && (call && !partial ||
          painted.recordedId === recordedId && painted.startedAt === startedAt) &&
        ((current && !painted.usesInput) || painted.input === sourceInput)) {
      if (parent && painted.pendingNative && !pendingNative) codeModeCellRefreshers.get(painted.cellView)?.();
      painted.pendingNative = pendingNative;
      updateLaunchRow.get(panel)?.(launch);
      return;
    }
    // Keep an open report when its full result moves from the primary slot to a companion.
    if (painted && painted.key === active && painted.state === 'current' && state === 'result' &&
        Number.isSafeInteger(version) && painted.version === version && painted.failed === failed &&
        !partial && !painted.usesInput && !selected.pages &&
        !painted.source?._meta?.['native-execution/live-preview']) {
      painted = {...painted, state, source, input:sourceInput, partial};
      updateLaunchRow.get(panel)?.(launch);
      return;
    }
    const readingCode = !selectionChanged && call?.settledJob ? expandedCallCode(panel) : undefined;
    updateLaunchRow.delete(panel);
    // Do not report the height of a one-line loading message to the host
    // between two fully rendered tabs. Only the new response may resize it.
    if (state==='deferred') {
      if (!panel.hasAttribute('aria-busy')) {
        const priorHeight=panel.getBoundingClientRect().height;
        if (priorHeight>0) panel.style.minBlockSize=Math.ceil(priorHeight)+'px';
      }
      panel.setAttribute('aria-busy','true');
    } else {
      panel.style.removeProperty('min-block-size');
      panel.removeAttribute('aria-busy');
    }
    disconnectViewOutput(panel);
    panel.replaceChildren();
    let usesInput = false;
    let cellView;
    if (selected?.cell) {
      cellView = appendCodeModeCell(selected.cell.id, panel, (args, signal) => readCellPage(selected.key, args, signal),
        selected.cell.startedAt, true);
    } else if (selected?.pages) {
      const page = source?._meta?.['native-execution/page'];
      let activePage;
      if (page) {
        const element = document.createElement('div');
        renderCall(source, sourceInput, element);
        panel.append(element);
        const link = source.content?.find(block => block.type === 'resource_link' &&
          ['native-js-report-page.json', 'stdout', 'stderr'].includes(block.name));
        let archive = page.original;
        let identified = archive !== undefined;
        activePage = {element, uri:link?.uri, matches(receipt) {
          if (!identified) {
            identified = true;
            const uri = link?.uri;
            if (link?.name === 'native-js-report-page.json' &&
                typeof uri === 'string' && uri.length <= 1024 * 1024 && receiptUri.test(uri)) {
              const saved = jsonReceipt(uri);
              if (saved?.format === 'native-result-json-v1') archive = {bytes:saved.total, sha256:saved.sha256};
            }
          }
          return archive?.bytes === receipt.bytes && archive.sha256 === receipt.sha256;
        }};
      }
      cellView = appendCodeModeCell(selected.pages.id, panel, (args, signal) => readCellPage(selected.key, args, signal),
        selected.pages.startedAt, true, true, activePage);
    } else if (selected) {
      if (current) usesInput = renderCall(result, input, panel, failed);
      else if (call?.partial && recordedId && !failed && !call.settledJob &&
          !call.result._meta?.[archiveKey] && !call.result._meta?.['native-execution/job-archive'] &&
          !call.result._meta?.['native-execution/job-output'] &&
          (!savedOutput || savedOutput.partial === true || savedOutput.stderr?.partial === true) &&
          call.result.content?.every(block => block.type === 'text')) {
        // A compact tab can hold just the status or a truncated stream. Only
        // resolve the selected tab, keeping its snapshot if the read fails.
        appendNativeResult(panel, recordedId, startedAt, true, readAuthorizedCell,
          target => renderCall(call.result, call.input, target, failed));
      } else if (call) {
        renderCall(call.result, call.input, panel, failed);
        if (call.partial) {
          const meta = call.result._meta;
          if (!meta?.[archiveKey] && !meta?.['native-execution/job-archive'] && recordedId) {
            appendNativeResult(panel, recordedId, startedAt, false, readAuthorizedCell);
          } else if (!meta?.[archiveKey] && !meta?.['native-execution/job-archive']) {
            const notice = document.createElement('p');
            notice.textContent = 'Полный результат — в строке вызова.';
            panel.append(notice);
          }
        }
      }
      else if (state === 'deferred') {
        panel.textContent = 'Загружаю результат…';
        if (!tabRead) void readSelectedTab(tabKey, part, recordedId);
      }
      else if (state === 'pending') panel.textContent = 'Выполняется.';
      else if (state === 'unconfirmed') panel.textContent = 'Состояние вызова неизвестно. Проверьте строку вызова.';
      else if (state === 'cancelled') panel.textContent = 'Вызов отменён.';
      else if (recordedId) {
        appendNativeResult(panel, recordedId, startedAt, true, readAuthorizedCell);
      }
      else if (state === 'error') panel.append(failedOutputNotice());
      else panel.textContent = 'Код и результат доступны в строке вызова.';
    }
    if (readingCode) restoreCallCode(panel, readingCode);
    painted = {key:active, tabKey, state, source, input:sourceInput, partial, usesInput, failed, version, recordedId, startedAt,
      cellView, pendingNative};
    updateLaunchRow.get(panel)?.(launch);
  }

  function refresh() {
    const recent = batchGroups(result, batch).filter(group => !evicted.has(group.key));
    for (const group of recent.slice(0, Math.max(0, recent.length - batchGroupLimit))) {
      evicted.add(group.key);
    }
    groups = recent.slice(-batchGroupLimit).map(group => ({
      ...group, tabs:group.tabs.filter(entry => !closed.has(entry.key)),
    })).filter(group => group.tabs.length);
    for (const group of groups) restorePageLabel(group);
    const liveGroups = new Set(groups.map(group => group.key));
    for (const key of colors.keys()) {
      if (!liveGroups.has(key)) colors.delete(key);
    }
    for (const group of groups) {
      if (group.cell && !colors.has(group.key)) {
        colors.set(group.key, batchGroupColors.find(color => ![...colors.values()].includes(color)));
      }
    }
    entries = new Map(groups.flatMap(group => [
      ...(group.cell ? [[group.key, {key:group.key, label:'Код Code Mode · ' + group.tabs[0].label, cell:group.cell}]] : []),
      ...group.tabs.map(entry => [entry.key, entry]),
    ]));
    for (const [key,snapshot] of openedTabs) {
      const item=entries.get(key);
      if (!item || snapshot.key!==batch.tabKey || snapshot.part!==batch.deferredParts?.[item.index] ||
          snapshot.failed!==item.failed) openedTabs.delete(key);
    }
    for (const key of cellPages.keys()) {
      if (!entries.has(key)) cellPages.delete(key);
    }
    if (!entries.has(active)) {
      selectionPinned = false;
      active = [...entries.values()].find(entry => entry.index === (batch.selected ?? batch.current))?.key
        ?? groups.at(-1)?.tabs.at(-1)?.key;
    }
    const nextLayout = JSON.stringify(groups.map(group => [group.key,
      group.tabs.map(entry => [entry.key, entry.label, entry.failed])]));
    if (layout !== nextLayout) {
      const selectedButton = painted?.key === active && controls.get(active);
      // Keep a visible selection in view when calls arrive before it.
      // If the user scrolled it offscreen, leave the current range alone.
      const keepVisible = selectedButton && Math.abs(tabScrollDistance(selectedButton)) <= 0.5;
      layout = nextLayout;
      updateBar();
      if (keepVisible) revealTab(controls.get(active));
    }
    paint();
    return painted?.usesInput;
  }

  bar.addEventListener('wheel', event => {
    if (event.ctrlKey || event.deltaX || !event.deltaY || bar.scrollWidth <= bar.clientWidth) return;
    const units = event.deltaMode;
    const scale = units === WheelEvent.DOM_DELTA_LINE ? 20
      : units === WheelEvent.DOM_DELTA_PAGE ? bar.clientWidth : 1;
    const before = bar.scrollLeft;
    bar.scrollLeft += event.deltaY * scale;
    if (bar.scrollLeft !== before) event.preventDefault();
  }, {passive:false});

  bar.addEventListener('keydown', event => {
    const key = event.target.dataset.tab;
    if (!key || !entries.has(key)) return;
    const keys = [...entries.keys()];
    const index = keys.indexOf(key);
    if (event.key === 'Delete' && !entries.get(key).cell) close(key);
    else if (event.key === 'ArrowRight') choose(keys[(index + 1) % keys.length], true);
    else if (event.key === 'ArrowLeft') choose(keys[(index + keys.length - 1) % keys.length], true);
    else if (event.key === 'Home') choose(keys[0], true);
    else if (event.key === 'End') choose(keys.at(-1), true);
    else return;
    event.preventDefault();
  });

  return {
    get result() { return result; },
    showHistoryState,
    get waveId() { return batch.waveId; },
    disconnect() {
      lengthRead?.controller.abort();
      savedLengths.clear();
      stopTabRead();
      selectedSnapshot = undefined;
      openedTabs.clear();
      cellPages.clear();
    },
    revealActiveTab() {
      const button = controls.get(active);
      if (button) revealTab(button);
    },
    update(nextResult, nextInput, nextBatch) {
      // show_error asks to open the saved failure now, even if the user
      // previously selected a tab. A redraw or a passive watch must never
      // steal the selection back after that explicit request.
      const meta = nextResult?._meta;
      const rank = meta?.['native-execution/view-rank'];
      if (selectionPinned && meta?.['native-execution/is-error'] === true &&
          Object.hasOwn(meta, 'native-execution/failed-input') && Number.isFinite(rank) &&
          rank !== result?._meta?.['native-execution/view-rank']) selectionPinned = false;
      if ((result !== nextResult || batch?.selected !== nextBatch.selected) && !selectionPinned) active = undefined;
      const previous = new Map();
      if (Array.isArray(batch?.parts) && Array.isArray(nextBatch.parts) && nextBatch.waveId === batch.waveId) {
        for (const [index, call] of companions) {
          if (Number.isSafeInteger(call.version)) previous.set(batch.parts[index], call);
        }
        // An open tab keeps its existing DOM when a subsequent cell makes it historical.
        const current = entries.get(active);
        if (current && painted?.key === active && painted.state === 'current' && !painted.usesInput &&
            !result?._meta?.['native-execution/live-preview']) {
          const part = batch.parts[batch.current];
          if (Number.isSafeInteger(part)) previous.set(part, {version:part, result, input});
        }
      }
      companions = new Map(nextBatch.companions.map(call => {
        const prior = previous.get(nextBatch.parts?.[call.index]);
        // Keep the displayed source when another group sends the same snapshot.
        // A retry has a new version even when it occupies the same tab.
        return [call.index, prior && prior.version === call.version ? prior : call];
      }));
      // Only the selected tab can carry a local body forward across deferred updates.
      const activePart = batch?.parts?.[entries.get(active)?.index];
      const nextIndex = nextBatch.parts?.indexOf(activePart);
      const deferredVersion = nextBatch.deferredParts?.[nextIndex];
      const prior = previous.get(activePart);
      if (batch?.tabKey===nextBatch.tabKey && Number.isSafeInteger(deferredVersion) && prior?.version === deferredVersion) {
        selectedSnapshot = {key:nextBatch.tabKey, part:deferredVersion, call:prior};
      }
      result = nextResult;
      input = nextInput;
      batch = nextBatch;
      return refresh();
    },
  };
}

function renderBatch(result, input, batch, container) {
  let view = batchTabViews.get(container);
  if (!view) {
    view = createBatchTabs(container);
    batchTabViews.set(container, view);
  }
  return view.update(result, input, batch);
}

let tabViewportWidth = window.innerWidth;
window.addEventListener('resize', () => {
  const width = window.innerWidth;
  if (width === tabViewportWidth) return;
  tabViewportWidth = width;
  batchTabViews.get(root.firstElementChild)?.revealActiveTab();
});

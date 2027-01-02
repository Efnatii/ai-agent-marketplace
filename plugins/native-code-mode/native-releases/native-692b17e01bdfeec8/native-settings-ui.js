const settingsKey = 'native-execution/settings';
const codeHistoryKey = 'native-execution/code-mode-history';
const isCodeModePanel = document.documentElement.dataset.nativeView === 'code_mode';
const defaults = {default_format:'report', preview_lines:80, background_after_ms:1200};
const get = id => document.getElementById('native-' + id);
const form = get('prefs');
const saveButton = get('save');
const status = get('status');
const refresh = get('refresh');
const draft = () => ({default_format:get('format').value, preview_lines:Number(get('lines').value),
  background_after_ms:get('delay').valueAsNumber});
let saved = defaults;
let revision = 0;
let token;
let pending;
let conflict;
let showData = false;
let requestSequence = 0;
const historyRequests = new Map();
const historyPanel = get('code-history');
const historyList = get('code-history-list');
const historyStatus = get('code-history-status');
const historyMore = get('code-history-more');
const historyRefresh = get('code-history-refresh');
let historyBefore;
let historySegment;
let historyStarted = false;
let historyLatestRow;
let historyRows = [];
let historyRequestVersion = 0;
let listCursor;
let listWatcher;
let listVisible = false;
let listClosed = false;

function stopListWatch() {
  listWatcher?.abort();
  listWatcher = undefined;
}

async function followCellList() {
  if (!isCodeModePanel || listClosed || !listVisible || document.hidden || !historyPanel.open ||
      !token || !Number.isSafeInteger(listCursor) || historyRefresh.disabled || listWatcher) return;
  const watcher = new AbortController();
  listWatcher = watcher;
  try {
    while (!watcher.signal.aborted) {
      const {watch} = await requestCodeHistory({watch_after:listCursor}, watcher.signal);
      if (watcher.signal.aborted || !watch || watch.superseded) return;
      if (watch.changed) {
        listWatcher = undefined;
        if (!historyRefresh.disabled) await loadCodeHistory(true, true);
        return;
      }
      if (!Number.isSafeInteger(watch.cursor)) return;
      listCursor = watch.cursor;
    }
  } catch {
    // A closed or disconnected panel resumes on its next visible read.
  } finally {
    if (listWatcher === watcher) listWatcher = undefined;
  }
}

function requestCodeHistory(args, signal) {
  const id = 'native-code-history-' + ++requestSequence;
  return new Promise((resolve, reject) => {
    signal?.throwIfAborted();
    const finish = (callback, value) => {
      clearTimeout(timer);
      historyRequests.delete(id);
      signal?.removeEventListener('abort', abort);
      callback(value);
    };
    const abort = () => finish(reject, signal.reason);
    const timer = setTimeout(() => finish(reject, Error('Codex не ответил. Попробуйте обновить историю.')),
      args.watch_after === undefined ? 15000 : 30000);
    historyRequests.set(id, {
      resolve: value => finish(resolve, value),
      reject: error => finish(reject, error),
      timer,
    });
    signal?.addEventListener('abort', abort, {once:true});
    send({id, method:'tools/call', params:{name:'native_code_mode_history', arguments:{token, ...args}}});
  });
}

function finishCodeHistory(data) {
  const request = historyRequests.get(data.id);
  if (!request) return;
  const value = data.result?._meta?.[codeHistoryKey];
  if (value) request.resolve(value);
  else request.reject(Error(data.result?.content?.[0]?.text ?? 'История Code Mode недоступна.'));
}

function onOpenHistoryDetail(details, panel, args, render, signal) {
  let reading = false;
  details.addEventListener('toggle', async () => {
    if (!details.open || !token || reading || signal?.aborted) return;
    reading = true;
    panel.textContent = 'Загрузка…';
    try {
      const result = await requestCodeHistory(args, signal);
      if (!signal?.aborted) render(result, panel);
    } catch (error) {
      if (!signal?.aborted) panel.textContent = error.message;
    } finally {
      reading = false;
    }
  });
}

function onOpenDiagnostics(details, panel, args, render, signal) {
  onOpenHistoryDetail(details, panel, {diagnostics:true,...args}, ({diagnostics}, panel) => {
    if (diagnostics?.available) render(diagnostics, panel);
    else panel.textContent = 'Журнал диагностики недоступен.';
  }, signal);
}

function recordParagraph(text) {
  const paragraph = document.createElement('p');
  paragraph.textContent = text;
  return paragraph;
}

const recordTime = value => value ? new Date(value).toLocaleString('ru-RU') : '';

function contextRecord(label, {timestamp, turn} = {}) {
  const line = recordParagraph([label, recordTime(timestamp), turn && 'ход ' + turn.slice(-8)]
    .filter(Boolean).join(' · '));
  if (turn) line.title = turn;
  return line;
}

function renderChatContext({context}, panel) {
  const attachment = context.skillAttachment;
  const attachedText = document.createElement('details');
  if (attachment) {
    const heading = document.createElement('summary');
    heading.textContent = 'Приложенный текст навыка · ' + attachment.bytes.toLocaleString('ru-RU') + ' Б';
    attachedText.append(heading, recordParagraph(attachment.file), contextRecord('Запись в истории', attachment.source),
      recordParagraph('SHA-256 текста · ' + attachment.sha256));
  }
  if (context.state !== 'recorded') {
    panel.textContent = context.state === 'incomplete' ? 'Полный снимок за пределами доступной части журнала.'
      : 'Снимок инструментов и инструкций в журнале отсутствует.';
    if (attachment) panel.append(attachedText);
    return;
  }
  const records = [contextRecord('Последняя запись о составе', context)];
  if (context.latestTurn && context.latestTurn !== context.turn) {
    records.push(contextRecord('Последний ход журнала', {turn:context.latestTurn}));
  }
  if (context.tools) {
    const catalog = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = 'Каталог MCP (' + context.tools.length + ')';
    const names = document.createElement('ul');
    for (const name of context.tools) {
      const item = document.createElement('li');
      item.textContent = name.replace(/^mcp__/, '');
      names.append(item);
    }
    catalog.append(summary, names);
    records.push(catalog);
  } else {
    records.push(recordParagraph('Каталог MCP в этом снимке отсутствует.'));
  }

  if (context.builtins.includes('functions.exec')) records.push(recordParagraph('Code Mode · functions.exec'));
  const {instructions} = context;
  if (instructions) {
    const agents = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = 'Инструкции AGENTS.md · ' + instructions.bytes.toLocaleString('ru-RU') + ' Б';
    agents.append(title);
    if (instructions.directory) agents.append(recordParagraph(instructions.directory));
    agents.append(contextRecord('Текст в журнале', instructions.source));
    agents.append(recordParagraph('SHA-256 записи · ' + instructions.sha256));
    records.push(agents);
  } else {
    records.push(recordParagraph('Запись об инструкциях AGENTS.md отсутствует.'));
  }
  for (const skill of context.nativeSkills) {
    const details = document.createElement('details');
    const title = document.createElement('summary');
    title.textContent = skill.shown === true ? 'native-execution · показан в каталоге навыков'
      : skill.shown === false ? 'native-execution · скрыт в каталоге навыков'
        : 'native-execution · запись о навыке';
    details.append(title, recordParagraph(skill.file));
    if (skill.catalogSource) details.append(contextRecord('Запись в каталоге навыков', skill.catalogSource));
    if (skill.fingerprint) {
      if (skill.fingerprintSource?.timestamp !== skill.catalogSource?.timestamp) {
        details.append(contextRecord('Дата отпечатка', skill.fingerprintSource));
      }
      details.append(recordParagraph('Отпечаток из журнала ' + skill.fingerprint));
    }
    records.push(details);
  }
  if (!context.nativeSkills.length) records.push(recordParagraph('Запись о навыке native-execution отсутствует.'));
  if (attachment) records.push(attachedText);
  else if (context.nativeSkills.length) records.push(recordParagraph('В прочитанном фрагменте истории нет полного текста навыка.'));
  panel.replaceChildren(...records);
}

const chatContext = get('chat-context');
onOpenHistoryDetail(chatContext, get('chat-context-list'), {view:'context'}, renderChatContext);

function renderAgentRules(advice) {
  const panel = get('agents');
  const states = {
    add:['Добавить правила Native в AGENTS.md','В глобальном файле нет блока Native. Его можно добавить, сохранив остальные инструкции.'],
    update:['Обновить правила Native в AGENTS.md','Обнаружена прежняя редакция. Проверьте разницу перед заменой.'],
    review:['Сверить правила Native в AGENTS.md','Возможны свои правила, неполная разметка или проблема с чтением. Проверьте файл вручную.'],
    override:['Проверить AGENTS.override.md','В профиле есть AGENTS.override.md. Сначала сверьте действующие инструкции в нём.'],
    current:['AGENTS.md · правила Native актуальны','Блок в глобальном файле совпадает с рекомендацией. В проекте могут действовать дополнительные инструкции.'],
    unavailable:['AGENTS.md · шаблон недоступен','Проверьте целостность установки Native.']
  };
  if (!Object.hasOwn(states,advice?.state)) { panel.hidden = true; return; }
  const [title,detail] = states[advice.state];
  const text = typeof advice.block === 'string' ? advice.block : '';
  panel.hidden = false;
  panel.querySelector('summary').textContent = title;
  get('agents-state').textContent = detail;
  get('agents-next').hidden = !text || advice.state === 'current';
  const block = get('agents-block');
  block.hidden = !text;
  block.textContent = text;
  get('agents-copy-status').textContent = '';
  get('agents-copy').hidden = !text;
  get('agents-copy').onclick = async () => {
    const status = get('agents-copy-status');
    try {
      await navigator.clipboard.writeText(text);
      status.textContent = 'Скопировано. Файл не изменён.';
    } catch {
      block.focus({preventScroll:true});
      const selection = window.getSelection();
      if (selection) selection.selectAllChildren(block);
      status.textContent = 'Текст выделен. Скопируйте его с клавиатуры.';
    }
  };
}

function renderConnection(connection) {
  const status = get('connection');
  const {active, installed} = connection ?? {};
  const pending = installed && installed !== active;
  chatContext.querySelector('summary').textContent = 'Инструменты и инструкции чата' +
    (pending ? ' · Native ждёт переподключения' : '');
  status.hidden = !active;
  const page = document.querySelector('meta[name="native-widget-content-sha256"]')?.content;
  status.textContent = active ? 'Активный выпуск Native — ' + active +
    (pending ? '\nУстановлен выпуск ' + installed + '.' : '') +
    (page ? '\nВерсия страницы настроек · ' + page.slice(0, 12) : '') : '';
}

function cellContextPanel(cell, signal) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'Инструменты и инструкции на момент вызова';
  const panel = document.createElement('div');
  panel.className = 'native-records';
  panel.setAttribute('role','status');
  onOpenHistoryDetail(details, panel, {view:'context', ...cellAddress(cell)}, renderChatContext, signal);
  details.append(summary, panel);
  return details;
}

const fileChanges = get('file-changes');
const fileChangeList = get('file-changes-list');
const fileChangeStatus = get('file-changes-status');
const fileChangeMore = get('file-changes-more');
let fileChangesBefore;

function fileChangeDetail(entry, change, title) {
  const detail = document.createElement('details');
  const heading = document.createElement('summary');
  heading.textContent = title;
  const body = document.createElement('div');
  body.className = 'archive-body';
  const status = document.createElement('span');
  status.setAttribute('role', 'status');
  const more = document.createElement('button');
  more.type = 'button';
  more.hidden = true;
  body.append(status, more);
  detail.append(heading, body);
  let code;
  let offset = 0;
  const extension = /\.([\w+-]+)$/.exec(change.destination ?? change.file)?.[1]?.toLowerCase();
  const language = change.type === 'update' ? 'diff'
    : globalThis.hljs?.getLanguage(extension ?? '') ? extension : 'text';
  async function load() {
    if (!token || more.disabled || offset === undefined) return;
    more.disabled = true;
    status.textContent = 'Загрузка…';
    try {
      const {fileChange:page} = await requestCodeHistory({
        view:'file_changes', result:{position:entry.position, block:change.block, offset},
      });
      const label = change.type === 'update' ? 'Правка' : 'Содержимое';
      const panel = literalPanel(page.text, label, language);
      const part = panel.querySelector('code');
      if (code) code.append(...part.childNodes);
      else {
        code = part;
        body.prepend(panel);
      }
      offset = page.offset;
      more.hidden = offset === undefined;
      more.textContent = 'Показать продолжение';
      status.textContent = '';
    } catch (error) {
      status.textContent = error.message;
      more.textContent = 'Повторить';
      more.hidden = false;
    } finally {
      more.disabled = false;
    }
  }
  detail.addEventListener('toggle', () => { if (detail.open && !code) void load(); });
  more.addEventListener('click', () => void load());
  return detail;
}

function fileChangeEntry(entry) {
  const detail = document.createElement('details');
  const heading = document.createElement('summary');
  const statuses = {completed:'Применено', failed:'Ошибка правки', declined:'Правка отклонена',
    inProgress:'Правка выполнялась', unknown:'Исход правки неизвестен'};
  const path = entry.changes.length === 1 ? entry.changes[0].file.split(/[/\\]/u).at(-1)
    : 'Файлов ' + entry.changes.length;
  heading.textContent = [recordTime(entry.timestamp), statuses[entry.status], path].filter(Boolean).join(' · ');
  const list = document.createElement('ul');
  const changes = entry.status === 'completed' ? {add:'Создан', delete:'Удалён', update:'Изменён'}
    : {add:'Создание', delete:'Удаление', update:'Изменение'};
  for (const change of entry.changes) {
    const item = document.createElement('li');
    const title = changes[change.type] + ' · ' + change.file +
      (change.destination ? ' → ' + change.destination : '');
    if (change.block === undefined) item.textContent = title;
    else item.append(fileChangeDetail(entry, change, title));
    list.append(item);
  }
  detail.append(heading, list);
  return detail;
}

async function loadFileChanges(before) {
  if (fileChangeMore.disabled || !token) return;
  fileChangeMore.disabled = true;
  fileChangeStatus.textContent = 'Загрузка…';
  try {
    const {fileChanges:page} = await requestCodeHistory({view:'file_changes', ...(before !== undefined && {before})});
    if (before === undefined) fileChangeList.replaceChildren();
    fileChangeList.append(...page.entries.map(fileChangeEntry));
    fileChangesBefore = page.before;
    fileChangeMore.hidden = fileChangesBefore === undefined;
    fileChangeMore.textContent = 'Ранее';
    fileChangeStatus.textContent = fileChangeList.childElementCount ? ''
      : fileChangeMore.hidden ? 'В журнале нет штатных записей о правках.' : 'В этой части журнала правок нет.';
  } catch (error) {
    fileChangesBefore = before;
    fileChangeStatus.textContent = error.message;
    fileChangeMore.textContent = 'Повторить';
    fileChangeMore.hidden = false;
  } finally {
    fileChangeMore.disabled = false;
  }
}

fileChanges.addEventListener('toggle', () => {
  if (fileChanges.open) void loadFileChanges();
});
fileChangeMore.addEventListener('click', () => void loadFileChanges(fileChangesBefore));

const toolActivity = get('tool-activity');
const toolActivityOverview = get('tool-activity-overview');
const toolActivityList = get('tool-activity-list');
const toolActivityStatus = get('tool-activity-status');
const toolActivityMore = get('tool-activity-more');
let toolActivityBefore;

const routeNames = {
  'native/node':'Node.js',
  'native/python':'Native Python',
  'native/powershell':'Native PowerShell',
  'native/bun':'Native Bun',
  'native/other':'Другие вызовы Native',
  shell:'Оболочка Codex',
};
const routeName = route => routeNames[route] ?? ('MCP ' + route.replace(/^mcp\//u, ''));
const recordedCallName = ({route, tool}) => tool ? routeName(route) + ' · ' + tool : routeName(route);
const milliseconds = ms => ms < 1000 ? ms + ' мс'
  : (ms / 1000).toLocaleString('ru-RU', {maximumFractionDigits:3}) + ' с';

function describeOverlap({ms, calls, count = calls.length}, name = recordedCallName) {
  const names = calls.map(name);
  if (count > calls.length) names.push('ещё ' + (count - calls.length));
  return [count, milliseconds(ms), names.join(' / ')].join(' · ');
}

const toolOutcomes = {completed:'Ответ получен', failed:'Ошибка вызова', declined:'Отклонено',
  interrupted:'Прервано', inProgress:'Выполняется', unknown:'Исход неизвестен'};
const toolErrors = {execution_timeout:'Истекло время вызова', execution_reset:'Сброс сеанса',
  reference_error:'Имя не определено', type_error:'Ошибка типа', syntax_error:'Ошибка синтаксиса',
  approval_required:'Вызов остановлен политикой согласования', transport_closed:'Соединение с MCP закрыто'};
const jobOutcomes = {running:'Задача передана в фон', stopping:'Запрошена остановка', completed:'Задача завершена',
  failed:'Ошибка задачи', error:'Ошибка задачи', cancelled:'Задача отменена', timeout:'Истекло время задачи',
  no_matches:'Совпадений нет', unknown:'Итог задачи неизвестен'};

function toolActivityEntry(entry) {
  const item = document.createElement('li');
  const timing = entry.sessionTiming;
  const jobOutcome = entry.jobState === 'running' && timing?.dispatch === 'queued'
    ? 'В очереди сеанса' : jobOutcomes[entry.jobState];
  item.textContent = [
    recordTime(entry.timestamp), entry.title ?? entry.archive?.title, recordedCallName(entry),
    entry.direct ? 'Прямой вызов' : entry.inCell || entry.parentCell ? 'Вызов ячейки' : entry.nearCell ? 'За тот же период' : '',
    toolErrors[entry.error] ?? toolOutcomes[entry.status], jobOutcome,
    entry.exit === undefined ? '' : 'Код завершения ' + entry.exit,
    entry.durationMs === undefined ? '' : milliseconds(entry.durationMs),
  ].filter(Boolean).join(' · ');
  if (timing?.queued_ms || timing?.dispatch === 'not_dispatched') {
    const details = document.createElement('details');
    const text = ['Ожидание в очереди · ' + milliseconds(timing.queued_ms)];
    if (timing.dispatch === 'not_dispatched') text.push('Код не передан');
    if (timing.after_dispatch_ms !== undefined) {
      text.push('После передачи кода · ' + milliseconds(timing.after_dispatch_ms));
    }
    details.append(textOf('summary', '', 'Время сеанса'), textOf('p', '', text.join(' · ')));
    item.append(details);
  }
  if (entry.archive) {
    archivePanel(entry.archive, entry.archive, {container:item, includeSource:true});
  } else if (entry.invocation !== undefined) {
    item.append(recordedInvocationPanel(entry));
  } else if (entry.launch) {
    const details = document.createElement('details');
    details.append(textOf('summary','', 'Запущенные программы'), textOf('pre','',entry.launch));
    item.append(details);
  }
  if (entry.parentCell) appendCodeModeCell(entry.parentCell, item, requestCodeHistory);
  return item;
}

function describeMcpOmission({server, reason}) {
  const name = 'MCP ' + server;
  if (reason === 'startup_pending') return name + ' ещё подключался при выборе инструментов';
  if (reason === 'no_ready_client') return name + ' был пропущен — у Codex не было готового соединения';
  return name + ' не был готов к этому шагу';
}

function renderToolActivityOverview({overview, omissions, nativeReads, earlierNative}) {
  toolActivityOverview.replaceChildren();
  if (overview?.count) {
    const header = overview.count.toLocaleString('ru-RU') + ' вызовов по журналу';
    const dates = [recordTime(overview.first), recordTime(overview.last)].filter(Boolean).join(' — ');
    toolActivityOverview.append(recordParagraph([header, dates].filter(Boolean).join(' · ')));
    const list = document.createElement('ul');
    for (const {route, count, failed, declined} of overview.routes) {
      const item = document.createElement('li');
      item.textContent = [routeName(route) + ' · ' + count, failed && ('Ошибок ' + failed),
        declined && ('Отклонено ' + declined)].filter(Boolean).join(' · ');
      list.append(item);
    }
    toolActivityOverview.append(list);
    if (overview.incomplete) toolActivityOverview.append(recordParagraph('Сводка по последней части журнала.'));
    if (overview.overlap) {
      toolActivityOverview.append(recordParagraph('Одновременно в одном ходе · ' +
        describeOverlap(overview.overlap) + ' · ' + recordTime(overview.overlap.startedAtMs)));
    }
  }
  for (const event of omissions ?? []) {
    toolActivityOverview.append(recordParagraph(recordTime(event.timestamp_ms) + ' · ' + describeMcpOmission(event)));
  }
  if (earlierNative?.length) {
    const details = document.createElement('details');
    const list = document.createElement('ul');
    list.className = 'native-records';
    list.append(...earlierNative.map(toolActivityEntry));
    details.append(textOf('summary', '', 'Ранние вызовы Native без карточки'), list);
    toolActivityOverview.append(details);
  }
  if (nativeReads) {
    const details = document.createElement('details');
    const pages = document.createElement('div');
    renderNativeReads(pages, nativeReads, overview?.incomplete ? 'По последней части журнала.' : '');
    details.append(textOf('summary', '', 'Страницы вывода Native'), pages);
    toolActivityOverview.append(details);
  }
}

async function loadToolActivity(before) {
  if (!token || toolActivityMore.disabled) return;
  toolActivityMore.disabled = true;
  toolActivityStatus.textContent = 'Загрузка…';
  try {
    const {toolActivity:page} = await requestCodeHistory({view:'tool_activity', ...(before !== undefined && {before})});
    if (before === undefined) {
      disconnectHistoryOutput(toolActivityOverview);
      disconnectHistoryOutput(toolActivityList);
      renderToolActivityOverview(page);
      toolActivityList.replaceChildren();
    }
    toolActivityList.append(...page.entries.map(toolActivityEntry));
    toolActivityBefore = page.before;
    toolActivityMore.hidden = toolActivityBefore === undefined;
    toolActivityMore.textContent = 'Ранее';
    toolActivityStatus.textContent = toolActivityList.childElementCount ? ''
      : toolActivityMore.hidden ? 'В журнале нет записанных вызовов MCP и оболочки.' : 'В этой части журнала записанных вызовов нет.';
  } catch (error) {
    toolActivityBefore = before;
    toolActivityStatus.textContent = error.message;
    toolActivityMore.textContent = 'Повторить';
    toolActivityMore.hidden = false;
  } finally {
    toolActivityMore.disabled = false;
  }
}

toolActivity.addEventListener('toggle', () => {
  if (toolActivity.open) void loadToolActivity();
});
toolActivityMore.addEventListener('click', () => void loadToolActivity(toolActivityBefore));

onOpenDiagnostics(get('code-events'),get('code-events-list'),{},({events},panel) => {
  if (!events.length) {
    panel.textContent = 'В сохранённой части журнала нет записей об этих сбоях.';
    return;
  }
  const list = document.createElement('ul');
  const labels = {
    provider_limit:'Исчерпан лимит использования модели',
    turn_error:'Ход завершился ошибкой',
    compact_retry:'Повтор автоматического сжатия после обрыва',
    sampling_retry:'Повтор запроса модели после обрыва',
  };
  for (const event of events) {
    const item = document.createElement('li');
    const what = event.kind === 'mcp_not_ready' ? describeMcpOmission(event)
      : event.kind === 'sampling_retry' && event.http_status ? 'Повтор запроса модели'
      : event.kind === 'compact_retry' && event.http_status ? 'Повтор автоматического сжатия'
      : labels[event.kind];
    item.textContent = [
      recordTime(event.timestamp_ms),
      what,
      event.http_status && ('HTTP ' + event.http_status),
      event.attempt && ('попытка ' + event.attempt + ' из ' + event.max_attempts),
      event.turn && ('ход ' + event.turn.slice(-8)),
    ].filter(Boolean).join(' · ');
    if (event.turn) item.title = event.turn;
    list.append(item);
  }
  panel.replaceChildren(list);
});

function cellTimingPanel(cell, executionTime, signal) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  summary.textContent = 'Время вызова';
  const panel = document.createElement('div');
  panel.setAttribute('role','status');
  onOpenDiagnostics(details,panel,cellAddress(cell),({timing},panel) => {
    const values = [];
    if (timing?.tool) {
      const {total_ms, dispatch_ms, handler_ms} = timing.tool;
      values.push('Весь вызов ' + total_ms + ' мс', 'Перед запуском ' + dispatch_ms + ' мс', 'Обработка ' + handler_ms + ' мс');
    }
    if (timing?.host_ms !== undefined) values.push('Хост Code Mode ' + Math.round(timing.host_ms) + ' мс');
    panel.textContent = values.join(' · ') || 'Детали замера вызова отсутствуют в журнале.';
  }, signal);
  details.append(summary, executionTime, panel);
  return details;
}

const renderedCellOutputs = new WeakMap();

function createCellOutputBlock(block, mediaReader) {
  if (block.type === 'text') {
    const figure = archiveText(block.text, block.label, undefined, {partial:block.partial});
    const group = document.createElement('div');
    const field = foldOutput(figure);
    const path = localImagePath(block.fileUri);
    const link = hostOpensFiles && path && imageFileLink(block.fileUri);
    if (path && (block.label === 'Ссылка на ресурс' || block.label === 'Ресурс')) {
      // The URI and description are preserved, without covering up the thumbnail.
      if (link) group.append(link);
      const info = document.createElement('details');
      info.append(textOf('summary', '', link ? 'Адрес и описание' : path.split('\\').at(-1)), field);
      group.append(info);
    } else {
      group.append(field);
      if (link) group.append(link);
    }
    return group;
  }
  if (block.type === 'image' || block.type === 'audio') return recordedMedia(block);
  if (block.type === 'archive_media' && mediaReader) {
    return archivedMediaPanel(block, mediaReader.source, mediaReader.read);
  }
  if (block.type === 'native_page_reference' || block.type === 'native_report_reference') {
    const details = document.createElement('details');
    details.append(textOf('summary', '', block.label));
    details.addEventListener('toggle', () => {
      if (details.open && details.childElementCount === 1) {
        details.append(savedReferencePanel(block));
      } else if (!details.open && details.childElementCount > 1) {
        details.lastElementChild.remove();
      }
    });
    return details;
  }
  return textOf('div', '', 'Сохранённый блок доступен в журнале.');
}

function cellOutput(pane, parts, continuesText, mediaReader) {
  const blocks = [];
  for (const part of parts) {
    const last = blocks.at(-1);
    if (part.type === 'text' && part.append && last?.type === 'text' &&
        (!part.fileUri || part.fileUri === last.fileUri)) last.text += part.text;
    else blocks.push({...part});
  }
  const display = [];
  let text = '';
  function flushText(partial = false) {
    if (!text) return;
    display.push({type:'text', text, label:'Вывод', partial});
    text = '';
  }
  for (const [index, part] of blocks.entries()) {
    if (part.type === 'text') {
      const value = part.text;
      const partial = continuesText && index === blocks.length - 1;
      // A resource and its matching link can both carry the very same address.
      // Only coalesce that exact URI within this response, never adjacent filenames.
      const media = blocks[index + 1];
      if (part.label === 'Ресурс' && localImagePath(value) && media?.fileUri === value &&
          (media.type === 'image' || (media.type === 'archive_media' && media.mediaType === 'image'))) {
        flushText();
        const reference = blocks[index + 2];
        if (reference?.type !== 'text' || reference.fileUri !== value ||
            reference.label !== 'Ссылка на ресурс' || !reference.text.split(/\r?\n/).includes(value)) {
          display.push({type:'text',text:value,label:part.label,fileUri:value,partial});
        }
        continue;
      }
      if (part.label || part.fileUri || (partial && /^[ \t\r\n]*[\[{]/.test(value)) || outputLanguage(value) !== 'text') {
        flushText();
        display.push({type:'text', text:value, label:part.label ?? 'Вывод', partial, fileUri:part.fileUri});
      } else {
        if (text && value && !text.endsWith('\n') && !value.startsWith('\n')) text += '\n';
        text += value;
      }
    } else {
      flushText();
      display.push(part.type === 'archive_media' ? {...part, mediaReader}
        : {type:part.type, src:part.src, label:part.label, incomplete:part.incomplete, fileUri:part.fileUri});
    }
  }
  flushText(continuesText);

  // Only the unfinished end of the response changes when another page arrives.
  const previous = renderedCellOutputs.get(pane) ?? [];
  if (!previous.length || previous[0].element.parentNode !== pane) pane.replaceChildren();
  const current = display.map((block, index) => {
    const old = previous[index];
    const attached = old?.element.parentNode === pane;
    if (attached && old.type === block.type && old.text === block.text
        && old.label === block.label && old.partial === block.partial && old.src === block.src
        && old.fileUri === block.fileUri && old.mediaType === block.mediaType && old.mimeType === block.mimeType
        && old.incomplete === block.incomplete && old.mediaReader === block.mediaReader
        && old.block === block.block && old.length === block.length) return old;
    const element = createCellOutputBlock(block, mediaReader);
    if (attached) {
      recordedMediaViews.get(old.element)?.detach();
      codeModeCellReaders.get(old.element)?.();
      disconnectViewOutput(old.element);
      old.element.replaceWith(element);
    }
    else pane.append(element);
    return {...block, element};
  });
  for (const {element} of previous.slice(current.length)) {
    recordedMediaViews.get(element)?.detach();
    codeModeCellReaders.get(element)?.();
    disconnectViewOutput(element);
    element.remove();
  }
  renderedCellOutputs.set(pane, current);
  if (!current.length && parts.length) pane.textContent = 'Пустой результат.';
}

const historyDisclosures = new WeakMap();

function disconnectHistoryOutput(container) {
  for (const details of container.querySelectorAll('[data-code-history-view]')) {
    historyDisclosures.get(details)?.();
  }
  disconnectViewOutput(container);
}

function historyDisclosure(details, render, visible = () => true) {
  let mounted;
  function unmount() {
    if (!mounted) return;
    const {controller, body} = mounted;
    mounted = undefined;
    controller.abort();
    disconnectHistoryOutput(body);
    body.remove();
  }
  function sync() {
    if (!details.isConnected || !details.open || !visible()) {
      unmount();
      return;
    }
    if (mounted) return;
    const controller = new AbortController();
    const body = document.createElement('div');
    const refresh = render(body, controller.signal);
    mounted = {controller, body, refresh};
    details.append(body);
  }
  details.dataset.codeHistoryView = '';
  historyDisclosures.set(details, unmount);
  details.addEventListener('toggle', sync);
  return {sync, unmount, refresh:() => mounted?.refresh?.()};
}

function recordedInvocationPanel(entry) {
  const details = document.createElement('details');
  details.append(textOf('summary', '', entry.route === 'shell' ? 'Команда и вывод'
    : entry.serviceResult ? 'Сохранённый ответ' : 'Код и результат'));
  historyDisclosure(details, (body, signal) => mountRecordedInvocation(body, entry, signal));
  return details;
}

function mountRecordedInvocation(body, {invocation, segment, serviceResult, route, tool, launch:recordedLaunch}, signal) {
  const isCommand = route === 'shell';
  const isNative = tool?.startsWith('native_js/');
  const code = document.createElement('div');
  code.hidden = serviceResult === true;
  const launch = document.createElement('div');
  if (recordedLaunch) launch.append(textOf('pre', '', recordedLaunch));
  const output = document.createElement('div');
  output.setAttribute('aria-label', isCommand ? 'Сохранённый вывод команды'
    : serviceResult ? 'Сохранённый ответ MCP' : isNative ? 'Сохранённый вывод Native' : 'Результат вызова Node REPL');
  const recordedBlocks = document.createElement('div');
  // Text fields fold independently. Images, audio and archive controls stay reachable.
  output.append(recordedBlocks);
  const outputLimit = textOf('div', '', '');
  outputLimit.setAttribute('role', 'status');
  outputLimit.hidden = true;
  const volume = document.createElement('div');
  volume.hidden = true;
  const fileChanges = document.createElement('div');
  fileChanges.hidden = true;
  const status = document.createElement('div');
  status.setAttribute('role', 'status');
  const moreCode = textOf('button', '', 'Показать продолжение кода');
  const moreOutput = textOf('button', '', 'Показать продолжение результата');
  for (const button of [moreCode, moreOutput]) {
    button.type = 'button';
    button.hidden = true;
  }
  const parts = [];
  let source = '';
  let language = 'javascript';
  let offset, next;
  let loaded = false;
  let loading = false;

  function renderResult({presentation, failed}) {
    const body = presentation?.rawJob && document.createDocumentFragment();
    const extras = body && document.createElement('div');
    if (body && renderRecordedRawJob(presentation, parts, failed, body, extras)) {
      appendInvocationDetails({}, body, extras);
      disconnectHistoryOutput(output);
      output.replaceChildren(body);
    } else {
      cellOutput(recordedBlocks, parts, next?.offset > 0);
      if (!parts.length) recordedBlocks.textContent = 'Пустой результат.';
    }
    moreOutput.hidden = !next;
    moreOutput.textContent = 'Показать продолжение результата';
  }

  async function load(args = {}) {
    if (loading) return;
    loading = true;
    moreCode.disabled = moreOutput.disabled = true;
    status.textContent = 'Загрузка…';
    try {
      const data = await requestCodeHistory({invocation,segment,...args}, signal);
      if (signal.aborted) return;
      if (data.command) {
        const {executable, cwd, options = []} = data.command;
        language = data.command.language ?? 'text';
        const argv = [executable, ...options].map(argument =>
          argument && !/[\s"'\p{C}]/u.test(argument) ? argument : JSON.stringify(argument));
        launch.replaceChildren(
          ...(executable ? [textOf('div','', 'Программа · ' + argv.join(' '))] : []),
          ...(cwd ? [textOf('div','', 'Рабочая папка · ' + cwd)] : []));
      }
      if (data.native) {
        language = data.native.language;
        if (data.source === undefined && data.native.script) {
          code.replaceChildren(literalPanel(data.native.script, 'Файл', 'text'));
        }
      }
      if (data.source !== undefined) {
        source += data.source;
        offset = data.offset;
        foldCode(source, isCommand ? 'Команда' : 'Код', language, code);
        code.hidden = false;
        moreCode.hidden = offset === undefined;
      }
      if (data.fileChanges) {
        fileChanges.replaceChildren();
        appendTextDetail('Изменения на диске', () =>
          outputPanel(data.fileChanges, 'Пути', 'text', false, 'detail'), fileChanges);
        fileChanges.hidden = false;
      }
      if (data.result?.state === 'available') {
        const omission = recordedOmissionNotice(data.result);
        outputLimit.hidden = !omission;
        outputLimit.textContent = omission ?? '';
        if (data.result.recordedVolume) {
          renderRecordedVolume(volume, 'Ответ MCP в журнале', data.result.recordedVolume);
        }
        parts.push(...data.result.parts);
        next = data.result.next && {position:invocation,...data.result.next};
        renderResult(data.result);
      } else if (data.result?.state === 'missing') {
        recordedBlocks.textContent = 'В журнале нет текста результата.';
        moreOutput.hidden = true;
      }
      loaded = true;
      status.textContent = '';
    } catch (error) {
      if (signal.aborted) return;
      status.textContent = error.message;
      if (!loaded) {
        moreOutput.textContent = 'Повторить';
        moreOutput.hidden = false;
      }
    } finally {
      loading = false;
      moreCode.disabled = moreOutput.disabled = false;
    }
  }

  moreCode.addEventListener('click', () => void load({offset}));
  moreOutput.addEventListener('click', () => void load(next ? {result:next} : {}));
  body.append(code,moreCode,...(isCommand || recordedLaunch ? [launch] : []),
    outputLimit,volume,output,moreOutput,fileChanges,status);
  void load();
}

function renderNativeReads(panel, {sources, more}, heading) {
  const list = document.createElement('ul');
  list.className = 'native-records';
  const number = value => value.toLocaleString('ru-RU');
  for (const entry of sources) {
    const {kind, stream, block, blocks, unit, total, through, received, pages, failed, unrecorded, state, integrity} = entry;
    const source = kind === 'job' ? `Запуск ${entry.number} · ${stream}` : `Отчёт Node.js ${entry.number}`;
    const name = blocks > 1 ? `${source} · блок ${block + 1} из ${blocks}` : source;
    const units = unit === 'bytes' ? 'байт' : 'ед. UTF-16';
    const size = state === 'unknown' ? 'Объём не подтверждён'
      : `${number(received)}${total === undefined ? '' : ' из ' + number(total)} ${units}`;
    const outcome = integrity === 'mismatch' ? 'Расхождение в данных'
      : state === 'complete' ? 'Целиком' : state === 'partial' ? 'Частично' : undefined;
    const prefix = state === 'partial' && through !== received ?
      (through ? `Без пропусков до ${number(through)} ${units}` : 'Начало не получено') : undefined;
    const label = [name, outcome, size, pages ? `Страниц: ${number(pages)}` : '', prefix,
      integrity === 'verified' ? 'SHA-256 совпал' : '',
      failed ? `Ошибок чтения: ${number(failed)}` : '', unrecorded ? `Страниц без данных в журнале: ${number(unrecorded)}` : ''];
    list.append(textOf('li','',label.filter(Boolean).join(' · ')));
  }
  panel.replaceChildren(...(heading ? [recordParagraph(heading)] : []), list);
  if (more) panel.append(recordParagraph(`Ещё источников: ${number(more)}`));
}

function cellCallsPanel(cell, refreshResult, signal) {
  const details = document.createElement('details');
  const heading = 'Вызовы за тот же период';
  const summary = textOf('summary', '', cell.recordedCalls?.count ? 'Вызовы ячейки' : heading);
  const overview = document.createElement('div');
  const reads = document.createElement('div');
  reads.hidden = true;
  const list = document.createElement('ul');
  list.className = 'native-records';
  const status = document.createElement('div');
  status.setAttribute('role', 'status');
  const more = textOf('button', '', 'Ещё вызовы');
  more.type = 'button';
  more.hidden = true;
  const refresh = textOf('button', 'code-mode-control code-mode-refresh', '↻');
  refresh.type = 'button';
  refresh.title = 'Обновить вызовы';
  refresh.setAttribute('aria-label', refresh.title);
  refresh.hidden = true;
  let loaded = false;
  let before;
  async function loadCalls(append = false) {
    if (more.disabled) return;
    more.disabled = true;
    refresh.disabled = true;
    status.textContent = 'Загрузка…';
    try {
      const {cellCalls:page} = await requestCodeHistory({view:'cell_calls', ...cellAddress(cell),
        ...(append && before !== undefined && {before})}, signal);
      if (signal.aborted) return;
      if (!append) {
        const confirmed = page.overview?.confirmed;
        const scope = page.state === 'missing' || (confirmed && confirmed === page.overview?.count) ? 'Вызовы ячейки'
          : confirmed ? 'Вызовы ячейки и соседние' : heading;
        summary.textContent = page.untilBackground || page.afterBackground === 'waiting' ? 'Вызовы фоновой ячейки'
          : page.afterBackground === 'finished' ? scope + ' · включая фон' : scope;
        overview.replaceChildren();
        reads.replaceChildren();
        reads.hidden = true;
        disconnectHistoryOutput(list);
        list.replaceChildren();
        loaded = page.state === 'available' && !page.untilBackground && !['waiting', 'unconfirmed'].includes(page.afterBackground);
        refresh.hidden = loaded || page.state === 'unlinked' || Boolean(page.turnEnd);
      }
      if (page.overview?.count) {
        const {outcomes, overlap, cellOverlap, cellSerial, backgroundOverlap} = page.overview;
        const labels = {completed:'Ответов', failed:'Ошибок', declined:'Отклонено',
          interrupted:'Прервано', inProgress:'Выполняется', background:'Фоновых без подтверждённого итога',
          unknown:'Исход неизвестен'};
        const counts = Object.keys(labels).filter(key => outcomes[key]).map(key => labels[key] + ' ' + outcomes[key]);
        overview.replaceChildren(recordParagraph(counts.join(' · ')));
        const concurrent = cellOverlap ?? overlap;
        const includesShell = page.overview.routes?.some(group => group.route === 'shell');
        if (cellSerial && loaded) overview.append(recordParagraph(includesShell
          ? 'Вызовы шли последовательно.' : 'Вызовы MCP шли последовательно.'));
        const name = call => (call.title ?? recordedCallName(call)) + (call.direct ? ' (напрямую)' : '');
        if (concurrent) {
          const label = cellOverlap
            ? includesShell ? 'Параллельные вызовы в ячейке' : 'Параллельные вызовы MCP в ячейке'
            : 'Перекрытие за этот период';
          overview.append(recordParagraph(label + ' · ' + describeOverlap(concurrent, name)));
        }
        for (const run of backgroundOverlap ?? []) {
          const label = run.kind === 'mixed' ? 'Процессы и языковые сеансы' :
            run.kind === 'session' ? 'Языковые сеансы после отправки кода' : 'Процессы запуска в sandbox';
          overview.append(recordParagraph(label + ' · ' + describeOverlap(run, name)));
        }
      }
      if (page.nativeReads || page.otherNativeReads) {
        for (const [data, heading] of [
          [page.nativeReads, 'Страницы по журналу ячейки'],
          [page.otherNativeReads, 'Страницы без подтверждённой привязки к ячейке'],
        ]) {
          if (!data) continue;
          const section = document.createElement('div');
          renderNativeReads(section, data, heading);
          reads.append(section);
        }
        reads.hidden = false;
      }
      if (page.serviceReadLimit) {
        reads.append(recordParagraph('Сводка охватывает часть цепочек страниц. Ответы доступны в списке вызовов.'));
        reads.hidden = false;
      }
      if (page.serviceReads?.length) {
        const list = document.createElement('ul');
        list.className = 'native-records';
        const relationship = {cell:'В ячейке', direct:'Прямые вызовы', nearby:'Рядом с ячейкой'};
        const state = {terminal:'В журнале есть вся цепочка страниц',
          terminal_from_zero:'В журнале есть цепочка от курсора 0 до конца',
          terminal_without_start:'Конец получен, начало цепочки не подтверждено',
          missing_next:'Следующей страницы нет в журнале',
          ambiguous:'Связь между страницами неоднозначна', limited:'Достигнут предел сводки',
          lines_complete:'В журнале есть весь исходник', lines_missing:'В журнале есть пропуски'};
        for (const read of page.serviceReads) {
          const fields = [read.tool, relationship[read.relation]];
          if (read.source) fields.push(`${read.source} · рев. ${read.revision}`);
          if (read.symbol && read.symbol !== '<module>') fields.push(`${read.symbol} (${read.firstLine}–${read.lastLine})`);
          fields.push(`Страниц: ${read.pages}`);
          if (read.totalLines !== undefined) fields.push(`Строки: ${read.coveredLines} из ${read.totalLines}`);
          if (read.firstMissingLine !== undefined) fields.push(`Первый пропуск: строка ${read.firstMissingLine}`);
          fields.push(state[read.state]);
          const line = textOf('li', '', fields.filter(Boolean).join(' · '));
          if (read.sha) line.title = `SHA-256 ${read.sha}`;
          list.append(line);
        }
        reads.append(list);
        reads.hidden = false;
      }
      list.append(...page.entries.map(entry => toolActivityEntry({...entry, segment:cell.segment})));
      before = page.before;
      more.hidden = before === undefined;
      more.textContent = 'Ещё вызовы';
      status.textContent = page.turnEnd === 'aborted' ? 'Ход прерван. Результат ячейки не записан.'
        : page.turnEnd === 'completed' ? 'Ход завершён. Результат ячейки не записан.'
        : page.state === 'missing' ? 'Итога ячейки пока нет в журнале.'
        : list.childElementCount ? '' : page.state === 'available'
        ? 'Codex не записал вызовов MCP и оболочки между запуском и ответом ячейки.'
        : 'Codex не сохранил связь ячейки с ходом.';
      return page.state;
    } catch (error) {
      if (signal.aborted) return;
      status.textContent = error.message;
      more.textContent = 'Повторить';
      more.hidden = false;
    } finally {
      more.disabled = false;
      refresh.disabled = false;
    }
  }
  details.addEventListener('toggle', () => {
    if (details.open && !loaded) void loadCalls();
  });
  more.addEventListener('click', () => void loadCalls(before !== undefined));
  refresh.addEventListener('click', async () => {
    if (await loadCalls() === 'available') await refreshResult();
  });
  details.append(summary, overview, reads, list, status, more, refresh);
  return details;
}

const callCountPlural = new Intl.PluralRules('ru');
const callCountForms = {one:'вызов', few:'вызова', many:'вызовов', other:'вызова'};

function describeCell(summary, cell) {
  const date = new Date(cell.timestamp);
  const timestamp = Number.isFinite(date.valueOf()) ? date.toLocaleString('ru-RU') : undefined;
  const description = cell.titles?.join(' / ') || timestamp;
  const {count, failed} = cell.recordedCalls ?? {};
  const countLabel = count && count.toLocaleString('ru-RU') + ' ' + callCountForms[callCountPlural.select(count)];
  summary.textContent = ['Code Mode', description, countLabel].filter(Boolean).join(' · ');
  if (failed) summary.append(textOf('span', 'code-mode-cell-error', ' · Ошибок: ' + failed.toLocaleString('ru-RU')));
  const hint = [timestamp, count && 'Вызовы MCP, записанные для этой ячейки'].filter(Boolean).join(' · ');
  if (hint) summary.title = hint;
}

function cellAddress({cell, segment}) {
  return {cell, segment};
}

function sameCell(left, right) {
  return left && right && left.cell === right.cell && left.segment === right.segment;
}

function codeCell(cell, latest) {
  const details = document.createElement('details');
  const summary = document.createElement('summary');
  describeCell(summary, cell);
  details.append(summary);
  const disclosure = historyDisclosure(details, (body, signal) => mountCodeCell(body, cell, signal),
    () => historyPanel.open);
  details.open = latest;
  return {...cellAddress(cell), details, update:value => describeCell(summary, value), ...disclosure};
}

function mountCodeCell(body, cell, signal) {
  const pane = document.createElement('div');
  const hint = document.createElement('div');
  hint.setAttribute('role', 'status');
  hint.hidden = true;
  const more = document.createElement('button');
  more.type = 'button';
  more.textContent = 'Показать продолжение кода';
  more.hidden = true;
  const output = document.createElement('div');
  output.setAttribute('aria-label', 'Результат ячейки');
  const executionNotice = recordParagraph('');
  executionNotice.hidden = true;
  const executionTime = document.createElement('p');
  executionTime.hidden = true;
  const outputLimit = document.createElement('div');
  outputLimit.setAttribute('role', 'status');
  outputLimit.hidden = true;
  const volume = document.createElement('div');
  volume.hidden = true;
  const journalVolume = document.createElement('div');
  journalVolume.hidden = true;
  const outputMore = document.createElement('button');
  outputMore.type = 'button';
  outputMore.textContent = 'Показать продолжение результата';
  outputMore.hidden = true;
  const outputStatus = document.createElement('div');
  outputStatus.setAttribute('role', 'status');
  outputStatus.hidden = true;
  const responses = document.createElement('div');
  const earlierResponse = textOf('button', '', 'Предыдущий ответ');
  const laterResponse = textOf('button', '', 'Следующий ответ');
  earlierResponse.type = laterResponse.type = 'button';
  responses.append(earlierResponse, laterResponse);
  responses.hidden = true;
  let source = '';
  let offset = 0;
  let nextResult;
  let earlier;
  let later;
  let execution;
  let resultState;
  let resultPosition;
  let backgroundIdReused = false;
  let mediaReader;
  const parts = [];

  function renderResult(result, replace = false) {
    if (replace) {
      parts.length = 0;
      execution = result.execution;
      resultState = result.state;
      resultPosition = result.position;
      const {position, source:origin} = result;
      mediaReader = result.state === 'available' && {
        source:origin, read:async (cursor, signal) =>
          (await requestCodeHistory({...cellAddress(cell), result:{position, ...cursor}}, signal)).result,
      };
      earlier = result.earlier;
      later = result.later;
      backgroundIdReused = result.backgroundIdReused === true;
      output.setAttribute('aria-label', result.via === 'wait' ? 'Ответ ожидания ячейки' : 'Результат ячейки');
      earlierResponse.hidden = earlier === undefined;
      laterResponse.hidden = later === undefined;
      responses.hidden = earlierResponse.hidden && laterResponse.hidden;
      const elapsedMs = execution?.elapsedMs;
      executionTime.hidden = elapsedMs === undefined;
      const timingLabel = execution?.state === 'running' ? 'Время до ответа' : 'Время выполнения';
      executionTime.textContent = elapsedMs === undefined ? '' : timingLabel + ' · ' + milliseconds(elapsedMs);
      const notices = [];
      if (result.outputTokensBeforeTruncation !== undefined) {
        const tokens = result.outputTokensBeforeTruncation.toLocaleString('ru-RU');
        notices.push('До ограничения ответа для модели было около ' + tokens + ' токенов сохранённого текста.');
      }
      if (result.recordedSessionOutputLoss) notices.push('В журнале отмечены пропуски уже на этапе сбора вывода ячейки.');
      if (result.recordedOmission) notices.push('Исходная страница ответа недоступна.');
      if (result.textOverLimit || result.journalTextOverLimit) {
        notices.push('В журнале отмечено превышение лимита текста для модели.');
      }
      if (result.archiveUnavailable) notices.push('Исходный вывод ячейки недоступен.');
      if (result.archiveStatus === 'size_limit') notices.push('Архив ограничен по размеру.');
      if (result.archiveStatus === 'queue_limit') notices.push('Часть вывода не вошла в очередь архива.');
      if (result.archiveStatus === 'interrupted') notices.push('В архиве сохранилась часть вывода.');
      outputLimit.textContent = notices.join(' ');
      outputLimit.hidden = !notices.length;
      renderRecordedVolume(volume, origin === 'archive' ? 'Исходный вывод ячейки' : 'Вывод ячейки в журнале',
        result.recordedVolume);
      renderRecordedVolume(journalVolume, 'Ответ для модели в журнале', result.journalVolume);
    }
    if (result.state !== 'available') {
      executionNotice.hidden = true;
      nextResult = undefined;
      outputMore.hidden = true;
      disconnectViewOutput(output);
      output.textContent = {
        missing:'В журнале пока нет результата.',
        unlinked:'Запись запуска не содержит идентификатор хода.',
      }[result.state];
      return;
    }
    parts.push(...(result.executionHeader === true ? result.parts.slice(1) : result.parts));
    nextResult = result.next && {position:result.position, ...result.next};
    cellOutput(output, parts, nextResult?.offset > 0, mediaReader);
    let status = {
      failed:'Ошибка выполнения.',
      terminated:'Выполнение остановлено.',
      unconfirmed:'Итог выполнения ячейки неизвестен.',
    }[execution?.state];
    if (execution?.state === 'running') {
      status = 'Ячейка запущена в фоне. Итог неизвестен.';
      if (later !== undefined) status = 'На момент этого ответа ячейка выполнялась в фоне.';
      else if (backgroundIdReused) status = 'Этот идентификатор выдан другому запуску. Итог этого запуска неизвестен.';
    }
    executionNotice.textContent = status ?? '';
    executionNotice.hidden = !status;
    if (!status && !parts.length) output.textContent = 'Пустой результат.';
    outputMore.hidden = !nextResult;
  }

  async function loadResultPage(result, replace, changedOnly = false) {
    if ((!result && !replace) || outputMore.disabled) return;
    outputMore.disabled = earlierResponse.disabled = laterResponse.disabled = true;
    outputStatus.hidden = true;
    try {
      const {result:page} = await requestCodeHistory({...cellAddress(cell), result}, signal);
      if (signal.aborted) return;
      if (!replace && (page.state !== 'available' || page.position !== result.position || page.source !== result.source)) {
        throw Error('Не удалось дочитать этот результат.');
      }
      if (!changedOnly || page.state !== resultState || page.position !== resultPosition
          || (page.backgroundIdReused === true) !== backgroundIdReused) {
        renderResult(page, replace);
      }
    } catch (error) {
      if (signal.aborted) return;
      outputStatus.textContent = error.message;
      outputStatus.hidden = false;
    } finally {
      outputMore.disabled = earlierResponse.disabled = laterResponse.disabled = false;
    }
  }
  function refreshPendingResult() {
    if (later !== undefined || backgroundIdReused) return;
    if (resultState === 'missing' || execution?.state === 'running') {
      return loadResultPage(undefined, true, true);
    }
  }
  outputMore.addEventListener('click', () => void loadResultPage(nextResult));
  earlierResponse.addEventListener('click', () => void loadResultPage({position:earlier, block:0, offset:0}, true));
  laterResponse.addEventListener('click', () => void loadResultPage({position:later, block:0, offset:0}, true));

  async function loadSource() {
    if (more.disabled) return;
    more.disabled = true;
    hint.textContent = 'Загрузка…';
    hint.hidden = false;
    try {
      const result = await requestCodeHistory({...cellAddress(cell), offset}, signal);
      if (signal.aborted) return;
      source += result.source;
      offset = result.offset;
      foldCode(source, 'Код', 'javascript', pane);
      if (result.result && resultState === undefined) renderResult(result.result, true);
      more.textContent = 'Показать продолжение кода';
      hint.hidden = true;
    } catch (error) {
      if (signal.aborted) return;
      hint.textContent = error.message;
      more.textContent = 'Повторить';
    } finally {
      more.hidden = offset === undefined;
      more.disabled = false;
    }
  }
  more.addEventListener('click',loadSource);
  body.append(pane, hint, more, outputLimit, volume, journalVolume, executionNotice,
    output, outputStatus, outputMore, responses,
    cellCallsPanel(cell, () => loadResultPage(undefined, true), signal),
    cellTimingPanel(cell, executionTime, signal), cellContextPanel(cell, signal));
  void loadSource();
  return refreshPendingResult;
}

async function loadCodeHistory(reset, reopening = false, newLaunch = false) {
  if (!token || (historyRefresh.disabled && !newLaunch)) return;
  const version = ++historyRequestVersion;
  historyStarted = true;
  historyMore.disabled = historyRefresh.disabled = true;
  if (!reopening || !historyList.childElementCount) {
    historyStatus.textContent = 'Загрузка…';
    historyStatus.hidden = false;
  }
  try {
    const page = await requestCodeHistory(reset ? {} : {before:historyBefore, segment:historySegment});
    if (version !== historyRequestVersion) return;
    if (reset) listCursor = page.cursor;
    const latest = reset || !historyLatestRow
      ? page.cells.find(cell => !cell.onlyOpensPanel && (!cell.opensThisWidget || cell.recordedCalls))
      : undefined;
    if (reopening && sameCell(latest, historyLatestRow)) {
      for (const cell of page.cells) historyRows.find(row => sameCell(row,cell))?.update(cell);
      historyStatus.hidden = true;
      await historyLatestRow.refresh();
      return;
    }
    if (reset) {
      for (const row of historyRows) row.unmount();
      historyRows = [];
      historyList.replaceChildren();
    }
    const rows = page.cells.map(cell => codeCell(cell, cell === latest));
    if (reset || latest) historyLatestRow = rows.find(row => sameCell(row,latest));
    historyList.append(...rows.map(row => row.details));
    historyRows.push(...rows);
    for (const row of rows) row.sync();
    historyBefore = page.before;
    historySegment = page.beforeSegment;
    historyMore.hidden = historyBefore === undefined;
    historyStatus.hidden = historyList.childElementCount > 0;
    historyStatus.textContent = historyMore.hidden ? 'Ячеек Code Mode в журнале нет.' : 'В этой части журнала ячеек нет.';
  } catch (error) {
    if (version === historyRequestVersion) {
      if (reset) listCursor = undefined;
      historyStatus.textContent = error.message;
      historyStatus.hidden = false;
    }
  } finally {
    if (version === historyRequestVersion) {
      historyMore.disabled = historyRefresh.disabled = false;
      void followCellList();
    }
  }
}

historyPanel.addEventListener('toggle', () => {
  if (!historyPanel.open) {
    stopListWatch();
    for (const row of historyRows) {
      if (row !== historyLatestRow) row.details.open = false;
      row.unmount();
    }
    return;
  }
  historyLatestRow?.sync();
  if (!historyStarted) void loadCodeHistory(true);
  else if (document.documentElement.dataset.nativeView === 'code_mode') void loadCodeHistory(true, true);
});
historyMore.addEventListener('click', () => void loadCodeHistory(false));
historyRefresh.addEventListener('click', () => void loadCodeHistory(true));

const samples = {
  node: {
    name:'Node.js', language:'javascript',
    print: value => 'nodeRepl.write(' + JSON.stringify(value) + ');',
    json:'nodeRepl.write(JSON.stringify({ cabinet: "ГРЩ-667", sheets: 4 }));',
    empty:'const cabinet = "ГРЩ-667";',
    state:'nodeRepl.write(cabinet);',
    error:'throw new Error("Файл не найден");',
    job:'await new Promise(resolve => setTimeout(resolve, 3000));\nnodeRepl.write("Сверка завершена");',
    long:'for (let i = 1; i <= 480; i++) nodeRepl.write("Строка " + i);',
    image:'nodeRepl.write(lines.join("\\n"));\nawait nodeRepl.emitImage(previewPng);',
    program:'const { execFileSync } = await import("node:child_process");\nnodeRepl.write(execFileSync("rg.exe", ["-n", "--", "ГРЩ-667", "."], { encoding: "utf8" }));',
  },
  python: {
    name:'Python', language:'python',
    print:value => 'print(' + JSON.stringify(value) + ')',
    json:'import json\nprint(json.dumps({"cabinet": "ГРЩ-667", "sheets": 4}, ensure_ascii=False))',
    empty:'cabinet = "ГРЩ-667"',
    state:'print(cabinet)',
    error:'raise FileNotFoundError("Файл не найден")',
    job:'from time import sleep\nsleep(3)\nprint("Сверка завершена")',
    long:'for i in range(1, 481):\n    print(f"Строка {i}")',
    program:'from subprocess import run\nrun(["rg.exe", "-n", "--", "ГРЩ-667", "."], check=True)',
  },
  powershell: {
    name:'PowerShell', language:'powershell',
    print:value => (value.split('\n').map(line => "Write-Output '" + line.replaceAll("'", "''") + "'").join('\n')),
    json:'@{ cabinet = "ГРЩ-667"; sheets = 4 } | ConvertTo-Json -Compress',
    empty:'$cabinet = "ГРЩ-667"',
    state:'$cabinet',
    error:'throw "Файл не найден"',
    job:'Start-Sleep -Seconds 3\n"Сверка завершена"',
    long:'1..480 | ForEach-Object { "Строка $_" }',
    program:'& rg.exe -n -- "ГРЩ-667" .',
  },
  bun: {
    name:'Bun · TypeScript', language:'typescript',
    print:value => 'console.log(' + JSON.stringify(value) + ');',
    json:'const sheets: number = 4;\nconsole.log(JSON.stringify({ cabinet: "ГРЩ-667", sheets }));',
    empty:'const cabinet: string = "ГРЩ-667";',
    state:'console.log(cabinet);',
    error:'throw new Error("Файл не найден");',
    job:'Bun.sleep(3000).then(() => console.log("Сверка завершена"));',
    long:'for (let i: number = 1; i <= 480; i++) console.log("Строка " + i);',
    program:'const search = Bun.spawnSync(["rg.exe", "-n", "--", "ГРЩ-667", "."]);\nconsole.log(search.stdout.toString());',
  },
};
samples['bun-js'] = {
  ...samples.bun,
  name:'Bun · JavaScript', language:'javascript',
  json:'const sheets = 4;\nconsole.log(JSON.stringify({ cabinet: "ГРЩ-667", sheets }));',
  empty:'const cabinet = "ГРЩ-667";',
  long:'for (let i = 1; i <= 480; i++) console.log("Строка " + i);',
};

const scripts = {
  node: {executable:'node.exe', options:[], file:'check.mjs'},
  python: {executable:'python.exe', options:['-X', 'utf8', '-u'], file:'check.py'},
  powershell: {executable:'powershell.exe', options:['-NoLogo', '-NoProfile', '-NonInteractive', '-File'], file:'check.ps1'},
  bun: {executable:'bun.exe', options:['run'], file:'check.ts'},
  'bun-js': {executable:'bun.exe', options:['run'], file:'check.mjs'},
};

const jobId = '00000000-0000-4000-8000-000000000001';
const archiveId = 'report-00000000000000000000000000000001';
const rows = Array.from({length:480}, (_, i) => 'Строка ' + (i + 1) + ' · Сверка исходных данных');
const diff = '--- old.txt\n+++ new.txt\n@@ -1 +1 @@\n-Листов: 3\n+Листов: 4';
const xml = '<?xml version="1.0"?>\n<cabinet id="ГРЩ-667">\n  <sheets>4</sheets>\n</cabinet>';
const documentJson = JSON.stringify({cabinet:'ГРЩ-667', sheets:4});
const textBlock = text => ({type:'text', text});
const fence = (text, language) => '\x60\x60\x60' + language + '\n' + (text && !text.endsWith('\n') ? text + '\n' : text) + '\x60\x60\x60';
const byteLength = text => new TextEncoder().encode(text).length;
const scriptOutput = 'Сверка завершена\n';
const scriptStreamHashes = {
  stdout:'b5a90f3c0a3abdb8e81d4d1f610cbe2a82396e6e477340bd81f53cf126d8ade0',
  stderr:'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
};
const textOf = (element, className, value) => {
  const node = document.createElement(element);
  node.className = className;
  node.textContent = value;
  return node;
};
const resourceLink = (name, value) => ({type:'resource_link', name, mimeType:'application/json',
  uri:'data:application/json;base64,' + btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(value))))});
let previewImage;

function imageAttachment() {
  if (previewImage) return previewImage;
  const canvas = document.createElement('canvas');
  canvas.width = 220;
  canvas.height = 56;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#27313d';
  ctx.fillRect(0, 0, 220, 56);
  ctx.strokeStyle = '#93d8ac';
  ctx.lineWidth = 3;
  ctx.beginPath();
  [[10,42],[47,36],[84,39],[121,28],[158,26],[195,12],[210,14]].forEach(([x,y],i) => {
    if (i === 0) ctx.moveTo(x,y);
    else ctx.lineTo(x,y);
  });
  ctx.stroke();
  previewImage = {type:'image', mimeType:'image/png', data:canvas.toDataURL('image/png').split(',')[1]};
  return previewImage;
}

function example(runtime, scenario) {
  const sample = samples[runtime];
  switch (scenario) {
    case 'json': return {code:sample.json, out:documentJson, report:'cabinet: ГРЩ-667\nsheets: 4', language:'json'};
    case 'diff': return {code:sample.print(diff), out:diff, language:'diff'};
    case 'xml': return {code:sample.print(xml), out:xml, language:'xml'};
    case 'long': return {code:sample.long, out:rows.join('\n'), long:true};
    case 'image': return {code:samples.node.image, out:rows.join('\n'), long:true, image:true};
    case 'error': return {code:sample.error, out:'Файл не найден', failed:true};
    case 'empty': return {code:sample.empty, out:''};
    case 'state': return {code:sample.state, out:'ГРЩ-667'};
    case 'program': return {code:sample.program, out:'spec.txt:12:ГРЩ-667', launch:'rg.exe -n -- "ГРЩ-667" . · код 0'};
    case 'script': {
      const {executable, options, file} = scripts[runtime];
      const launchCwd = 'C:\\';
      const code = ["& '" + executable + "'", ...options, "'" + file + "'"].join(' ');
      return {code, out:scriptOutput.trimEnd(), sourceLanguage:'powershell', file,
        launch:'«' + executable + '» · папка запуска «' + launchCwd + '» · код завершения 0',
        raw:{content:[textBlock('Запуск завершён.')], structuredContent:{
          state:'completed', job_id:jobId, executable, args:[...options, file],
          launch_cwd:launchCwd, exit_code:0, signal:null, elapsed_ms:120,
          streams:{
            stdout:{bytes:byteLength(scriptOutput),sha256:scriptStreamHashes.stdout},
            stderr:{bytes:0,sha256:scriptStreamHashes.stderr},
          },
          stdout:{encoding:'utf8',text:scriptOutput},
        }}};
    }
    case 'background': return {code:sample.job, out:'', job:true, state:'running'};
    case 'completed': return {code:sample.job, out:'Сверка завершена', job:true, state:'completed'};
    case 'cancelled': return {code:sample.job, out:'', job:true, state:'cancelled', failed:true};
    default: {
      const out = 'Файл проверен.\nНайдено 4 листа.\nРазмеры совпадают.';
      return {code:sample.print(out), out};
    }
  }
}

function renderSample(runtime, scenario, format, options, nested = false) {
  const sample = samples[runtime];
  const isBun = runtime === 'bun' || runtime === 'bun-js';
  const languageArg = isBun ? 'bun' : runtime;
  const run = example(runtime, scenario);
  const source = fence(run.code, run.sourceLanguage ?? sample.language);
  const snippet = run.long ? rows.slice(0, options.preview_lines).join('\n') : run.out;
  const language = run.language ?? 'text';
  const title = get('case').selectedOptions[0].textContent;
  const elements = [];
  if (!nested) {
    elements.push(textOf('div','native-preview-title','Пример · ' + title));
    if (scenario === 'image') elements.push(textOf('div','native-preview-note','PNG возвращает Node.js.'));
  }
  const text = (run.state === 'running'
    ? 'Продолжается в фоне. Запуск «' + jobId + '».'
    : run.state === 'cancelled' ? 'Запуск отменён.' : '');
  const original = run.raw ?? (run.job && runtime !== 'node' ? {
    content:[textBlock(text || 'Запуск завершён.')], structuredContent:{
      state:run.state, job_id:jobId, exit_code:run.state === 'completed' ? 0 : null,
      ...(run.out && {stdout:{encoding:'utf8',text:run.out + '\n'}}),
    },
  } : {content:run.out || text ? [textBlock(run.out || text)] : []});
  if (run.failed) original.isError = true;
  const images = run.image ? [imageAttachment()] : [];
  original.content.push(...images);
  const shown = snippet || text || 'Нет вывода.';
  const notice = run.long ? 'Показано ' + options.preview_lines + ' из ' + rows.length + ' строк.' : '';
  const links = run.long
    ? [resourceLink('native-js-report-reference.json',
      {format:'native-result-json-v1',report_id:archiveId,bytes:byteLength(JSON.stringify(original))})]
    : run.job && runtime !== 'node' ? [resourceLink('native-job.json', original.structuredContent)] : [];
  if (run.job && !nested) {
    const delay = runtime === 'node' ? 'yield_time_ms ячейки Code Mode' : options.background_after_ms + ' мс';
    elements.push(textOf('div','native-preview-note','Ожидание до фонового выполнения · ' + delay));
  }
  const sourceShown = !run.job || run.state === 'running' || format === 'raw';
  let result;
  if (format === 'raw_view') {
    result = {content:[...(sourceShown ? [textBlock(source)] : []),
      textBlock(fence(shown, language)), ...images, ...links,
      ...(notice ? [textBlock(notice)] : [])], ...(run.failed && {isError:true})};
  } else if (format === 'raw') {
    result = original;
  } else {
    result = {content:[textBlock([sourceShown ? source : '',run.report || shown,notice,
      run.launch].filter(Boolean).join('\n\n')), ...images, ...links], ...(run.failed && {isError:true})};
  }
  const args = {title, ...(get('view').value !== 'default' && {output_format:format})};
  if (runtime !== 'node') args.language = languageArg;
  if (isBun) args.source_type = sample.language;
  if (scenario === 'script') {
    if (runtime !== 'bun-js') delete args.language;
    delete args.source_type;
    args.script_path = run.file;
  } else args.code = run.code;
  if (run.job && run.state !== 'running' && runtime !== 'node') {
    delete args.code;
    delete args.language;
    delete args.source_type;
    args.job_id = jobId;
    if (run.state === 'cancelled') args.action = 'cancel';
  }

  if (showData) {
    const tool = !args.job_id ? 'js' : args.action === 'cancel' ? 'exec_job' : 'exec_wait';
    const safeResult = {...result, content:result.content.map(block => block.type === 'image'
      ? {type:block.type,mimeType:block.mimeType} : block)};
    const data = {tool:'native_js/' + tool, arguments:args, result:safeResult};
    elements.push(literalPanel(JSON.stringify(data, null, 4), 'MCP', 'json'));
    if (format !== 'raw' && run.long) {
      elements.push(textOf('p','native-preview-note','Полный вывод читается из архива. Превью показывает только начало.'));
    }
    return elements;
  }

  const panel = document.createElement('div');
  const extras = document.createElement('div');
  extras.className = 'call-details';
  // The card retains the launch source even when the wait or cancel request only contains a job ID.
  panel.append(sourcePanel(run.code, 'Код', run.sourceLanguage ?? sample.language));
  const output = renderOutput({text:snippet, language, status:text, partial:run.long}, original, 'Нет вывода.',
    panel, extras);
  appendAttachments([...images, ...links, ...(notice ? [textBlock(notice)] : [])], true,
    undefined, output, undefined, panel, extras);
  if (run.launch) appendTextDetail('Запуски', () => outputPanel(run.launch, 'Запуски', 'text', false, 'detail'), extras);
  if (extras.childElementCount) appendDetails('Дополнительно', extras, panel).className = 'call-detail-group';
  return [...elements, ...panel.childNodes];
}

function preview() {
  const options = draft();
  const choice = get('view').value;
  const format = choice === 'default' ? options.default_format : choice;
  const scenario = get('case').value;
  const runtime = scenario === 'image' ? 'node' : get('language').value;
  root.setAttribute('aria-label',showData ? 'Данные вызова' : 'Предпросмотр карточки');
  if (scenario === 'batch') {
    const cells = [
      ['node','json','Сверить состав'],
      ['python','text','Проверить листы'],
    ];
    const items = cells.map(([runtime, example, label]) => {
      const detail = document.createElement('details');
      detail.open = true;
      detail.append(textOf('summary','native-preview-title',label), ...renderSample(runtime, example, format, options, true));
      return detail;
    });
    root.replaceChildren(textOf('div','native-preview-note','Пример дочерних вызовов штатного Code Mode.'), ...items);
  } else root.replaceChildren(...renderSample(runtime, scenario, format, options));
}

function controls() {
  const changed = Object.keys(defaults).some(field => draft()[field] !== saved[field]);
  saveButton.disabled = !token || !changed || !!pending || !!conflict || !form.checkValidity();
  refresh.hidden = !conflict;
}

function setForm(values) {
  get('format').value = values.default_format;
  get('lines').value = values.preview_lines;
  get('delay').value = values.background_after_ms;
  controls();
  preview();
}

function accept(values) {
  saved = {...values};
  revision = values.revision;
  conflict = undefined;
  setForm(values);
}

function renderRecentArchives(entries) {
  const section = get('archives');
  const list = get('archive-list');
  list.replaceChildren();
  for (const entry of entries ?? []) {
    archivePanel(entry, entry, {container:list,caption:entry.title,includeSource:true});
  }
  section.hidden = list.childElementCount === 0;
}

form.addEventListener('input', () => { controls(); preview(); });
get('defaults').addEventListener('click', () => setForm(defaults));
refresh.addEventListener('click', () => {
  if (conflict) accept(conflict);
  status.textContent = 'Загружены сохранённые значения.';
});
for (const id of ['language','case','view']) get(id).addEventListener('change', preview);
for (const [id, value] of [['card', false], ['data', true]]) {
  get(id).addEventListener('click', () => {
    showData = value;
    get('card').setAttribute('aria-pressed',String(!value));
    get('data').setAttribute('aria-pressed',String(value));
    preview();
  });
}

function savePreferences() {
  if (saveButton.disabled) return;
  const id = 'native-save-' + ++requestSequence;
  const timer = setTimeout(() => {
    pending = undefined;
    status.textContent = 'Codex не подтвердил запись. Откройте настройки заново, чтобы проверить результат.';
    controls();
  },15000);
  pending = {id, timer};
  controls();
  status.textContent = 'Сохраняю…';
  send({id,method:'tools/call',params:{name:'native_settings_save',arguments:{token,revision,...draft()}}});
}
saveButton.addEventListener('click',savePreferences);
form.addEventListener('submit',event => {
  event.preventDefault();
  savePreferences();
});

if (host !== window) {
  let tearingDown = false;
  window.addEventListener('message', ({source, data}) => {
    if (source !== host || data?.jsonrpc !== '2.0') return;
    if (data.method === 'ui/resource-teardown' && data.id != null) {
      tearingDown = true;
      listClosed = true;
      stopListWatch();
      listObserver?.disconnect();
      sizeObserver.disconnect();
      cancelAnimationFrame(sizeFrame);
      clearTimeout(pending?.timer);
      disconnectHistoryOutput(document.body);
      for (const request of historyRequests.values()) clearTimeout(request.timer);
      historyRequests.clear();
      send({id:data.id,result:{}});
      return;
    }
    if (tearingDown) return;
    if (data.id === 'native-settings-init' && data.result) {
      updateFileCapability(data.result);
      send({method:'ui/notifications/initialized'});
    }
    if (data.method === 'ui/notifications/tool-result') {
      const values = data.params?._meta?.[settingsKey];
      if (!values) {
        status.textContent = isCodeModePanel ? 'Контекст чата недоступен.'
          : 'Codex открыл предпросмотр. Для сохранения повторно вызовите «Настройки Native».';
        return;
      }
      const newLaunch = token !== values.token;
      if (newLaunch) {
        stopListWatch();
        listCursor = undefined;
      }
      token = values.token;
      historyPanel.hidden = !token;
      toolActivity.hidden = !token;
      if (values.view === 'code_mode') {
        document.documentElement.dataset.nativeView = values.view;
        historyPanel.closest('[data-native-settings]').setAttribute('aria-label','Code Mode');
        historyPanel.querySelector('summary').textContent = 'Code Mode · последняя ячейка';
        historyPanel.after(toolActivity);
        root.replaceChildren();
        status.textContent = token ? '' : 'Откройте виджет Code Mode из чата.';
        if (token) {
          if (newLaunch || (historyPanel.open && !historyStarted)) {
            void loadCodeHistory(true, false, newLaunch);
          }
          historyPanel.open = true;
        }
        return;
      }
      chatContext.hidden = !token;
      renderConnection(values.connection);
      renderAgentRules(values.agentRules);
      fileChanges.hidden = !token;
      accept(values);
      renderRecentArchives(data.params._meta['native-execution/recent-raw']);
      status.textContent = values.error ?? (token ? '' : 'Для сохранения откройте настройки из чата.');
    }
    finishCodeHistory(data);
    if (!pending || data.id !== pending.id) return;
    clearTimeout(pending.timer);
    pending = undefined;
    const values = data.result?._meta?.[settingsKey];
    if (data.error || data.result?.isError || !values) {
      conflict = values;
      status.textContent = data.result?.content?.find(block => block.type === 'text')?.text ??
        'Codex не подтвердил запись. Проверьте значения в новой панели.';
    } else {
      accept(values);
      status.textContent = 'Сохранено в профиле Native.';
    }
    controls();
  });
  send({id:'native-settings-init',method:'ui/initialize',params:{protocolVersion:'2026-01-26',
    appInfo:{name:document.title,version:'1.0.0'},appCapabilities:{}}});
  let measuredSize, reportedSize, sizeFrame;
  function scheduleSizeReport() {
    if (tearingDown || !measuredSize || document.hidden || sizeFrame !== undefined) return;
    sizeFrame = requestAnimationFrame(() => {
      sizeFrame = undefined;
      if (document.hidden) return;
      const {width, height} = measuredSize;
      if (width === reportedSize?.width && height === reportedSize?.height) return;
      reportedSize = measuredSize;
      send({method:'ui/notifications/size-changed',params:{width,height}});
    });
  }
  const sizeObserver = new ResizeObserver(([entry]) => {
    const {width, height} = entry.contentRect;
    measuredSize = {width:Math.round(width),height:Math.ceil(height)};
    scheduleSizeReport();
  });
  const listObserver = isCodeModePanel ? new IntersectionObserver(([entry]) => {
    listVisible = entry.isIntersecting;
    if (listVisible) void followCellList();
    else stopListWatch();
  }) : undefined;
  listObserver?.observe(historyPanel);
  if (isCodeModePanel) document.addEventListener('visibilitychange', () => {
    if (document.hidden) stopListWatch();
    else void followCellList();
  });
  sizeObserver.observe(document.body);
  document.addEventListener('visibilitychange',scheduleSizeReport);
} else status.textContent = isCodeModePanel ? 'Откройте виджет Code Mode из чата.'
  : 'Предпросмотр. Сохранение доступно в Codex App.';
if (!isCodeModePanel) {
  controls();
  preview();
}

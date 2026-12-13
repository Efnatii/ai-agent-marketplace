// Visible MCP calls return a single report. Only explicit automation gets structuredContent.
export const operations = {
  search: "Поиск", search_link: "Ссылка на поиск", suggest: "Поисковые подсказки",
  capabilities: "Возможности поиска", refresh_accounts: "Обновление аккаунтов",
  read_saved_page: "Разбор сохранённой страницы",
};

const modes = {
  web: "Сайты", images: "Картинки", videos: "Видео", news: "Новости", maps: "Карты",
  shopping: "Покупки", scholar: "Академия", patents: "Патенты", lens: "Google Lens",
  reverse_image: "Поиск по изображению", ai_mode: "AI Mode", ai_overview: "Обзор ИИ",
};
const access = {
  hidden: "Без открытия вкладки", visible: "В активной вкладке", direct: "Напрямую",
  auto: "Автоматически",
};
const refreshNotes = {
  empty: "В этом профиле нет распознанных аккаунтов. Проверьте вход в браузере.",
  failed: "Не удалось обновить список. Проверьте вход в профиле браузера и повторите обновление.",
  pending: "Обновление ещё идёт.", switch_required: "Подтвердите выбор аккаунта в меню Яндекс ID.",
  profile_page: "Браузер не открыл вкладку профиля. Откройте панель браузера и обновите список.",
  profile_ui: "На странице Яндекса не удалось определить активный аккаунт.",
  blocked: "Яндекс просит пройти проверку в браузере.",
};
const bridgeNotes = {
  ready: "Подключён", extension_disconnected: "Расширение отключено",
  bridge_unavailable: "Не отвечает", multiple_extensions: "Подключено несколько профилей",
};
const filterLabels = {
  author:"автор", year_from:"год от", year_to:"год до включительно",
  required_words:"обязательные слова", word_forms:"точные словоформы",
  exact: "точная фраза", exclude: "исключить", any_of: "любой вариант", title: "заголовок",
  in_url: "слово в адресе", site: "сайт", file_type: "формат", language: "язык", region: "регион",
  country: "страна", host: "хост", domain: "домен", url_prefix: "начало адреса", before: "до", after: "после",
  image_color: "цвет", image_size: "размер", image_orientation: "ориентация", video_duration: "длительность",
  inventor: "изобретатель", assignee: "правообладатель",
};
const labels = {
  large:"крупные", medium:"средние", horizontal:"горизонтальная", vertical:"вертикальная", square:"квадратная",
  short:"короткие", long:"длинные", blue:"синий", red:"красный", yellow:"жёлтый", green:"зелёный",
  white:"белый", black:"чёрный", gray:"серый", orange:"оранжевый", purple:"фиолетовый", pink:"розовый", brown:"коричневый",
};
const compact = value => String(value ?? "").replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069\s]+/gu, " ").trim();
const safe = value => compact(value).replace(/[\\[\]\x60<>]/gu, "\\$&");
function cleanURL(url) {
  // Keep the address copyable in clients which present the report as plain text.
  return url.href.replace(/(?:%[89a-f][a-f0-9])+/giu, part => {
    try { return decodeURIComponent(part); } catch { return part; }
  }).replace(/\(/gu, "%28").replace(/\)/gu, "%29");
}
function address(value) {
  try {
    const url = new URL(value);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return null;
    return url;
  } catch { return null; }
}
function link(label, url) {
  if (!url) return safe(label);
  return "[" + safe(label) + "](" + cleanURL(url) + ")";
}
function plural(count, one, few, many) {
  const d = count % 10;
  return count + " " + (count % 100 >= 11 && count % 100 <= 14 ? many : d === 1 ? one : d >= 2 && d <= 4 ? few : many);
}
function needsReload(loaded, bundled) {
  const valid = v => typeof v === "string" && /^\d+(?:\.\d+){0,3}$/u.test(v);
  if (!valid(loaded) || !valid(bundled)) return false;
  const a = loaded.split(".").map(Number), b = bundled.split(".").map(Number);
  for (let i=0; i<4; i++) {
    const delta = (b[i] ?? 0) - (a[i] ?? 0);
    if (delta) return delta > 0;
  }
  return false;
}

function slots(ids, selected) {
  if (!ids?.length) return "Аккаунты не найдены";
  return ids.map(i => "№" + i + (i === selected ? " (выбран)" : "")).join(", ");
}
function filters(args) {
  const applied = [];
  for (const [field, title] of Object.entries(filterLabels)) {
    const value = args[field];
    if (value === undefined) continue;
    if (field === "year_from" && args.year_to) {
      applied.push("год публикации — " + (value === args.year_to ? value : value + "–" + args.year_to));
      continue;
    }
    if (field === "year_to" && args.year_from) continue;
    const rendered = Array.isArray(value) ? value.join(field === "any_of" ? " или " : ", ") : field === "file_type" ? value.toUpperCase() :
      /^(?:image_|video_)/u.test(field) ? labels[value] ?? value : value;
    applied.push(title + " — " + safe(rendered));
  }
  if (args.page > 1) applied.push("страница " + args.page);
  return applied.length ? "Условия поиска  ·  " + applied.join(" · ") : "";
}
function card(row, index, seen, mode) {
  const site = address(row.url), image = address(row.image_url), source = address(row.source_url);
  const sourceOnly = mode === "web" && !site && source;
  const target = sourceOnly ? null : site ?? image ?? source ?? address(row.thumbnail_url);
  const name = compact(row.title) || target?.hostname || "Материал";
  const details = [row.publication_number, row.publisher, row.publication_date ?? row.date, row.duration, row.merchant, row.price,
    row.width && row.height ? row.width + " × " + row.height : null, row.authors, row.inventor, row.assignee]
    .filter(Boolean).map(safe);
  const host = target?.hostname.replace(/^www\./u, "");
  if (sourceOnly) details.unshift("Только сайт — " + link(source.hostname, source));
  if (host && host !== name && target.hostname !== name && !row.publisher && !row.merchant) details.unshift(host);
  if (image && site) details.push(link("Оригинал", image));
  const thumb = address(row.thumbnail_url);
  if (!image && thumb && site && site.href !== thumb.href) details.push(link("Превью", thumb));
  const lines = [(index + 1) + ". " + (row.merchant && !site ? safe(name) : link(name, target))];
  if (details.length) lines.push("   " + details.join(" · "));
  const snippet = compact(row.snippet);
  if (snippet && snippet !== name && !seen.has(snippet)) {
    seen.add(snippet);
    lines.push("   " + safe(snippet.length > 300 ? snippet.slice(0, 297) + "…" : snippet));
  }
  return lines.join("\n");
}

export function searchReport(tool, provider, args, data) {
  const google = provider === "google-search";
  const brand = google ? "Google" : "Яндекс";
  const modeName = key => key === "chat" ? (google ? "Gemini" : "Алиса") :
    key === "ai_overview" && !google ? "Быстрый ответ ИИ" : modes[key];
  const mode = modeName(data.mode ?? args.mode ?? "web");
  const originalTitle = tool === "search" ? mode : operations[tool];
  const heading = compact(args.report_title) || originalTitle;
  const route = data.source === "saved_html" ? "Сохранённая страница" : data.ai_mode_bridge === "imagegen" ?
    "AI Mode через ImageGen" : access[data.visibility] ?? (data.source === "direct" ? access.direct : null);
  const parts = [safe(heading)];
  const append = value => {
    if (value && !parts.some(p => p.toLowerCase().includes(value.toLowerCase()))) parts.push(value);
  };
  append(brand);
  if (tool === "search") append(mode);
  if (data.ai_mode_bridge === "imagegen") append("через ImageGen");
  else if (data.source !== "saved_html" || !/сохран[её]н/iu.test(heading)) append(route);
  const lines = [parts.join(" · ")];
  if (typeof args.comment === "string" && compact(args.comment) && compact(args.comment) !== heading) {
    lines.push(safe(args.comment));
  }
  const query = compact(data.query);
  if (query && query !== heading && !["chat", "ai_mode", "lens", "reverse_image"].includes(data.mode)) {
    lines.push("Запрос — " + safe(query));
  }
  const applied = data.status === "invalid_arguments" ? "" : filters(args);
  if (applied) lines.push(applied);
  if (data.search_modes) {
    const bridge = data.bridge ?? {};
    const key = data.account_parameter;
    const inventory = data.search_modes.map(modeName).filter(Boolean);
    const available = data.browser_optional_modes.map(modeName).filter(Boolean);
    lines.push("", "Подключение");
    if (data.plugin_version) lines.push("• Версия плагина — " + data.plugin_version);
    lines.push("• Мост — " + (bridgeNotes[bridge.status] ?? "Состояние неизвестно").toLowerCase());
    if (bridge.extension_version) lines.push("• Сейчас в браузере — расширение " + bridge.extension_version);
    lines.push(
      "• " + (bridge[key + "s"]?.length ? (google && !Number.isInteger(bridge[key]) ?
        "Сохранённые аккаунты, выбор не подтверждён — " : "Аккаунты — ") : "") + slots(bridge[key + "s"], bridge[key]),
      "• По умолчанию — " + (access[bridge.default_visibility] ?? "Автоматически").toLowerCase());
    const reader = !google && bridge.profile_reader_version;
    if (reader) lines.push("• Модуль Яндекс ID — " + reader);
    if (!google && refreshNotes[bridge.yandex_refresh]) lines.push(refreshNotes[bridge.yandex_refresh]);
    if (google && data.ai_mode_dialogue) lines.push("• В режиме ИИ можно продолжить диалог через поисковый мост.");
    if (bridge.status === "ready" && needsReload(bridge.extension_version, data.bundled_extension_version)) {
      lines.push("", "Обновление", "Расширение " + data.bundled_extension_version +
        " ещё не загружено. Обновите копию через node setup.mjs --install. Перезагрузите «Поисковый мост Codex» в списке расширений браузера.");
    } else if (reader && bridge.extension_version && reader !== bridge.extension_version) {
      lines.push("Версии расширения и модуля Яндекс ID различаются. Перезагрузите расширение.");
    }
    if (bridge.status === "multiple_extensions") {
      lines.push("Оставьте «Принимать запросы Codex» включённым только в одном профиле.");
    }
    if (data.package_root) {
      lines.push("", "Настройка · Node.js " + data.node_version,
        "Выполните команды в папке плагина", data.package_root,
        "1. node setup.mjs --check проверит файлы и команды без обращения к поисковику.",
        "2. node setup.mjs --install подготовит постоянную папку расширения. Загрузите её как распакованное расширение в одном профиле.",
        "3. node setup.mjs --connect проверит подключение браузера.",
        "У Google и Яндекса общий мост. Для поиска напрямую расширение не требуется.");
    } else if (bridge.status !== "ready") {
      lines.push("Для настройки вызовите capabilities с setup=true. Для поиска без расширения выберите direct.");
    }
    lines.push("", "Поиск через браузер", inventory.join(" · "), "", "Без аккаунта и расширения",
      "Подсказки, поисковые ссылки и разбор сохранённых страниц.",
      "Прямые запросы зависят от того, отдаёт ли сайт карточки без входа.", available.join(" · "));
    return lines.join("\n");
  }
  if (tool === "refresh_accounts" && data.refresh_status) {
    const switched = args.yandex_account !== undefined && data.current_account === args.yandex_account;
    lines.push("", data.refresh_status === "ok" ? (switched ? "Выбран Яндекс ID №" + data.current_account : "Список обновлён") :
      google && data.refresh_status === "blocked" ? "Google просит пройти проверку в браузере." :
      !google && data.visibility==="hidden" && ["profile_page","profile_ui"].includes(data.refresh_status) ?
      "Не удалось прочитать Яндекс ID без вкладки. Откройте Яндекс ID в этом профиле или явно выберите видимый режим." :
      refreshNotes[data.refresh_status] ?? "Обновление не завершено.");
    if (data.tab_check?.created===0 && data.tab_check?.new_tabs===0) lines.push("Новых вкладок не было.");
    if (data.accounts?.length) lines.push((data.refresh_status !== "ok" ? "Последний сохранённый список — " : "") +
      slots(data.accounts, google && data.refresh_status !== "ok" ? undefined : data.current_account));
    return lines.join("\n");
  }
  if (tool === "search_link" && data.status === "ok") {
    lines.push("", link("Открыть поиск · " + mode, address(data.search_url)));
    return lines.join("\n");
  }
  const results = data.results ?? [];
  if (data.status !== "ok") {
    const message = data.status === "direct_unavailable" && ["chat","ai_mode"].includes(data.mode) ?
      "Для ответа нужен браузерный мост. Выберите активную вкладку или скрытый режим." :
      (data.message || "Не удалось получить выдачу.").replaceAll("search_url", "ссылку на поиск");
    lines.push("", safe(message));
    if (!google && data.mode==="chat" && data.visibility==="visible" &&
        ["chat_input_unavailable","chat_send_unconfirmed","chat_response_timeout"].includes(data.status)) {
      lines.push("Оставьте панель браузера Codex открытой до ответа Алисы. Проверьте беседу перед повтором.");
    }
    if (tool === "search" && !results.length && !data.answer && data.search_url && data.mode !== "chat") {
      lines.push("Подтверждённых результатов нет. Ниже ссылка на сам запрос.");
    }
    if (data.search_url) lines.push(link(data.mode === "chat" ? "Открыть чат · " + mode : "Открыть поиск",address(data.search_url)));
  } else {
    if (data.answer) lines.push("", "Ответ", data.answer.trim());
    if (results.length) {
      const count = data.answer ? plural(results.length, "источник", "источника", "источников") :
        tool === "suggest" ? plural(results.length, "подсказка", "подсказки", "подсказок") :
        plural(results.length, "результат", "результата", "результатов");
      lines.push("", count);
      if (tool === "suggest") {
        for (const row of results) lines.push("• " + safe(row.title));
      } else {
        const seen = new Set();
        lines.push(results.map((row,i)=>card(row,i,seen,data.mode ?? args.mode)).join("\n\n"));
      }
    } else if (data.answer && data.mode !== "chat" && !data.conversation_id) lines.push("", "В ответе нет ссылок на источники.");
  }
  const notes = [];
  if (data.news_fallback) {
    notes.push(data.status==="ok" ? "Лента новостей недоступна. Ссылки получены из раздела новостей Google." :
      "Лента и публичная страница новостей не дали выдачу. Для отрисовки страницы выберите поиск через мост.");
  }
  if (data.mode === "images" && results.some(r => !r.image_url && !r.thumbnail_url)) {
    notes.push("У части карточек есть только ссылка на страницу. Прямой адрес картинки и превью получить не удалось.");
  }
  if (args.video_duration && results.some(r => !r.duration)) {
    notes.push("Фильтр длительности передан Google. На части карточек время не указано.");
  }
  if (data.status === "ok" && data.document_checks?.length) {
    const fields = {title:"заголовок",url:"адрес",author:"строку авторов",year:"год публикации",words:"слова в заголовке или фрагменте"};
    const checked = new Intl.ListFormat("ru").format(data.document_checks.map(k=>fields[k]));
    notes.push("В каждой карточке проверил " + checked + ".");
  }
  if (data.content_check) {
    const label=data.content_check==="pdf"?"сигнатуру PDF":"условия в тексте найденных страниц";
    notes.push("Проверил " + label + ". Прочитано документов — " + data.checked_documents +
      ". Показано подтверждённых — " + results.length + ".");
  } else if (data.status === "ok" && data.mode === "web" && results.length &&
      (args.exact || args.exclude || args.required_words || args.word_forms)) {
    notes.push("Полный текст страниц не проверялся.");
  }
  if (tool === "search" && data.mode === "web" && data.status === "ok" && results.length) {
    const docs = new Set(results.map(r=>address(r.url)?.href).filter(Boolean));
    if (docs.size < results.length || (args.limit > 1 && docs.size < args.limit)) {
      notes.push("Разных ссылок на документы — " + docs.size + ".");
    }
  }
  if (data.mode === "shopping") {
    const listing = results.find(row => !row.url && row.merchant && row.source_url);
    if (listing) notes.push(link("Выдача Google Покупок", address(listing.source_url)) +
      ". Для товаров без ссылки Google показал цену и магазин, но не дал прямой адрес предложения.");
  }
  if (tool === "search" && data.mode === "web" && results.length > 1 && !data.answer &&
      results.every(r=>r.url) && new Set(results.map(r=>address(r.url)?.hostname)).size === 1) {
    const host = address(results[0].url)?.hostname;
    if (host) notes.push("Все ссылки ведут на " + host + ".");
  }
  if (data.status === "ok" && ["chat", "ai_mode"].includes(data.mode) && !data.conversation_id) {
    notes.push("Сервис не вернул код для следующего вопроса.");
  }
  if (data.tab_check?.created === 0 && data.tab_check?.new_tabs === 0) notes.push("Новых вкладок не было.");
  else if (data.tab_check?.created || data.tab_check?.new_tabs) notes.push("Во время запроса браузер зарегистрировал новые вкладки.");
  const account = data.google_account ?? data.yandex_account;
  if (account !== undefined && data.account_verified) notes.push(google ? "Подтверждён аккаунт №" + account + "." :
    "Метка в выдаче совпала с профилем Яндекса №" + account + ".");
  else if (args.google_account !== undefined || args.yandex_account !== undefined) {
    if (data.status === "ok") notes.push("Запрошен аккаунт №" + (args.google_account ?? args.yandex_account) +
      ". На странице не удалось подтвердить профиль.");
  }
  if (data.format_check) notes.push("Формат проверен по адресам оригиналов.");
  if (data.orientation_verified === false) notes.push("На странице нет размеров для проверки ориентации всех картинок.");
  if (notes.length) lines.push("", notes.join(" "));
  if (data.conversation_id) lines.push("Код беседы для продолжения — " + data.conversation_id);
  return lines.join("\n");
}

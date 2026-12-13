import { createInterface } from "node:readline";
import { open } from "node:fs/promises";
import { isAbsolute } from "node:path";
import { fileURLToPath } from "node:url";
import { directSearch, parsePage, suggestions } from "./direct.mjs";
import { checkBodyArgs, verifyResults, withDocumentDefaults } from "./documents.mjs";
import { bridgeHealth, bridgeSearch } from "./bridge-client.mjs";
import { maxGoogleAccount, searchVisibilities } from "./bridge-contract.mjs";
import { operations, searchReport } from "./report.mjs";
import extension from "./extension/manifest.json" with { type: "json" };
const version = "1.13.0";
// Only a separately launched test process may expose machine-readable results.
// In the desktop app a structured result creates a second, visible JSON panel.
const testProtocol = process.env.CODEX_SEARCH_TEST_PROTOCOL === "1";
const displayHint = "В Code Mode сохраните результат в r и выведите только text(r.content[0].text) один раз. Не печатайте объект r, JSON или дополнительные поля.";

const guidance = {
  imagegen_unavailable: "Не удалось подключиться к расширению Google AI Mode для ImageGen.",
  imagegen_unconfirmed: "Служба не подтвердила получение ответа. Проверьте историю перед повторной отправкой.",
  imagegen_visibility_required: "В настройках выбран конкретный способ открытия. Для этого моста нужна автоматика.",
  shopping_unavailable: "Google показал справку о покупках. Карточек товаров в ответе нет.",
  account_update_required: "Для выбора Яндекс ID обновите расширение «Поисковый мост Codex» до версии 1.6.0 или новее.",
  filter_unconfirmed: "В выдаче не найдено изображений с подтверждаемым форматом или ориентацией.",
  document_filter_unconfirmed: "Поисковик вернул карточки, но ни одна не подтверждает заданные ограничения. Упростите фильтры или откройте следующую страницу.",
  javascript_required: "В публичном ответе нет карточек. Страница требует JavaScript. Для отрисовки нужен мост.",
  blocked: "Поисковик требует проверки. Откройте search_url в своём браузере.",
  consent_required: "Поисковик ожидает согласия в браузере. Откройте search_url.",
  sign_in_required: "Режим требует входа в аккаунт. Откройте search_url.",
  no_results: "Поисковик сообщил, что результатов нет.",
  yandex_account_unavailable: "Обновите список аккаунтов Яндекса в меню моста.",
  google_account_mismatch: "Аккаунт на странице Google отличается от выбранного. Обновите список в расширении.",
  region_unavailable: "Сервис недоступен в регионе подключённого браузера.",
  chat_send_unavailable: "Поле заполнено, но кнопка отправки недоступна.",
  chat_send_unconfirmed: "Чат не подтвердил отправку. Перед повтором проверьте историю диалога.",
  chat_write_failed: "Редактор чата не принял текст. Сообщение не отправлено.",
  chat_draft_present: "В чате есть черновик. Его содержимое сохранено, сообщение не отправлено.",
  yandex_switch_required: "В меню моста выберите профиль Яндекса и подтвердите вход в Яндекс ID.",
  conversation_unavailable: "Диалог недоступен для этого профиля. Начните новый чат.",
  chat_input_unavailable: "Поле или кнопка отправки чата недоступны.",
  chat_response_timeout: "Ответ вовремя не появился. Проверьте историю беседы перед повторной отправкой.",
  ai_answer_unavailable: "Поисковик не показал готовый ответ ИИ на этот запрос.",
  hidden_render_unavailable: "Не удалось загрузить страницу без вкладки. Откройте сайт в подключённом браузере. Если он уже открыт, проверьте доступ к сервису.",
  direct_unavailable: "Публичная страница не вернула данные для этого режима.",
  direct_timeout: "Публичная страница не ответила за отведённое время.",
  bridge_unavailable: "Мост не отвечает. Попросите показать настройку плагина или вызовите capabilities с setup=true. Для прямого поиска выберите direct.",
  extension_disconnected: "Служба работает. Подключите «Поисковый мост Codex» в выбранном браузере. Вызов capabilities с setup=true покажет папку и команды установки.",
  multiple_extensions: "Оставьте приём запросов включённым в одном профиле браузера.",
  bridge_timeout: "Браузерный мост не вернул результат в отведённое время.",
  bridge_busy: "В очереди браузерного моста слишком много запросов.",
  browser_tab_denied: "Браузер не открыл вкладку. Откройте панель браузера в этом чате и повторите поиск.",
  background_tab_unsupported: "Этот браузер требует активную вкладку. В режиме hidden запрос не открыт.",
  hidden_parser_unavailable: "В этом профиле браузера недоступен разбор выдачи в режиме hidden.",
  google_account_unavailable: "Указанный аккаунт отсутствует в пуле расширения. Обновите список аккаунтов в браузере.",
  unavailable: "Публичная страница поиска не открылась. Доступна ссылка search_url.",
  layout_unrecognized: "Страница открылась, но выдачу этого вида не удалось распознать.",
  saved_page_error: "Укажите доступный локальный HTML-файл выдачи размером до 6 МБ.",
};
export const choice = (values, description) => ({ type: "string", enum: values, description });
export const text = (maxLength, description, pattern) => ({
  type: "string", minLength: 1, maxLength, description, ...(pattern ? { pattern } : {}),
});

export function selectImages(output, args) {
  if (output.status !== "ok" || args.mode !== "images" || !(args.file_type || args.image_orientation)) return output;
  const wanted = args.file_type?.toLowerCase().replace(/^jpeg$/u, "jpg");
  const results = output.results.filter(row => {
    if (wanted) {
      let original;
      try { original = new URL(row.image_url); } catch { return false; }
      const format = original.pathname.match(/\.(png|jpe?g|gif)$/iu)?.[1].toLowerCase().replace(/^jpeg$/u, "jpg");
      if (format !== wanted) return false;
    }
    if (args.image_orientation && row.width > 0 && row.height > 0) {
      const actual = row.width === row.height ? "square" : row.width > row.height ? "horizontal" : "vertical";
      if (actual !== args.image_orientation) return false;
    }
    return true;
  }).slice(0, args.limit);
  return { ...output, results, status: results.length ? "ok" : "filter_unconfirmed",
    ...(wanted ? { format_check: "original_url_extension" } : {}),
    ...(args.image_orientation ? { orientation_verified: results.length > 0 &&
      results.every(row => row.width > 0 && row.height > 0) } : {}) };
}

const normalize = value => String(value ?? "").normalize("NFKC").replace(/\s+/gu," ").trim().toLowerCase();
function readablePath(value) {
  try { return decodeURI(value); } catch { return value; }
}

function documentChecks(args) {
  const checks = [];
  if (args.mode !== "web" && args.mode !== "scholar") return checks;
  if (args.title) checks.push("title");
  if (args.mode === "web") {
    if (!args.verify_content && (args.word_forms || args.required_words)) checks.push("words");
    if (args.host || args.site || args.domain || args.url_prefix || args.in_url) checks.push("url");
  } else {
    if (args.author) checks.push("author");
    if (args.year_from || args.year_to) checks.push("year");
  }
  return checks;
}

function includesWord(text, word) {
  const escaped = normalize(word).replace(/[.*+?^\x24{}()|[\]\\]/gu,"\\$&");
  return new RegExp("(^|[^\\p{L}\\p{M}\\p{N}])" + escaped + "(?=$|[^\\p{L}\\p{M}\\p{N}])","u").test(text);
}

// Check only attributes exposed in the card. Body text can be absent from a search snippet.
export function selectDocuments(output, args) {
  const checks = documentChecks(args);
  if (!checks.length || output.status !== "ok") return output;
  const results = output.results.filter(row => {
    if (args.title && !normalize(row.title).includes(normalize(args.title))) return false;
    if (checks.includes("url")) {
      try {
        const url = new URL(row.url || row.source_url);
        if (!["http:","https:"].includes(url.protocol) || url.username || url.password) return false;
        const host = url.hostname.replace(/\.$/u,"");
        if (args.host && host !== normalize(args.host)) return false;
        const scope = normalize(args.site ?? args.domain);
        if (scope && host !== scope && !host.endsWith("." + scope)) return false;
        if (args.in_url || args.url_prefix) {
          if (!row.url) return false;
          const path = readablePath(url.pathname + url.search);
          if (args.in_url && !normalize(host + path).includes(normalize(readablePath(args.in_url)))) return false;
          if (args.url_prefix) {
            const prefix = new URL("https://" + args.url_prefix);
            if (host !== prefix.hostname || !path.startsWith(readablePath(prefix.pathname + prefix.search))) return false;
          }
        }
      } catch { return false; }
    }
    if (checks.includes("words")) {
      const summary = normalize([row.title,row.snippet].filter(Boolean).join(" "));
      const terms = [...(args.word_forms ?? []), ...(args.required_words ?? [])];
      if (!terms.every(term => includesWord(summary,term))) return false;
    }
    if (checks.includes("author")) {
      const byline = normalize(row.authors).split(/\s+[-–—]\s+/u)[0];
      if (!includesWord(byline,args.author)) return false;
    }
    if (checks.includes("year")) {
      const years = [...String(row.authors ?? "").matchAll(/\b(1[5-9]\d{2}|20\d{2}|21\d{2})\b/gu)];
      const year = Number(years.at(-1)?.[0]);
      if (!year || year < (args.year_from ?? 1500) || year > (args.year_to ?? 2199)) return false;
    }
    return true;
  }).slice(0,args.limit);
  return { ...output, results, status:results.length ? "ok" : "document_filter_unconfirmed",
    document_checks:checks };
}

// Adjacent citation chips have no whitespace in textContent. Split only whole
// tokens made up of labels that match actual source hosts on this response.
export function selectYandexOverview(output, limit) {
  if (output.status !== "ok" || !Array.isArray(output.results)) return output;
  const results = output.results.slice(0, limit);
  if (!output.answer) return { ...output, results };
  const labels = new Set();
  for (const {title, url} of output.results) {
    if (typeof title !== "string" || !title.includes(".")) continue;
    try {
      const host = new URL(url).hostname;
      const name = title.replace(/\*$/u, "").toLowerCase();
      if (name === host || name === host.replace(/^www\./u, "")) labels.add(title);
    } catch { /* No matching hostname. */ }
  }
  const names = [...labels].sort((a,b) => b.length - a.length);
  // The rendered widget repeats its sources after the rating control. Remove
  // only a complete list, keeping the provider's notices and any body text.
  const body = output.answer.replace(
    / Оценить ответ (\d{1,2}) источник(?:а|ов)? (.+?) ((?:\*РКН: .+? )?ИИ может ошибаться — проверяйте важное\.)(?: Подробнее)?$/u,
    (footer, count, list, notices) => {
      const entries = list.split(" ");
      if (entries.length !== Number(count) || !entries.every(item => labels.has(item))) return footer;
      return "\n\n" + notices;
    });
  const answer = body.replace(/(\S+)( ?)/gu, (match, token, space, offset) => {
    const parts = [];
    for (let at = 0; at < token.length;) {
      const label = names.find(name => token.startsWith(name, at));
      if (!label) return match;
      parts.push(label);
      at += label.length;
    }
    if (parts.length < 2) return match;
    const paragraph = space && /[А-ЯЁA-Z]/u.test(body[offset + match.length] ?? "");
    return "(" + parts.join(", ") + ")" + (paragraph ? "\n\n" : space);
  });
  return { ...output, results, answer };
}

// A single Maps listing can link to its reviews, gallery and prices. These
// actions must never occupy additional places in the result list.
export function selectYandexPlaces(output, limit) {
  if (output.status !== "ok") return output;
  const places = new Map();
  for (const row of output.results) {
    let url;
    try { url = new URL(row.url); } catch { continue; }
    if (!row.title?.trim() || url.protocol !== "https:" || url.port || url.username || url.password ||
        !/^(?:www\.)?yandex\.(?:ru|com)$/iu.test(url.hostname)) continue;
    const id = url.pathname.match(/^\/maps\/org\/(?:[^/]+\/)?(\d+)\/?$/u)?.[1];
    if (!id || places.has(id)) continue;
    places.set(id, row);
    if (places.size >= limit) break;
  }
  const results = [...places.values()];
  return { ...output, results, status: results.length ? "ok" : "layout_unrecognized" };
}

export function excludeShoppingHelp(output, args={}) {
  if (output.status !== "ok") return output;
  const results = output.results.filter(row => {
    try {
      if (!row.url && row.source_url && row.merchant && row.title && /\d/u.test(row.price ?? "")) {
        const source = new URL(row.source_url);
        return source.origin === "https://www.google.com" && !source.username && !source.password &&
          source.pathname === "/search" && source.searchParams.get("udm") === "28" && Boolean(source.searchParams.get("q"));
      }
      const url = new URL(row.url);
      return /^https?:$/u.test(url.protocol) && !/^(?:accounts|policies|support|consent)\.google\./iu.test(url.hostname) &&
        !/^\/(?:aclk|search)(?:\/|$)/u.test(url.pathname);
    } catch { return false; }
  });
  if(args.merchant_links_only) {
    const sellers=results.filter(row=>{
      if(!row.url || !row.title || !row.merchant || !/\d/u.test(row.price??""))return false;
      const u=new URL(row.url);
      return u.protocol==="https:" && !u.username && !u.password && !u.port && u.pathname!=="/" &&
        !/(^|\.)(google\.[a-z.]+|googleadservices\.com|doubleclick\.net)$/iu.test(u.hostname) &&
        !/^\/(?:aclk|pagead|search|cart|checkout|basket|login|account|auth)(?:\/|$)/iu.test(u.pathname);
    }).slice(0,args.limit);
    return {...output,results:sellers,status:sellers.length?"ok":"merchant_link_unavailable"};
  }
  return { ...output, results, status:results.length ? "ok" : "shopping_unavailable" };
}

// Some rendered answers include both mutually exclusive clipboard notices
// and the feedback form. Remove only that paired UI suffix, never a lone phrase.
export function cleanModeAnswer(value) {
  const match = /(?:\s+)(?:Скопировано в буфер обмена\s*Не удалось скопировать данные в буфер обмена\.|Copied to clipboard\s*(?:Couldn't|Could not|Failed to) copy(?: to clipboard)?\.?)/iu.exec(value);
  if (!match || !/(?:в ваш отзыв|в отзыв будет добавлена|отзыв и улучшить|include[d]? in your feedback|feedback will include)/iu.test(value.slice(match.index))) return value;
  return value.slice(0,match.index).trimEnd();
}

export function plugin(provider) {
  const { id, title, modes, extract, paged, urlFor } = provider;
  const searchFields = {
    query: text(1500, "Поисковый запрос. Для lens и reverse_image передайте общедоступный HTTPS URL изображения."),
    mode: { type: "string", enum: Object.keys(modes), default: "web",
      description: id === "google-search" ?
        "ai_mode — Режим ИИ Google (AI Mode), ai_overview — Обзор ИИ, chat — чат Gemini, web — страницы, shopping — товары, lens — по картинке." :
        "web — страницы, maps — места, ai_overview — быстрый ответ ИИ, chat — Алиса, reverse_image — по картинке." },
    ...provider.filters,
    page: { type: "integer", minimum: 1, maximum: 10, default: 1 },
  };
  const linkSchema = schema({ ...searchFields, mode: { ...searchFields.mode,
    enum: Object.keys(modes).filter(mode => mode !== "chat") } }, ["query"]);
  const findSchema = schema({
    ...searchFields,
    mode: { ...searchFields.mode, enum: extract },
    limit: { type: "integer", minimum: 1, maximum: 20, default: 8,
      description: "Максимум результатов после фильтрации. Если нужны три документа, укажите 3. Запас кандидатов плагин запрашивает сам." },
  }, ["query"]);
  const tools = {
    capabilities: {
      description: `Показать номера аккаунтов, выбранный профиль, версии плагина «${title}» и расширения, доступные режимы и состояние подключения. ` +
        "Вызов без параметров читает текущие данные без поиска, открытия вкладки, переключения и обновления списка. Для установки передайте setup=true.",
      inputSchema: schema({
        setup: { type:"boolean", description:"Показать локальную папку плагина и команды для настройки. Не изменяет файлы." },
      }),
      async handle({setup}) {
        const bridge = await bridgeHealth();
        return { status: "ok", provider: id, browser_available: bridge.extension_connected, bridge,
          ...(setup ? {package_root:fileURLToPath(new URL(".",import.meta.url)),node_version:process.versions.node} : {}),
          plugin_version: version, bundled_extension_version: extension.version, filters: Object.keys(provider.filters),
          ...(id === "google-search" ? { ai_mode_dialogue: Boolean(bridge.ai_mode_dialogue &&
            /^1\.(?:[7-9]|[1-9]\d+)\./u.test(bridge.extension_version ?? "")) } : {}),
          account_parameter: id === "google-search" ? "google_account" : "yandex_account",
          search_modes: extract, link_modes: linkSchema.properties.mode.enum, paged_modes: paged,
          transports: ["visible", "hidden", "direct"], browser_optional_modes: provider.directModes,
          saved_page_modes: linkSchema.properties.mode.enum };
      },
    },
    suggest: {
      description: "Получить поисковые подсказки для начала фразы напрямую, без моста и аккаунта.",
      inputSchema: schema({ query: text(300, "Начало поисковой фразы."), limit: findSchema.properties.limit }, ["query"]),
      async handle({ query, limit }) {
        return { provider: id, query, source: "direct", ...await suggestions(id, query, limit) };
      },
    },
    refresh_accounts: {
      description: "Обновить список аккаунтов. Для просмотра без обновления используйте capabilities." +
        (id === "yandex-search" ? " С явно переданным номером меняет активный Яндекс ID. Без вкладки выберите visibility=hidden при открытом Яндекс ID." : " Может открыть временную вкладку."),
      inputSchema: schema(id === "yandex-search" ? {
        visibility: choice(["auto","hidden","visible"], "Без вкладки на открытой странице Яндекс ID, с временной вкладкой или по настройкам."),
        yandex_account: {
        type:"integer", minimum:0, maximum:9, description:"Только по просьбе сменить профиль. Номер из последнего списка Яндекс ID.",
      } } : {}),
      async handle({ yandex_account, visibility }) {
        let hidden=false;
        if (id==="yandex-search") {
          const bridge = await bridgeHealth(true);
          const fail = status => ({provider:id,status,results:[]});
          if (bridge.status !== "ready") return fail(bridge.status);
          const [major,minor] = (bridge.extension_version ?? "").split(".").map(Number);
          hidden=visibility==="hidden" || ((!visibility || visibility==="auto") && bridge.default_visibility==="hidden");
          if (hidden && !(major>1 || major===1 && minor>=8)) {
            return {...fail("account_update_required"),message:"Для работы с Яндекс ID без вкладки перезагрузите поисковый мост версии 1.8.0 или новее."};
          }
          if (yandex_account !== undefined) {
            if (!(major > 1 || major === 1 && minor >= 6)) return fail("account_update_required");
            if (!bridge.yandex_accounts?.includes(yandex_account)) return fail("yandex_account_unavailable");
          }
        }
        // The v1 relay requires the original refresh envelope. Only a
        // compatible reader may receive the explicit no-tab instruction.
        const out = await bridgeSearch({ provider:id, mode:"refresh_accounts", limit:1, visibility:"visible",
          ...(hidden?{account_visibility:"hidden"}:{}), yandex_account });
        if (yandex_account !== undefined && out.status === "ok" && out.current_account !== yandex_account) {
          return {...out, provider:id, status:"yandex_switch_required",refresh_status:"switch_required"};
        }
        return { provider:id, ...out, ...(hidden?{visibility:"hidden"}:{}) };
      },
    },
    search_link: {
      description: `Сформировать ссылку «${title}» без запроса к сайту и открытия вкладки. Подходит, когда нужна только ссылка на поиск.`,
      inputSchema: linkSchema,
      async handle(args) {
        return { status: "ok", provider: id, mode: args.mode, page: args.page, query:args.query, search_url: urlFor(args) };
      },
    },
    search: {
      description: `Начните с search «${title}». Достаточно query. Для поиска по сайту добавьте site. В limit передайте запрошенное число результатов. ` +
        (id === "google-search"
          ? "Для «Режима ИИ» Google (AI Mode), в том числе для одного вопроса с источниками, выберите mode=ai_mode. Для «Обзора ИИ» — mode=ai_overview. Для чата Gemini — mode=chat. "
          : "Для быстрого ответа ИИ Яндекса с источниками выберите mode=ai_overview. Для чата Алисы — mode=chat. ") +
        "Без открытия вкладки укажите visibility=hidden, с вкладкой — visible, напрямую — direct. " +
        "С exact и указанным сайтом проверяются тексты страниц. Для других фраз или проверки сигнатуры PDF добавьте verify_content=true. " +
        "Цитируйте только адреса из полученных карточек. Ссылка «Открыть поиск» ведёт к запросу.",
      inputSchema: schema({
        ...findSchema.properties,
        verify_content:{type:"boolean",description:"Только web. Проверить публичные HTTPS-страницы без входа по exact, exclude, any_of и словам. По умолчанию включено с exact и заданным сайтом без file_type. false оставляет только карточки. Для file_type=pdf без слов проверяется сигнатура."},
        visibility: { type: "string", enum: [...searchVisibilities, "direct"], default: "auto",
          description: "visible и hidden используют мост с вкладкой или без неё. direct обращается к сайту без моста и аккаунта. auto берёт настройку расширения." },
        conversation_id: text(36, "Для уточнения передайте код беседы из предыдущего ответа, тот же профиль и режим.", "^[a-f0-9-]{36}$"),
        ...(provider.askImageGen ? { ai_mode_bridge: choice(["search", "imagegen"],
          "Для AI Mode используется поисковый мост search. Только по явной просьбе можно выбрать прежний вариант imagegen.") } : {}),
        ...(id === "google-search" ? {
          merchant_links_only:{type:"boolean",description:"Только shopping. Оставить товары с ценой, продавцом и прямой ссылкой магазина. Убрать ссылки на поиск Google."},
          google_account: {
          type: "integer", minimum: 0, maximum: maxGoogleAccount,
          description: "Номер аккаунта из Google-пула расширения. По умолчанию используется выбранный в меню аккаунт.",
        } } : { yandex_account: {
          type: "integer", minimum: 0, maximum: 9, description: "Номер активного Яндекс ID из пула моста.",
        } }),
      }, ["query"]),
      async handle(args) {
        const search_url = urlFor(args);
        const info = { provider: id, mode: args.mode, query: args.query, page: args.page, search_url };
        args=withDocumentDefaults(args);
        checkBodyArgs(args);
        if (args.merchant_links_only && args.mode!=="shopping") throw new TypeError("Для прямых ссылок на продавцов выберите shopping.");
        let visibility = args.visibility ?? "auto";
        if (visibility === "auto" && (await bridgeHealth(args.ai_mode_bridge !== "imagegen")).default_visibility === "direct") visibility = "direct";
        const accountKey = id === "google-search" ? "google_account" : "yandex_account";
        if (args.ai_mode_bridge && args.mode !== "ai_mode") throw new TypeError("Для выбора моста нужен режим ИИ Google.");
        if (args.ai_mode_bridge === "imagegen") {
          if (visibility !== "auto") throw new TypeError("Мост ImageGen для режима ИИ поддерживает только автоматическую видимость.");
          const output = await provider.askImageGen(args,await bridgeHealth());
          return { ...info, ...output, ai_mode_bridge:"imagegen", visibility,source:"browser_extension" };
        }
        const filtered = id === "yandex-search" && args.mode === "images" && (args.file_type || args.image_orientation);
        const places = id === "yandex-search" && args.mode === "maps";
        const overview = id === "yandex-search" && args.mode === "ai_overview";
        const requested = places || overview ? 20 : filtered || documentChecks(args).length || args.verify_content || args.merchant_links_only ? Math.min(20, args.limit + 8) : args.limit;
        const selected = result => overview ? selectYandexOverview(result, args.limit) :
          places ? selectYandexPlaces(result, args.limit) : filtered ? selectImages(result, args) :
          args.mode === "shopping" ? excludeShoppingHelp(result,args) : selectDocuments(result,args.verify_content?{...args,limit:requested}:args);
        if (args.conversation_id && !["chat", "ai_mode"].includes(args.mode)) throw new TypeError("Для диалога используйте chat или ai_mode.");
        if (visibility === "direct") {
          if (args[accountKey] !== undefined || args.conversation_id) throw new TypeError("Для аккаунтов и диалогов нужен мост.");
          const output = provider.directModes.includes(args.mode)
            ? await directSearch(id, search_url, { ...args, limit:requested }) : { status: "direct_unavailable", results: [] };
          return { ...info, ...await verifyResults(selected(output),args), source: "direct", visibility };
        }
        const organic = id === "yandex-search" && args.mode === "web";
        const limit = organic ? Math.min(20, requested + 4) : requested;
        const output = await bridgeSearch({ provider: id, mode: args.mode, url: search_url, limit,
          visibility, [accountKey]: args[accountKey],
          ...(args.mode === "chat" ? { prompt: args.query } : {}),
          ...(args.conversation_id ? { conversation_id: args.conversation_id } : {}) });
        if (organic && output.status === "ok") {
          output.results = output.results.filter(row => !/^https?:\/\/yabs\.yandex\.[^/]+\/count\//iu.test(row.url))
            .slice(0, requested);
          if (!output.results.length) output.status = "layout_unrecognized";
        }
        return { ...info, ...await verifyResults(selected(output),args), source: "browser_extension" };
      },
    },
    read_saved_page: {
      description: `Извлечь карточки «${title}» из HTML, который пользователь сохранил в браузере.`,
      inputSchema: schema({
        ...findSchema.properties,
        mode: linkSchema.properties.mode,
        html_path: text(2048, "Абсолютный локальный путь к HTML-файлу, предоставленному пользователем."),
      }, ["query", "html_path"]),
      async handle(args) {
        const search_url = urlFor(args);
        const info = { provider: id, mode: args.mode, query: args.query, page: args.page, search_url,
          source: "saved_html" };
        const unavailable = status => ({ ...info, status, results: [] });
        if (!isAbsolute(args.html_path) || /^[\\/]{2}/u.test(args.html_path) || !/\.html?$/iu.test(args.html_path)) {
          return unavailable("saved_page_error");
        }
        let html;
        try {
          const input = await open(args.html_path, "r");
          try {
            const stat = await input.stat();
            if (!stat.isFile() || stat.size > 6 * 1024 * 1024) return unavailable("saved_page_error");
            html = new TextDecoder("utf-8", { fatal: true }).decode(await input.readFile());
          } finally {
            await input.close();
          }
        } catch { return unavailable("saved_page_error"); }
        try {
          const filtered = id === "yandex-search" && args.mode === "images" && (args.file_type || args.image_orientation);
          const places = id === "yandex-search" && args.mode === "maps";
          const overview = id === "yandex-search" && args.mode === "ai_overview";
          const output = parsePage(args.mode, places || overview || filtered || documentChecks(args).length ? 20 : args.limit, html, search_url);
          return { ...info, ...(overview ? selectYandexOverview(output, args.limit) :
            places ? selectYandexPlaces(output, args.limit) : filtered ? selectImages(output, args) :
            args.mode === "shopping" ? excludeShoppingHelp(output) : selectDocuments(output,args)) };
        } catch { return unavailable("saved_page_error"); }
      },
    },
  };

  for (const tool of Object.values(tools)) {
    Object.assign(tool.inputSchema.properties,{
      report_title: text(100, "Краткий заголовок карточки для пользователя. Не меняет запрос."),
      comment: text(350, "Коротко поясните, что проверяется и зачем. Видно в отчёте. В поисковик не передаётся."),
      ...(testProtocol ? { output_format: choice(["report", "raw"], "Формат для отдельного запуска автотестов.") } : {}),
    });
  }

  async function handle(message) {
    const { method, params = {} } = message;
    if (method === "initialize") {
      const protocol = params.protocolVersion;
      return {
        protocolVersion: ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"].includes(protocol) ?
          protocol : "2025-11-25",
        capabilities: { tools: {} },
        serverInfo: { name: id, title, version },
        instructions: "Для выдачи вызовите search с query, для ссылки без поиска — search_link. " +
          (id === "google-search"
            ? "«Режим ИИ» (AI Mode) — mode=ai_mode, «Обзор ИИ» — mode=ai_overview, Gemini — mode=chat. "
            : "Быстрый ответ ИИ — mode=ai_overview, Алиса — mode=chat. ") +
          "Для просмотра аккаунтов и версий без вкладки вызовите capabilities без параметров. " +
          "Для установки и диагностики используйте capabilities с setup=true. " +
          "Для отчёта задайте короткий заголовок report_title и пояснение comment. " + displayHint + " " +
          "При отказе или нехватке ссылок укажите, сколько получено. Адрес из собственного запроса не является находкой.",
      };
    }
    if (method === "ping") return {};
    if (method === "tools/list") {
      return { tools: Object.entries(tools).map(([name, { description, inputSchema }]) =>
        ({ name, title: operations[name] + " · " + title, description: description + " " + displayHint, inputSchema,
          _meta: { "openai/toolInvocation/invoking": operations[name] + " · " + title,
            "openai/toolInvocation/invoked": title + " · отчёт готов" },
          annotations: { title: operations[name] + " · " + title, readOnlyHint: !["search", "refresh_accounts"].includes(name),
          destructiveHint: false, openWorldHint: true } })) };
    }
    if (method !== "tools/call") throw { code: -32601, message: "Method not found" };
    const tool = Object.hasOwn(tools, params.name) ? tools[params.name] : null;
    if (!tool) throw { code: -32602, message: "Unknown tool" };
    // Older clients may still have the old schema cached. Keep their calls
    // usable without allowing any tool argument to opt into a second panel.
    const input = { ...params.arguments };
    if (!testProtocol) delete input.output_format;
    const error = validate(input, tool.inputSchema);
    let result;
    if (error) {
      result = { status: "invalid_arguments", message: error };
    } else {
      const args = { mode: "web", page: 1, limit: 8, ...input };
      try {
        if (args.query) args.query = args.query.trim();
        if (args.page > 1 && !paged.includes(args.mode)) throw new TypeError("В этом режиме доступна первая страница.");
        result = await tool.handle(args);
      } catch (error) {
        result = error instanceof TypeError && /[А-Яа-яЁё]/u.test(error.message) ?
          { status:"invalid_arguments",message:error.message } : { status:"unavailable", results:[] };
      }
    }
    if (result.mode === "ai_mode" && result.answer) result.answer = cleanModeAnswer(result.answer);
    if(result.status==="merchant_link_unavailable")result.message="Google показал предложения, но не дал прямую ссылку на товар у продавца.";
    result.message ??= guidance[result.status];
    const report = searchReport(params.name, id, input, result);
    return { content: [{ type: "text", text: report }],
      ...(testProtocol && input.output_format === "raw" ? { structuredContent:result } : {}),
      isError: !["ok", "no_results"].includes(result.status) };

  }

  return {
    async serve() {
      const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
      for await (const line of input) {
        let message;
        try {
          message = JSON.parse(line);
          if (message?.jsonrpc !== "2.0" || typeof message.method !== "string") {
            throw { code: -32600, message: "Invalid request" };
          }
          if (!Object.hasOwn(message, "id")) continue;
          write({ id: message.id, result: await handle(message) });
        } catch (error) {
          const code = error instanceof SyntaxError ? -32700 : error.code;
          write({ id: message?.id ?? null,
            error: { code: Number.isInteger(code) ? code : -32603,
              message: Number.isInteger(code) ? (code === -32700 ? "Parse error" : error.message) : "Internal error" } });
        }
      }
    },
  };
}

function schema(properties, required = []) {
  return { type: "object", properties, required, additionalProperties: false };
}

function validate(values, { properties, required }) {
  if (!values || typeof values !== "object" || Array.isArray(values)) return "Аргументы должны быть JSON-объектом.";
  for (const field of required) {
    if (!Object.hasOwn(values, field)) return `Укажите ${field}.`;
  }
  for (const [field, value] of Object.entries(values)) {
    const entry = Object.hasOwn(properties, field) ? properties[field] : null;
    if (!entry) return `Неизвестный параметр ${field}.`;
    if (entry.type === "array") {
      if (!Array.isArray(value) || value.length < entry.minItems || value.length > entry.maxItems ||
          value.some(item => validate({ item }, schema({ item: entry.items })))) return "Проверьте список " + field + ".";
    } else if (entry.type === "boolean") {
      if (typeof value !== "boolean") return "Укажите true или false для " + field + ".";
    } else if (entry.type === "integer") {
      if (!Number.isInteger(value) || value < entry.minimum || value > entry.maximum) return `Проверьте диапазон ${field}.`;
    } else if (typeof value !== "string" || !value.trim() || value.length > (entry.maxLength ?? 1500) ||
      (entry.enum && !entry.enum.includes(value)) || (entry.pattern && !new RegExp(entry.pattern, "u").test(value))) {
      return `Недопустимое значение ${field}.`;
    }
  }
  return null;
}

function write(data) {
  process.stdout.write(JSON.stringify({ jsonrpc: "2.0", ...data }) + "\n");
}

export const commonFilters = {
  any_of: { type: "array", items: text(100, "Вариант слова или фразы.", '^[^"]+$'),
    minItems: 2, maxItems: 8, description: "Достаточно одного из вариантов в дополнение к запросу, только web." },
  image_size: choice(["large", "medium"], "Размер картинок, только images."),
  image_color: choice(["red", "orange", "yellow", "green", "blue", "purple", "pink", "white", "gray", "black", "brown"],
    "Основной цвет, только images."),
  exact: text(220, "Точная фраза без кавычек.", '^[^"]+$'),
  exclude: text(120, "Исключить одно слово или фразу.", '^[^"]+$'),
  title: text(150, "Слова в заголовке страницы.", '^[^"]+$'),
  after: text(10, "После даты ГГГГ-ММ-ДД.", "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
  before: text(10, "До даты ГГГГ-ММ-ДД.", "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
  site: text(253, "Домен, например python.org.", "^[A-Za-z0-9][A-Za-z0-9.-]*\\.[A-Za-z0-9]+$"),
  file_type: text(10, "Расширение файла без точки, например pdf.", "^[A-Za-z0-9]+$"),
  language: text(2, "Двухбуквенный код языка.", "^[a-z]{2}$"),
};

export function refineQuery({ query, mode, exact, exclude, title, after, before, any_of, image_size, image_color }, engine) {
  if ((image_size || image_color) && mode !== "images") throw new TypeError("Параметры картинок доступны в images.");
  if (!(exact || exclude || title || after || before || any_of)) return query;
  if (mode !== "web") throw new TypeError("Расширенные операторы доступны в режиме web.");
  const google = engine === "google";
  const words = [query];
  if (any_of) words.push("(" + any_of.map(value => '"' + value.trim() + '"').join(google ? " OR " : " | ") + ")");
  if (exact) words.push(`"${exact}"`);
  if (exclude) words.push(`-"${exclude}"`);
  if (title) words.push((google ? "intitle:" : "title:") + `"${title}"`);
  for (const date of [after, before].filter(Boolean)) {
    if (Number.isNaN(Date.parse(date)) || new Date(date).toISOString().slice(0, 10) !== date) {
      throw new TypeError("Проверьте календарную дату.");
    }
  }
  if (after && before && after >= before) throw new TypeError("Начало периода должно быть раньше конца.");
  if (!google && after && before) {
    const first = new Date(Date.parse(after) + 86400000);
    const last = new Date(Date.parse(before) - 86400000);
    if (first > last) throw new TypeError("Между датами нет полных дней.");
    const compact = date => date.toISOString().slice(0, 10).replaceAll("-", "");
    words.push("date:" + compact(first) + (first < last ? ".." + compact(last) : ""));
    return words.join(" ");
  }
  if (after) words.push(google ? "after:" + after : "date:>" + after.replaceAll("-", ""));
  if (before) words.push(google ? "before:" + before : "date:<" + before.replaceAll("-", ""));
  return words.join(" ");
}

export function imageAddress(value) {
  let url;
  try { url = new URL(value); } catch { throw new TypeError("Укажите HTTPS URL изображения."); }
  if (url.protocol !== "https:" || url.username || url.password) throw new TypeError("Укажите HTTPS URL изображения.");
  return url.href;
}

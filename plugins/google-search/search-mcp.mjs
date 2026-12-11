import { createInterface } from "node:readline";
import { open } from "node:fs/promises";
import { isAbsolute } from "node:path";
import { findBrowser, scanSavedPage, withBrowser } from "./browser.mjs";
import { extractResults } from "./serp-dom.mjs";
import { bridgeHealth, bridgeSearch } from "./bridge-client.mjs";
import { maxGoogleAccount, searchVisibilities } from "./bridge-contract.mjs";

const guidance = {
  blocked: "Поисковик требует проверки. Откройте search_url в своём браузере.",
  consent_required: "Поисковик ожидает согласия в браузере. Откройте search_url.",
  sign_in_required: "Режим требует входа в аккаунт. Откройте search_url.",
  no_results: "Поисковик сообщил, что результатов нет.",
  browser_missing: "Установите Chromium, Chrome или Edge либо укажите CODEX_SEARCH_BROWSER.",
  client_missing: "Для поиска по Google Новостям нужен curl.",
  browser_failed: "Отдельный браузер не запустился или потерял соединение.",
  bridge_unavailable: "Локальный поисковый мост не запущен. Инструкция находится в README плагина.",
  extension_disconnected: "Загрузите расширение «Поисковый мост Codex» в выбранном браузере и откройте его профиль.",
  multiple_extensions: "Оставьте приём запросов включённым в одном профиле браузера.",
  bridge_timeout: "Браузерный мост не вернул результат в отведённое время.",
  bridge_busy: "В очереди браузерного моста слишком много запросов.",
  browser_tab_denied: "Выбранный браузер отказался открыть вкладку. Доступна ссылка search_url.",
  background_tab_unsupported: "Этот браузер требует активную вкладку. В режиме hidden запрос не открыт.",
  google_account_unavailable: "Указанный аккаунт отсутствует в пуле расширения. Обновите список аккаунтов в браузере.",
  unavailable: "Публичная страница поиска не открылась. Доступна ссылка search_url.",
  layout_unrecognized: "Страница открылась, но выдачу этого вида не удалось распознать.",
  saved_page_error: "Укажите доступный локальный HTML-файл выдачи размером до 6 МБ.",
};
const text = (maxLength, description, pattern) => ({
  type: "string", minLength: 1, maxLength, description, ...(pattern ? { pattern } : {}),
});

export function plugin(provider) {
  const { id, title, modes, extract, paged, urlFor } = provider;
  const searchFields = {
    query: text(1500, "Поисковый запрос. Для lens и reverse_image передайте общедоступный HTTPS URL изображения."),
    mode: { type: "string", enum: Object.keys(modes), default: "web" },
    ...provider.filters,
    page: { type: "integer", minimum: 1, maximum: 10, default: 1 },
  };
  const linkSchema = schema(searchFields, ["query"]);
  const findSchema = schema({
    ...searchFields,
    mode: { ...searchFields.mode, enum: extract },
    limit: { type: "integer", minimum: 1, maximum: 20, default: 8 },
  }, ["query"]);
  const tools = {
    capabilities: {
      description: `Проверить, доступен ли браузер для работы с «${title}» без ключа, и выяснить поддерживаемые режимы.`,
      inputSchema: schema({}),
      async handle() {
        const [bridge, browser] = await Promise.all([bridgeHealth(), findBrowser()]);
        return { status: "ok", provider: id, browser_available: Boolean(browser), bridge,
          search_modes: extract, link_modes: Object.keys(modes), paged_modes: paged,
          browser_optional_modes: Object.keys(provider.direct ?? {}),
          saved_page_modes: extract.filter(mode => !provider.direct?.[mode]) };
      },
    },
    search_link: {
      description: `Сформировать ссылку «${title}» для открытия пользователем или передачи в браузер.`,
      inputSchema: linkSchema,
      async handle(args) {
        return { status: "ok", provider: id, mode: args.mode, page: args.page, search_url: urlFor(args) };
      },
    },
    search: {
      description: `Выполнить «${title}» и вернуть ссылки, фрагменты и доступные медиа.`,
      inputSchema: schema({
        ...findSchema.properties,
        visibility: { type: "string", enum: searchVisibilities, default: "auto",
          description: "auto выбирает видимость по режиму запроса, visible открывает активную вкладку, hidden требует фоновую вкладку." },
        ...(id === "google-search" ? { google_account: {
          type: "integer", minimum: 0, maximum: maxGoogleAccount,
          description: "Номер аккаунта из Google-пула расширения. По умолчанию используется выбранный в меню аккаунт.",
        } } : {}),
      }, ["query"]),
      async handle(args) {
        const search_url = urlFor(args);
        const info = { provider: id, mode: args.mode, query: args.query, page: args.page, search_url };
        const visibility = args.visibility ?? "auto";
        if (visibility === "auto" && args.google_account === undefined &&
            provider.direct && Object.hasOwn(provider.direct, args.mode)) {
          const browser = await bridgeHealth();
          if (browser.google_account === undefined) {
            const direct = await provider.direct[args.mode](args);
            if (direct.status !== "unavailable" || !browser.extension_connected) return { ...info, ...direct };
          }
        }
        const output = await bridgeSearch({ provider: id, mode: args.mode, url: search_url, limit: args.limit,
          visibility, ...(args.google_account === undefined ? {} : { google_account: args.google_account }) });
        return { ...info, ...output, source: "browser_extension" };
      },
    },
    read_saved_page: {
      description: `Извлечь карточки «${title}» из HTML, который пользователь сохранил в браузере.`,
      inputSchema: schema({
        ...findSchema.properties,
        mode: { ...findSchema.properties.mode, enum: extract.filter(mode => !provider.direct?.[mode]) },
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
        const browser = await findBrowser();
        if (!browser) return unavailable("browser_missing");
        try {
          return { ...info, ...await withBrowser(browser,
            cdp => scanSavedPage(cdp, html, search_url, extractResults, args.mode, args.limit)) };
        } catch { return unavailable("browser_failed"); }
      },
    },
  };

  async function handle(message) {
    const { method, params = {} } = message;
    if (method === "initialize") {
      const protocol = params.protocolVersion;
      return {
        protocolVersion: ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"].includes(protocol) ?
          protocol : "2025-11-25",
        capabilities: { tools: {} },
        serverInfo: { name: id, title, version: "1.2.1" },
      };
    }
    if (method === "ping") return {};
    if (method === "tools/list") {
      return { tools: Object.entries(tools).map(([name, { description, inputSchema }]) =>
        ({ name, description, inputSchema, annotations: { readOnlyHint: true, openWorldHint: true } })) };
    }
    if (method !== "tools/call") throw { code: -32601, message: "Method not found" };
    const tool = Object.hasOwn(tools, params.name) ? tools[params.name] : null;
    if (!tool) throw { code: -32602, message: "Unknown tool" };
    const error = validate(params.arguments ?? {}, tool.inputSchema);
    let result;
    if (error) {
      result = { status: "invalid_arguments", message: error };
    } else {
      const args = { mode: "web", page: 1, limit: 8, ...params.arguments };
      try {
        if (args.query) args.query = args.query.trim();
        if (args.page > 1 && !paged.includes(args.mode)) throw new TypeError("В этом режиме доступна первая страница.");
        result = await tool.handle(args);
      } catch (error) {
        if (!(error instanceof TypeError)) throw error;
        result = { status: "invalid_arguments", message: error.message };
      }
    }
    result.message ??= guidance[result.status];
    const lines = [`${title} · ${result.status}`];
    if (result.message) lines.push(result.message);
    if (result.answer) lines.push(result.answer);
    for (const row of result.results ?? []) {
      const link = row.url || row.image_url || row.thumbnail_url;
      lines.push(`- ${row.title || "Результат"} — ${link ?? `сайт источника ${row.source_url}`}`);
      if (row.snippet) lines.push(row.snippet);
    }
    if (result.search_url) lines.push(result.search_url);
    return { content: [{ type: "text", text: lines.join("\n") }], structuredContent: result,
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
    if (entry.type === "integer") {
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
  site: text(253, "Домен, например python.org.", "^[A-Za-z0-9][A-Za-z0-9.-]*\\.[A-Za-z0-9]+$"),
  file_type: text(10, "Расширение файла без точки, например pdf.", "^[A-Za-z0-9]+$"),
  language: text(2, "Двухбуквенный код языка.", "^[a-z]{2}$"),
};

export function imageAddress(value) {
  let url;
  try { url = new URL(value); } catch { throw new TypeError("Укажите HTTPS URL изображения."); }
  if (url.protocol !== "https:" || url.username || url.password) throw new TypeError("Укажите HTTPS URL изображения.");
  return url.href;
}

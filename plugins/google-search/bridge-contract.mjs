export const extensionId = "kglmcloehhnammichgnfhjfhbnnbabok";
export const protocolVersion = 1;
export const defaultPort = 15552;
export const searchVisibilities = ["auto", "visible", "hidden"];
export const maxGoogleAccount = 9;
export const isAssistant = mode => ["ai_mode", "ai_overview", "chat"].includes(mode);

export function localEndpoint(address = "http://127.0.0.1:" + defaultPort) {
  const match = /^http:\/\/127\.0\.0\.1:([1-9]\d{3,4})\/?$/u.exec(address);
  if (!match || Number(match[1]) < 1024 || Number(match[1]) > 65535) return null;
  return "http://127.0.0.1:" + match[1];
}

const routes = {
  "google-search": {
    web: ["www.google.com", "/search", "q"],
    images: ["www.google.com", "/search", "q", "2"],
    videos: ["www.google.com", "/search", "q", "7"],
    ai_mode: ["www.google.com", "/search", "q", "50"],
    ai_overview: ["www.google.com", "/search", "q"],
    news: ["www.google.com", "/search", "q", undefined, "nws"],
    maps: ["www.google.com", "/maps/search/", "query"],
    shopping: ["www.google.com", "/search", "q", "28"],
    scholar: ["scholar.google.com", "/scholar", "q"],
    patents: ["patents.google.com", "/", "q"],
    lens: ["lens.google.com", "/uploadbyurl", "url"],
    chat: ["gemini.google.com", "/app"],
  },
  "yandex-search": {
    web: ["yandex.ru", "/search/", "text"],
    images: ["yandex.ru", "/images/search", "text"],
    videos: ["yandex.ru", "/video/search", "text"],
    maps: ["yandex.ru", "/maps/", "text"],
    reverse_image: ["yandex.ru", "/images/search", "url"],
    ai_overview: ["yandex.ru", "/search/", "text"],
    chat: ["alice.yandex.ru", "/"],
  },
};

export function bridgeJob(value) {
  if (value?.mode === "refresh_accounts") {
    if (value.account_visibility !== undefined &&
        (value.provider !== "yandex-search" || value.account_visibility !== "hidden")) return false;
    if (value.google_account !== undefined || value.conversation_id !== undefined) return false;
    if (value.yandex_account !== undefined && (value.provider !== "yandex-search" ||
        !Number.isInteger(value.yandex_account) || value.yandex_account < 0 || value.yandex_account > 9)) return false;
    return ["google-search", "yandex-search"].includes(value.provider) && value.limit === 1 &&
      value.visibility === "visible" && value.url === undefined && value.prompt === undefined;
  }
  if (!value || typeof value !== "object" || typeof value.url !== "string" || value.url.length > 20000 ||
      !Number.isInteger(value.limit) || value.limit < 1 || value.limit > 20) return false;
  if (value.visibility !== undefined && !searchVisibilities.includes(value.visibility)) return false;
  for (const service of ["google", "yandex"]) {
    const index = value[service + "_account"];
    if (index !== undefined && (value.provider !== service + "-search" ||
        !Number.isInteger(index) || index < 0 || index > 9)) return false;
  }
  if (value.mode === "chat") {
    if (typeof value.prompt !== "string" || !value.prompt.trim() || value.prompt.length > 1500) return false;
    if (value.conversation_id !== undefined && !/^[a-f0-9-]{36}$/u.test(value.conversation_id)) return false;
  } else if (value.mode === "ai_mode" && value.conversation_id !== undefined) {
    if (value.prompt !== undefined || typeof value.conversation_id !== "string" ||
        !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/u.test(value.conversation_id)) return false;
  } else if (value.prompt !== undefined || value.conversation_id !== undefined) return false;
  const provider = Object.hasOwn(routes, value.provider) ? routes[value.provider] : null;
  const route = provider && Object.hasOwn(provider, value.mode) ? provider[value.mode] : null;
  if (!route) return false;
  try {
    const url = new URL(value.url);
    const [hostname, path, query, udm, tbm] = route;
    if (url.protocol !== "https:" || url.username || url.password || url.port || url.hash) return false;
    if (value.mode === "chat") return url.hostname === hostname && url.pathname === path && !url.search;
    if (query === "url") {
      const image = new URL(url.searchParams.get(query));
      if (image.protocol !== "https:" || image.username || image.password) return false;
    }
    const previousNewsRoute = value.provider === "google-search" && value.mode === "news" &&
      url.hostname === "news.google.com" && url.pathname === "/search" && !url.searchParams.has("tbm");
    const selectedRoute = url.hostname === hostname && url.pathname === path &&
      (url.searchParams.get("tbm") ?? undefined) === tbm;
    return (selectedRoute || previousNewsRoute) && Boolean(url.searchParams.get(query)?.trim()) &&
      (url.searchParams.get("udm") ?? undefined) === udm;
  } catch { return false; }
}

export function allowedPage(provider, value) {
  try {
    const url = new URL(value);
    const google = ["www.google.com", "google.com", "news.google.com", "consent.google.com", "accounts.google.com",
      "scholar.google.com", "patents.google.com", "lens.google.com", "gemini.google.com"];
    const yandex = ["yandex.ru", "www.yandex.ru", "yandex.com", "www.yandex.com", "ya.ru", "www.ya.ru",
      "passport.yandex.ru", "passport.yandex.com", "alice.yandex.ru", "alice.yandex.com"];
    return url.protocol === "https:" && !url.port && !url.username && !url.password &&
      (provider === "google-search" ? google : yandex).includes(url.hostname);
  } catch { return false; }
}

export const bridgeStatuses = [
  "ok", "blocked", "consent_required", "sign_in_required", "no_results",
  "unavailable", "layout_unrecognized", "browser_tab_denied", "background_tab_unsupported",
  "google_account_unavailable", "bridge_timeout", "hidden_parser_unavailable",
  "yandex_account_unavailable", "yandex_switch_required", "conversation_unavailable",
  "chat_input_unavailable", "chat_response_timeout", "ai_answer_unavailable", "hidden_render_unavailable",
  "chat_send_unavailable", "chat_send_unconfirmed", "chat_write_failed", "chat_draft_present",
  "google_account_mismatch", "region_unavailable", "javascript_required",
];

export const extensionId = "kglmcloehhnammichgnfhjfhbnnbabok";
export const protocolVersion = 1;
export const defaultPort = 15552;
export const searchVisibilities = ["auto", "visible", "hidden"];
export const maxGoogleAccount = 9;

const routes = {
  "google-search": {
    web: ["www.google.com", "/search", "q"],
    images: ["www.google.com", "/search", "q", "2"],
    videos: ["www.google.com", "/search", "q", "7"],
    ai_mode: ["www.google.com", "/search", "q", "50"],
    news: ["www.google.com", "/search", "q", undefined, "nws"],
  },
  "yandex-search": {
    web: ["yandex.ru", "/search/", "text"],
    images: ["yandex.ru", "/images/search", "text"],
    videos: ["yandex.ru", "/video/search", "text"],
  },
};

export function bridgeJob(value) {
  if (!value || typeof value !== "object" || typeof value.url !== "string" || value.url.length > 20000 ||
      !Number.isInteger(value.limit) || value.limit < 1 || value.limit > 20) return false;
  if (value.visibility !== undefined && !searchVisibilities.includes(value.visibility)) return false;
  if (value.google_account !== undefined && (value.provider !== "google-search" ||
      !Number.isInteger(value.google_account) || value.google_account < 0 || value.google_account > maxGoogleAccount)) return false;
  const provider = Object.hasOwn(routes, value.provider) ? routes[value.provider] : null;
  const route = provider && Object.hasOwn(provider, value.mode) ? provider[value.mode] : null;
  if (!route) return false;
  try {
    const url = new URL(value.url);
    const [hostname, path, query, udm, tbm] = route;
    const previousNewsRoute = value.provider === "google-search" && value.mode === "news" &&
      url.hostname === "news.google.com" && url.pathname === "/search" && !url.searchParams.has("tbm");
    const selectedRoute = url.hostname === hostname && url.pathname === path &&
      (url.searchParams.get("tbm") ?? undefined) === tbm;
    return url.protocol === "https:" && !url.username && !url.password && !url.port &&
      (selectedRoute || previousNewsRoute) && Boolean(url.searchParams.get(query)?.trim()) &&
      (url.searchParams.get("udm") ?? undefined) === udm;
  } catch { return false; }
}

export function allowedPage(provider, value) {
  try {
    const url = new URL(value);
    const google = ["www.google.com", "google.com", "news.google.com", "consent.google.com", "accounts.google.com"];
    const yandex = ["yandex.ru", "www.yandex.ru", "yandex.com", "www.yandex.com", "ya.ru", "www.ya.ru",
      "passport.yandex.ru", "passport.yandex.com"];
    return url.protocol === "https:" && !url.port &&
      (provider === "google-search" ? google : yandex).includes(url.hostname);
  } catch { return false; }
}

export const bridgeStatuses = [
  "ok", "blocked", "consent_required", "sign_in_required", "no_results",
  "unavailable", "layout_unrecognized", "browser_tab_denied", "background_tab_unsupported",
  "google_account_unavailable", "bridge_timeout", "hidden_parser_unavailable",
];

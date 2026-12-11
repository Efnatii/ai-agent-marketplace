import { commonFilters, imageAddress, plugin } from "./search-mcp.mjs";
import { searchNews } from "./news.mjs";

const modes = {
  web: ["https://www.google.com/search", "q"],
  images: ["https://www.google.com/search", "q", { udm: 2 }],
  videos: ["https://www.google.com/search", "q", { udm: 7 }],
  news: ["https://news.google.com/search", "q"],
  ai_mode: ["https://www.google.com/search", "q", { udm: 50 }],
  maps: ["https://www.google.com/maps/search/", "query", { api: 1 }],
  shopping: ["https://www.google.com/search", "q", { udm: 28 }],
  scholar: ["https://scholar.google.com/scholar", "q"],
  patents: ["https://patents.google.com/", "q"],
  lens: ["https://lens.google.com/uploadbyurl", "url"],
};

function urlFor({ mode, query, site, file_type, language, country, page }) {
  if ((site || file_type) && !["web", "images", "videos"].includes(mode)) {
    throw new TypeError("site и file_type доступны для web, images и videos.");
  }
  const [base, key, forced] = modes[mode];
  const target = new URL(base);
  const words = [query, site && `site:${site}`, file_type && `filetype:${file_type}`].filter(Boolean).join(" ");
  target.searchParams.set(key, mode === "lens" ? imageAddress(query) : words);
  for (const [name, value] of Object.entries(forced ?? {})) target.searchParams.set(name, value);
  if (language && mode !== "lens") target.searchParams.set("hl", language);
  if (country && mode !== "lens") target.searchParams.set("gl", country);
  if (language && mode === "web") target.searchParams.set("lr", `lang_${language}`);
  if (page > 1) target.searchParams.set("start", String((page - 1) * 10));
  return target.href;
}

await plugin({
  id: "google-search", title: "Google Поиск", modes,
  extract: ["web", "images", "videos", "news", "ai_mode"], paged: ["web"],
  direct: { news: searchNews },
  filters: { ...commonFilters, country: {
    type: "string", minLength: 2, maxLength: 2, pattern: "^[a-z]{2}$", description: "Двухбуквенный код страны.",
  } },
  urlFor,
  accepts: value => {
    try {
      const { protocol, hostname } = new URL(value);
      return protocol === "https:" && ["www.google.com", "google.com", "news.google.com",
        "consent.google.com", "accounts.google.com"].includes(hostname);
    } catch { return false; }
  },
}).serve();

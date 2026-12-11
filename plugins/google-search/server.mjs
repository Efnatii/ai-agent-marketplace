import { commonFilters, imageAddress, plugin, refineQuery } from "./search-mcp.mjs";

const modes = {
  web: ["https://www.google.com/search", "q"],
  images: ["https://www.google.com/search", "q", { udm: 2 }],
  videos: ["https://www.google.com/search", "q", { udm: 7 }],
  news: ["https://www.google.com/search", "q", { tbm: "nws" }],
  ai_mode: ["https://www.google.com/search", "q", { udm: 50, arv: 1 }],
  ai_overview: ["https://www.google.com/search", "q"],
  chat: ["https://gemini.google.com/app"],
  maps: ["https://www.google.com/maps/search/", "query", { api: 1 }],
  shopping: ["https://www.google.com/search", "q", { udm: 28 }],
  scholar: ["https://scholar.google.com/scholar", "q"],
  patents: ["https://patents.google.com/", "q"],
  lens: ["https://lens.google.com/uploadbyurl", "url"],
};

function urlFor(args) {
  const { mode, query, site, file_type, language, country, page } = args;
  const refined = refineQuery(args, "google");
  if (mode === "chat") {
    if (language || country || site || file_type) throw new TypeError("Для чата задайте язык в самом вопросе.");
    return modes.chat[0];
  }
  if ((site || file_type) && !["web", "images", "videos"].includes(mode)) {
    throw new TypeError("site и file_type доступны для web, images и videos.");
  }
  const [base, key, forced] = modes[mode];
  const target = new URL(base);
  const words = [refined, site && `site:${site}`, file_type && `filetype:${file_type}`].filter(Boolean).join(" ");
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
  extract: Object.keys(modes), paged: ["web", "scholar"],
  directModes: ["web", "images", "videos", "news", "shopping", "scholar", "patents", "lens", "maps", "ai_overview"],
  filters: { ...commonFilters, country: {
    type: "string", minLength: 2, maxLength: 2, pattern: "^[a-z]{2}$", description: "Двухбуквенный код страны.",
  } },
  urlFor,
}).serve();

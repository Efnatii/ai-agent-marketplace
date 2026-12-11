import { choice, commonFilters, imageAddress, plugin, refineQuery, text } from "./search-mcp.mjs";
import { askImageGen, imageGenReady } from "./ai-mode.mjs";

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
  const scholar = mode === "scholar";
  const refined = refineQuery(scholar ? { ...args,title:undefined } : args, "google");
  if ((args.author || args.year_from || args.year_to) && !scholar) {
    throw new TypeError("Для поиска по автору или году публикации выберите Академию.");
  }
  if (args.year_from > args.year_to) throw new TypeError("Начальный год позже конечного.");
  if ((args.inventor || args.assignee) && mode !== "patents") throw new TypeError("Для поиска по автору или владельцу выберите patents.");
  if (args.in_url && mode !== "web") throw new TypeError("Поиск по адресу доступен только в web.");
  if (args.video_duration && mode !== "videos") throw new TypeError("Длительность задают только для videos.");
  if (mode === "lens" && (language || country)) throw new TypeError("Язык и страна недоступны для Lens.");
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
  if (scholar) {
    const terms = [words];
    if (args.title && args.title !== query) terms.push('"' + args.title + '"');
    if (args.author) terms.push('author:"' + args.author + '"');
    if (args.year_from) target.searchParams.set("as_ylo", String(args.year_from));
    if (args.year_to) target.searchParams.set("as_yhi", String(args.year_to));
    target.searchParams.set(key,terms.join(" "));
  }
  if (args.in_url) target.searchParams.set(key, words + ' inurl:"' + args.in_url + '"');
  if (mode === "images") {
    const filters = [];
    if (args.image_size) filters.push(args.image_size === "large" ? "isz:l" : "isz:m");
    if (args.image_color) filters.push("ic:specific", "isc:" + args.image_color);
    if (filters.length) target.searchParams.set("tbs", filters.join(","));
  }
  if (args.video_duration) target.searchParams.set("tbs", "dur:" + args.video_duration[0]);
  if (mode === "patents") {
    target.searchParams.set("num", "20");
    if (page > 1) target.searchParams.set("page", String(page - 1));
    if (args.inventor) target.searchParams.set("inventor", args.inventor);
    if (args.assignee) target.searchParams.set("assignee", args.assignee);
    if (country) target.searchParams.set("country", country.toUpperCase());
    if (language) {
      const languages = { en: "ENGLISH", ru: "RUSSIAN", de: "GERMAN", fr: "FRENCH", es: "SPANISH",
        zh: "CHINESE", ja: "JAPANESE", ko: "KOREAN", pt: "PORTUGUESE", it: "ITALIAN" };
      if (!languages[language]) throw new TypeError("Для этого языка фильтр Патентов не настроен.");
      target.searchParams.set("language", languages[language]);
    }
    return target.href;
  }
  for (const [name, value] of Object.entries(forced ?? {})) target.searchParams.set(name, value);
  if (language && mode !== "lens") target.searchParams.set("hl", language);
  if (country && mode !== "lens") target.searchParams.set("gl", country);
  if (language && mode === "web") target.searchParams.set("lr", `lang_${language}`);
  if (page > 1) target.searchParams.set("start", String((page - 1) * 10));
  return target.href;
}

await plugin({
  id: "google-search", title: "Google Поиск", modes, askImageGen, imageGenReady,
  extract: Object.keys(modes), paged: ["web", "scholar", "patents"],
  directModes: ["web", "images", "videos", "news", "shopping", "scholar", "patents", "lens", "maps", "ai_overview"],
  filters: { ...commonFilters,
    author: text(120, "Фамилия или имя с инициалами в строке авторов Академии.", '^[^"]+$'),
    year_from: {type:"integer", minimum:1500, maximum:2199, description:"Первый год публикации включительно, только Академия."},
    year_to: {type:"integer", minimum:1500, maximum:2199, description:"Последний год публикации включительно, только Академия."},
    inventor: text(160, "Изобретатель в Google Патентах."),
    assignee: text(180, "Заявитель или правообладатель в Google Патентах."),
    in_url: text(180, "Слово или часть адреса страницы в web.", '^[^"\\s]+$'),
    video_duration: choice(["short", "medium", "long"], "Длительность видео в videos."),
    country: {
    type: "string", minLength: 2, maxLength: 2, pattern: "^[a-z]{2}$", description: "Двухбуквенный код страны.",
  } },
  urlFor,
}).serve();

import { choice, commonFilters, imageAddress, plugin, refineQuery, text } from "./search-mcp.mjs";

const modes = {
  web: "https://yandex.ru/search/",
  images: "https://yandex.ru/images/search",
  videos: "https://yandex.ru/video/search",
  maps: "https://yandex.ru/maps/",
  reverse_image: "https://yandex.ru/images/search",
  ai_overview: "https://yandex.ru/search/",
  chat: "https://alice.yandex.ru/",
};

const wordList = description => ({ type:"array", minItems:1, maxItems:8, description,
  items:text(80,"Одно слово без поисковых операторов.","^[\\p{L}\\p{N}][\\p{L}\\p{N}_-]*$") });

function urlFor(args) {
  const { mode, query, file_type, language, region, page } = args;
  // For the same address the host operator is stricter, as it excludes subdomains.
  const site = args.host && args.site?.toLowerCase() === args.host.toLowerCase() ? undefined : args.site;
  const refined = refineQuery(args, "yandex");
  if ((args.required_words || args.word_forms) && mode !== "web") {
    throw new TypeError("Обязательные слова и словоформы доступны для поиска по сайтам.");
  }
  if ((site || file_type) && !["web", "images"].includes(mode)) throw new TypeError("Для site и file_type выберите web или images.");
  if ((language || args.host || args.domain || args.url_prefix) && mode !== "web") {
    throw new TypeError("Для поиска по языку, хосту, домену или адресу выберите web.");
  }
  if (args.image_orientation && mode !== "images") throw new TypeError("Ориентацию задают только для images.");
  if ([site, args.host, args.domain, args.url_prefix].filter(Boolean).length > 1) {
    throw new TypeError("Выберите одно ограничение адреса. Для сайта укажите site, для точного хоста — host, для зоны — domain, для начала адреса — url_prefix.");
  }
  if (region && ["maps", "chat"].includes(mode)) throw new TypeError("Добавьте город в текст запроса.");
  if (mode === "chat") return modes.chat;
  const target = new URL(modes[mode]);
  if (mode === "reverse_image") {
    target.searchParams.set("rpt", "imageview");
    target.searchParams.set("url", imageAddress(query));
  } else if (mode === "images") {
    target.searchParams.set("text", refined);
    if (site) target.searchParams.set("site", site);
    if (file_type) {
      if (!/^(png|jpe?g|gif)$/iu.test(file_type)) throw new TypeError("Выберите PNG, JPG или GIF.");
      target.searchParams.set("itype", file_type.toLowerCase().replace("jpeg", "jpg"));
    }
    if (args.image_size) target.searchParams.set("isize", args.image_size);
    if (args.image_color) target.searchParams.set("icolor", args.image_color);
    if (args.image_orientation) target.searchParams.set("iorient", args.image_orientation);
  } else {
    const words = [refined, ...(args.required_words ?? []).map(w => "+" + w), ...(args.word_forms ?? []).map(w => "!" + w),
      site && `site:${site}`, file_type && `mime:${file_type}`,
      language && `lang:${language}`].filter(Boolean).join(" ");
    const scope = args.host ? "host:" + args.host : args.domain ? "domain:" + args.domain :
      args.url_prefix ? "url:" + args.url_prefix + "*" : "";
    target.searchParams.set("text", scope ? words + " " + scope : words);
  }
  if (region) target.searchParams.set("lr", region);
  if (page > 1) target.searchParams.set("p", String(page - 1));
  return target.href;
}

await plugin({
  id: "yandex-search", title: "Яндекс Поиск", modes,
  extract: Object.keys(modes), paged: ["web", "videos"],
  directModes: ["web", "images", "videos", "maps", "reverse_image", "ai_overview"],
  filters: { ...commonFilters,
    required_words: wordList("Обязательные слова. Каждое должно быть видно в заголовке или фрагменте, только web."),
    word_forms: wordList("Точные словоформы в заголовке или фрагменте, только web."),
    host: text(253, "Точный хост без поддоменов, например docs.python.org. Только web. Используйте вместо site.", commonFilters.site.pattern),
    domain: text(63, "Доменная зона, например ru, только web.", "^[A-Za-z][A-Za-z0-9-]*$"),
    url_prefix: text(260, "Начало адреса без протокола и звёздочки, например docs.python.org/3/, только web.",
      "^[A-Za-z0-9][A-Za-z0-9.-]*\\.[A-Za-z0-9]+/[^\\s*\"]*$"),
    image_orientation: choice(["horizontal", "vertical", "square"], "Ориентация картинки для images."),
    region: {
    type: "string", minLength: 1, maxLength: 10, pattern: "^[0-9]+$", description: "Код региона Яндекса.",
  } },
  urlFor,
}).serve();

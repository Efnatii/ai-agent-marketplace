import { commonFilters, imageAddress, plugin } from "./search-mcp.mjs";

const modes = {
  web: "https://yandex.ru/search/",
  images: "https://yandex.ru/images/search",
  videos: "https://yandex.ru/video/search",
  maps: "https://yandex.ru/maps/",
  reverse_image: "https://yandex.ru/images/search",
};

function urlFor({ mode, query, site, file_type, language, region, page }) {
  if ((site || file_type || language) && mode !== "web") {
    throw new TypeError("site, file_type и language доступны в режиме web.");
  }
  if (region && mode === "maps") throw new TypeError("Для Карт добавьте город к запросу.");
  const target = new URL(modes[mode]);
  if (mode === "reverse_image") {
    target.searchParams.set("rpt", "imageview");
    target.searchParams.set("url", imageAddress(query));
  } else {
    const words = [query, site && `site:${site}`, file_type && `mime:${file_type}`,
      language && `lang:${language}`].filter(Boolean).join(" ");
    target.searchParams.set("text", words);
  }
  if (region) target.searchParams.set("lr", region);
  if (page > 1) target.searchParams.set("p", String(page - 1));
  return target.href;
}

await plugin({
  id: "yandex-search", title: "Яндекс Поиск", modes,
  extract: ["web", "images", "videos"], paged: ["web", "videos"],
  filters: { ...commonFilters, region: {
    type: "string", minLength: 1, maxLength: 10, pattern: "^[0-9]+$", description: "Код региона Яндекса.",
  } },
  urlFor,
  accepts: value => {
    try {
      const { protocol, hostname } = new URL(value);
      return protocol === "https:" && ["yandex.ru", "www.yandex.ru", "yandex.com", "www.yandex.com",
        "ya.ru", "www.ya.ru", "passport.yandex.ru", "passport.yandex.com"].includes(hostname);
    } catch { return false; }
  },
}).serve();

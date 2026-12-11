import { commonFilters, imageAddress, plugin, refineQuery } from "./search-mcp.mjs";

const modes = {
  web: "https://yandex.ru/search/",
  images: "https://yandex.ru/images/search",
  videos: "https://yandex.ru/video/search",
  maps: "https://yandex.ru/maps/",
  reverse_image: "https://yandex.ru/images/search",
  ai_overview: "https://yandex.ru/search/",
  chat: "https://alice.yandex.ru/",
};

function urlFor(args) {
  const { mode, query, site, file_type, language, region, page } = args;
  const refined = refineQuery(args, "yandex");
  if ((site || file_type || language) && mode !== "web") {
    throw new TypeError("site, file_type и language доступны в режиме web.");
  }
  if (region && ["maps", "chat"].includes(mode)) throw new TypeError("Добавьте город в текст запроса.");
  if (mode === "chat") return modes.chat;
  const target = new URL(modes[mode]);
  if (mode === "reverse_image") {
    target.searchParams.set("rpt", "imageview");
    target.searchParams.set("url", imageAddress(query));
  } else {
    const words = [refined, site && `site:${site}`, file_type && `mime:${file_type}`,
      language && `lang:${language}`].filter(Boolean).join(" ");
    target.searchParams.set("text", words);
  }
  if (region) target.searchParams.set("lr", region);
  if (page > 1) target.searchParams.set("p", String(page - 1));
  return target.href;
}

await plugin({
  id: "yandex-search", title: "Яндекс Поиск", modes,
  extract: Object.keys(modes), paged: ["web", "videos"],
  directModes: ["web", "images", "videos", "maps", "reverse_image", "ai_overview"],
  filters: { ...commonFilters, region: {
    type: "string", minLength: 1, maxLength: 10, pattern: "^[0-9]+$", description: "Код региона Яндекса.",
  } },
  urlFor,
}).serve();
